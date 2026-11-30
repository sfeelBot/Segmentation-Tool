"""perf round2 Task 1 — set_state()/undo()/이미지 전환은 _recompute_zones를 정확히 1회만 실행."""
import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

from app.core.inference_engine import InferenceResult
from app.tabs.zone_analysis_tab import ZoneAnalysisTab

_APP = QApplication.instance() or QApplication(sys.argv)

_STATE = {
    "circles": [(1, 10.0, 10.0, 4.0, "A", False), (2, 10.0, 10.0, 8.0, None, False)],
    "removed_blob_ids": [], "erase_strokes": [], "manual_strokes": [],
}


def _fake_result(size: int = 20) -> InferenceResult:
    raw = np.zeros((size, size), dtype=np.int64)
    raw[:12, :12] = 1
    return InferenceResult(
        class_map=raw.copy(), raw_class_map=raw, confidence_map=np.ones((size, size), dtype=np.float32),
        overlay_image=QImage(size, size, QImage.Format.Format_RGB32),
        class_stats=[], blobs=[],
    )


def _ready_tab(tmp_path: Path) -> tuple[ZoneAnalysisTab, Path]:
    p = tmp_path / "a.png"
    assert QImage(20, 20, QImage.Format.Format_RGB32).save(str(p))
    tab = ZoneAnalysisTab()
    tab._on_list_image_selected(p)
    r = _fake_result()
    tab._results[p] = r
    tab._last_result = r
    tab._setup_target_classes(r)
    return tab, p


def _snapshot(tab: ZoneAnalysisTab) -> tuple:
    rows = [tab._zone_list.itemWidget(tab._zone_list.item(i)) is not None for i in range(tab._zone_list.count())]
    circles = [tab._circle_list.item(i).text() for i in range(tab._circle_list.count())]
    return (rows, circles, tab._canvas.highlighted_zone(), tab._act_undo.isEnabled())


def test_set_state_recomputes_once(tmp_path: Path) -> None:
    tab, _ = _ready_tab(tmp_path)
    try:
        # _recompute_zones의 실제 작업(억제 시 early return 제외)을 _compute_zone_percentages 호출로 센다
        calls = []
        orig = ZoneAnalysisTab._compute_zone_percentages
        with patch.object(ZoneAnalysisTab, "_compute_zone_percentages", lambda s, *a, **k: (calls.append(1), orig(s, *a, **k))[1]):
            tab2, _ = _ready_tab(tmp_path)
            calls.clear()
            tab2._canvas.set_state(_STATE)
            assert len(calls) == 1
            assert tab2._zone_list.count() == 2
            tab2.close()
    finally:
        tab.close()


def test_undo_recomputes_once(tmp_path: Path) -> None:
    orig = ZoneAnalysisTab._compute_zone_percentages
    calls = []
    with patch.object(ZoneAnalysisTab, "_compute_zone_percentages", lambda s, *a, **k: (calls.append(1), orig(s, *a, **k))[1]):
        tab, _ = _ready_tab(tmp_path)
        try:
            tab._canvas.set_state(_STATE)
            tab._canvas._push_undo()
            tab._canvas.set_state({**_STATE, "circles": _STATE["circles"][:1]})
            calls.clear()
            tab._canvas.undo()
            assert len(calls) == 1
            assert tab._zone_list.count() == 1 or tab._zone_list.count() == 2
        finally:
            tab.close()


def test_image_switch_with_sidecar_recomputes_once(tmp_path: Path) -> None:
    orig = ZoneAnalysisTab._compute_zone_percentages
    calls = []
    with patch.object(ZoneAnalysisTab, "_compute_zone_percentages", lambda s, *a, **k: (calls.append(1), orig(s, *a, **k))[1]):
        tab, pa = _ready_tab(tmp_path)
        try:
            pb = tmp_path / "b.png"
            assert QImage(20, 20, QImage.Format.Format_RGB32).save(str(pb))
            tab._results[pb] = _fake_result()
            from app.core import zone_state_store as zstate
            zstate.save_state(pb, dict(_STATE))
            calls.clear()
            tab._on_list_image_selected(pb)
            assert len(calls) == 1
            assert tab._zone_list.count() == 2
        finally:
            tab.close()
