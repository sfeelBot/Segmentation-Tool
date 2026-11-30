"""BUG-070 회귀 — 다중 클래스 이미지에서 타겟 클래스를 바꾸고 편집한 뒤 A→B→A로
전환하면, 복원된 타겟 클래스·마스크가 전환 직전과 같아야 한다(콤보가 첫 클래스로
되돌아가 사이드카 편집이 다른 클래스 마스크에 적용되던 문제)."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image
from PyQt6 import QtSvg  # noqa: F401  # Windows DLL load order before torch imports
from PyQt6.QtWidgets import QApplication

from app.core.inference_engine import InferenceResult
from app.tabs.zone_analysis_tab import ZoneAnalysisTab


def _result(raw: np.ndarray) -> InferenceResult:
    return InferenceResult(
        class_map=raw.copy(), raw_class_map=raw,
        confidence_map=np.ones(raw.shape, dtype=np.float32),
        overlay_image=None, class_stats=[], blobs=[],
    )


def test_multi_class_target_restored_after_image_switch(tmp_path: Path) -> None:
    _app_ref = QApplication.instance() or QApplication([])
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    for p in (a, b):
        Image.new("RGB", (40, 40), (9, 9, 9)).save(p)
    raw_a = np.zeros((40, 40), dtype=np.int64)
    raw_a[:10, :10] = 1
    raw_a[20:35, 20:35] = 2
    raw_b = np.zeros((40, 40), dtype=np.int64)
    raw_b[5:15, 5:15] = 1

    tab = ZoneAnalysisTab()
    try:
        tab._results = {a: _result(raw_a), b: _result(raw_b)}
        tab._on_list_image_selected(a)
        assert tab._target_combo.count() == 2, "사전조건: 다중 클래스"
        tab._target_combo.setCurrentIndex(1)
        assert tab._target_class_id == 2
        st = tab._canvas.get_state()
        st["circles"] = [(0, 20.0, 20.0, 15.0, "c0", False)]
        st["manual_strokes"] = [(True, [(5.0, 30.0, 3.0)])]
        tab._canvas.set_state(st)
        before_mask = tab._current_target_mask().copy()
        before_pct = tab._compute_zone_percentages()
        tab._save_timer.stop()
        tab._flush_state()

        tab._on_list_image_selected(b)
        tab._on_list_image_selected(a)

        assert tab._target_class_id == 2, "타겟 클래스가 전환 직전 값으로 복원"
        assert tab._target_combo.currentIndex() == 1
        assert np.array_equal(tab._current_target_mask(), before_mask)
        assert tab._compute_zone_percentages() == before_pct
    finally:
        tab.close()
