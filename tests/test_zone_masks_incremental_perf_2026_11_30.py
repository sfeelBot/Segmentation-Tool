"""perf 2026-11-30 Task 2 — 편집 마스크 소형 LRU + 증분 획 적용.

`_ai_and_final_masks()`가 획 추가/Undo 때마다 전체 재계산(`apply_edits`)과
`np.array_equal`인지, 그리고 획 추가 시 새 획만 재생하는지 검증한다.
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

from app.core import zone_metrics
from app.core.inference_engine import InferenceResult
from app.tabs.zone_analysis_tab import ZoneAnalysisTab

_APP = QApplication.instance() or QApplication(sys.argv)
_W, _H = 600, 500


def _make_tab(tmp_path: Path) -> ZoneAnalysisTab:
    rng = np.random.default_rng(0)
    raw = np.zeros((_H, _W), dtype=np.int64)
    for _ in range(25):
        x, y = int(rng.integers(0, _W - 60)), int(rng.integers(0, _H - 60))
        raw[y:y + int(rng.integers(5, 60)), x:x + int(rng.integers(5, 60))] = 1
    result = InferenceResult(
        class_map=raw.copy(), raw_class_map=raw,
        confidence_map=np.ones((_H, _W), dtype=np.float32),
        overlay_image=QImage(_W, _H, QImage.Format.Format_RGB32),
        class_stats=[], blobs=[],
    )
    img = tmp_path / "img.png"
    assert QImage(_W, _H, QImage.Format.Format_RGB32).save(str(img))
    tab = ZoneAnalysisTab()
    tab._image_path = img
    tab._last_result = result
    # 오프스크린에서 모달이 뜨면 멈추므로 예외로 바꾼다.
    with patch("app.tabs.zone_analysis_tab.QMessageBox.critical",
               side_effect=lambda *a: (_ for _ in ()).throw(AssertionError(a[-1]))):
        tab._setup_target_classes(result)
    assert tab._target_class_id == 1
    return tab


def _stroke(rng: np.random.Generator) -> tuple[bool, list[tuple[float, float, float]]]:
    draw = bool(rng.integers(0, 2))
    cx, cy = float(rng.uniform(0, _W)), float(rng.uniform(0, _H))
    pts = [(cx + 3.0 * i, cy + 2.0 * i, float(rng.integers(3, 25))) for i in range(6)]
    return draw, pts


def _commit(tab: ZoneAnalysisTab, stroke) -> None:
    """mouseReleaseEvent의 획 커밋 경로와 같은 상태 변화(눌림 시 push → 놓을 때 append)."""
    c = tab._canvas
    c._push_undo()
    c._manual_strokes.append(stroke)
    c._edit_rev += 1


def _full(tab: ZoneAnalysisTab) -> tuple[np.ndarray, np.ndarray]:
    c = tab._canvas
    return zone_metrics.apply_edits(
        tab._last_result.class_map == tab._target_class_id,
        c.manual_strokes(), c.removed_blob_ids(), c.removed_points(), c.blob_labels(),
    )


def _assert_equal_full(tab: ZoneAnalysisTab) -> None:
    ai, final = tab._ai_and_final_masks()
    ai_ref, final_ref = _full(tab)
    assert np.array_equal(ai, ai_ref)
    assert np.array_equal(final, final_ref)
    assert not final.flags.writeable and not ai.flags.writeable


def test_incremental_equals_full_replay(tmp_path: Path) -> None:
    tab = _make_tab(tmp_path)
    try:
        rng = np.random.default_rng(1)
        _assert_equal_full(tab)
        for _ in range(12):
            _commit(tab, _stroke(rng))
            _assert_equal_full(tab)
    finally:
        tab.close()


def test_undo_returns_previous_result(tmp_path: Path) -> None:
    tab = _make_tab(tmp_path)
    try:
        rng = np.random.default_rng(2)
        strokes = [_stroke(rng) for _ in range(5)]
        for s in strokes:
            _commit(tab, s)
            _assert_equal_full(tab)
        for _ in range(3):
            tab._canvas.undo()
            _assert_equal_full(tab)
        for s in strokes[2:]:   # 같은 획 재적용
            _commit(tab, s)
            _assert_equal_full(tab)
        for _ in range(5):   # 획 0개까지 전부 취소
            tab._canvas.undo()
            _assert_equal_full(tab)
        assert tab._canvas.manual_strokes() == []
    finally:
        tab.close()


def test_blob_delete_then_stroke_falls_back(tmp_path: Path) -> None:
    tab = _make_tab(tmp_path)
    try:
        rng = np.random.default_rng(3)
        c = tab._canvas
        for _ in range(3):
            _commit(tab, _stroke(rng))
            _assert_equal_full(tab)
        ys, xs = np.nonzero(tab._ai_and_final_masks()[1])
        c._push_undo()
        c._removed_points.append((int(xs[0]), int(ys[0]), len(c._manual_strokes)))
        c._edit_rev += 1
        _assert_equal_full(tab)
        for _ in range(3):
            _commit(tab, _stroke(rng))
            _assert_equal_full(tab)
        for _ in range(5):   # 블랍 삭제 이전까지 Undo
            c.undo()
            _assert_equal_full(tab)
    finally:
        tab.close()


def test_incremental_skips_replay(tmp_path: Path) -> None:
    tab = _make_tab(tmp_path)
    try:
        rng = np.random.default_rng(4)
        for _ in range(4):
            _commit(tab, _stroke(rng))
            tab._ai_and_final_masks()
        lengths: list[int] = []
        real = zone_metrics.apply_manual_strokes

        def spy(mask, strokes):
            lengths.append(len(strokes))
            return real(mask, strokes)

        with patch("app.core.zone_metrics.apply_manual_strokes", side_effect=spy):
            _commit(tab, _stroke(rng))
            tab._ai_and_final_masks()
        assert lengths == [1], lengths   # 5획 전체가 아니라 새 획 1개만 재생
    finally:
        tab.close()


def test_lru_drops_orphan_class_map_entries(tmp_path: Path) -> None:
    """threshold/타겟 변경으로 class_map이 바뀌면 이전 class_map 항목은 적중할 수 없으므로 비운다."""
    tab = _make_tab(tmp_path)
    try:
        rng = np.random.default_rng(5)
        for _ in range(3):
            _commit(tab, _stroke(rng))
            tab._ai_and_final_masks()
            old = tab._last_result
            tab._last_result = InferenceResult(
                class_map=old.class_map.copy(), raw_class_map=old.raw_class_map,
                confidence_map=old.confidence_map, overlay_image=old.overlay_image,
                class_stats=[], blobs=[])
            tab._canvas.undo()   # 새 class_map은 편집 없는 상태에서 시작
            tab._ai_and_final_masks()
            cur = tab._last_result.class_map
            assert all(v[0] is cur for v in tab._masks_cache.values())
        # 현재 class_map에서 증분·Undo 적중은 여전히 동작
        for _ in range(3):
            _commit(tab, _stroke(rng))
            _assert_equal_full(tab)
        tab._canvas.undo()
        _assert_equal_full(tab)
        assert len(tab._masks_cache) >= 3
    finally:
        tab.close()
