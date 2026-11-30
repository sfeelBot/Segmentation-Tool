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
        assert len(tab._orig_small_cache) == 0
    finally:
        tab.close()


def _make_images(tmp_path: Path, n: int, w: int = 120, h: int = 80):
    paths = []
    for i in range(n):
        p = tmp_path / f"img{i}.png"
        Image.fromarray(np.full((h, w, 3), 10 + i * 40, dtype=np.uint8)).save(str(p))
        paths.append(p)
    return paths


def test_resized_original_lru_three_entries(tmp_path: Path):
    a, b, c, d = _make_images(tmp_path, 4)
    size = (60, 40)
    tab = ZoneAnalysisTab()
    try:
        real_open = Image.open
        with patch("app.tabs.zone_analysis_tab.Image.open", side_effect=real_open) as mock_open:
            arrs = {p: tab._resized_original(p, size) for p in (a, b, c)}
            assert mock_open.call_count == 3
            for p in (a, b, c, a, b):   # 재방문은 디코딩 0회
                tab._resized_original(p, size)
            assert mock_open.call_count == 3
            tab._resized_original(d, size)   # 4번째 — 가장 오래된(c: a,b 재방문 뒤) 제거
            assert mock_open.call_count == 4
            tab._resized_original(a, size)
            tab._resized_original(b, size)
            tab._resized_original(d, size)
            assert mock_open.call_count == 4
            tab._resized_original(c, size)   # 밀려난 c만 재디코딩
            assert mock_open.call_count == 5
        assert len(tab._orig_small_cache) == 3
        for p, arr in arrs.items():
            assert not arr.flags.writeable
            assert int(arr[0, 0, 0]) == int(np.array(real_open(str(p)).convert("RGB"))[0, 0, 0])
        assert not np.array_equal(arrs[a], arrs[b])
    finally:
        tab.close()


def test_warm_switch_no_decode_and_no_refilter(tmp_path: Path):
    a, b, c = _make_images(tmp_path, 3)
    tab = ZoneAnalysisTab()
    try:
        for p in (a, b, c):
            tab._results[p] = _result_for(120, 80)
        for p in (a, b, c):   # 첫 방문(콜드)
            tab._on_list_image_selected(p)
        real_open = Image.open
        with patch("app.tabs.zone_analysis_tab.Image.open", side_effect=real_open) as mock_open, \
                patch("app.tabs.zone_analysis_tab.engine.refilter", wraps=engine.refilter) as mock_refilter:
            for p in (a, b, a, b, c, a):
                tab._on_list_image_selected(p)
            assert mock_open.call_count == 0
            print("warm refilter calls:", mock_refilter.call_count)
            assert mock_refilter.call_count == 0
    finally:
        tab.close()
        for p in (a, b, c):
            Path(p.stem + ".zone.json").unlink(missing_ok=True)
