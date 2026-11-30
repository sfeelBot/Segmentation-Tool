"""zone 오버레이 보정을 축소 도메인에서 수행 — 레거시(원본 해상도 복사 후 축소)와 픽셀 동일 검증.

스펙: docs/superpowers/specs/2026-11-30-zone-postprocess-perf-design.md
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
import pytest
from PIL import Image
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

from app.core import inference_engine as engine
from app.core.annotation_store import ClassDef
from app.core.inference_engine import InferenceResult
from app.tabs.zone_analysis_tab import ZoneAnalysisTab

_APP = QApplication.instance() or QApplication(sys.argv)

TARGET = 2
CLASSES = {
    0: ClassDef(0, "bg", (0, 0, 0)),
    1: ClassDef(1, "a", (255, 0, 0)),
    2: ClassDef(2, "t", (0, 255, 0)),
    3: ClassDef(3, "c", (0, 0, 255)),
}


def _class_map_and_final(h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(0)
    cm = np.zeros((h, w), dtype=np.int64)
    for cid in (1, 2, 3):
        for _ in range(6):
            y, x = int(rng.integers(0, h - 20)), int(rng.integers(0, w - 20))
            cm[y:y + int(rng.integers(5, h // 3 + 6)), x:x + int(rng.integers(5, w // 3 + 6))] = cid
    final = np.zeros((h, w), dtype=bool)
    cv2.circle(final.view(np.uint8), (w // 3, h // 2), max(3, min(h, w) // 5), 1, -1)
    final[: h // 4, w // 2:] = True   # 타겟 밖 영역 포함
    return cm, final


def _legacy(cm: np.ndarray, final: np.ndarray):
    corrected = cm.copy()
    corrected[corrected == TARGET] = 0
    corrected[final] = TARGET
    _, color, fg, _ = engine._colorize_layer(corrected, CLASSES)
    return color, fg


def _new(cm: np.ndarray, final: np.ndarray):
    small = engine.downscale_class_map(cm)
    work = small.copy() if small is cm else small   # 축소 없음이면 사본 필요
    work[work == TARGET] = 0
    work[engine.downscale_mask(final, work.shape)] = TARGET
    return engine.colorize_work_map(work, CLASSES)


@pytest.mark.parametrize("h,w", [(100, 80), (2003, 3001), (3648, 5472)])
def test_new_path_matches_legacy(h: int, w: int) -> None:
    cm, final = _class_map_and_final(h, w)
    color_l, fg_l = _legacy(cm, final)
    color_n, fg_n = _new(cm, final)
    assert np.array_equal(color_l, color_n)
    assert np.array_equal(fg_l, fg_n)


def test_downscale_mask_matches_class_map_grid() -> None:
    cm, _ = _class_map_and_final(2003, 3001)
    small = engine.downscale_class_map(cm)
    assert np.array_equal(engine.downscale_mask(cm == TARGET, small.shape), small == TARGET)


def test_downscale_noop_when_small() -> None:
    cm = np.zeros((10, 12), dtype=np.int64)
    assert engine.downscale_class_map(cm) is cm
    m = np.zeros((10, 12), dtype=bool)
    assert engine.downscale_mask(m, m.shape) is m


def test_reblend_overlay_matches_legacy(tmp_path: Path, monkeypatch) -> None:
    h, w = 2003, 3001
    png = tmp_path / "a.png"
    Image.fromarray(np.random.default_rng(1).integers(0, 255, (h, w, 3), dtype=np.uint8)).save(png)
    cm, _ = _class_map_and_final(h, w)
    result = InferenceResult(
        class_map=cm, raw_class_map=cm, confidence_map=np.ones((h, w), dtype=np.float32),
        overlay_image=QImage(w, h, QImage.Format.Format_RGB32), class_stats=[], blobs=[],
    )
    monkeypatch.setattr(engine, "load_classes", lambda: list(CLASSES.values()))
    tab = ZoneAnalysisTab()
    try:
        tab._last_result = result
        tab._target_class_id = TARGET
        tab._image_path = png
        tab._canvas._manual_strokes.append((True, [(900.0, 800.0, 60.0), (1000.0, 850.0, 60.0)]))
        tab._canvas._edit_rev += 1

        def expected(opacity: float) -> QImage:
            _, final = tab._ai_and_final_masks()
            color, fg = _legacy(cm, final)
            hh, ww = color.shape[:2]
            orig = np.array(Image.open(png).convert("RGB").resize((ww, hh), Image.BILINEAR), dtype=np.uint8)
            return engine._blend(orig, color, fg, opacity, ww, hh)

        for opacity in (tab._overlay_opacity, 0.35):
            tab._overlay_opacity = opacity
            tab._reblend_overlay()
            assert tab._last_result.overlay_image == expected(opacity)
        assert np.array_equal(cm, result.class_map) and result.class_map is cm
    finally:
        tab.close()


# ---- colorize_work_map 룩업 테이블화 ----

def _legacy_colorize(cm: np.ndarray, cls_map: dict):
    color_img = np.zeros((*cm.shape, 3), dtype=np.uint8)
    for cid, cls in cls_map.items():
        color_img[cm == cid] = cls.color
    return color_img, cm != 0


_CLS = {
    1: ClassDef(1, "a", (255, 0, 0)),
    3: ClassDef(3, "b", (0, 255, 0)),
    200: ClassDef(200, "c", (1, 2, 3)),
}


def _rand_map(lo: int, hi: int, dtype) -> np.ndarray:
    rng = np.random.default_rng(0)
    return rng.integers(lo, hi + 1, size=(37, 53)).astype(dtype)


@pytest.mark.parametrize("name,cm,cls_map", [
    ("lut_int64_subset", _rand_map(0, 255, np.int64), _CLS),
    ("ids_missing_from_cls_map", _rand_map(0, 5, np.int64), _CLS),
    ("uint8", _rand_map(0, 255, np.uint8), _CLS),
    ("negative_fallback", _rand_map(-3, 5, np.int64), {**_CLS, -2: ClassDef(-2, "n", (9, 9, 9))}),
    ("over_255_fallback", _rand_map(0, 300, np.int64), {**_CLS, 299: ClassDef(299, "x", (7, 7, 7))}),
    ("uint16", _rand_map(0, 300, np.uint16), _CLS),
    ("float_fallback", _rand_map(0, 4, np.float32), _CLS),
    ("empty_cls_map", _rand_map(0, 5, np.int64), {}),
    ("int32_with_oob_key", _rand_map(0, 4, np.int32), {**_CLS, 1000: ClassDef(1000, "y", (4, 4, 4))}),
    ("big_uint8", np.random.default_rng(1).integers(0, 256, (1365, 2048)).astype(np.uint8), _CLS),
    ("big_int64", np.random.default_rng(2).integers(0, 256, (1365, 2048)).astype(np.int64), _CLS),
    ("key_over_255", _rand_map(0, 255, np.int64), {**_CLS, 256: ClassDef(256, "z", (5, 5, 5))}),
])
def test_colorize_work_map_matches_legacy(name, cm, cls_map) -> None:
    color, fg = engine.colorize_work_map(cm, cls_map)
    ref_color, ref_fg = _legacy_colorize(cm, cls_map)
    assert color.dtype == np.uint8 and color.shape == (*cm.shape, 3)
    assert color.flags.c_contiguous  # 후속 _blend가 의존
    assert np.array_equal(color, ref_color)
    assert np.array_equal(fg, ref_fg)


def test_colorize_work_map_lut_avoids_per_class_compare() -> None:
    """LUT 경로는 맵 전체에 대한 클래스별 == 비교를 하지 않는다 (큰 cls_map도 비교 0회)."""
    class Counting(np.ndarray):
        eq_calls = 0
        def __eq__(self, other):  # noqa: D105
            Counting.eq_calls += 1
            return np.ndarray.__eq__(self, other)
        __hash__ = None

    cm = _rand_map(0, 255, np.int64).view(Counting)
    cls_map = {i: ClassDef(i, str(i), (i, i, i)) for i in range(1, 20)}
    Counting.eq_calls = 0
    engine.colorize_work_map(cm, cls_map)
    assert Counting.eq_calls == 0
