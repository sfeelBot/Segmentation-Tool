"""perf round3 Task 3 — zone_stats bbox 크롭 + 존 면적 캐시: 레거시와 비트 동일, 전체 크기 연산 없음."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest

from app.core.zone_metrics import zone_stats


def _legacy(zone_mask, target):
    area = np.count_nonzero(zone_mask)
    if area == 0:
        return 0.0
    hit = np.count_nonzero(zone_mask & target)
    return hit / area * 100.0


def _disk(h, w, cy, cx, r):
    yy, xx = np.ogrid[:h, :w]
    return (yy - cy) ** 2 + (xx - cx) ** 2 <= r * r


def _blob(h, w, y0, y1, x0, x1):
    m = np.zeros((h, w), dtype=bool)
    m[y0:y1, x0:x1] = True
    return m


def _cases():
    h, w = 90, 120
    z = _disk(h, w, 45, 60, 30)
    yield "empty_target", z, np.zeros((h, w), bool)
    yield "zero_area", np.zeros((h, w), bool), _blob(h, w, 0, 50, 0, 50)
    yield "edge_straddle", z, _blob(h, w, 0, 20, 0, 40)
    yield "image_corner", z, _blob(h, w, h - 5, h, w - 5, w)
    yield "partial_zone", _blob(h, w, 10, 30, 10, 30), _blob(h, w, 0, 90, 20, 120)
    yield "full_cover", z, np.ones((h, w), bool)
    yield "int_target", z, _blob(h, w, 20, 70, 30, 90).astype(np.uint8)
    for shape in ((900, 1200), (2003, 3001)):
        for seed in range(4):
            rng = np.random.default_rng(seed)
            zz = _disk(*shape, shape[0] // 2 + seed * 7, shape[1] // 2 - seed * 11, 300 + seed * 40)
            tt = rng.random(shape) < 0.3 if seed % 2 else _blob(
                *shape, int(rng.integers(0, 500)), int(rng.integers(600, shape[0])),
                int(rng.integers(0, 900)), int(rng.integers(1000, shape[1])))
            yield f"rand_{shape[0]}_{seed}", zz, tt


@pytest.mark.parametrize("name,zone,target", list(_cases()), ids=lambda v: v if isinstance(v, str) else "")
def test_equals_legacy_exact(name, zone, target) -> None:
    expected = _legacy(zone, target.astype(bool) if target.dtype != bool else target) \
        if target.dtype != bool else _legacy(zone, target)
    if target.dtype != bool:
        expected = _legacy(zone, target.astype(bool))
    assert zone_stats(zone, target) == expected
    assert zone_stats(zone, target, zone_area=int(np.count_nonzero(zone))) == expected


def test_no_full_size_ops_when_area_given(monkeypatch) -> None:
    h, w = 2000, 3000
    zone = _disk(h, w, 1000, 1500, 900)
    target = _blob(h, w, 900, 950, 1400, 1480)
    area = int(np.count_nonzero(zone))
    sizes = []
    orig = np.count_nonzero

    def spy(a, *args, **kw):
        sizes.append(np.size(a))
        return orig(a, *args, **kw)

    monkeypatch.setattr(np, "count_nonzero", spy)
    got = zone_stats(zone, target, zone_area=area)
    monkeypatch.undo()
    assert got == _legacy(zone, target)
    assert sizes and max(sizes) < h * w // 100, sizes


def test_tab_percentages_cache_zone_area(tmp_path, monkeypatch) -> None:
    from tests.test_zone_set_state_single_recompute_2026_11_30 import _STATE, _ready_tab
    tab, _ = _ready_tab(tmp_path)
    try:
        tab._canvas.set_state(_STATE)
        first = tab._compute_zone_percentages()
        full = tab._last_result.raw_class_map.size
        sizes = []
        orig = np.count_nonzero

        def spy(a, *args, **kw):
            sizes.append(np.size(a))
            return orig(a, *args, **kw)

        monkeypatch.setattr(np, "count_nonzero", spy)
        second = tab._compute_zone_percentages()
        monkeypatch.undo()
        assert second == first
        assert full not in sizes, sizes
    finally:
        tab.close()
