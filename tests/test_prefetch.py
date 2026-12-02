"""trainer._prefetch: 백그라운드 스레드로 배치를 미리 읽는 이터레이터."""
import threading
import time
from contextlib import closing

import pytest

from app.core.trainer import _prefetch


def test_prefetch_preserves_order_and_items():
    items = [(i, str(i)) for i in range(20)]
    assert list(_prefetch(items)) == items


def test_prefetch_propagates_exception():
    def gen():
        yield 1
        yield 2
        raise ValueError("boom")

    got = []
    with pytest.raises(ValueError, match="boom"):
        for x in _prefetch(gen()):
            got.append(x)
    assert got == [1, 2]


def test_prefetch_early_stop_releases_thread():
    base = threading.active_count()

    def endless():
        i = 0
        while True:
            yield i
            i += 1

    with closing(_prefetch(endless(), depth=2)) as it:
        assert next(it) == 0
        assert next(it) == 1
    deadline = time.time() + 5
    while threading.active_count() > base and time.time() < deadline:
        time.sleep(0.05)
    assert threading.active_count() == base


def test_prefetch_overlaps_producer_and_consumer():
    def slow():
        for i in range(5):
            time.sleep(0.05)
            yield i

    t0 = time.perf_counter()
    for _ in _prefetch(slow()):
        time.sleep(0.05)
    # 직렬이면 0.5s, 겹치면 ~0.3s
    assert time.perf_counter() - t0 < 0.45
