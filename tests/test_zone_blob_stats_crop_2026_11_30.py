"""zone_blob_stats bbox 크롭 최적화 — 레거시 구현과 모든 필드 동일해야 한다."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.core.zone_metrics import (
    Zone, ZoneBlobStat, compute_blob_labels, disk_mask, zone_blob_stats,
)


def _legacy_zone_blob_stats(zones, ai_mask, final_mask, confidence_map):
    labels, stats, centroids = compute_blob_labels(final_mask)
    n_labels = stats.shape[0]
    flat_labels = labels.ravel()
    ai_flat = ai_mask.ravel()
    conf_flat = confidence_map.ravel().astype(np.float64)
    ai_labels = flat_labels[ai_flat]
    ai_conf = conf_flat[ai_flat]
    ai_cnt = np.bincount(ai_labels, minlength=n_labels)
    ai_sum = np.bincount(ai_labels, weights=ai_conf, minlength=n_labels)
    h, w = final_mask.shape
    results = []
    for lbl in range(1, n_labels):
        pixel_count = int(stats[lbl, cv2.CC_STAT_AREA])
        if pixel_count == 0:
            continue
        cnt = int(ai_cnt[lbl])
        ai_score = float(ai_sum[lbl] / cnt) if cnt > 0 else None
        cx, cy = centroids[lbl]
        px = min(max(int(round(cx)), 0), w - 1)
        py = min(max(int(round(cy)), 0), h - 1)
        zone_name = "미분류"
        for zone in zones:
            if zone.mask[py, px]:
                zone_name = zone.name
                break
        results.append(ZoneBlobStat(
            zone_name=zone_name, blob_id=lbl, pixel_count=pixel_count,
            ai_score=ai_score, centroid_x=float(cx), centroid_y=float(cy),
            bbox_x=int(stats[lbl, cv2.CC_STAT_LEFT]),
            bbox_y=int(stats[lbl, cv2.CC_STAT_TOP]),
            bbox_w=int(stats[lbl, cv2.CC_STAT_WIDTH]),
            bbox_h=int(stats[lbl, cv2.CC_STAT_HEIGHT]),
        ))
    return results


def _zones(h, w):
    cx, cy = w / 2, h / 2
    r = min(h, w) * 0.4
    inner = disk_mask(cx, cy, r * 0.5, (h, w))
    outer = disk_mask(cx, cy, r, (h, w)) & ~inner
    return [Zone(0, "중심부", inner), Zone(1, "링 1", outer)]


def _case(h, w, seed, n_blobs=15):
    rng = np.random.default_rng(seed)
    final = np.zeros((h, w), bool)
    for _ in range(n_blobs):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        bw, bh = int(rng.integers(1, 40)), int(rng.integers(1, 40))
        final[y:y + bh, x:x + bw] = True   # 가장자리에 닿는 블랍 포함
    ai = final & (rng.random((h, w)) < 0.6)           # 일부만 겹침
    ai |= (rng.random((h, w)) < 0.01) & ~final         # final 밖의 AI 픽셀(지운 자리)
    conf = rng.random((h, w)).astype(np.float32)
    return _zones(h, w), ai, final, conf


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("shape", [(900, 1200), (2003, 3001)])
def test_equals_legacy(shape, seed):
    zones, ai, final, conf = _case(*shape, seed)
    assert zone_blob_stats(zones, ai, final, conf) == _legacy_zone_blob_stats(zones, ai, final, conf)


@pytest.mark.parametrize("seed", range(4))
def test_irregular_blob_centroids_bit_identical(seed):
    # 불규칙(점박이) 블랍: 사각형과 달리 (Σx)/n + x0 가 (Σx + x0·n)/n 과 1ulp 달라질 수 있다.
    h, w = 1500, 2000
    rng = np.random.default_rng(seed)
    final = np.zeros((h, w), bool)
    for _ in range(20):
        x, y = int(rng.integers(300, w - 300)), int(rng.integers(300, h - 300))
        bw, bh = int(rng.integers(20, 250)), int(rng.integers(20, 250))
        final[y:y + bh, x:x + bw] |= rng.random((bh, bw)) < 0.6
    ai = final & (rng.random((h, w)) < 0.5)
    conf = rng.random((h, w)).astype(np.float32)
    zones = _zones(h, w)
    new = zone_blob_stats(zones, ai, final, conf)
    assert len(new) > 100
    assert new == _legacy_zone_blob_stats(zones, ai, final, conf)   # == (np.isclose 금지)


def test_empty_mask():
    h, w = 100, 120
    zones = _zones(h, w)
    empty = np.zeros((h, w), bool)
    conf = np.ones((h, w), np.float32)
    assert zone_blob_stats(zones, empty, empty, conf) == []
    assert zone_blob_stats(zones, empty | True, empty, conf) == []   # ai만 있고 final 없음


def test_edge_touching_and_fully_manual():
    h, w = 80, 90
    zones = _zones(h, w)
    final = np.zeros((h, w), bool)
    final[0:3, 0:3] = True            # 좌상단 모서리
    final[h - 2:h, w - 5:w] = True    # 우하단 모서리, 수동(ai 없음)
    ai = np.zeros((h, w), bool)
    ai[0:3, 0:3] = True
    conf = np.full((h, w), 0.5, np.float32)
    new = zone_blob_stats(zones, ai, final, conf)
    assert new == _legacy_zone_blob_stats(zones, ai, final, conf)
    assert [s.ai_score for s in new] == [0.5, None]


class _SpyArray(np.ndarray):
    sizes: list[int] = []

    def astype(self, dtype, *a, **k):
        if np.dtype(dtype) == np.float64:
            _SpyArray.sizes.append(self.size)
        return super().astype(dtype, *a, **k)


def test_no_full_confidence_float64():
    zones, ai, final, conf = _case(900, 1200, 0, n_blobs=3)
    spy = conf.view(_SpyArray)
    _SpyArray.sizes = []
    zone_blob_stats(zones, ai, final, spy)
    assert all(s < conf.size for s in _SpyArray.sizes), _SpyArray.sizes
