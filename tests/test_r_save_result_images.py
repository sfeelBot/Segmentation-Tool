"""R부검사 탭 '결과 이미지 저장' — 검출 완료 이미지를 마스크/ROI/브러시 보정이 그려진
PNG로 일괄 저장(중복 stem은 _2 접미)."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
from PyQt6 import QtSvg  # noqa: F401  # Windows DLL load order before torch imports
from PyQt6.QtWidgets import QApplication

from app.tabs.r_analysis_tab import RAnalysisTab

_app = QApplication.instance() or QApplication([])


def _write(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.zeros((100, 100, 3), dtype=np.uint8))


def _read(path: Path) -> np.ndarray:
    return cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)


def _tab(tmp: Path) -> tuple[RAnalysisTab, Path, Path, Path, Path]:
    a, a2, b, c = tmp / "a.png", tmp / "sub" / "a.png", tmp / "b.png", tmp / "c.png"
    for p in (a, a2, b, c):
        _write(p)
    tab = RAnalysisTab()
    tab._cells = {"c1": [a, b, c], "c2": [a2]}
    stroke = [(True, [(50.0, 50.0, 10.0)])]
    tab._image_data(a).update(manual_strokes=stroke, area=300, roi_override=(10, 10, 80, 80))
    tab._image_data(a2).update(manual_strokes=stroke, area=300)
    tab._image_data(c)   # 검출 안 함(area=0)
    return tab, a, a2, b, c


def test_saves_detected_images_with_overlay_and_dedups_stem(tmp_path):
    tab, *_ = _tab(tmp_path / "src")
    out = tmp_path / "out"
    out.mkdir()
    assert tab._save_result_images(out) == (2, 0)
    assert sorted(p.name for p in out.iterdir()) == ["a.png", "a_2.png"]
    img = _read(out / "a.png")
    assert img[50, 50, 1] > 50                      # 브러시 보정 마스크(초록) 반영
    assert tuple(img[2, 2]) == (0, 0, 0)            # 마스크/ROI 밖은 원본 그대로
    assert tuple(img[10, 50]) == (191, 212, 45)     # ROI 사각형(teal, BGR)
    assert tuple(_read(out / "a_2.png")[10, 50]) == (0, 0, 0)   # ROI 없는 이미지


def test_current_image_uses_canvas_state_and_opacity(tmp_path):
    tab, a, a2, b, c = _tab(tmp_path / "src")
    tab._load_image(b)
    tab._canvas.set_state({
        "roi": None, "erase_strokes": [], "removed_blob_regions": [],
        "manual_strokes": [(True, [(20.0, 20.0, 5.0)])],
    })   # b는 저장 데이터엔 검출 이력이 없지만 캔버스엔 브러시가 있다
    tab._canvas.set_mask_opacity(255)
    out = tmp_path / "out"
    out.mkdir()
    tab._save_result_images(out)
    assert tuple(_read(out / "b.png")[20, 20]) == (94, 197, 34)   # alpha 255 = 마스크색


def test_nothing_detected_saves_zero(tmp_path):
    tab, a, a2, b, c = _tab(tmp_path / "src")
    tab._image_data_map.clear()
    out = tmp_path / "out"
    out.mkdir()
    assert tab._save_result_images(out) == (0, 0)
    assert list(out.iterdir()) == []


def test_case_insensitive_stem_dedup(tmp_path):
    src = tmp_path / "src"
    upper, lower = src / "A.png", src / "sub" / "a.png"
    for p in (upper, lower):
        _write(p)
    tab = RAnalysisTab()
    tab._cells = {"c1": [upper], "c2": [lower]}
    stroke = [(True, [(50.0, 50.0, 10.0)])]
    for p in (upper, lower):
        tab._image_data(p).update(manual_strokes=stroke, area=300)
    out = tmp_path / "out"
    out.mkdir()
    assert tab._save_result_images(out) == (2, 0)
    assert sorted(p.name.lower() for p in out.iterdir()) == ["a.png", "a_2.png"]


def test_write_failure_is_counted(tmp_path):
    tab, *_ = _tab(tmp_path / "src")
    assert tab._save_result_images(tmp_path / "missing_dir") == (0, 2)
