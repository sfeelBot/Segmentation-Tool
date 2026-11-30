import os

import torch
import torch.nn as nn

from app.core.trainer import _tune_cpu


def _model() -> nn.Module:
    return nn.Sequential(nn.Conv2d(3, 4, 3), nn.BatchNorm2d(4), nn.Conv2d(4, 2, 1))


def test_tune_cpu_is_noop_on_cuda():
    m = _model()
    before = torch.get_num_threads()
    _tune_cpu(m, torch.device("cuda"))
    assert torch.get_num_threads() == before
    assert m[0].weight.is_contiguous()


def test_tune_cpu_applies_selected_setting():
    prev = torch.get_num_threads()
    try:
        m = _model()
        _tune_cpu(m, torch.device("cpu"))
        assert torch.get_num_threads() == (os.cpu_count() or prev)
        assert m[0].weight.is_contiguous(memory_format=torch.channels_last)
    finally:
        torch.set_num_threads(prev)


def test_tune_cpu_preserves_state_dict_shapes():
    prev = torch.get_num_threads()
    try:
        m = _model()
        shapes = {k: v.shape for k, v in m.state_dict().items()}
        _tune_cpu(m, torch.device("cpu"))
        assert {k: v.shape for k, v in m.state_dict().items()} == shapes
    finally:
        torch.set_num_threads(prev)
