"""perf 2026-11-30 T5: threshold 변경 시 블랍 표(연결요소·평균 신뢰도) 캐시.

같은 (raw class_map, confidence_map) 객체로 threshold만 바꾸면 연결요소를 다시 구하지
않고, 결과(class_map·blobs 전 필드)는 기존 구현과 비트 동일해야 한다.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
import pytest

from app.core import inference_engine as engine
from app.core.annotation_store import ClassDef
from app.core.inference_engine import BlobStat

_CLASSES = [
    ClassDef(0, "background", (0, 0, 0)),
    ClassDef(1, "rust", (255, 0, 0)),
    ClassDef(2, "dent", (0, 255, 0)),
    ClassDef(3, "scratch", (0, 0, 255)),
]


def _legacy_compute_blobs_and_filter(class_map, confidence_map, classes, min_confidence, min_pixel_size):
    """변경 전 `_compute_blobs_and_filter` 원문 복사본(비교 기준)."""
    filtered = class_map
    blobs: list[BlobStat] = []
    name_by_id = {c.class_id: c.name for c in classes}
    blob_id = 1
    for cid in (int(c) for c in np.unique(class_map)):
        if cid == 0:
            continue
        mask = (class_map == cid).astype(np.uint8)
        n_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if n_labels <= 1:
            continue
        flat_labels = labels.ravel()
        flat_conf = confidence_map.ravel().astype(np.float64)
        cnt = np.bincount(flat_labels, minlength=n_labels)
        sum_conf = np.bincount(flat_labels, weights=flat_conf, minlength=n_labels)
        mean_per_label = sum_conf / np.maximum(cnt, 1)
        reject_labels: list[int] = []
        for lbl in range(1, n_labels):
            pixel_count = int(stats[lbl, cv2.CC_STAT_AREA])
            mean_conf = float(mean_per_label[lbl])
            if mean_conf < min_confidence or pixel_count < min_pixel_size:
                reject_labels.append(lbl)
                continue
            cx, cy = centroids[lbl]
            bx, by = int(stats[lbl, cv2.CC_STAT_LEFT]), int(stats[lbl, cv2.CC_STAT_TOP])
            bw, bh = int(stats[lbl, cv2.CC_STAT_WIDTH]), int(stats[lbl, cv2.CC_STAT_HEIGHT])
            blob_conf = confidence_map[by:by + bh, bx:bx + bw][
                labels[by:by + bh, bx:bx + bw] == lbl
            ].astype(np.float64)
            blobs.append(BlobStat(
                blob_id=blob_id, class_id=cid,
                class_name=name_by_id.get(cid, f"class_{cid}"),
                pixel_count=pixel_count, mean_confidence=mean_conf,
                min_confidence=float(blob_conf.min()), max_confidence=float(blob_conf.max()),
                centroid_x=float(cx), centroid_y=float(cy),
                bbox_x=bx, bbox_y=by, bbox_w=bw, bbox_h=bh,
            ))
            blob_id += 1
        if reject_labels:
            if filtered is class_map:
                filtered = class_map.copy()
            filtered[np.isin(labels, reject_labels)] = 0
    return filtered, blobs


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch):
    monkeypatch.setattr(engine, "_blob_table_cache", None, raising=False)


def _maps(h: int = 500, w: int = 600, seed: int = 0, n_classes: int = 3):
    """다중 클래스 + 불규칙(점박이) 블랍 + 가장자리에 닿는 블랍."""
    rng = np.random.default_rng(seed)
    cm = np.zeros((h, w), dtype=np.int64)
    speck = rng.random((h, w))
    cm[speck < 0.04] = 1                                   # 점박이 노이즈 (작은 블랍 다수)
    cm[(speck > 0.97) & (np.arange(w)[None, :] > w // 2)] = min(2, n_classes)
    cm[0:60, 0:90] = 1                                     # 좌상단 모서리에 닿음
    cm[h - 40:h, w - 70:w] = min(2, n_classes)             # 우하단 모서리
    cm[200:260, 300:420][rng.random((60, 120)) < 0.6] = n_classes   # 불규칙 블랍
    cm[100:130, w - 1] = 1                                 # 우측 경계 1px 세로줄
    conf = rng.random((h, w)).astype(np.float32)
    return cm, conf


def _assert_same(cm, conf, min_c, min_px):
    exp_map, exp_blobs = _legacy_compute_blobs_and_filter(cm.copy(), conf.copy(), _CLASSES, min_c, min_px)
    got_map, got_blobs = engine._compute_blobs_and_filter(cm, conf, _CLASSES, min_c, min_px)
    assert got_map.dtype == exp_map.dtype
    assert np.array_equal(got_map, exp_map)
    assert got_blobs == exp_blobs   # dataclass == : 모든 필드 정확히 동일(float도 ==)
    return got_map, got_blobs


def test_multiclass_repeated_threshold_changes_match_legacy():
    cm, conf = _maps()
    before_cm, before_conf = cm.copy(), conf.copy()
    for min_c in (0.0, 0.9, 0.3, 0.0, 0.5, 0.49):
        for min_px in (0, 1, 5, 40, 0):
            _assert_same(cm, conf, min_c, min_px)
    # (f) 호출자 배열을 mutate하지 않는다
    assert np.array_equal(cm, before_cm)
    assert np.array_equal(conf, before_conf)


def test_two_class_map_and_float64_confidence():
    cm, conf = _maps(seed=3, n_classes=2)
    conf64 = conf.astype(np.float64) ** 0.5
    for min_c, min_px in ((0.0, 0), (0.55, 3), (0.2, 100)):
        _assert_same(cm, conf64, min_c, min_px)


def test_no_rejects_returns_same_object_as_before():
    cm, conf = _maps(seed=1)
    got_map, _ = engine._compute_blobs_and_filter(cm, conf, _CLASSES, 0.0, 0)
    assert got_map is cm   # legacy: reject 없으면 복사하지 않음
    got_map, _ = engine._compute_blobs_and_filter(cm, conf, _CLASSES, 0.9, 0)
    assert got_map is not cm


def test_empty_and_absent_classes():
    conf = np.full((50, 60), 0.7, dtype=np.float32)
    empty = np.zeros((50, 60), dtype=np.int64)
    m, b = _assert_same(empty, conf, 0.5, 10)
    assert b == [] and m is empty
    only3 = np.zeros((50, 60), dtype=np.int64)
    only3[10:20, 10:20] = 3   # 클래스 1·2는 없음
    _assert_same(only3, conf, 0.0, 0)
    _assert_same(only3, conf, 0.8, 0)
    _assert_same(np.zeros((0, 0), dtype=np.int64), np.zeros((0, 0), dtype=np.float32), 0.0, 0)


def test_unknown_class_ids_and_negative_fallback():
    conf = np.random.default_rng(5).random((40, 40)).astype(np.float32)
    cm = np.zeros((40, 40), dtype=np.int64)
    cm[0:5, 0:5] = 7          # classes에 없는 id → class_7
    cm[10:15, 10:15] = -2     # 음수 → np.unique 폴백
    cm[20:25, 20:25] = 70000  # 큰 값 → 폴백
    for min_c in (0.0, 0.4):
        _assert_same(cm, conf, min_c, 0)


def _count_cc(monkeypatch) -> list:
    calls: list = []
    real = cv2.connectedComponentsWithStats
    monkeypatch.setattr(cv2, "connectedComponentsWithStats",
                        lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    return calls


def _new_vs(exp, cm, conf, min_c, min_px):
    got_map, got_blobs = engine._compute_blobs_and_filter(cm, conf, _CLASSES, min_c, min_px)
    assert np.array_equal(got_map, exp[0]) and got_blobs == exp[1]


def test_array_replacement_recomputes(monkeypatch):
    cm, conf = _maps(seed=2)
    _assert_same(cm, conf, 0.3, 5)
    # (e) 같은 값의 새 객체 → 재계산되고 결과 동일
    cm2, conf2 = cm.copy(), conf.copy()
    calls = _count_cc(monkeypatch)
    conf3 = conf2 * 0.5
    cm3 = cm2.copy()
    cm3[0:60, 0:90] = 2
    # 순서: 새 객체 쌍 → confidence 맵만 교체 → raw 맵만 교체. 각 단계는 직전 단계의
    # 캐시 항목과 한쪽 배열만 다르다(legacy는 캐시를 건드리지 않는다).
    for c_map, c_conf in ((cm2, conf2), (cm2, conf3), (cm3, conf3)):
        exp = _legacy_compute_blobs_and_filter(c_map, c_conf, _CLASSES, 0.3, 5)
        calls.clear()
        _new_vs(exp, c_map, c_conf, 0.3, 5)
        assert len(calls) > 0
        calls.clear()
        _new_vs(exp, c_map, c_conf, 0.3, 5)   # 같은 쌍 재호출은 적중
        assert calls == []


def test_second_call_skips_connected_components(monkeypatch):
    cm, conf = _maps(seed=4)
    engine._compute_blobs_and_filter(cm, conf, _CLASSES, 0.0, 0)
    exps = [_legacy_compute_blobs_and_filter(cm, conf, _CLASSES, c, p)
            for c, p in ((0.6, 10), (0.0, 0), (0.3, 2))]
    calls = _count_cc(monkeypatch)
    for exp, (c, p) in zip(exps, ((0.6, 10), (0.0, 0), (0.3, 2))):
        _new_vs(exp, cm, conf, c, p)
    assert calls == []
