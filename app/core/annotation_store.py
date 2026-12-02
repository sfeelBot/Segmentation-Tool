"""JSON 어노테이션 읽기·쓰기 + RLE 코덱."""
import json
import threading
import uuid
import weakref
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.core import project as _project
from app.core.file_io import atomic_write
from app.core.logger import get_logger

log = get_logger(__name__)

DEFAULT_PALETTE: list[tuple[int, int, int]] = [
    (  0,   0,   0),  # 0 background
    (255,  59,  59),  # 1
    ( 59, 255,  59),  # 2
    ( 59, 130, 255),  # 3
    (255, 230,  59),  # 4
    (255,  59, 255),  # 5
    ( 59, 255, 255),  # 6
    (255, 140,  59),  # 7
]


@dataclass
class ClassDef:
    class_id: int
    name: str
    color: tuple[int, int, int]


@dataclass
class AnnotationItem:
    annotation_id: str
    class_id: int
    type: str           # "polygon" | "brush_mask"
    order: int = 0
    # polygon
    points: list[tuple[float, float]] = field(default_factory=list)
    # brush_mask (decoded, stored as (H,W) uint8 in memory)
    mask: np.ndarray | None = None
    width: int = 0
    height: int = 0


# ── 클래스 I/O ────────────────────────────────────────────────────────────────

# classes.json 파싱 결과 캐시 — 오버레이 rebuild 마다 파일을 다시 읽지 않는다.
# 키는 (경로, mtime_ns, size). save_classes 는 무조건 무효화한다(mtime 해상도 방어).
_classes_cache: "tuple[tuple, list[ClassDef]] | None" = None
_classes_cache_lock = threading.Lock()


def _classes_cache_clear() -> None:
    global _classes_cache
    with _classes_cache_lock:
        _classes_cache = None


def load_classes() -> list[ClassDef]:
    global _classes_cache
    f = _project.classes_file()
    try:
        st = f.stat()
    except OSError:
        return _default_classes()
    key = (str(f), st.st_mtime_ns, st.st_size)
    with _classes_cache_lock:
        hit = _classes_cache
    if hit is not None and hit[0] == key:
        return list(hit[1])
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        classes = [ClassDef(**c) for c in data]
    except Exception:
        return _default_classes()
    with _classes_cache_lock:
        _classes_cache = (key, classes)
    return list(classes)


