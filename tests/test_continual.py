import hashlib
import json

import pytest
import torch
import torch.nn as nn

from app.core import continual as C
from app.core.inference_engine import load_checkpoint_meta
from app.core.trainer import TrainingConfig, _build_optimizer, _build_scheduler


class Tiny(nn.Module):
    def __init__(self, nc: int = 2, extra: bool = False) -> None:
        super().__init__()
        self.conv = nn.Conv2d(3, nc, 1)
        if extra:
            self.more = nn.Conv2d(3, 3, 1)

    def forward(self, x):
        return self.conv(x)


def _cfg(**kw) -> TrainingConfig:
    base = dict(epochs=10, lr=1e-2, optimizer="Adam", scheduler="none")
    base.update(kw)
    return TrainingConfig(**base)


def _step(model, opt) -> None:
    opt.zero_grad()
    model(torch.randn(1, 3, 4, 4)).sum().backward()
    opt.step()


def _make_ckpt(tmp_path, *, epoch=3, nc=2, source="preset:simple_unet", sched="none",
               name="a_epoch_0003.pt", **extra):
    cfg = _cfg(scheduler=sched, epochs=10)
    model = Tiny(nc)
    opt = _build_optimizer(model, cfg)
    _step(model, opt)
    scheduler = _build_scheduler(opt, cfg, 1)
    ckpt = {
        "epoch": epoch, "model_state_dict": model.state_dict(),
        "optimizer_state_dict": opt.state_dict(),
        "scheduler_state_dict": scheduler.state_dict() if scheduler else None,
        "train_loss": 1.0, "val_loss": 1.0, "metrics": {"mean_iou": 0.4},
        "config": {"image_w": 8, "image_h": 8, "sample_mode": "resize",
                   "model_source": source, "scheduler": sched, "num_classes": nc},
    }
    ckpt.update(extra)
    path = tmp_path / name
    torch.save(ckpt, path)
    return path, ckpt


def _compat(ckpt, mode="resume", **kw):
    args = dict(num_classes=2, model_source="preset:simple_unet", image_w=8, image_h=8,
                sample_mode="resize", target_epochs=5)
    args.update(kw)
    return C.check_compat(ckpt, mode, **args)


# -- check_compat ------------------------------------------------------------

def test_compat_ok(tmp_path):
    _, ck = _make_ckpt(tmp_path)
    r = _compat(ck)
    assert r.ok and not r.warnings


@pytest.mark.parametrize("mode", ["resume", "finetune"])
def test_compat_blocks_num_classes_and_preset(tmp_path, mode):
    _, ck = _make_ckpt(tmp_path)
    assert not _compat(ck, mode, num_classes=3).ok
    assert not _compat(ck, mode, model_source="preset:other").ok


def test_compat_warnings_and_old_ckpt(tmp_path):
    _, ck = _make_ckpt(tmp_path)
    r = _compat(ck, model_source="loaded", image_w=16)
    assert r.ok and len(r.warnings) == 2
    assert _compat(ck, sample_mode="random_crop").infos
    # old ckpt: no num_classes / model_source -> check skipped (warning only)
    ck["config"] = {}
    r = _compat(ck, num_classes=9)
    assert r.ok and r.warnings
    ck.pop("config")
    assert _compat(ck).ok


def test_compat_epoch_range(tmp_path):
    _, ck = _make_ckpt(tmp_path, epoch=3)
    assert not _compat(ck, target_epochs=3).ok
    assert not _compat(ck, target_epochs=2).ok
    assert _compat(ck, target_epochs=4).ok
    assert _compat(ck, "finetune", target_epochs=1).ok  # finetune: epoch range n/a


def test_load_checkpoint_corrupt(tmp_path):
    bad = tmp_path / "bad.pt"
    bad.write_bytes(b"not a checkpoint")
    with pytest.raises(C.ContinualError):
        C.load_checkpoint(bad)
    with pytest.raises(C.ContinualError):
        C.load_checkpoint(tmp_path / "missing.pt")
    torch.save({"x": 1}, bad)
    with pytest.raises(C.ContinualError):
        C.load_checkpoint(bad)


# -- load_into ---------------------------------------------------------------

