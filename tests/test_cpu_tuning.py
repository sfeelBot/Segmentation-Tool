import io
import os

import pytest
import torch
import torch.nn as nn

from app.core import trainer
from app.core.trainer import _tune_cpu
from tests.test_training_performance import _TinyFourImageDataset

# weight (4,3,3,3): NCHW 와 channels_last 의 stride 가 확실히 다르다.
NCHW = (27, 9, 3, 1)
NHWC = (27, 1, 9, 3)


def _model() -> nn.Module:
    return nn.Sequential(nn.Conv2d(3, 4, 3), nn.BatchNorm2d(4), nn.Conv2d(4, 2, 1))


@pytest.fixture
def keep_threads():
    prev = torch.get_num_threads()
    yield prev
    torch.set_num_threads(prev)


def test_tune_cpu_is_noop_on_cuda(keep_threads):
    m = _model()
    restore = _tune_cpu(m, torch.device("cuda"))  # GPU 불필요: 분기만 탄다
    assert torch.get_num_threads() == keep_threads
    assert m[0].weight.stride() == NCHW
    restore()
    assert torch.get_num_threads() == keep_threads
    assert m[0].weight.stride() == NCHW


def test_tune_cpu_applies_then_restores(keep_threads):
    m = _model()
    restore = _tune_cpu(m, torch.device("cpu"))
    assert torch.get_num_threads() == (os.cpu_count() or keep_threads)
    assert m[0].weight.stride() == NHWC
    restore()
    assert torch.get_num_threads() == keep_threads
    assert m[0].weight.stride() == NCHW


def test_tune_cpu_handles_cpu_count_none(monkeypatch, keep_threads):
    monkeypatch.setattr(os, "cpu_count", lambda: None)
    restore = _tune_cpu(_model(), torch.device("cpu"))
    assert torch.get_num_threads() == keep_threads
    restore()
    assert torch.get_num_threads() == keep_threads


def test_tune_cpu_preserves_state_dict_shapes(keep_threads):
    m = _model()
    shapes = {k: v.shape for k, v in m.state_dict().items()}
    _tune_cpu(m, torch.device("cpu"))
    assert {k: v.shape for k, v in m.state_dict().items()} == shapes


def test_tuned_checkpoint_roundtrips_into_fresh_nchw_model(keep_threads):
    m = _model().eval()
    _tune_cpu(m, torch.device("cpu"))
    buf = io.BytesIO()
    torch.save(m.state_dict(), buf)
    buf.seek(0)
    fresh = _model().eval()
    fresh.load_state_dict(torch.load(buf, weights_only=True), strict=True)
    assert fresh[0].weight.stride() == NCHW
    x = torch.randn(2, 3, 8, 8)
    with torch.no_grad():
        assert torch.allclose(m(x), fresh(x), atol=1e-5)


class _ConvNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Conv2d(3, 4, 3, padding=1)
        self.head = nn.Conv2d(4, 2, 1)

    def forward(self, x):
        return self.head(self.conv(x))


def _worker(monkeypatch, tmp_path, model):
    monkeypatch.setattr(trainer, "SegmentationDataset", _TinyFourImageDataset)
    monkeypatch.setattr(trainer, "pick_device", lambda _c: torch.device("cpu"))
    monkeypatch.setattr(trainer, "should_use_amp", lambda *_a: False)
    monkeypatch.setattr(trainer._project, "checkpoints_dir", lambda: tmp_path)
    return trainer.TrainerWorker(
        model,
        trainer.TrainingConfig(epochs=1, batch_size=1, image_w=4, image_h=4,
                               val_split=0.25, num_workers=0, checkpoint_every=1),
        num_classes=2,
    )


def test_training_restores_threads_and_layout_after_normal_run(monkeypatch, tmp_path, keep_threads):
    model = _ConvNet()
    _worker(monkeypatch, tmp_path, model)._train()
    assert torch.get_num_threads() == keep_threads
    assert model.conv.weight.stride() == NCHW
    ckpt = torch.load(next(tmp_path.glob("*best.pt")), weights_only=True)
    fresh = _ConvNet()
    fresh.load_state_dict(ckpt["model_state_dict"], strict=True)


def test_training_restores_threads_and_layout_after_exception(monkeypatch, tmp_path, keep_threads):
    class Boom(_ConvNet):
        def forward(self, x):
            raise RuntimeError("boom")

    model = Boom()
    with pytest.raises(RuntimeError, match="boom"):
        _worker(monkeypatch, tmp_path, model)._train()
    assert torch.get_num_threads() == keep_threads
    assert model.conv.weight.stride() == NCHW