def save_classes(classes: list[ClassDef]) -> None:
    _project.classes_file().parent.mkdir(parents=True, exist_ok=True)
    _project.classes_file().write_text(
        json.dumps([{"class_id": c.class_id, "name": c.name, "color": list(c.color)}
                    for c in classes], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _classes_cache_clear()


def _default_classes() -> list[ClassDef]:
    return [
        ClassDef(0, "background", (0, 0, 0)),
        ClassDef(1, "object",     (255, 59, 59)),
    ]


# ── 어노테이션 I/O ────────────────────────────────────────────────────────────

def has_annotations(image_path: Path) -> bool:
    """이 이미지에 어노테이션이 하나라도 있는지, RLE 디코딩 없이(가볍게) 확인.
    대형 프로젝트를 일괄 처리할 때(내보내기 등) load() 전에 필터링용으로 쓴다."""
    json_path = _ann_path(image_path)
    if not json_path.exists():
        return False
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(data.get("annotations"))


def load(image_path: Path) -> list[AnnotationItem]:
    json_path = _ann_path(image_path)
    if not json_path.exists():
        return []
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return []

    items: list[AnnotationItem] = []
    for a in data.get("annotations", []):
        if a["type"] == "polygon":
            items.append(AnnotationItem(
                annotation_id=a["annotation_id"],
                class_id=a["class_id"],
                type="polygon",
                order=a.get("order", 0),
                points=[tuple(p) for p in a["points"]],
            ))
        elif a["type"] == "brush_mask":
            w, h = a["width"], a["height"]
            try:
                mask = rle_decode(a.get("rle", ""), h, w)
            except MemoryError as exc:   # numpy _ArrayMemoryError는 MemoryError 서브클래스
                log.warning(
                    f"brush_mask 디코딩 실패(메모리 부족) — "
                    f"annotation_id={a.get('annotation_id')} 건너뜀 "
                    f"(image={image_path.name}, {w}x{h}): {exc}"
                )
                continue
            items.append(AnnotationItem(
                annotation_id=a["annotation_id"],
                class_id=a["class_id"],
                type="brush_mask",
                order=a.get("order", 0),
                mask=mask,
                width=w,
                height=h,
            ))
    return sorted(items, key=lambda x: x.order)


def save(image_path: Path, annotations: list[AnnotationItem],
         img_w: int, img_h: int) -> None:
    _project.annotations_dir().mkdir(parents=True, exist_ok=True)
    ok_flag = get_ok(image_path)   # preserve existing ok flag
    ann_list = []
    for i, a in enumerate(annotations):
        a.order = i
        if a.type == "polygon":
            ann_list.append({
                "annotation_id": a.annotation_id,
                "class_id": a.class_id,
                "type": "polygon",
                "order": i,
                "points": [[p[0], p[1]] for p in a.points],
            })
        elif a.type == "brush_mask" and a.mask is not None:
            rle = rle_encode(a.mask)
            if not rle:   # 빈 마스크는 저장하지 않음 — 별도 mask.any() 전체 스캔 불필요
                continue
            ann_list.append({
                "annotation_id": a.annotation_id,
                "class_id": a.class_id,
                "type": "brush_mask",
                "order": i,
                "width": a.width,
                "height": a.height,
                "rle": rle,
            })

    doc = {
        "version": "1.0",
        "image": image_path.name,
        "width": img_w,
        "height": img_h,
        "annotations": ann_list,
    }
    if ok_flag:
        doc["ok"] = True
    atomic_write(_ann_path(image_path), lambda p: p.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
    ))


def new_id() -> str:
    return str(uuid.uuid4())


def _ann_path(image_path: Path) -> Path:
    return _project.annotations_dir() / f"{image_path.stem}.json"


# ── 라벨 상태 / OK 플래그 ──────────────────────────────────────────────────────

def get_label_status(image_path: Path) -> str:
    """Return 'labeled', 'ok', or 'unlabeled'."""
    json_path = _ann_path(image_path)
    if not json_path.exists():
        return "unlabeled"
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
        if data.get("ok"):
            return "ok"
        if data.get("annotations"):
            return "labeled"
    except Exception:
        pass
    return "unlabeled"


def get_ok(image_path: Path) -> bool:
    json_path = _ann_path(image_path)
    if not json_path.exists():
        return False
    try:
        return bool(json.loads(json_path.read_text(encoding="utf-8")).get("ok", False))
    except Exception:
        return False


def set_ok(image_path: Path, ok: bool, img_w: int = 0, img_h: int = 0) -> None:
    _project.annotations_dir().mkdir(parents=True, exist_ok=True)
    json_path = _ann_path(image_path)
    try:
        data = json.loads(json_path.read_text(encoding="utf-8")) if json_path.exists() else {}
    except Exception:
        data = {}
    data.setdefault("version", "1.0")
    data.setdefault("image", image_path.name)
    if img_w:
        data["width"] = img_w
    if img_h:
        data["height"] = img_h
    if ok:
        data["ok"] = True
    else:
        data.pop("ok", None)
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def set_ok_and_clear_annotations(image_path: Path) -> None:
    """Mark one image OK and clear labels with one atomic JSON replacement.

    This intentionally does not open or decode the image (or brush masks).  Existing
    metadata such as image dimensions is retained.  Repeating the operation is safe.
    """
    ann_dir = _project.annotations_dir()
    ann_dir.mkdir(parents=True, exist_ok=True)
    json_path = _ann_path(image_path)
    if json_path.exists():
        data = json.loads(json_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"Annotation document must be a JSON object: {json_path}")
    else:
        data = {}
    data.setdefault("version", "1.0")
    data.setdefault("image", image_path.name)
    data["annotations"] = []
    data["ok"] = True

    atomic_write(json_path, lambda p: p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    ))


# ── RLE コーデック ─────────────────────────────────────────────────────────────

