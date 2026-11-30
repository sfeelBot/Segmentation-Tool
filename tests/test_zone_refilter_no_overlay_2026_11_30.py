"""perf: refilter(build_overlay=False)는 이미지 디코딩·합성을 생략하고,
zone 탭은 이후 reblend로 오버레이를 채운다(결과 픽셀 불변)."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image
from PyQt6.QtWidgets import QApplication

from app.core import inference_engine as engine
from app.core.annotation_store import ClassDef
from app.core.inference_engine import InferenceResult
from app.tabs.zone_analysis_tab import ZoneAnalysisTab

_APP = QApplication.instance() or QApplication(sys.argv)

_CLASSES = [ClassDef(0, "background", (0, 0, 0)), ClassDef(1, "t", (255, 0, 0))]


def _inputs(tmp_path: Path, size: int = 40):
    rng = np.random.default_rng(0)
    img = tmp_path / "a.png"
    Image.fromarray(rng.integers(0, 255, (size, size, 3), dtype=np.uint8)).save(img)
    raw = np.zeros((size, size), dtype=np.int64)
    raw[5:20, 5:25] = 1
    conf = np.full((size, size), 0.9, dtype=np.float32)
    return img, raw, conf


def _call(img, raw, conf, **kw):
    return engine.refilter(raw, conf, img, 0.5, 1, 0.5, classes=_CLASSES, **kw)


def _qimg_bytes(q) -> bytes:
    ptr = q.constBits()
    ptr.setsize(q.sizeInBytes())
    return bytes(ptr)


def test_default_builds_overlay(tmp_path: Path) -> None:
    img, raw, conf = _inputs(tmp_path)
    r = _call(img, raw, conf)
    assert not r.overlay_image.isNull() and r.overlay_image.width() == 40


def test_no_overlay_skips_decode_and_blend(tmp_path: Path) -> None:
    img, raw, conf = _inputs(tmp_path)
    ref = _call(img, raw, conf)
    with patch.object(engine.Image, "open") as m_open, \
            patch.object(engine, "_colorize_and_blend") as m_blend:
        r = _call(img, raw, conf, build_overlay=False)
    m_open.assert_not_called()
    m_blend.assert_not_called()
    assert r.overlay_image.isNull()
    assert np.array_equal(r.class_map, ref.class_map)
    assert r.blobs == ref.blobs and r.class_stats == ref.class_stats


def _tab_with(tmp_path: Path, legacy: bool):
    img, raw, conf = _inputs(tmp_path)
    tab = ZoneAnalysisTab()
    tab._on_list_image_selected(img)
    res = InferenceResult(class_map=raw.copy(), raw_class_map=raw, confidence_map=conf,
                          overlay_image=engine.QImage(), class_stats=[], blobs=[])
    tab._last_result = res
    orig = engine.refilter
    if legacy:
        def forced(*a, **k):
            k.pop("build_overlay", None)
            return orig(*a, **k)
        ctx = patch("app.tabs.zone_analysis_tab.engine.refilter", forced)
    else:
        ctx = patch("app.tabs.zone_analysis_tab.engine.refilter", orig)
    with ctx:
        tab._setup_target_classes(res)
    return tab


def test_tab_overlay_filled_and_identical_to_legacy(tmp_path: Path) -> None:
    (tmp_path / "n").mkdir(); (tmp_path / "o").mkdir()
    new = _tab_with(tmp_path / "n", legacy=False)
    old = _tab_with(tmp_path / "o", legacy=True)
    try:
        assert not new._last_result.overlay_image.isNull()
        assert _qimg_bytes(new._last_result.overlay_image) == _qimg_bytes(old._last_result.overlay_image)
        pn, po = new._canvas.pixmap().toImage(), old._canvas.pixmap().toImage()
        assert pn.size() == po.size() and _qimg_bytes(pn) == _qimg_bytes(po)
    finally:
        new.close(); old.close()
