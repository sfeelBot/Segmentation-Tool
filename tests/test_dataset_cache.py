"""SegmentationDataset raw 캐시 경로가 legacy(PIL) 경로와 바이트 단위로 같은 출력을 내는지 검증."""
import json
import logging
import os
import random
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image

from app.core import dataset as dataset_mod
from app.core import image_cache, project
from app.core.annotation_store import rle_encode
from app.core.dataset import SegmentationDataset


@pytest.fixture()
def proj(tmp_path: Path):
    previous = project.current()
    current = project.Project(tmp_path / "project")
    current.ensure_dirs()
    project._current = current
    rng = np.random.default_rng(1)
    specs = [("a", 600, 540, "RGB"), ("b", 700, 520, "RGB"),
             ("c", 300, 200, "RGB"), ("d", 640, 640, "RGBA")]
    for name, w, h, mode in specs:
        ch = 4 if mode == "RGBA" else 3
        Image.fromarray(rng.integers(0, 255, (h, w, ch), dtype=np.uint8), mode).save(
            current.images_dir / f"{name}.png")
        brush = np.zeros((h, w), np.uint8)
        brush[h // 2:h // 2 + 30, w // 3:w // 3 + 40] = 1
        (current.annotations_dir / f"{name}.json").write_text(json.dumps({
            "width": w, "height": h, "annotations": [
                {"type": "polygon", "class_id": 1, "order": 0,
                 "points": [[50, 60], [200, 70], [120, 180]]},
                {"type": "brush_mask", "class_id": 2, "order": 1,
                 "width": w, "height": h, "rle": rle_encode(brush)}]}), encoding="utf-8")
    try:
        yield current
    finally:
        project._current = previous


def _pair(**kw):
    kw.setdefault("image_size", (512, 512))
    return (SegmentationDataset(use_cache=False, **kw), SegmentationDataset(use_cache=True, **kw))


def _same(legacy, cached, idx, seed):
    random.seed(seed)
    li, lm = legacy[idx]
    random.seed(seed)
    ci, cm = cached[idx]
    assert torch.equal(li, ci) and torch.equal(lm, cm), f"idx={idx}"


def test_random_crop_patches_identical_to_legacy(proj):
    legacy, cached = _pair(mode="random_crop", defect_sample_prob=0.7, patches_per_image=10)
    assert len(legacy) == len(cached) >= 30
    for k, idx in enumerate(range(len(legacy))):
        _same(legacy, cached, idx, k)


@pytest.mark.parametrize("mode", ["center_crop", "resize"])
def test_center_crop_and_resize_identical_to_legacy(proj, mode):
    legacy, cached = _pair(mode=mode)
    for idx in range(len(legacy)):
        _same(legacy, cached, idx, idx)


def test_small_image_and_rgba_identical_to_legacy(proj):
    legacy, cached = _pair(mode="random_crop", patches_per_image=3)
    names = [p[0].stem for p in legacy._pairs]
    for stem in ("c", "d"):  # c: 패치보다 작음(resize 폴백), d: RGBA
        i = names.index(stem)
        for j in range(3):
            _same(legacy, cached, i + j * len(names), j)


def test_augment_fn_receives_same_arrays(proj):
    seen = {True: [], False: []}

    def rec(flag):
        def fn(image, mask):
            seen[flag].append((image.copy(), mask.copy()))
            return {"image": image, "mask": mask}
        return fn

    legacy = SegmentationDataset(mode="random_crop", patches_per_image=2, use_cache=False,
                                 augment_fn=rec(False))
    cached = SegmentationDataset(mode="random_crop", patches_per_image=2, use_cache=True,
                                 augment_fn=rec(True))
    for idx in range(len(legacy)):
        _same(legacy, cached, idx, idx)
    assert len(seen[True]) == len(seen[False]) > 0
    for (li, lm), (ci, cm) in zip(seen[False], seen[True]):
        assert li.dtype == ci.dtype and li.flags.c_contiguous and ci.flags.c_contiguous
        assert np.array_equal(li, ci) and np.array_equal(lm, cm)


def test_resize_mode_is_memoized_per_image(proj, monkeypatch):
    calls = []
    real = image_cache.get_arrays
    monkeypatch.setattr(image_cache, "get_arrays",
                        lambda *a, **k: (calls.append(a[0]), real(*a, **k))[1])
    ds = SegmentationDataset(mode="resize", use_cache=True)
    first = ds[0]
    second = ds[0]
    assert len(calls) == 1
    assert torch.equal(first[0], second[0]) and torch.equal(first[1], second[1])
    # augment_fn 이 있으면 메모이즈하지 않는다
    calls.clear()
    ds2 = SegmentationDataset(mode="resize", use_cache=True,
                              augment_fn=lambda image, mask: {"image": image, "mask": mask})
    ds2[0]
    ds2[0]
    assert len(calls) == 2


def test_cache_unavailable_falls_back_to_legacy(proj, monkeypatch, caplog):
    def boom(*a, **k):
        raise image_cache.CacheUnavailable("disk full")
    monkeypatch.setattr(image_cache, "get_arrays", boom)
    legacy, cached = _pair(mode="random_crop", patches_per_image=2)
    caplog.set_level(logging.WARNING)
    with caplog.at_level(logging.WARNING):
        for idx in range(len(legacy)):
            _same(legacy, cached, idx, idx)
    warns = [r for r in caplog.records if "캐시" in r.getMessage() and r.levelno == logging.WARNING]
    assert len(warns) == cached.num_pairs  # 이미지당 1회


def test_unavailable_is_per_image_and_not_retried(proj, monkeypatch):
    real = image_cache.get_arrays
    calls = []

    def flaky(img, ann, render, *a, **k):
        calls.append(img.stem)
        if img.stem == "a":
            raise image_cache.CacheUnavailable("x")
        return real(img, ann, render, *a, **k)
    monkeypatch.setattr(image_cache, "get_arrays", flaky)
    legacy, cached = _pair(mode="center_crop")
    names = [p[0].stem for p in cached._pairs]
    for rnd in range(2):
        for idx in range(len(cached)):
            _same(legacy, cached, idx, idx)
    assert calls.count("a") == 1                      # 실패한 이미지는 재시도 안 함
    assert all(calls.count(n) == 2 for n in names if n != "a")  # 나머지는 계속 캐시 사용


def test_annotation_edit_during_training_is_picked_up(proj):
    ds = SegmentationDataset(mode="resize", use_cache=True)
    _, before = ds[0]
    ann = ds._pairs[0][1]
    data = json.loads(ann.read_text(encoding="utf-8"))
    data["annotations"] = [{"type": "polygon", "class_id": 3, "order": 0,
                            "points": [[0, 0], [500, 0], [500, 500], [0, 500]]}]
    ann.write_text(json.dumps(data), encoding="utf-8")
    st = ann.stat()
    os.utime(ann, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    _, after = ds[0]
    assert not torch.equal(before, after)
    assert 3 in after.unique().tolist()


def _add_image(proj, name, w, h):
    rng = np.random.default_rng(7)
    Image.fromarray(rng.integers(0, 255, (h, w, 3), dtype=np.uint8), "RGB").save(
        proj.images_dir / f"{name}.png")
    (proj.annotations_dir / f"{name}.json").write_text(json.dumps({
        "width": w, "height": h, "annotations": [
            {"type": "polygon", "class_id": 1, "order": 0,
             "points": [[50, 60], [200, 70], [120, 180]]}]}), encoding="utf-8")


@pytest.mark.parametrize("mode", ["center_crop", "random_crop", "resize"])
def test_patch_width_image_arrays_are_writable(proj, mode):
    _add_image(proj, "wide", 512, 900)   # 패치 폭 == 이미지 폭 → 슬라이스가 C-연속
    seen = []

    def writer(image, mask):
        seen.append((image.flags.writeable, mask.flags.writeable))
        image[0, 0] = 1   # in-place 쓰기가 가능해야 한다
        mask[0, 0] = 1
        return {"image": image, "mask": mask}

    legacy = SegmentationDataset(mode=mode, patches_per_image=2, use_cache=False, augment_fn=writer)
    cached = SegmentationDataset(mode=mode, patches_per_image=2, use_cache=True, augment_fn=writer)
    i = [p[0].stem for p in cached._pairs].index("wide")
    for k in range(2):
        _same(legacy, cached, i + k * cached.num_pairs, k)
    assert seen and all(a and b for a, b in seen)


def test_cache_dir_fixed_at_construction(proj, tmp_path):
    ds = SegmentationDataset(mode="center_crop", use_cache=True)
    project._current = None
    other = tmp_path / "elsewhere"
    other.mkdir()
    cwd = os.getcwd()
    os.chdir(other)
    try:
        ds[0]
    finally:
        os.chdir(cwd)
    assert list(proj.cache_dir.glob("*.npy"))
    assert not list(other.rglob("*.npy"))


def test_dataset_is_picklable(proj):
    import pickle
    ds = SegmentationDataset(mode="center_crop", use_cache=True)
    ds[0]
    ds2 = pickle.loads(pickle.dumps(ds))
    assert torch.equal(ds[0][0], ds2[0][0])