def test_strict_failure_message_lists_keys(tmp_path):
    _, ck = _make_ckpt(tmp_path)
    with pytest.raises(C.ContinualError) as e:
        C.load_into(Tiny(extra=True), None, None, ck, "resume")
    assert "more.weight" in str(e.value) and "missing" in str(e.value)
    with pytest.raises(C.ContinualError):  # shape mismatch
        C.load_into(Tiny(nc=3), None, None, ck, "finetune")


def test_resume_restores_optimizer_and_epoch(tmp_path):
    _, ck = _make_ckpt(tmp_path, epoch=3)
    model = Tiny()
    opt = _build_optimizer(model, _cfg(lr=0.5))
    assert C.load_into(model, opt, None, ck, "resume") == 3
    assert opt.state and opt.param_groups[0]["lr"] == pytest.approx(1e-2)
    assert torch.equal(model.conv.weight, ck["model_state_dict"]["conv.weight"])


def test_finetune_resets_everything_but_weights(tmp_path):
    _, ck = _make_ckpt(tmp_path, sched="step")
    model = Tiny()
    opt = _build_optimizer(model, _cfg(lr=0.5))
    assert C.load_into(model, opt, None, ck, "finetune") == 0
    assert not opt.state and opt.param_groups[0]["lr"] == 0.5
    assert torch.equal(model.conv.weight, ck["model_state_dict"]["conv.weight"])


def test_resume_optimizer_mismatch_blocked(tmp_path):
    _, ck = _make_ckpt(tmp_path)
    model = Tiny()
    sgd = _build_optimizer(model, _cfg(optimizer="SGD"))
    with pytest.raises(C.ContinualError, match="Fine-tune"):
        C.load_into(model, sgd, None, ck, "resume")


def test_resume_scheduler_presence_mismatch(tmp_path):
    _, ck = _make_ckpt(tmp_path, sched="none")
    model = Tiny()
    opt = _build_optimizer(model, _cfg())
    sch = _build_scheduler(opt, _cfg(scheduler="step"), 1)
    with pytest.raises(C.ContinualError):
        C.load_into(model, opt, sch, ck, "resume")
    _, ck2 = _make_ckpt(tmp_path, sched="step", name="b.pt")
    with pytest.raises(C.ContinualError):
        C.load_into(Tiny(), opt, None, ck2, "resume")


@pytest.mark.parametrize("name", ["step", "exp", "cosine", "plateau", "onecycle",
                                  "warmup_cosine", "poly", "cosine_restart"])
def test_scheduler_resume_matches_continuous(name):
    cfg = _cfg(scheduler=name, epochs=10, sched_step_size=2, sched_warmup_epochs=2)

    def run(model, opt, sch, n):
        lrs = []
        for _ in range(n):
            _step(model, opt)
            sch.step(1.0) if name == "plateau" else sch.step()
            lrs.append(opt.param_groups[0]["lr"])
        return lrs

    m = Tiny()
    o = _build_optimizer(m, cfg)
    s = _build_scheduler(o, cfg, 1)  # onecycle: 1 step/epoch -> total_steps=10
    run(m, o, s, 4)
    ck = {"epoch": 4, "model_state_dict": m.state_dict(), "optimizer_state_dict": o.state_dict(),
          "scheduler_state_dict": s.state_dict()}
    expected = run(m, o, s, 5)

    m2 = Tiny()
    o2 = _build_optimizer(m2, cfg)
    s2 = _build_scheduler(o2, cfg, 1)
    assert C.load_into(m2, o2, s2, ck, "resume") == 4
    assert s2.last_epoch == 4
    assert run(m2, o2, s2, 5) == pytest.approx(expected)


