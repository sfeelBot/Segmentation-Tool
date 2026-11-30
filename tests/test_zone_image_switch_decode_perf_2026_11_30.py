"""zone 이미지 전환 시 원본 디코딩 1회로 축소 (perf 2026-11-30 Task 4)."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest
from PIL import Image
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

from app.core import inference_engine as engine
from app.core.inference_engine import InferenceResult, overlay_size
from app.tabs.zone_analysis_tab import ZoneAnalysisTab

_APP = QApplication.instance() or QApplication(sys.argv)


@pytest.mark.parametrize("shape,expected", [
    ((100, 80), (80, 100)),          # 2048 이하 — 그대로 (w, h)
    ((2048, 2048), (2048, 2048)),    # 경계
    ((3001, 2003), (1367, 2048)),    # 세로가 긴 초과 (round(2003*2048/3001)=1367)
    ((2003, 3001), (2048, 1367)),    # 가로가 긴 초과
])
def test_overlay_size(shape, expected):
    assert overlay_size(shape) == expected


@pytest.mark.parametrize("shape", [(100, 80), (3001, 2003), (2003, 3001)])
def test_overlay_size_matches_downscale_class_map(shape):
    cm = np.zeros(shape, dtype=np.int64)
    w, h = overlay_size(shape)
    assert engine.downscale_class_map(cm).shape == (h, w)


def _noise_png(path: Path, w: int, h: int) -> None:
    rng = np.random.default_rng(0)
    Image.fromarray(rng.integers(0, 256, (h, w, 3), dtype=np.uint8)).save(str(path))


def _result_for(w: int, h: int) -> InferenceResult:
    raw = np.zeros((h, w), dtype=np.int64)
    raw[:h // 4, :w // 4] = 1
    return InferenceResult(
        class_map=raw.copy(), raw_class_map=raw, confidence_map=np.ones((h, w), dtype=np.float32),
        overlay_image=QImage(w, h, QImage.Format.Format_RGB32), class_stats=[], blobs=[],
    )


def test_first_switch_decodes_once_and_fills_small_cache(tmp_path: Path):
    w, h = 2100, 1500
    p = tmp_path / "a.png"
    _noise_png(p, w, h)
    tab = ZoneAnalysisTab()
    try:
        res = _result_for(w, h)
        tab._results[p] = res
        size = overlay_size(res.class_map.shape)
        real_open = Image.open
        with patch("app.tabs.zone_analysis_tab.Image.open", side_effect=real_open) as mock_open:
            tab._on_list_image_selected(p)
            got = tab._resized_original(p, size)
            assert mock_open.call_count <= 1
        legacy = np.array(real_open(str(p)).convert("RGB").resize(size, Image.BILINEAR), dtype=np.uint8)
        assert np.array_equal(got, legacy)
        assert not got.flags.writeable
    finally:
        tab.close()
        Path("a.zone.json").unlink(missing_ok=True)


def test_no_result_does_not_fill_small_cache(tmp_path: Path):
    p = tmp_path / "b.png"
    _noise_png(p, 64, 48)
    tab = ZoneAnalysisTab()
    try:
        tab._on_list_image_selected(p)
        assert tab._orig_small_cache is None
    finally:
        tab.close()
