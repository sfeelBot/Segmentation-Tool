"""이미지·마스크 raw memmap 캐시 테스트."""
import json
import os
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.core import image_cache
from app.core.dataset import _render_mask
from app.core.image_cache import CacheUnavailable, clear_cache, get_arrays


def _make(tmp_path: Path, w: int = 40, h: int = 30, cid: int = 1):
    img = tmp_path / "한글 이미지.png"
    rng = np.random.default_rng(0)
    Image.fromarray(rng.integers(0, 255, (h, w, 3), dtype=np.uint8)).save(img)
    ann = tmp_path / "a.json"
    _write_ann(ann, cid)
    return img, ann


def _write_ann(ann: Path, cid: int) -> None:
    ann.write_text(json.dumps({"annotations": [
        {"type": "polygon", "class_id": cid, "order": 0,
         "points": [[2, 2], [20, 2], [20, 20]]}]}), encoding="utf-8")


def test_get_arrays_matches_pil_decode(tmp_path):
    img, ann = _make(tmp_path)
    rgb, mask = get_arrays(img, ann, _render_mask, tmp_path / "c")
    assert np.array_equal(rgb, np.array(Image.open(img).convert("RGB")))
    assert np.array_equal(mask, np.array(_render_mask(ann, 40, 30)))
    assert isinstance(rgb, np.memmap) and isinstance(mask, np.memmap)


def test_second_call_does_not_decode(tmp_path):
    img, ann = _make(tmp_path)
    get_arrays(img, ann, _render_mask, tmp_path / "c")
    calls = []

    def counting(*a):
        calls.append(a)
        return _render_mask(*a)

    get_arrays(img, ann, counting, tmp_path / "c")
    assert calls == []


