"""Phase 8: the checks that run before anyone is watching.

The two tests that matter here both come from the CPU rehearsal, which is the
one the handout requires and the one that turned out not to work.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_an_empty_cuda_visible_devices_is_treated_as_no_gpu(monkeypatch):
    """`CUDA_VISIBLE_DEVICES=""` reports is_available() TRUE, device_count() 0.

    That pair is worse than either alone: the ladder would name a healthy GPU
    and then fail on first use, and the CPU rehearsal would silently have run
    on the GPU. `device.py` must call it what it is.
    """
    from plastivore.models import device

    class FakeCuda:
        @staticmethod
        def is_available():
            return True

        @staticmethod
        def device_count():
            return 0

        @staticmethod
        def mem_get_info():
            raise AssertionError("must not be reached with no devices visible")

    class FakeTorch:
        cuda = FakeCuda()

    monkeypatch.setattr(device, "_torch", lambda: FakeTorch())
    st = device.cuda_status()

    assert st["available"] is False
    assert "device_count" in st["reason"]


def test_a_real_gpu_is_still_reported_as_available(monkeypatch):
    """The complement, so the guard above cannot pass by disabling CUDA."""
    from plastivore.models import device

    class FakeCuda:
        @staticmethod
        def is_available():
            return True

        @staticmethod
        def device_count():
            return 1

        @staticmethod
        def mem_get_info():
            return (4 * 2**30, 8 * 2**30)

        @staticmethod
        def get_device_name(i):
            return "FakeGPU"

        @staticmethod
        def get_device_capability(i):
            return (12, 0)

    class FakeTorch:
        cuda = FakeCuda()

    monkeypatch.setattr(device, "_torch", lambda: FakeTorch())
    st = device.cuda_status()

    assert st["available"] is True
    assert st["name"] == "FakeGPU"


def test_the_layer_a_cache_key_separates_precisions():
    """fp16 and fp32 are different computations, so they are different keys.

    This is what makes a GPU-warmed cache a MISS on the CPU path, which is
    correct - and the reason preflight checks the key the demo will actually
    look up rather than counting rows.
    """
    from plastivore.hashing import cache_key

    a = cache_key("esm2_masked_marginal", "1.0.0", sequence_sha256="x",
                  model_id="m", dtype="float16")
    b = cache_key("esm2_masked_marginal", "1.0.0", sequence_sha256="x",
                  model_id="m", dtype="float32")
    assert a != b, "a cache that ignored dtype would return fp16 numbers to a "\
                   "caller who asked for fp32"


def test_preflight_runs_and_reports_ready(tmp_path):
    """The script itself, end to end. It is the thing run under pressure."""
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "preflight.py")],
        capture_output=True, text=True, timeout=1800, cwd=ROOT,
        env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"},
    )
    out = proc.stdout
    assert "PLASTIVORE preflight" in out
    # Every section must report, or a silent skip looks like a pass.
    for section in ("Environment", "Offline posture", "Model weights",
                    "Compute device", "Scaffold library", "Layer A cache",
                    "Validation gate", "One real design request",
                    "The order sheet"):
        assert section in out, f"preflight skipped: {section}"
    assert proc.returncode == 0, f"preflight says NOT READY:\n{out[-2000:]}"
    assert "READY" in out


def test_the_demo_script_names_the_reliable_way_to_disable_cuda():
    """`CUDA_VISIBLE_DEVICES=""` does not disable CUDA. The doc has to say so."""
    doc = (ROOT / "docs" / "product" / "demo-script.md").read_text(
        encoding="utf-8"
    )
    assert "CUDA_VISIBLE_DEVICES=-1" in doc
    assert "device_count" in doc, "the doc must explain why, not just instruct"
    assert "--offline" in doc
