"""오버레이 빌드 반복 비용 캐시(load_classes mtime 캐시, _mask_bbox 잠긴 마스크 캐시) 회귀 테스트."""
import gc
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
import pytest
from PyQt6.QtWidgets import QApplication

from app.core import annotation_store as store
from app.core.annotation_store import AnnotationItem, ClassDef
from app.widgets import annotation_canvas as ac

_app = QApplication.instance() or QApplication([])
W, H = 400, 300


def _legacy_mask_bbox(mask, margin=1):
    x, y, w, h = cv2.boundingRect(mask)
    if w == 0 or h == 0:
        return None
    ih, iw = mask.shape
    return max(0, x - margin), max(0, y - margin), min(iw, x + w + margin), min(ih, y + h + margin)


def _anns():
    m1 = np.zeros((H, W), np.uint8); cv2.circle(m1, (100, 100), 30, 1, -1)
    m2 = np.zeros((H, W), np.uint8); cv2.circle(m2, (250, 150), 40, 1, -1)
    m1.flags.writeable = False; m2.flags.writeable = False
    return [
        AnnotationItem("a", 1, "brush_mask", order=0, mask=m1, width=W, height=H),
        AnnotationItem("b", 2, "brush_mask", order=1, mask=m2, width=W, height=H),
        AnnotationItem("c", 1, "polygon", order=2, points=[(300, 20), (380, 40), (340, 100)]),
    ]


def _render(anns, selected=(), sc=0.5, cls=None):
    cls = cls or {c.class_id: c.color for c in store.load_classes()}
    w = ac._OverlayWorker(anns, W, H, sc, set(selected), cls)
    out = {}
    w.done.connect(lambda im: out.__setitem__("im", im))
    w.run()
    im = out["im"]
    return bytes(im.constBits().asstring(im.sizeInBytes()))


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    from app.core import project as _p
    monkeypatch.setattr(_p, "classes_file", lambda: tmp_path / "classes.json")
    store._classes_cache_clear()
    ac._bbox_cache_clear()
    yield
    store._classes_cache_clear()
    ac._bbox_cache_clear()


@pytest.mark.parametrize("sc", [0.5, 1.0])
@pytest.mark.parametrize("selected", [(), ("a", "c")])
def test_overlay_bytes_equal_legacy(monkeypatch, sc, selected):
    anns = _anns()
    new = _render(anns, selected, sc)
    new2 = _render(anns, selected, sc)            # 캐시 적중 경로
    monkeypatch.setattr(ac, "_mask_bbox", _legacy_mask_bbox)
    old = _render(anns, selected, sc)
    assert new == old and new2 == old


def test_load_classes_parsed_once_and_invalidated_on_save(monkeypatch):
    store.save_classes([ClassDef(0, "bg", (0, 0, 0)), ClassDef(1, "x", (1, 2, 3))])
    calls = []
    real = json.loads
    monkeypatch.setattr(store.json, "loads", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    for _ in range(5):
        assert tuple(store.load_classes()[1].color) == (1, 2, 3)
    assert len(calls) == 1
    store.save_classes([ClassDef(0, "bg", (0, 0, 0)), ClassDef(1, "x", (9, 9, 9))])
    assert tuple(store.load_classes()[1].color) == (9, 9, 9)


def test_class_color_change_reflected_in_overlay():
    store.save_classes([ClassDef(0, "bg", (0, 0, 0)), ClassDef(1, "x", (255, 0, 0)), ClassDef(2, "y", (0, 255, 0))])
    anns = _anns()
    before = _render(anns)
    store.save_classes([ClassDef(0, "bg", (0, 0, 0)), ClassDef(1, "x", (0, 0, 255)), ClassDef(2, "y", (0, 255, 0))])
    assert _render(anns) != before


def test_bbox_computed_once_per_locked_mask(monkeypatch):
    anns = _anns()
    calls = []
    real = cv2.boundingRect
    monkeypatch.setattr(cv2, "boundingRect", lambda m: (calls.append(1), real(m))[1])
    for _ in range(4):
        _render(anns)
    assert len(calls) == 2          # 잠긴 brush 마스크 2개, 1회씩


def test_writable_mask_not_cached(monkeypatch):
    m = np.zeros((H, W), np.uint8); m[10:20, 10:20] = 1
    calls = []
    real = cv2.boundingRect
    monkeypatch.setattr(cv2, "boundingRect", lambda a: (calls.append(1), real(a))[1])
    assert ac._mask_bbox(m) == (9, 9, 21, 21)
    m[100:110, 100:110] = 1
    assert ac._mask_bbox(m) == (9, 9, 111, 111)
    assert len(calls) == 2


def test_replaced_mask_uses_new_bbox():
    a = _anns()
    old = ac._mask_bbox(a[0].mask)
    new = np.zeros((H, W), np.uint8); new[200:220, 300:320] = 1
    new.flags.writeable = False
    assert ac._mask_bbox(new) != old
    assert ac._mask_bbox(new) == (299, 199, 321, 221)


def test_cache_holds_no_strong_ref_and_is_bounded():
    m = np.zeros((H, W), np.uint8); m[5:9, 5:9] = 1; m.flags.writeable = False
    ac._mask_bbox(m)
    assert len(ac._bbox_cache) == 1
    del m
    gc.collect()
    assert len(ac._bbox_cache) == 0
    keep = []
    for i in range(ac._BBOX_CACHE_MAX + 20):
        x = np.zeros((8, 8), np.uint8); x[1, 1] = 1; x.flags.writeable = False
        keep.append(x); ac._mask_bbox(x)
    assert len(ac._bbox_cache) <= ac._BBOX_CACHE_MAX