def test_scheduler_horizon(tmp_path):
    _, ck = _make_ckpt(tmp_path, sched="onecycle", epoch=0)  # total_steps=10, last_epoch=0
    assert C.resume_scheduler_name(ck, "none") == "onecycle"
    assert C.check_scheduler_horizon(ck, "onecycle", 10, 1) == []
    with pytest.raises(C.ContinualError, match="OneCycle"):
        C.check_scheduler_horizon(ck, "onecycle", 10, 2)  # more images -> more steps/epoch
    _, cos = _make_ckpt(tmp_path, sched="cosine", name="c.pt")
    assert C.check_scheduler_horizon(cos, "cosine", 10, 1) == []
    assert len(C.check_scheduler_horizon(cos, "cosine", 11, 1)) == 1
    assert len(C.check_scheduler_horizon(cos, "warmup_cosine", 11, 1)) == 1
    assert C.resume_scheduler_name({}, "step") == "step"


# -- history / best / val ----------------------------------------------------

def test_seed_history_from_ckpt_and_best(tmp_path):
    hist = [{"epoch": e, "train_loss": 1.0, "val_loss": 1.0, "mean_iou": i}
            for e, i in [(1, 0.2), (2, 0.7), (3, 0.5), (4, 0.9)]]
    path, ck = _make_ckpt(tmp_path, epoch=3, history=hist)
    h, best = C.seed_history(ck, path)
    assert [r["epoch"] for r in h] == [1, 2, 3] and best == 0.7  # epoch 4 is past ckpt


def test_seed_history_json_fallback_and_empty(tmp_path):
    path, ck = _make_ckpt(tmp_path, epoch=2)
    rows = [{"epoch": e, "train_loss": 1.0, "val_loss": 1.0, "mean_iou": 0.1 * e} for e in (1, 2, 3)]
    (tmp_path / "a_training_metrics.json").write_text(json.dumps(rows), encoding="utf-8")
    h, best = C.seed_history(ck, path)
    assert len(h) == 2 and best == pytest.approx(0.2)
    (tmp_path / "a_training_metrics.json").unlink()
    h, best = C.seed_history(ck, path)
    assert h == [] and best == 0.4  # metrics.mean_iou fallback
    assert C.source_prefix(tmp_path / "x_best.pt") == "x_"
    assert C.source_prefix(tmp_path / "best.pt") == ""


def test_pick_val_images_inherit_add_remove_fallback(tmp_path):
    _, ck = _make_ckpt(tmp_path, val_images=["b.png", "d.png"])
    s = C.pick_val_images(["a.png", "b.png", "c.png", "d.png"], ck)
    assert s.inherited and s.val_idx == [1, 3] and s.train_idx == [0, 2]
    s = C.pick_val_images(["a.png", "b.png", "n1.png", "n2.png"], ck)  # d removed, 2 new
    assert s.val_idx == [1] and s.train_idx == [0, 2, 3]
    assert not C.pick_val_images(["a.png", "c.png"], ck).inherited      # all val removed
    assert not C.pick_val_images(["b.png", "d.png"], ck).inherited      # no train left
    old = C.pick_val_images(["a.png"], {})                              # old ckpt
    assert not old.inherited and old.note


# -- format compat / immutability --------------------------------------------

def test_new_format_loads_with_default_weights_only_and_inference_meta(tmp_path):
    scaler = torch.amp.GradScaler("cpu", enabled=False)
    extras = C.checkpoint_extras(
        history=[{"epoch": 1, "train_loss": 1.0, "val_loss": 0.5, "mean_iou": 0.3}],
        best_iou=0.3, val_images=["a.png"], mode="resume", parent="a_best.pt",
        parent_epoch=3, scaler=scaler)
    path, _ = _make_ckpt(tmp_path, name="new.pt", **extras)
    ck = C.load_checkpoint(path)  # default weights_only
    assert ck["continual"] == {"mode": "resume", "parent": "a_best.pt", "parent_epoch": 3}
    assert "scaler_state_dict" not in ck
    assert load_checkpoint_meta(path) is not None
    old, _ = _make_ckpt(tmp_path, name="old.pt")
    assert C.load_into(Tiny(), None, None, C.load_checkpoint(old), "resume") == 3


def test_source_checkpoint_unchanged(tmp_path):
    path, _ = _make_ckpt(tmp_path)
    before = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
    ck = C.load_checkpoint(path)
    model = Tiny()
    opt = _build_optimizer(model, _cfg())
    for mode in C.MODES:
        C.load_into(model, opt, None, ck, mode)
    C.seed_history(ck, path)
    assert before == (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
