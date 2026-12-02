"""이미지·마스크 raw memmap 캐시 — 대용량 이미지를 매 패치마다 디코딩하지 않도록
RGB/마스크를 `.npy` 로 한 번만 풀어 두고 `mmap_mode="r"` 로 읽는다.

Qt 의존성 없음. 실패 시 `CacheUnavailable` 을 raise — 호출자가 기존 경로로 폴백한다.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
from PIL import Image

from app.core.logger import get_logger

log = get_logger(__name__)

# 마스크 렌더링(dataset._render_mask)이나 이미지 디코딩 로직이 바뀌면 올릴 것 — 메타에 저장되어
# 값이 다르면 기존 캐시를 무효화하고 다시 만든다. (inspect.getsource 는 PyInstaller 빌드에서 불가)
CACHE_VERSION = 1

# 캐시가 디스크를 끝까지 채우면 best.pt·어노테이션 저장이 실패하므로, 이만큼은 항상 비워 둔다.
_MIN_FREE_RESERVE_BYTES = 2 * 1024**3

# ponytail: 캐시 락 없음(동일 내용 덮어쓰기라 안전). 삭제된 이미지의 캐시는 데이터셋 생성 시 prune_cache() 가 정리.


class CacheUnavailable(Exception):
    """캐시 생성·읽기 실패 (디스크 부족, 권한 등)."""


def _stat_key(img_path: Path, ann_path: Path) -> dict[str, int]:
    si = img_path.stat()
    try:
        sa = ann_path.stat()
        ann = (sa.st_mtime_ns, sa.st_size)
    except OSError:  # 어노테이션 없음 → 빈 마스크
        ann = (0, 0)
    return {"img_mtime_ns": si.st_mtime_ns, "img_size": si.st_size,
            "ann_mtime_ns": ann[0], "ann_size": ann[1],
            "cache_version": CACHE_VERSION}


def _open_valid(
    paths: tuple[Path, Path, Path], key: dict[str, int]
) -> tuple[np.ndarray, np.ndarray] | None:
    """메타·shape 가 현재 상태와 맞으면 (rgb, mask) memmap, 아니면 None."""
    img_p, mask_p, meta_p = paths
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if any(meta.get(k) != v for k, v in key.items()):
            return None
        h, w = meta["h"], meta["w"]
        rgb = np.load(img_p, mmap_mode="r")
        mask = np.load(mask_p, mmap_mode="r")
    except (OSError, ValueError, KeyError):
        return None
    if rgb.shape != (h, w, 3) or mask.shape != (h, w):
        return None
    return rgb, mask


def _open_valid_retry(
    paths: tuple[Path, Path, Path], key: dict[str, int], tries: int = 20
) -> tuple[np.ndarray, np.ndarray] | None:
    """동시 생성 중 다른 스레드의 os.replace 와 겹치면 일시적으로 열기 실패 — 짧게 재시도."""
    for i in range(tries):
        hit = _open_valid(paths, key)
        if hit is not None:
            return hit
        time.sleep(0.01 * (i + 1) / 4)
    return None


def _atomic_write(dst: Path, writer: Callable[[Path], None]) -> None:
    tmp = dst.with_name(f"{dst.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    try:
        writer(tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def get_arrays(
    img_path: Path,
    ann_path: Path,
    render_mask: Callable[[Path, int, int], Image.Image],
    cache_dir: Path | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """(H×W×3 uint8 RGB, H×W uint8 mask) memmap. 없거나 무효면 생성한다."""
    if cache_dir is None:
        from app.core import project
        cache_dir = project.cache_dir()
    name = img_path.name
    paths = (cache_dir / f"{name}.img.npy", cache_dir / f"{name}.mask.npy",
             cache_dir / f"{name}.meta.json")
    try:
        key = _stat_key(img_path, ann_path)
        hit = _open_valid(paths, key)
        if hit is not None:
            return hit
        cache_dir.mkdir(parents=True, exist_ok=True)
        with Image.open(img_path) as im:
            rgb = np.asarray(im.convert("RGB"))
        h, w = rgb.shape[:2]
        mask = np.asarray(render_mask(ann_path, w, h))
        # 임시 파일을 쓰기 전에 여유 공간 확인 (disk_usage 의 OSError 는 아래에서 CacheUnavailable 로 변환)
        if shutil.disk_usage(cache_dir).free < rgb.nbytes + mask.nbytes + _MIN_FREE_RESERVE_BYTES:
            raise CacheUnavailable(f"디스크 여유 공간 부족: {img_path.name}")
        try:
            # 메타는 마지막에 — 메타가 있으면 배열이 완전하다는 보장
            _atomic_write(paths[0], lambda t: _save_npy(t, rgb))
            _atomic_write(paths[1], lambda t: _save_npy(t, mask))
            _atomic_write(paths[2], lambda t: t.write_text(
                json.dumps({**key, "h": h, "w": w}), encoding="utf-8"))
        except OSError:
            # Windows: 다른 스레드/워커가 이미 mmap 중인 파일은 교체 불가 — 유효하면 그걸 쓴다
            hit = _open_valid_retry(paths, key)
            if hit is None:
                raise
            return hit
        hit = _open_valid_retry(paths, key)
        if hit is None:
            raise CacheUnavailable(f"캐시 검증 실패: {img_path}")
        return hit
    except CacheUnavailable:
        raise
    except (OSError, ValueError) as e:
        log.warning(f"이미지 캐시 사용 불가({img_path.name}): {e}")
        raise CacheUnavailable(str(e)) from e


def _save_npy(path: Path, arr: np.ndarray) -> None:
    with open(path, "wb") as f:  # np.save 의 '.npy' 자동 추가 방지
        np.save(f, arr)


def clear_cache(cache_dir: Path | None = None) -> int:
    """캐시 폴더의 *.npy / *.meta.json 삭제. 삭제한 파일 수를 반환."""
    if cache_dir is None:
        from app.core import project
        cache_dir = project.cache_dir()
    n = 0
    for pat in ("*.npy", "*.meta.json"):
        for p in cache_dir.glob(pat):
            try:
                p.unlink()
                n += 1
            except OSError as e:
                log.warning(f"캐시 파일 삭제 실패 {p}: {e}")
    return n


_CACHE_SUFFIXES = (".img.npy", ".mask.npy", ".meta.json")


def prune_cache(valid_names: Iterable[str], cache_dir: Path | None = None) -> int:
    """현재 이미지 목록에 없는(삭제된 이미지의) 캐시 파일을 지운다. 삭제한 파일 수를 반환."""
    if cache_dir is None:
        from app.core import project
        cache_dir = project.cache_dir()
    valid = set(valid_names)
    n = 0
    for p in cache_dir.glob("*"):
        for suf in _CACHE_SUFFIXES:
            if p.name.endswith(suf):
                if p.name[: -len(suf)] not in valid:
                    try:
                        p.unlink()
                        n += 1
                    except OSError as e:
                        log.warning(f"캐시 파일 삭제 실패 {p}: {e}")
                break
    return n
