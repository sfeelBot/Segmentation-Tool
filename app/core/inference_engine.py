"""추론 엔진 — 체크포인트 로드, 전처리, 포워드 패스, 마스크 컬러화."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from PyQt6.QtGui import QImage

from app.core.dataset import IMAGENET_MEAN, IMAGENET_STD
from app.core.annotation_store import ClassDef, load_classes
from app.core import project as _project
from app.core.logger import get_logger

log = get_logger(__name__)


@dataclass
class ClassStat:
    class_id: int
    name: str
    color: tuple[int, int, int]
    pixel_pct: float


@dataclass
class BlobStat:
    """연결 요소(blob) 하나의 통계 — Excel 내보내기·필터링에 쓰인다."""
    blob_id: int
    class_id: int
    class_name: str
    pixel_count: int
    mean_confidence: float   # 0~1
    min_confidence: float
    max_confidence: float
    centroid_x: float
    centroid_y: float
    bbox_x: int
    bbox_y: int
    bbox_w: int
    bbox_h: int


@dataclass
class InferenceResult:
    class_map: np.ndarray          # (H, W) int64 — 필터 적용 후 원본 해상도
    raw_class_map: np.ndarray      # (H, W) int64 — 필터 적용 전 원본 argmax 클래스맵 (재필터링용)
    confidence_map: np.ndarray     # (H, W) float32 — 픽셀별 최고 클래스 확률 (재필터링용)
    overlay_image: QImage          # 원본 + 컬러 마스크 블렌딩 결과 (QPixmap 변환은 GUI 스레드에서)
    class_stats: list[ClassStat]
    blobs: list[BlobStat]


PreparedInference = tuple[dict, torch.device]


def prepare_inference(model: nn.Module, checkpoint_path: Path | str) -> PreparedInference:
    """일괄 추론에서 체크포인트와 모델 가중치를 한 번만 준비한다."""
    device = _pick_device()
    ckpt = torch.load(str(checkpoint_path), map_location=device)
    model.load_state_dict(ckpt.get("model_state_dict", ckpt), strict=False)
    model.to(device).eval()
    return ckpt, device


def run(
    model: nn.Module,
    image_path: Path | str,
    checkpoint_path: Path | str,
    opacity: float = 0.5,
    min_confidence: float = 0.0,
    min_pixel_size: int = 0,
    prepared: PreparedInference | None = None,
    classes: list[ClassDef] | None = None,
) -> InferenceResult:
    """
    Returns InferenceResult.
    opacity: 0.0 = 원본만, 1.0 = 마스크만
    min_confidence: blob 평균 신뢰도 하한 (0~1) — 미달 blob은 배경으로 제거
    min_pixel_size: blob 최소 픽셀 수 — 미달 blob은 배경으로 제거
    classes: None이면 현재 프로젝트의 classes.json (load_classes()) 사용 — 기존 호출부는
        인자를 넘기지 않으므로 동작 변화 없음. 프로젝트 독립적으로 클래스를 지정하고 싶으면
        (예: 존 분석 탭) 직접 채워서 넘긴다.
    """
    classes  = classes if classes is not None else load_classes()
    cls_map  = {c.class_id: c for c in classes}
    ckpt, device = prepared or prepare_inference(model, checkpoint_path)

    # ── 이미지 전처리 ──────────────────────────────────────────────────────────
    pil_img = Image.open(str(image_path)).convert("RGB")
    orig_w, orig_h = pil_img.size

    import torchvision.transforms.functional as TF  # 지연 임포트 — 콜드 기동 단축

    # 학습 시와 같은 크기로 resize (체크포인트 config 없으면 512×512)
    infer_size = _infer_size_from_ckpt(ckpt)
    resized = pil_img.resize(infer_size, Image.BILINEAR)
    img_np  = np.array(resized, dtype=np.uint8)
    tensor  = TF.to_tensor(img_np)
    tensor  = TF.normalize(tensor, IMAGENET_MEAN, IMAGENET_STD)
    tensor  = tensor.unsqueeze(0).to(device)   # (1, 3, H, W)

    # ── 포워드 패스 ───────────────────────────────────────────────────────────
    with torch.no_grad():
        output = model(tensor)                 # (1, C, H, W)
        probs  = torch.softmax(output, dim=1)

    conf_small, class_map_small = probs.max(dim=1)   # 둘 다 (1, h, w)
    conf_small      = conf_small.squeeze(0).cpu().numpy().astype(np.float32)
    class_map_small = class_map_small.squeeze(0).cpu().numpy()

    # ── 원본 해상도로 리사이즈 ────────────────────────────────────────────────
    raw_class_map = np.array(
        Image.fromarray(class_map_small.astype(np.uint8)).resize(
            (orig_w, orig_h), Image.NEAREST
        ),
        dtype=np.int64,
    )
    confidence_map = np.array(
        Image.fromarray(conf_small).resize((orig_w, orig_h), Image.BILINEAR),
        dtype=np.float32,
    )

    # ── blob 분석 + threshold 필터링 ─────────────────────────────────────────
    class_map, blobs = _compute_blobs_and_filter(
        raw_class_map, confidence_map, classes, min_confidence, min_pixel_size
    )

    # ── 컬러화 + 블렌딩 ───────────────────────────────────────────────────────
    overlay_img = _colorize_and_blend(
        pil_img, class_map, cls_map, opacity
    )

    # ── 클래스 통계 ───────────────────────────────────────────────────────────
    total = class_map.size
    stats: list[ClassStat] = []
    for c in classes:
        pct = float((class_map == c.class_id).sum()) / total * 100.0
        stats.append(ClassStat(c.class_id, c.name, c.color, round(pct, 2)))
    stats.sort(key=lambda s: s.pixel_pct, reverse=True)

    return InferenceResult(
        class_map=class_map,
        raw_class_map=raw_class_map,
        confidence_map=confidence_map,
        overlay_image=overlay_img,
        class_stats=stats,
        blobs=blobs,
    )


def run_sliding_window(
    model: nn.Module,
    image_path: Path | str,
    checkpoint_path: Path | str,
    overlap: int = 64,
    opacity: float = 0.5,
    min_confidence: float = 0.0,
    min_pixel_size: int = 0,
    prepared: PreparedInference | None = None,
    classes: list[ClassDef] | None = None,
) -> InferenceResult:
    """패치 학습 모델용 슬라이딩 윈도우 추론.

    1) 체크포인트 로드 + patch_size 확인
    2) 원본 이미지를 stride = patch_size - overlap 간격으로 패치 분할
    3) 각 패치 추론 → 소프트맥스 확률 누적
    4) 겹치는 영역 평균(weighted blend) → argmax → class_map
    5) 결과를 원본 해상도로 오버레이 합성

    classes: None이면 load_classes() 폴백 (run()과 동일 규약).
    """
    classes = classes if classes is not None else load_classes()
    cls_map = {c.class_id: c for c in classes}
    ckpt, device = prepared or prepare_inference(model, checkpoint_path)

    pil_img = Image.open(str(image_path)).convert("RGB")
    orig_w, orig_h = pil_img.size
    pw, ph = _infer_size_from_ckpt(ckpt)   # 패치 크기
    n_classes = len(classes)

    stride_x = max(1, pw - overlap)
    stride_y = max(1, ph - overlap)

    # 확률 누적 배열: float16 로 메모리 절약 (C × H × W)
    acc    = np.zeros((n_classes, orig_h, orig_w), dtype=np.float32)
    counts = np.zeros((orig_h, orig_w), dtype=np.float32)

    # 패치 좌표 목록 생성 (경계 근처는 이미지 안으로 클리핑)
    patches: list[tuple[int, int]] = []
    y = 0
    while True:
        y1 = min(y + ph, orig_h);  y0 = y1 - ph
        x = 0
        while True:
            x1 = min(x + pw, orig_w);  x0 = x1 - pw
            patches.append((x0, y0))
            if x1 >= orig_w:
                break
            x += stride_x
        if y1 >= orig_h:
            break
        y += stride_y

    # 배치 추론 (batch_size=4 로 GPU 효율화)
    batch_size = 4
    for i in range(0, len(patches), batch_size):
        batch_coords = patches[i : i + batch_size]
        tensors = []
        for x0, y0 in batch_coords:
            patch  = pil_img.crop((x0, y0, x0 + pw, y0 + ph))
            t      = _preprocess_patch(patch)
            tensors.append(t)
        batch = torch.cat(tensors, dim=0).to(device)
        with torch.no_grad():
            out   = model(batch)                                      # (B, C, ph, pw)
            probs = torch.softmax(out, dim=1).cpu().numpy().astype(np.float32)  # (B, C, ph, pw)
        for j, (x0, y0) in enumerate(batch_coords):
            acc[:, y0:y0+ph, x0:x0+pw]  += probs[j]
            counts[y0:y0+ph, x0:x0+pw]  += 1.0

    # 평균 → argmax / confidence
    counts = np.maximum(counts, 1.0)
    probs_avg = acc / counts[None]
    confidence_map = probs_avg.max(axis=0).astype(np.float32)
    raw_class_map  = probs_avg.argmax(axis=0).astype(np.int64)

    class_map, blobs = _compute_blobs_and_filter(
        raw_class_map, confidence_map, classes, min_confidence, min_pixel_size
    )

    overlay_img = _colorize_and_blend(pil_img, class_map, cls_map, opacity)
    total = class_map.size
    stats = sorted(
        [ClassStat(c.class_id, c.name, c.color,
                   round(float((class_map == c.class_id).sum()) / total * 100, 2))
         for c in classes],
        key=lambda s: s.pixel_pct, reverse=True,
    )
    return InferenceResult(
        class_map=class_map,
        raw_class_map=raw_class_map,
        confidence_map=confidence_map,
        overlay_image=overlay_img,
        class_stats=stats,
        blobs=blobs,
    )


def refilter(
    raw_class_map: np.ndarray,
    confidence_map: np.ndarray,
    image_path_or_pil: "Path | str | Image.Image",
    min_confidence: float,
    min_pixel_size: int,
    opacity: float,
    classes: list[ClassDef] | None = None,
    *,
    build_overlay: bool = True,
) -> InferenceResult:
    """모델 재실행 없이 threshold 만 바꿔 InferenceResult를 재계산.

    build_overlay=False: 이미지를 열지도 합성하지도 않고 overlay_image는 null QImage —
    호출부가 reblend 등으로 직접 채울 때만 쓴다(zone 탭, 20MP 재디코딩 회피).

    UI(추론 탭)에서 min_confidence/min_pixel_size 슬라이더·스핀박스 값이 바뀔 때
    호출한다 — numpy/cv2 연산만 수행하므로 opacity 슬라이더처럼 forward pass를
    다시 돌리지 않는다.

    classes: None이면 load_classes() 폴백 (run()과 동일 규약).
    """
    classes = classes if classes is not None else load_classes()
    cls_map = {c.class_id: c for c in classes}
    class_map, blobs = _compute_blobs_and_filter(
        raw_class_map, confidence_map, classes, min_confidence, min_pixel_size
    )
    if build_overlay:
        pil_img = (
            image_path_or_pil if isinstance(image_path_or_pil, Image.Image)
            else Image.open(str(image_path_or_pil)).convert("RGB")
        )
        overlay_img = _colorize_and_blend(pil_img, class_map, cls_map, opacity)
    else:
        overlay_img = QImage()

    total = class_map.size
    stats = sorted(
        [ClassStat(c.class_id, c.name, c.color,
                   round(float((class_map == c.class_id).sum()) / total * 100, 2))
         for c in classes],
        key=lambda s: s.pixel_pct, reverse=True,
    )
    return InferenceResult(
        class_map=class_map,
        raw_class_map=raw_class_map,
        confidence_map=confidence_map,
        overlay_image=overlay_img,
        class_stats=stats,
        blobs=blobs,
    )


def reblend(
    result: InferenceResult,
    image_path_or_pil: "Path | str | Image.Image",
    opacity: float,
) -> QImage:
    """기존 필터 결과를 유지한 채 오버레이만 다시 합성한다.

    QImage를 반환한다 — QPixmap 생성은 스레드 세이프하지 않으므로 호출부(GUI 스레드)에서
    QPixmap.fromImage()로 변환해야 한다.
    """
    pil_img = (
        image_path_or_pil if isinstance(image_path_or_pil, Image.Image)
        else Image.open(str(image_path_or_pil)).convert("RGB")
    )
    return _colorize_and_blend(
        pil_img, result.class_map,
        {c.class_id: c for c in load_classes()}, opacity,
    )


def colorize_class_map(
    class_map: np.ndarray,
    image_path_or_pil: "Path | str | Image.Image",
    opacity: float,
) -> QImage:
    """임의의 class_map 배열로 직접 합성 — InferenceResult를 요구하지 않는다.

    호출자가 수동 보정(브러시) 등을 반영한 class_map 사본을 만들어 넘기는 용도.
    원본 result.class_map 등은 건드리지 않는다(호출자 책임).
    """
    pil_img = (
        image_path_or_pil if isinstance(image_path_or_pil, Image.Image)
        else Image.open(str(image_path_or_pil)).convert("RGB")
    )
    return _colorize_and_blend(
        pil_img, class_map,
        {c.class_id: c for c in load_classes()}, opacity,
    )


def blob_at(result: InferenceResult, x: int, y: int) -> BlobStat | None:
    """class_map(원본 해상도) 위의 정수 픽셀 좌표 (x, y)가 속한 blob을 반환한다.

    result.blobs는 _compute_blobs_and_filter()가 filtered class_map(거부된 blob은
    이미 배경 0으로 지워진 상태) 위에서 클래스별로 순서대로(래스터 스캔 순서) 담아둔
    것이다. 여기서 같은 filtered class_map을 동일 클래스·8-connectivity로 다시
    라벨링하면, 로컬 라벨 번호(1..n)는 거부된 blob이 이미 없으므로 result.blobs의
    (같은 class_id로 필터링한) 순서와 1:1 대응한다 — 별도 매칭/캐시 구조 불필요.
    """
    h, w = result.class_map.shape
    if not (0 <= x < w and 0 <= y < h):
        return None
    cid = int(result.class_map[y, x])
    if cid == 0:
        return None
    mask = (result.class_map == cid).astype(np.uint8)
    n_labels, labels = cv2.connectedComponentsWithStats(mask, connectivity=8)[:2]
    local_label = int(labels[y, x])
    if local_label == 0:
        return None
    same_class = [b for b in result.blobs if b.class_id == cid]
    idx = local_label - 1
    if not (0 <= idx < len(same_class)):
        return None
    return same_class[idx]


def export_blobs_to_excel(rows: list[tuple[str, BlobStat]], out_path: Path) -> None:
    """(이미지파일명, BlobStat) 목록을 xlsx로 저장 — 헤더만 볼드, 시트 1개."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "blobs"
    headers = [
        "이미지파일명", "blob_id", "class_id", "클래스명", "픽셀수(면적)",
        "평균 신뢰도(%)", "최소 신뢰도(%)", "최대 신뢰도(%)",
        "중심x", "중심y", "bbox_x", "bbox_y", "bbox_w", "bbox_h",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for image_name, b in rows:
        ws.append([
            image_name, b.blob_id, b.class_id, b.class_name, b.pixel_count,
            round(b.mean_confidence * 100, 2),
            round(b.min_confidence * 100, 2),
            round(b.max_confidence * 100, 2),
            round(b.centroid_x, 1), round(b.centroid_y, 1),
            b.bbox_x, b.bbox_y, b.bbox_w, b.bbox_h,
        ])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


def _preprocess_patch(patch: Image.Image) -> torch.Tensor:
    """PIL 패치 → 정규화된 (1, 3, H, W) 텐서."""
    import torchvision.transforms.functional as TF  # 지연 임포트 — 콜드 기동 단축

    img_np = np.array(patch, dtype=np.uint8)
    t = TF.to_tensor(img_np)
    t = TF.normalize(t, [0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    return t.unsqueeze(0)


def _infer_mode_from_ckpt(ckpt: dict) -> str:
    """체크포인트에 저장된 sample_mode 반환. 없으면 'resize'."""
    cfg = ckpt.get("config", {})
    return cfg.get("sample_mode", "resize")


def list_checkpoints() -> list[Path]:
    ckpt_dir = _project.checkpoints_dir()
    if not ckpt_dir.exists():
        return []
    return sorted(ckpt_dir.glob("*.pt"), key=lambda p: p.stat().st_mtime)


@dataclass
class CheckpointMeta:
    path: Path
    epoch: int
    train_loss: float
    val_loss: float
    mean_iou: float
    model_source: str = ""   # "preset:simple_unet" | "loaded" | ""


def load_checkpoint_meta(path: Path) -> CheckpointMeta:
    """model_state_dict를 제외한 스칼라 메타데이터만 읽는다."""
    try:
        ckpt = torch.load(str(path), map_location="cpu")
        metrics = ckpt.get("metrics", {})
        cfg     = ckpt.get("config", {})
        return CheckpointMeta(
            path         = path,
            epoch        = int(ckpt.get("epoch", 0)),
            train_loss   = float(ckpt.get("train_loss", float("nan"))),
            val_loss     = float(ckpt.get("val_loss",   float("nan"))),
            mean_iou     = float(metrics.get("mean_iou", float("nan"))),
            model_source = str(cfg.get("model_source", "")),
        )
    except Exception:
        return CheckpointMeta(path=path, epoch=0,
                              train_loss=float("nan"),
                              val_loss=float("nan"),
                              mean_iou=float("nan"),
                              model_source="")


def load_model_from_ckpt(ckpt_path: Path) -> "nn.Module | None":
    """체크포인트 메타에서 model_source 를 읽어 자동으로 모델 인스턴스화.
    프리셋 모델이면 fresh weights 로 반환, 알 수 없으면 None.

    체크포인트 자체에 저장된 num_classes(2026-11-05 이후 학습분)를 생성자에
    전달해 출력 채널 수를 실제 학습 때와 맞춘다 — 넘기지 않으면 프리셋 기본값
    (2)로 고정돼, 클래스가 2개보다 많은 프로젝트에서는 나중에 실제 추론 시
    `load_state_dict`가 head 레이어 shape mismatch로 터진다. num_classes가
    없는(이 수정 이전에 저장된) 구 체크포인트는 현재 프로젝트의 라벨 클래스
    수로 최선을 다해 추정한다."""
    try:
        ckpt = torch.load(str(ckpt_path), map_location="cpu")
        cfg  = ckpt.get("config", {})
        src  = cfg.get("model_source", "")
    except Exception:
        log.exception(f"체크포인트 로드 실패: {ckpt_path}")
        return None

    if not src.startswith("preset:"):
        return None

    key = src[len("preset:"):]
    num_classes = cfg.get("num_classes")
    if num_classes is None:
        try:
            num_classes = len(load_classes())
        except Exception:
            num_classes = None
    try:
        from app.model_presets import load_preset_code
        from app.core.model_loader import load_from_code
        code = load_preset_code(key)
        if not code:
            log.error(f"프리셋 '{key}' 코드 파일을 찾을 수 없음 — {ckpt_path}")
            return None
        result = load_from_code(code, num_classes=num_classes)
        if not result.ok:
            log.error(f"프리셋 '{key}' 재구성 실패 — {ckpt_path}: {result.error}")
        return result.model if result.ok else None
    except Exception:
        log.exception(f"프리셋 '{key}' 재구성 중 예외 — {ckpt_path}")
        return None


def model_source_label(source: str) -> str:
    """model_source 문자열을 사람이 읽기 쉬운 짧은 이름으로 변환."""
    if not source:
        return "—"
    if source == "loaded":
        return "사용자 모델"
    if source.startswith("preset:"):
        key = source[len("preset:"):]
        try:
            from app.model_presets import preset_by_key
            info = preset_by_key(key)
            if info:
                return info.title.split("(")[0].strip()
        except Exception:
            pass
        return key
    return source


# ── 내부 헬퍼 ─────────────────────────────────────────────────────────────────

def _compute_blobs_and_filter(
    class_map: np.ndarray,
    confidence_map: np.ndarray,
    classes: list[ClassDef],
    min_confidence: float,
    min_pixel_size: int,
) -> tuple[np.ndarray, list[BlobStat]]:
    """클래스별 연결 요소(blob)를 분리해 threshold 미달 blob은 배경(0)으로 되돌린다.

    class_id == 0(배경)은 blob 대상에서 제외. 인자로 받은 class_map은 mutate하지 않으며,
    실제 reject가 있을 때만 복사한다. blob_id는 이미지 전체 기준 1부터 순차 부여.
    """
    filtered = class_map
    blobs: list[BlobStat] = []
    name_by_id = {c.class_id: c.name for c in classes}
    blob_id = 1

    for cid, n_labels, labels, stats, centroids, mean_per_label in _blob_table(class_map, confidence_map):
        reject_labels: list[int] = []
        for lbl in range(1, n_labels):   # 0 = 배경 라벨
            pixel_count = int(stats[lbl, cv2.CC_STAT_AREA])
            mean_conf = float(mean_per_label[lbl])

            if mean_conf < min_confidence or pixel_count < min_pixel_size:
                reject_labels.append(lbl)
                continue

            cx, cy = centroids[lbl]
            bx, by = int(stats[lbl, cv2.CC_STAT_LEFT]), int(stats[lbl, cv2.CC_STAT_TOP])
            bw, bh = int(stats[lbl, cv2.CC_STAT_WIDTH]), int(stats[lbl, cv2.CC_STAT_HEIGHT])
            blob_conf = confidence_map[by:by + bh, bx:bx + bw][
                labels[by:by + bh, bx:bx + bw] == lbl
            ].astype(np.float64)
            blobs.append(BlobStat(
                blob_id=blob_id,
                class_id=cid,
                class_name=name_by_id.get(cid, f"class_{cid}"),
                pixel_count=pixel_count,
                mean_confidence=mean_conf,
                min_confidence=float(blob_conf.min()),
                max_confidence=float(blob_conf.max()),
                centroid_x=float(cx),
                centroid_y=float(cy),
                bbox_x=int(stats[lbl, cv2.CC_STAT_LEFT]),
                bbox_y=int(stats[lbl, cv2.CC_STAT_TOP]),
                bbox_w=int(stats[lbl, cv2.CC_STAT_WIDTH]),
                bbox_h=int(stats[lbl, cv2.CC_STAT_HEIGHT]),
            ))
            blob_id += 1

        if reject_labels:
            if filtered is class_map:
                filtered = class_map.copy()
            reject_lut = np.zeros(n_labels, dtype=bool)
            reject_lut[reject_labels] = True
            filtered[reject_lut[labels]] = 0   # np.isin과 같은 마스크, 정렬 없는 룩업

    return filtered, blobs


# perf 2026-11-30 T5: threshold(min_confidence/min_pixel_size)와 무관한 클래스별 블랍 표
# (연결요소 라벨·stats·중심점·bincount 평균 신뢰도)를 마지막 입력 1쌍에 대해 캐시한다.
# 키는 두 배열 객체의 `is` 동일성이고 값이 두 배열의 강한 참조를 쥐어 id 재사용이 없다.
# 같은 배열 객체를 호출 사이에 in-place 수정하는 사용은 지원하지 않는다(호출부는
# InferenceResult.raw_class_map/confidence_map을 읽기만 한다). 워커 스레드(추론 QThread)와
# GUI 스레드가 함께 부르므로 슬롯 읽기/쓰기는 락으로 보호하고, 표 자체는 읽기 전용이다.
_blob_table_lock = threading.Lock()
_blob_table_cache: tuple[np.ndarray, np.ndarray, list[tuple]] | None = None


def _blob_table(class_map: np.ndarray, confidence_map: np.ndarray) -> list[tuple]:
    """[(cid, n_labels, labels, stats, centroids, mean_per_label)] — 배경·빈 클래스 제외, cid 오름차순."""
    global _blob_table_cache
    with _blob_table_lock:
        cached = _blob_table_cache
    if cached is not None and cached[0] is class_map and cached[1] is confidence_map:
        return cached[2]

    table: list[tuple] = []
    flat_conf: np.ndarray | None = None
    for cid in _present_class_ids(class_map):
        if cid == 0:
            continue
        mask = (class_map == cid).view(np.uint8)
        n_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if n_labels <= 1:
            continue
        # per-blob mean confidence — 라벨별 O(H×W) 부울 인덱싱 대신 bincount로 전체 픽셀을
        # 한 번씩만 훑는다. min/max는 채택된 blob만 그 bbox 안에서 구한다 — 전체 픽셀
        # ufunc.at 산포가 느렸다(zone perf D7, 결과 동일).
        if flat_conf is None:
            flat_conf = confidence_map.ravel().astype(np.float64)
        flat_labels = labels.ravel()
        cnt = np.bincount(flat_labels, minlength=n_labels)
        sum_conf = np.bincount(flat_labels, weights=flat_conf, minlength=n_labels)
        mean_per_label = sum_conf / np.maximum(cnt, 1)
        for arr in (labels, stats, centroids, mean_per_label):
            arr.flags.writeable = False
        table.append((cid, n_labels, labels, stats, centroids, mean_per_label))

    with _blob_table_lock:
        _blob_table_cache = (class_map, confidence_map, table)
    return table


def _present_class_ids(class_map: np.ndarray) -> list[int]:
    """np.unique(class_map)와 같은 오름차순 id 목록 — 작은 음 아닌 정수면 bincount로 빠르게."""
    if class_map.size and np.can_cast(class_map.dtype, np.intp):
        lo, hi = int(class_map.min()), int(class_map.max())
        if lo >= 0 and hi < 65536:
            return [int(c) for c in np.flatnonzero(np.bincount(class_map.ravel()))]
    return [int(c) for c in np.unique(class_map)]


def _pick_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def _infer_size_from_ckpt(ckpt: dict) -> tuple[int, int]:
    cfg = ckpt.get("config", {})
    w   = cfg.get("image_w", 512)
    h   = cfg.get("image_h", 512)
    return (int(w), int(h))


# 화면 미리보기 오버레이 최대 크기 (annotation_canvas.py의 _MAX_OVERLAY_DIM과 동일 기준).
# class_map(원본 해상도, InferenceResult.class_map으로 반환/저장에 쓰임)은 절대 건드리지 않고
# 컬러화+블렌딩용 작업 배열만 여기서 로컬로 축소한다.
_MAX_OVERLAY_DIM = 2048


def _colorize_and_blend(
    orig: Image.Image,
    class_map: np.ndarray,
    cls_map: dict[int, ClassDef],
    opacity: float,
) -> QImage:
    """원본 + 컬러 마스크를 블렌딩한 QImage를 반환한다.

    QThread 워커에서도 호출되므로(run/run_sliding_window) QPixmap은 절대 만들지 않는다 —
    QPixmap은 GUI 스레드 전용이라 백그라운드 스레드에서 생성하면 undefined behavior다.
    QPixmap 변환이 필요한 호출부는 반드시 GUI 스레드에서 QPixmap.fromImage()를 사용한다.

    2026-11-12(zone perf D4): 본문을 순서 그대로 `_colorize_layer` + `_blend`로 나눴다 —
    Zone 탭이 색칠 레이어를 캐시해 불투명도 변경 시 블렌드만 다시 한다. 결과 동일.
    """
    _, color_img, foreground, (w, h) = _colorize_layer(class_map, cls_map)
    orig_np = np.array(orig.resize((w, h), Image.BILINEAR), dtype=np.uint8)
    return _blend(orig_np, color_img, foreground, opacity, w, h)


def overlay_size(shape: tuple[int, int]) -> tuple[int, int]:
    """`shape=(h, w)` class_map의 미리보기 오버레이 크기 `(w, h)` — 축소 규칙의 단일 출처."""
    h, w = shape
    max_dim = max(h, w)
    if max_dim <= _MAX_OVERLAY_DIM:
        return w, h
    scale = _MAX_OVERLAY_DIM / max_dim
    return max(1, round(w * scale)), max(1, round(h * scale))


def downscale_class_map(class_map: np.ndarray) -> np.ndarray:
    """미리보기 크기(`_MAX_OVERLAY_DIM`)로 NEAREST 축소한 int64 사본. 이미 작으면 입력 그대로."""
    nw, nh = overlay_size(class_map.shape)
    if (nh, nw) == class_map.shape:
        return class_map
    # class_map은 정수 클래스 ID이므로 NEAREST로만 축소 (보간 시 클래스 ID가 오염됨).
    # 원본 class_map 배열(호출자 소유)은 mutate하지 않고 새 배열을 만든다.
    return np.array(
        Image.fromarray(class_map.astype(np.uint8)).resize((nw, nh), Image.NEAREST),
        dtype=np.int64,
    )


def downscale_mask(mask: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """bool 마스크를 `shape=(h, w)`로 NEAREST 축소 — `downscale_class_map`과 같은 샘플 격자."""
    if mask.shape == tuple(shape):
        return mask
    h, w = shape
    return np.array(
        Image.fromarray(mask.astype(np.uint8)).resize((w, h), Image.NEAREST),
        dtype=bool,
    )


def colorize_work_map(
    class_map_work: np.ndarray, cls_map: dict[int, ClassDef],
) -> tuple[np.ndarray, np.ndarray]:
    """(color_img, foreground) — 이미 축소된 작업 배열을 클래스 색으로 칠한다."""
    h, w = class_map_work.shape
    if class_map_work.dtype.kind in "iu" and class_map_work.size and (
        class_map_work.dtype == np.uint8
        or (class_map_work.min() >= 0 and class_map_work.max() <= 255)
    ):
        # 값이 0..255면 256행 룩업 테이블로 색칠 (클래스별 == 불필요).
        # cv2.LUT는 단일 채널 입력에 3채널 LUT를 허용하지 않아(lutcn == cn 필요)
        # GRAY2BGR로 채널을 복제한 뒤 (256,1,3) LUT를 한 번 적용한다.
        lut = np.zeros((256, 3), dtype=np.uint8)
        for cid, cls in cls_map.items():
            if 0 <= cid <= 255:
                lut[cid] = cls.color
        idx = cv2.cvtColor(class_map_work.astype(np.uint8, copy=False), cv2.COLOR_GRAY2BGR)
        return cv2.LUT(idx, lut.reshape(256, 1, 3)), class_map_work != 0
    color_img = np.zeros((h, w, 3), dtype=np.uint8)
    for cid, cls in cls_map.items():
        color_img[class_map_work == cid] = cls.color
    return color_img, class_map_work != 0


def _colorize_layer(
    class_map: np.ndarray, cls_map: dict[int, ClassDef],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[int, int]]:
    """(class_map_work, color_img, foreground, (w, h)) — 미리보기 크기 축소 + 클래스 색칠."""
    class_map_work = downscale_class_map(class_map)
    color_img, foreground = colorize_work_map(class_map_work, cls_map)
    h, w = class_map_work.shape
    return class_map_work, color_img, foreground, (w, h)


def _blend(
    orig_np: np.ndarray, color_img: np.ndarray, foreground: np.ndarray,
    opacity: float, w: int, h: int,
) -> QImage:
    """(w, h)로 축소한 원본(BILINEAR, uint8 RGB) 위에 색칠 레이어를 opacity로 블렌드."""
    return _to_qimage(_blend_array(orig_np, color_img, foreground, opacity), w, h)


def _blend_array(
    orig_np: np.ndarray, color_img: np.ndarray, foreground: np.ndarray, opacity: float,
) -> np.ndarray:
    """`_blend`의 픽셀 연산 — 화소별 함수라 부분 영역에 적용해도 전체 결과의 같은 영역과 동일."""
    blended = orig_np.copy()
    blended[foreground] = (
        orig_np[foreground] * (1 - opacity) + color_img[foreground] * opacity
    ).clip(0, 255).astype(np.uint8)
    return blended


def _to_qimage(blended: np.ndarray, w: int, h: int) -> QImage:
    # tobytes() 사본 — QImage가 이후 바뀔 수 있는 배열 버퍼를 참조하지 않게 한다.
    return QImage(blended.tobytes(), w, h, w * 3, QImage.Format.Format_RGB888)


class BlendState(NamedTuple):
    """직전 증분 합성 입력·결과(배열은 읽기 전용 사본, orig_np는 호출자 객체 참조)."""
    orig_np: np.ndarray
    opacity: float
    color_img: np.ndarray
    foreground: np.ndarray
    blended: np.ndarray


def _frozen(a: np.ndarray) -> np.ndarray:
    a = a.copy()
    a.setflags(write=False)
    return a


def blend_incremental(
    orig_np: np.ndarray, color_img: np.ndarray, foreground: np.ndarray,
    opacity: float, w: int, h: int, prev: BlendState | None,
) -> tuple[QImage, BlendState]:
    """`_blend`와 바이트 동일한 QImage — 직전과 같은 `orig_np` 객체·opacity·shape면
    바뀐 화소의 bbox만 다시 합성한다. 그 외에는 전체 합성으로 폴백.

    ponytail: `orig_np` 동일성은 객체 `is`로만 본다 — 호출자가 같은 배열을 제자리 수정하면
    감지하지 못한다(Zone 탭의 축소 원본은 읽기 전용 캐시라 해당 없음)."""
    if (
        prev is not None and prev.orig_np is orig_np and prev.opacity == opacity
        and prev.color_img.shape == color_img.shape == orig_np.shape
        and prev.foreground.shape == foreground.shape == orig_np.shape[:2]
    ):
        # 행·열 축약만 쓴다 — (h,w,3)의 any(axis=2)는 20ms대로 느리다.
        ch_c = color_img != prev.color_img
        ch_f = foreground != prev.foreground
        hh, ww = foreground.shape
        rows = np.flatnonzero(ch_c.reshape(hh, -1).any(axis=1) | ch_f.any(axis=1))
        if rows.size == 0:
            return _to_qimage(prev.blended, w, h), prev
        cols = np.flatnonzero(ch_c.any(axis=0).any(axis=1) | ch_f.any(axis=0))
        y0, y1, x0, x1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
        if (y1 - y0) * (x1 - x0) * 2 <= hh * ww:
            blended = prev.blended.copy()
            blended[y0:y1, x0:x1] = _blend_array(
                orig_np[y0:y1, x0:x1], color_img[y0:y1, x0:x1],
                foreground[y0:y1, x0:x1], opacity,
            )
            blended.setflags(write=False)
            state = BlendState(orig_np, opacity, _frozen(color_img), _frozen(foreground), blended)
            return _to_qimage(blended, w, h), state
    blended = _blend_array(orig_np, color_img, foreground, opacity)
    blended.setflags(write=False)
    state = BlendState(orig_np, opacity, _frozen(color_img), _frozen(foreground), blended)
    return _to_qimage(blended, w, h), state