def test_invalidated_when_annotation_mtime_changes(tmp_path):
    img, ann = _make(tmp_path, cid=1)
    get_arrays(img, ann, _render_mask, tmp_path / "c")
    _write_ann(ann, 2)
    st = ann.stat()
    os.utime(ann, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    calls = []

    def counting(*a):
        calls.append(a)
        return _render_mask(*a)

    _, mask = get_arrays(img, ann, counting, tmp_path / "c")
    assert len(calls) == 1
    assert mask.max() == 2


def test_invalidated_when_image_changes(tmp_path):
    img, ann = _make(tmp_path, 40, 30)
    get_arrays(img, ann, _render_mask, tmp_path / "c")
    Image.fromarray(np.zeros((50, 60, 3), np.uint8)).save(img)
    rgb, mask = get_arrays(img, ann, _render_mask, tmp_path / "c")
    assert rgb.shape == (50, 60, 3) and mask.shape == (50, 60)


@pytest.mark.parametrize("damage", ["truncate", "no_meta"])
def test_partial_cache_is_regenerated(tmp_path, damage):
    img, ann = _make(tmp_path)
    cdir = tmp_path / "c"
    get_arrays(img, ann, _render_mask, cdir)
    if damage == "truncate":
        p = cdir / f"{img.name}.img.npy"
        p.write_bytes(p.read_bytes()[: p.stat().st_size // 2])
    else:
        (cdir / f"{img.name}.meta.json").unlink()
    rgb, mask = get_arrays(img, ann, _render_mask, cdir)
    assert np.array_equal(rgb, np.array(Image.open(img).convert("RGB")))
    calls = []
    get_arrays(img, ann, lambda *a: calls.append(a) or _render_mask(*a), cdir)
    assert calls == []


def test_concurrent_creation_is_safe(tmp_path):
    img, ann = _make(tmp_path)
    expect = np.array(Image.open(img).convert("RGB"))
    results, errors = [], []

    def work():
        try:
            rgb, _ = get_arrays(img, ann, _render_mask, tmp_path / "c")
            results.append(np.array_equal(rgb, expect))
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    ts = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors and results == [True] * 4


def test_unwritable_cache_dir_raises_cache_unavailable(tmp_path):
    img, ann = _make(tmp_path)
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(CacheUnavailable):
        get_arrays(img, ann, _render_mask, blocker)


def test_clear_cache_removes_files(tmp_path):
    img, ann = _make(tmp_path)
    cdir = tmp_path / "c"
    get_arrays(img, ann, _render_mask, cdir)
    assert clear_cache(cdir) > 0
    assert not list(cdir.glob("*.npy"))


def _bump_mtime(p: Path) -> None:
    st = p.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))


def test_annotation_edit_while_old_arrays_open_never_returns_stale(tmp_path):
    img, ann = _make(tmp_path, cid=1)
    cdir = tmp_path / "c"
    rgb0, mask0 = get_arrays(img, ann, _render_mask, cdir)  # memmap 을 열어 둔 채 유지
    assert mask0.max() == 1
    _write_ann(ann, 2)
    _bump_mtime(ann)
    try:
        _, mask = get_arrays(img, ann, _render_mask, cdir)
    except CacheUnavailable:  # Windows: 열린 memmap 때문에 교체 불가 — 폴백 허용
        return
    assert mask.max() == 2  # 옛 마스크(1)를 돌려주면 안 된다


def test_image_change_while_old_arrays_open_never_returns_stale(tmp_path):
    img, ann = _make(tmp_path, 40, 30)
    cdir = tmp_path / "c"
    rgb0, mask0 = get_arrays(img, ann, _render_mask, cdir)  # memmap 유지
    new = np.full((50, 60, 3), 7, np.uint8)
    Image.fromarray(new).save(img)
    _bump_mtime(img)
    try:
        rgb, mask = get_arrays(img, ann, _render_mask, cdir)
    except CacheUnavailable:
        return
    assert rgb.shape == (50, 60, 3) and mask.shape == (50, 60)
    assert np.array_equal(rgb, new)


def test_cache_version_bump_regenerates(tmp_path, monkeypatch):
    img, ann = _make(tmp_path)
    cdir = tmp_path / "c"
    get_arrays(img, ann, _render_mask, cdir)
    monkeypatch.setattr(image_cache, "CACHE_VERSION", image_cache.CACHE_VERSION + 1)
    calls = []

    def counting(*a):
        calls.append(a)
        return _render_mask(*a)

    rgb, mask = get_arrays(img, ann, counting, cdir)
    assert len(calls) == 1
    assert np.array_equal(rgb, np.array(Image.open(img).convert("RGB")))
    assert np.array_equal(mask, np.array(_render_mask(ann, 40, 30)))


def test_low_disk_space_raises_and_leaves_no_files(tmp_path, monkeypatch):
    img, ann = _make(tmp_path)
    cdir = tmp_path / "c"
    monkeypatch.setattr(image_cache.shutil, "disk_usage",
                        lambda p: type("U", (), {"free": 1024})())
    with pytest.raises(CacheUnavailable):
        get_arrays(img, ann, _render_mask, cdir)
    assert not list(cdir.iterdir())


def test_disk_usage_oserror_is_cache_unavailable(tmp_path, monkeypatch):
    img, ann = _make(tmp_path)

    def boom(p):
        raise OSError("x")

    monkeypatch.setattr(image_cache.shutil, "disk_usage", boom)
    with pytest.raises(CacheUnavailable):
        get_arrays(img, ann, _render_mask, tmp_path / "c")


def test_plenty_of_disk_space_works(tmp_path, monkeypatch):
    img, ann = _make(tmp_path)
    monkeypatch.setattr(image_cache.shutil, "disk_usage",
                        lambda p: type("U", (), {"free": 10**15})())
    rgb, _ = get_arrays(img, ann, _render_mask, tmp_path / "c")
    assert rgb.shape == (30, 40, 3)


def test_prune_cache_removes_only_deleted_image_files(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    for name in ("keep.png", "gone.png"):
        for suf in (".img.npy", ".mask.npy", ".meta.json"):
            (cache / f"{name}{suf}").write_bytes(b"x")
    (cache / "other.txt").write_text("남겨둘 파일")
    assert image_cache.prune_cache(["keep.png"], cache) == 3
    assert sorted(p.name for p in cache.iterdir()) == [
        "keep.png.img.npy", "keep.png.mask.npy", "keep.png.meta.json", "other.txt"]
