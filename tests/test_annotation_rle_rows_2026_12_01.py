"""RLE 행 범위 인코딩 + 인코딩 캐시(2026-12-01) 회귀 테스트.
기존 rle_encode 를 _legacy_rle_encode 로 복사해 새 구현과 문자열 동등성을 확인한다."""
import gc
import json
import sys
import time
import weakref
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pytest

from app.core import annotation_store as store
from app.core.annotation_store import AnnotationItem


def _legacy_rle_encode(mask: np.ndarray) -> str:
    flat = mask.flatten()
    flat = (flat != 0).view(np.uint8)
    if not flat.any():
        return ""
    diff = np.diff(flat.astype(np.int8), prepend=np.int8(0), append=np.int8(0))
    starts = np.where(diff == 1)[0]
    ends = np.where(diff == -1)[0]
    n = min(len(starts), len(ends))
    if n == 0:
        return ""
    lengths = ends[:n] - starts[:n]
    pairs = np.empty(n * 2, dtype=np.int64)
    pairs[0::2] = starts[:n]
    pairs[1::2] = lengths
    return " ".join(map(str, pairs.tolist()))


def _blob(h, w, seed, n=6):
    import cv2
    rng = np.random.default_rng(seed)
    m = np.zeros((h, w), np.uint8)
    for _ in range(n):
        cv2.circle(m, (int(rng.integers(0, w)), int(rng.integers(0, h))),
                   int(rng.integers(1, max(2, min(h, w) // 4))), 1, -1)
    return m


def _cases():
    z = np.zeros((20, 30), np.uint8)
    one = z.copy(); one[7, 11] = 1
    cross = z.copy(); cross[5, 25:] = 1; cross[6, :4] = 1       # 행 경계를 넘는 run
    cross2 = z.copy(); cross2[19, 29] = 1; cross2[0, 0] = 1
    first = z.copy(); first[0, 3:9] = 1
    last = z.copy(); last[19, 3:9] = 1
    firstlast = z.copy(); firstlast[0, 5] = 1; firstlast[19, 5] = 1
    full = np.ones((20, 30), np.uint8)
    narrow = np.zeros((20, 1), np.uint8); narrow[3:9, 0] = 1; narrow[15, 0] = 1
    wide_row = np.zeros((1, 30), np.uint8); wide_row[0, 4:9] = 1
    base = _blob(40, 50, 3)
    cases = {
        "empty": z, "one": one, "cross": cross, "cross2": cross2, "first": first,
        "last": last, "firstlast": firstlast, "full": full, "narrow": narrow,
        "wide_row": wide_row,
        "noncontig_T": np.ascontiguousarray(base.T).T,
        "noncontig_slice": _blob(80, 100, 4)[::2, ::3],
        "bool": base.astype(bool), "int64": (base * 7).astype(np.int64),
        "uint8_255": base * 255,
    }
    for s in range(8):
        cases[f"blob{s}"] = _blob(120, 160, s)
        r = np.random.default_rng(100 + s)
        cases[f"speckle{s}"] = (r.random((60, 70)) < 0.05).astype(np.uint8)
    return cases


@pytest.mark.parametrize("name", list(_cases()))
def test_equals_legacy(name):
    m = _cases()[name]
    assert store.rle_encode(m) == _legacy_rle_encode(m)


def test_equals_legacy_big_blob_and_timing():
    m = np.zeros((3648, 5472), np.uint8)
    m[1000:1100, 2000:2300] = 1
    m[1500:1510, 5400:] = 1
    m[1511, :20] = 1
    t = time.perf_counter(); new = store.rle_encode(m); t_new = time.perf_counter() - t
    t = time.perf_counter(); old = _legacy_rle_encode(m); t_old = time.perf_counter() - t
    assert new == old
    print(f"old {t_old*1000:.1f}ms new {t_new*1000:.1f}ms")


@pytest.fixture()
def ann_dir(tmp_path, monkeypatch):
    d = tmp_path / "annotations"
    monkeypatch.setattr(store._project, "annotations_dir", lambda: d)
    return d


def _anns():
    out = []
    ms = [_blob(120, 160, 0), np.zeros((120, 160), np.uint8), _blob(120, 160, 5, 2)]
    ms[1][10, 150:] = 1; ms[1][11, :9] = 1      # 행 경계를 넘는 run
    for i, m in enumerate(ms):
        out.append(AnnotationItem(store.new_id(), 1 + i % 2, "brush_mask", order=i,
                                  mask=m, width=160, height=120))
    out.append(AnnotationItem("poly", 1, "polygon", order=3, points=[(1.0, 2.0), (5.0, 2.0), (3.0, 9.0)]))
    return out


def test_save_bytes_identical_and_roundtrip(ann_dir, monkeypatch):
    img = Path("x_img.png")
    anns = _anns()
    store.save(img, anns, 160, 120)
    new_bytes = (ann_dir / "x_img.json").read_bytes()
    store._rle_cache_clear()
    with monkeypatch.context() as mp:
        mp.setattr(store, "rle_encode", _legacy_rle_encode)
        store.save(img, anns, 160, 120)
    assert (ann_dir / "x_img.json").read_bytes() == new_bytes
    for a in anns:
        if a.mask is not None:
            a.mask.setflags(write=False)
    loaded = store.load(img)
    by_id = {a.annotation_id: a for a in loaded}
    for a in anns:
        if a.type == "brush_mask" and a.mask.any():
            assert np.array_equal(by_id[a.annotation_id].mask != 0, a.mask != 0)


# ── 캐시 ──────────────────────────────────────────────────────────────────────

@pytest.fixture()
def counter(monkeypatch):
    store._rle_cache_clear()
    calls = []
    real = store._encode_rows
    monkeypatch.setattr(store, "_encode_rows", lambda m: (calls.append(1), real(m))[1])
    return calls


def test_locked_mask_cached(counter):
    m = _blob(50, 60, 1); m.setflags(write=False)
    a = store.rle_encode(m); b = store.rle_encode(m)
    assert a == b == _legacy_rle_encode(m) and len(counter) == 1


def test_writable_mask_not_cached(counter):
    m = _blob(50, 60, 1)
    store.rle_encode(m); store.rle_encode(m)
    assert len(counter) == 2


def test_replaced_array_misses(counter):
    m = _blob(50, 60, 1); m.setflags(write=False)
    store.rle_encode(m)
    m2 = m.copy(); m2[0, 0] = 1; m2.setflags(write=False)
    assert store.rle_encode(m2) == _legacy_rle_encode(m2) and len(counter) == 2


def test_dropped_mask_not_kept_alive(counter):
    m = _blob(50, 60, 1); m.setflags(write=False)
    store.rle_encode(m)
    r = weakref.ref(m)
    del m
    gc.collect()
    assert r() is None and len(store._rle_cache) == 0


def test_readonly_view_of_writable_base_not_cached(counter):
    base = _blob(50, 60, 1)
    v = base[:]; v.setflags(write=False)
    store.rle_encode(v); store.rle_encode(v)
    assert len(counter) == 2


def test_id_reuse_after_free_misses(counter):
    m = _blob(50, 60, 1); m.setflags(write=False)
    store.rle_encode(m)
    old_id = id(m)
    del m
    gc.collect()
    keep = []
    for _ in range(2000):   # 같은 id 를 얻을 때까지 시도(비결정적이면 아래 위조 항목 테스트가 보장)
        n = np.zeros((50, 60), np.uint8); n[3, 3] = 1; n.setflags(write=False)
        keep.append(n)
        if id(n) == old_id:
            break
    n = keep[-1]
    assert store.rle_encode(n) == _legacy_rle_encode(n)


def test_stale_entry_with_reused_id_guarded(counter):
    # 죽은 배열의 항목이 남아 있고 새 배열이 같은 id 라고 가정한 위조 항목
    dead = np.zeros((4, 4), np.uint8); r = weakref.ref(dead); del dead
    new = np.zeros((4, 4), np.uint8); new[1, 1] = 1; new.setflags(write=False)
    store._rle_cache[id(new)] = (r, "STALE")
    assert store.rle_encode(new) == _legacy_rle_encode(new) != "STALE"


def test_lru_evicts_oldest_only(counter):
    ms = []
    for i in range(65):
        m = np.zeros((4, 4), np.uint8); m[i % 4, i % 3] = 1; m.setflags(write=False)
        ms.append(m); store.rle_encode(m)
    assert len(counter) == 65
    store.rle_encode(ms[1]); store.rle_encode(ms[64])     # 남아 있음
    assert len(counter) == 65
    store.rle_encode(ms[0])                                # 제거됨
    assert len(counter) == 66


def test_canvas_do_save_locks_masks(ann_dir):
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QPixmap
    from app.widgets.annotation_canvas import AnnotationCanvas
    app = QApplication.instance() or QApplication([])
    c = AnnotationCanvas()
    c._image_path = Path("y_img.png"); c._pixmap = QPixmap(60, 60); c._img_w = c._img_h = 60
    m = np.zeros((60, 60), np.uint8); m[5:9, 5:9] = 1
    c._annotations = [AnnotationItem("a", 1, "brush_mask", mask=m, width=60, height=60)]
    c._do_save(sync=True)
    assert not m.flags.writeable


def test_decoded_locked_mask_is_cacheable(counter):
    rle = store.rle_encode(_blob(50, 60, 3))
    m = store.rle_decode(rle, 50, 60)
    assert m.base is None and m.dtype == np.uint8 and m.flags.c_contiguous
    m.setflags(write=False)
    assert store._cacheable(m)
    n = len(counter)
    store.rle_encode(m); store.rle_encode(m)
    assert len(counter) == n + 1


@pytest.mark.parametrize("kind", ["empty", "full", "rand0", "rand1"])
def test_decode_encode_roundtrip(kind):
    rng = np.random.default_rng(7)
    shape = (13, 17)
    m = {"empty": np.zeros(shape, np.uint8), "full": np.ones(shape, np.uint8),
         "rand0": (rng.random(shape) > .5).astype(np.uint8),
         "rand1": (rng.random(shape) > .9).astype(np.uint8)}[kind]
    d = store.rle_decode(store.rle_encode(m), *shape)
    assert d.shape == shape and np.array_equal(d, m) and d.base is None
    assert store.rle_decode("  ", *shape).base is None