# 읽기 전용(잠금) 마스크의 인코딩 결과 캐시 — 변경 없는 재저장 시 20MP 마스크를 다시
# 훑지 않는다. 배열은 약한 참조로만 잡아(undo 메모리 예산 밖에서 마스크를 붙들지 않음)
# 죽은 배열의 항목은 콜백이 지우고, 적중 시 ref() is mask 로 id 재사용을 막는다.
# 쓰기 가능 배열(또는 쓰기 가능 base 의 뷰)은 캐시하지 않는다.
# 콜백은 GC 시점에 락 보유 중인 같은 스레드에서 재진입할 수 있어 RLock 을 쓴다.
_RLE_CACHE_MAX = 64
_rle_cache: "OrderedDict[int, tuple[weakref.ref, str]]" = OrderedDict()
_rle_cache_lock = threading.RLock()


def _rle_cache_clear() -> None:
    with _rle_cache_lock:
        _rle_cache.clear()


def _cacheable(mask: np.ndarray) -> bool:
    if mask.flags.writeable:
        return False
    base_flags = getattr(mask.base, "flags", None)
    return base_flags is None or not base_flags.writeable


def _encode_rows(mask: np.ndarray) -> str:
    """0이 아닌 행 범위만 평탄화해 인코딩한다(밖의 행은 전부 0이라 run 목록이 같다)."""
    rows = mask.any(axis=1)
    if not rows.any():
        return ""
    row0 = int(rows.argmax())
    row1 = len(rows) - int(rows[::-1].argmax())
    flat = mask[row0:row1].flatten()   # 항상 복사본 → 이후 메인 스레드 수정 영향 없음
    flat = (flat != 0).view(np.uint8)
    # int8로 캐스팅 후 diff — uint8 그대로 diff하면 1→0 하강엣지(-1)가
    # 부호없는 정수 언더플로우로 255가 되어 diff==-1 매칭이 항상 실패한다 (BUG-002).
    diff   = np.diff(flat.astype(np.int8), prepend=np.int8(0), append=np.int8(0))
    starts = np.where(diff == 1)[0]
    ends   = np.where(diff == -1)[0]
    # 경쟁 조건으로 전환 수가 불일치하는 경우 방어 처리
    n = min(len(starts), len(ends))
    if n == 0:
        return ""
    lengths = ends[:n] - starts[:n]
    pairs   = np.empty(n * 2, dtype=np.int64)
    pairs[0::2] = starts[:n] + row0 * mask.shape[1]
    pairs[1::2] = lengths
    return " ".join(map(str, pairs.tolist()))


def rle_encode(mask: np.ndarray) -> str:
    """numpy 벡터 연산으로 RLE 인코딩(행 범위 한정 + 잠금 마스크 결과 캐시)."""
    if not _cacheable(mask):
        return _encode_rows(mask)
    key = id(mask)
    with _rle_cache_lock:
        hit = _rle_cache.get(key)
        if hit is not None and hit[0]() is mask:
            _rle_cache.move_to_end(key)
            return hit[1]
    rle = _encode_rows(mask)

    def _drop(r, k=key):
        with _rle_cache_lock:
            if _rle_cache.get(k, (None,))[0] is r:
                del _rle_cache[k]

    with _rle_cache_lock:
        _rle_cache[key] = (weakref.ref(mask, _drop), rle)
        _rle_cache.move_to_end(key)
        while len(_rle_cache) > _RLE_CACHE_MAX:
            _rle_cache.popitem(last=False)
    return rle


def rle_decode(rle: str, height: int, width: int) -> np.ndarray:
    """numpy 파싱으로 RLE 디코딩. base 없는 배열을 돌려준다(view 의 쓰기 가능 base 때문에
    _cacheable 이 False 가 되지 않도록)."""
    m = np.zeros((height, width), dtype=np.uint8)
    flat = m.reshape(-1)  # m 의 view — 쓰기는 m 에 반영
    s = rle.strip()
    if not s:
        return m
    arr = np.fromstring(s, dtype=np.int64, sep=" ")
    starts  = arr[0::2].tolist()
    lengths = arr[1::2].tolist()
    for st, ln in zip(starts, lengths):
        flat[st: st + ln] = 1
    return m
