"""zone 오버레이 증분 합성 — `blend_incremental`이 `_blend`와 바이트 동일한지 검증.

스펙: docs/superpowers/specs/2026-12-01-zone-postprocess-perf-round3-design.md (Task 2)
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

CLASSES = {
    0: ClassDef(0, "bg", (0, 0, 0)),
    1: ClassDef(1, "a", (255, 0, 0)),
    2: ClassDef(2, "t", (0, 255, 0)),
    3: ClassDef(3, "c", (0, 0, 255)),
}


def _qbytes(q: QImage) -> tuple:
    return q.width(), q.height(), q.format(), q.bytesPerLine(), bytes(q.constBits().asstring(q.sizeInBytes()))


def _layer(rng, h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    cm = rng.integers(0, 4, (h, w)).astype(np.int64)
    cm[rng.random((h, w)) < 0.5] = 0
    return engine.colorize_work_map(cm, CLASSES)


def _check(orig, color, fg, opacity, prev):
    h, w = fg.shape
    q, state = engine.blend_incremental(orig, color, fg, opacity, w, h, prev)
    assert _qbytes(q) == _qbytes(engine._blend(orig, color, fg, opacity, w, h))
    return state


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_blend_incremental_matches_blend(seed: int, monkeypatch) -> None:
    rng = np.random.default_rng(seed)
    h, w = 301, 457
    orig = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    color, fg = _layer(rng, h, w)
    calls: list[tuple] = []
    real = engine._blend_array
    monkeypatch.setattr(engine, "_blend_array", lambda o, c, f, op: (calls.append(f.shape), real(o, c, f, op))[1])

    st = _check(orig, color, fg, 0.5, None)                 # (a) prev=None
    st = _check(orig, color, fg, 0.5, st)                   # (b) 같은 입력
    st = _check(orig, color.copy(), fg.copy(), 0.5, st)     # (b') 같은 값 다른 객체

    # (c) 연속 편집 20회 — 작은 직사각형·산발 점·전체
    small_paths = 0
    for i in range(20):
        color, fg = color.copy(), fg.copy()
        kind = i % 4
        if kind in (0, 1):
            y, x = int(rng.integers(0, h - 20)), int(rng.integers(0, w - 20))
            cm = np.full((15, 17), int(rng.integers(0, 4)), dtype=np.int64)
            c2, f2 = engine.colorize_work_map(cm, CLASSES)
            color[y:y + 15, x:x + 17] = c2
            fg[y:y + 15, x:x + 17] = f2
        elif kind == 2:
            ys, xs = rng.integers(0, h, 30), rng.integers(0, w, 30)
            fg[ys, xs] = ~fg[ys, xs]
            color[ys, xs] = rng.integers(0, 256, (30, 3), dtype=np.uint8)
        else:
            color, fg = _layer(rng, h, w)
        calls.clear()
        st = _check(orig, color, fg, 0.5, st)
        if kind in (0, 1) and calls and calls[0] != (h, w):
            small_paths += 1
    assert small_paths >= 5   # 작은 변경은 증분(bbox) 경로를 탄다

    st = _check(orig, color, fg, 0.3, st)                   # (d) opacity 변경
    st = _check(orig, color, fg, 0.3, st)
    st = _check(orig.copy(), color, fg, 0.3, st)            # (e) 같은 값 다른 객체
    orig2 = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    st = _check(orig2, color, fg, 0.3, st)                  # (e) 다른 값
    # (f) 크기가 다른 입력
    o3 = rng.integers(0, 256, (h + 5, w - 3, 3), dtype=np.uint8)
    c3, f3 = _layer(rng, h + 5, w - 3)
    st = _check(o3, c3, f3, 0.3, st)
    st = _check(orig2, color, fg, 0.3, st)
    # (g) foreground만 / color_img만 변경
    fg2 = fg.copy(); fg2[10:40, 20:60] = ~fg2[10:40, 20:60]
    st = _check(orig2, color, fg2, 0.3, st)
    c4 = color.copy(); c4[50:90, 100:130] = 77
    st = _check(orig2, c4, fg2, 0.3, st)


def test_state_does_not_alias_caller_arrays() -> None:
    """호출자가 배열을 제자리 수정해도 직전 상태가 오염되지 않는다."""
    rng = np.random.default_rng(9)
    h, w = 120, 160
    orig = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    color, fg = _layer(rng, h, w)
    st = _check(orig, color, fg, 0.6, None)
    color[5:20, 5:20] = 200
    fg[5:20, 5:20] = True
    st = _check(orig, color, fg, 0.6, st)
    color[30:60, 30:60] = 9
    q, st2 = engine.blend_incremental(orig, color, fg, 0.6, w, h, st)
    before = _qbytes(q)
    _check(orig, color, ~fg, 0.6, st2)   # 다음 증분 합성이 이전 QImage를 건드리지 않음
    assert _qbytes(q) == before


# ---- 탭 적용 ----

def _blob_map(seed: int, h: int, w: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    cm = np.zeros((h, w), dtype=np.int64)
    for cid in (1, 2, 3):
        for _ in range(6):
            y, x = int(rng.integers(0, h - 20)), int(rng.integers(0, w - 20))
            cm[y:y + int(rng.integers(5, h // 3 + 6)), x:x + int(rng.integers(5, w // 3 + 6))] = cid
    return cm


def test_reblend_overlay_incremental_matches_legacy(tmp_path: Path, monkeypatch) -> None:
    h, w = 1203, 2601   # > 2048 → 축소 경로
    pngs, results = [], []
    for k in range(2):
        png = tmp_path / f"{k}.png"
        Image.fromarray(np.random.default_rng(10 + k).integers(0, 255, (h, w, 3), dtype=np.uint8)).save(png)
        cm = _blob_map(k, h, w)
        pngs.append(png)
        results.append(InferenceResult(
            class_map=cm, raw_class_map=cm, confidence_map=np.ones((h, w), dtype=np.float32),
            overlay_image=QImage(w, h, QImage.Format.Format_RGB32), class_stats=[], blobs=[],
        ))
    monkeypatch.setattr(engine, "load_classes", lambda: list(CLASSES.values()))
    tab = ZoneAnalysisTab()
    canvas = tab._canvas
    try:
        def use(k: int) -> None:
            tab._last_result = results[k]
            tab._image_path = pngs[k]

        def expected() -> bytes:
            cm = tab._last_result.class_map
            _, final = tab._ai_and_final_masks()
            corrected = cm.copy()
            corrected[corrected == tab._target_class_id] = 0
            corrected[final] = tab._target_class_id
            _, color, fg, (ww, hh) = engine._colorize_layer(corrected, CLASSES)
            orig = np.array(Image.open(tab._image_path).convert("RGB").resize((ww, hh), Image.BILINEAR), dtype=np.uint8)
            return _qbytes(engine._blend(orig, color, fg, tab._overlay_opacity, ww, hh))

        def check() -> None:
            tab._reblend_overlay()
            assert _qbytes(tab._last_result.overlay_image) == expected()

        shapes: list[tuple] = []
        real = engine._blend_array
        monkeypatch.setattr(engine, "_blend_array", lambda o, c, f, op: (shapes.append(f.shape), real(o, c, f, op))[1])
        use(0)
        tab._target_class_id = 2
        check()
        full = shapes[-1]
        for i in range(4):   # 브러시 획
            canvas._manual_strokes.append((i != 2, [(300.0 + 200 * i, 400.0, 40.0), (360.0 + 200 * i, 450.0, 40.0)]))
            canvas._edit_rev += 1
            check()
        assert any(s != full for s in shapes)   # 탭이 증분 경로를 쓴다
        canvas._manual_strokes.pop(); canvas._edit_rev += 1   # Undo
        check()
        tab._overlay_opacity = 0.35
        check()
        tab._set_overlay_visible(False)
        tab._set_overlay_visible(True)
        assert _qbytes(tab._last_result.overlay_image) == expected()
        tab._target_class_id = 1   # 타겟 전환
        check()
        use(1); check()            # A → B → A
        use(0); check()
        canvas._manual_strokes.append((True, [(1500.0, 900.0, 60.0)])); canvas._edit_rev += 1
        check()
    finally:
        tab.close()
