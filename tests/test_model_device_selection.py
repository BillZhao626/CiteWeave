"""Explicit CPU placement must avoid an unnecessary CUDA driver probe."""

import runpy
from pathlib import Path

import pytest

select_device = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/model_gateway.py"))[
    "select_device"
]


def test_cpu_is_explicit_and_never_probes_cuda():
    def forbidden():
        pytest.fail("CPU execution must not probe the GPU driver")

    assert select_device("cpu", forbidden) == "cpu"


def test_default_auto_and_explicit_cuda_keep_the_existing_availability_boundary():
    assert select_device("auto", lambda: True) == "cuda"
    assert select_device("auto", lambda: False) == "cpu"
    with pytest.raises(RuntimeError, match="explicit_cuda_device_unavailable"):
        select_device("cuda", lambda: False)
    with pytest.raises(ValueError, match="unsupported_model_device"):
        select_device("invented", lambda: True)
