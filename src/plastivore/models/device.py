"""The device failure ladder.

    NEVER DEGRADE SILENTLY.

Applied at REQUEST time on MEASURED free VRAM, not at import time on a guess.
Free VRAM at import says nothing about free VRAM when a request arrives with a
browser, a projector and a screen recorder also running.

    CUDA fp16 batch 8
      -> batch 2              (under 3 GiB free)
      -> CPU fp32 batch 1     + a loud red banner
      -> cached-only mode     live buttons disabled AND labelled as disabled

Every rung below the first carries a `banner`, and the UI is required to show
it. A CPU-path answer is still correct; an answer the judge believes came from
the GPU when it did not is a misrepresentation, and that is the failure this
module exists to prevent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from plastivore.config import DEVICE
from plastivore.errors import DeviceUnavailable

GIB = 1024 ** 3


@dataclass(frozen=True)
class DeviceChoice:
    """The rung of the ladder actually in use, and why."""

    rung: str
    device: str  # "cuda" | "cpu" | "none"
    dtype: str  # "float16" | "float32"
    batch_size: int
    degraded: bool
    banner: str | None
    reason: str
    free_vram_gib: float | None = None
    total_vram_gib: float | None = None
    device_name: str | None = None

    @property
    def live_compute_available(self) -> bool:
        """False means cached-only: live buttons must be disabled and said so."""
        return self.device != "none"

    def as_dict(self) -> dict[str, Any]:
        return {
            "rung": self.rung,
            "device": self.device,
            "dtype": self.dtype,
            "batch_size": self.batch_size,
            "degraded": self.degraded,
            "banner": self.banner,
            "reason": self.reason,
            "free_vram_gib": self.free_vram_gib,
            "total_vram_gib": self.total_vram_gib,
            "device_name": self.device_name,
            "live_compute_available": self.live_compute_available,
        }


def _torch() -> Any | None:
    try:
        import torch

        return torch
    except ImportError:
        return None


def cuda_status() -> dict[str, Any]:
    """Measured, now. Never cached -- that is the whole point."""
    torch = _torch()
    if torch is None:
        return {"available": False, "reason": "torch is not installed"}
    try:
        if not torch.cuda.is_available():
            return {"available": False, "reason": "torch.cuda.is_available() is False"}
        # `is_available()` IS NOT ENOUGH, and the case that proves it is the
        # rehearsal this project requires.
        #
        # With `CUDA_VISIBLE_DEVICES=""` torch reports is_available() TRUE and
        # device_count() ZERO. That is the worst pair: the ladder would report
        # a healthy GPU, name it, and then fail on first use. It also means the
        # CPU rehearsal would have run on the GPU and nobody would have
        # noticed until the venue.
        #
        # `CUDA_VISIBLE_DEVICES=-1` gives a clean False, but the fix does not
        # belong in the instructions - it belongs here, where the ladder is
        # supposed to never degrade silently.
        if torch.cuda.device_count() < 1:
            return {
                "available": False,
                "reason": (
                    "torch.cuda.is_available() is True but device_count() is "
                    "0 - CUDA_VISIBLE_DEVICES hides every device. Treating "
                    "this as no GPU, which is what it is."
                ),
            }
        free, total = torch.cuda.mem_get_info()
        return {
            "available": True,
            "free_gib": free / GIB,
            "total_gib": total / GIB,
            "name": torch.cuda.get_device_name(0),
            "capability": ".".join(str(x) for x in torch.cuda.get_device_capability(0)),
        }
    except (RuntimeError, AssertionError) as exc:
        # A wrong CUDA wheel surfaces here, often as "no kernel image is
        # available for execution on the device". That is NOT a driver
        # problem: it means the wheel has no sm_120 kernels. The fix is the
        # index URL. See memory/ENVIRONMENT.md.
        return {"available": False, "reason": f"CUDA query failed: {exc}"}


def choose_device(
    *,
    allow_cpu: bool = True,
    allow_cached_only: bool = True,
    required_free_gib: float | None = None,
) -> DeviceChoice:
    """Pick the highest rung this machine can currently sustain."""
    status = cuda_status()

    if status.get("available"):
        free = float(status["free_gib"])
        total = float(status["total_gib"])
        name = status.get("name")
        need = required_free_gib if required_free_gib is not None else 0.0

        if free >= max(DEVICE.reduced_batch_free_gib, need):
            return DeviceChoice(
                rung="cuda-fp16-full",
                device="cuda",
                dtype="float16",
                batch_size=DEVICE.cuda_batch_full,
                degraded=False,
                banner=None,
                reason=f"{free:.2f} GiB free of {total:.2f} GiB",
                free_vram_gib=free,
                total_vram_gib=total,
                device_name=name,
            )

        if free >= need:
            return DeviceChoice(
                rung="cuda-fp16-reduced",
                device="cuda",
                dtype="float16",
                batch_size=DEVICE.cuda_batch_reduced,
                degraded=True,
                banner=(
                    f"REDUCED BATCH - only {free:.2f} GiB of GPU memory free "
                    f"(under {DEVICE.reduced_batch_free_gib:.0f} GiB). Running "
                    f"on GPU at batch {DEVICE.cuda_batch_reduced}; slower, same "
                    f"numbers."
                ),
                reason=f"only {free:.2f} GiB free of {total:.2f} GiB",
                free_vram_gib=free,
                total_vram_gib=total,
                device_name=name,
            )

    gpu_reason = status.get("reason", "insufficient free VRAM")

    if allow_cpu:
        return DeviceChoice(
            rung="cpu-fp32",
            device="cpu",
            dtype="float32",
            batch_size=DEVICE.cpu_batch,
            degraded=True,
            banner=(
                "RUNNING ON CPU - the GPU is unavailable. Results are correct "
                "but substantially slower. This banner is deliberate: an "
                "answer computed on a different device than you believe is a "
                "misrepresentation."
            ),
            reason=f"GPU unavailable: {gpu_reason}",
            free_vram_gib=status.get("free_gib"),
            total_vram_gib=status.get("total_gib"),
            device_name=status.get("name"),
        )

    if allow_cached_only:
        return DeviceChoice(
            rung="cached-only",
            device="none",
            dtype="float32",
            batch_size=0,
            degraded=True,
            banner=(
                "CACHED RESULTS ONLY - no compute device is available. Live "
                "recompute is DISABLED. Nothing shown here was computed just "
                "now; every figure comes from the cache and is labelled with "
                "its timestamp."
            ),
            reason=f"GPU unavailable: {gpu_reason}; CPU not permitted",
            device_name=status.get("name"),
        )

    raise DeviceUnavailable(
        tried=["cuda-fp16-full", "cuda-fp16-reduced", "cpu-fp32", "cached-only"],
        detail=f"  GPU unavailable: {gpu_reason}",
    )


def describe_devices() -> dict[str, Any]:
    """What GET /api/health reports. The truth about the machine."""
    status = cuda_status()
    choice = choose_device()
    return {
        "cuda": status,
        "chosen": choice.as_dict(),
        "note": (
            "Measured at request time, not at import. Free VRAM when the "
            "process started says nothing about free VRAM now."
        ),
    }


def torch_dtype(choice: DeviceChoice) -> Any:
    torch = _torch()
    if torch is None:
        raise DeviceUnavailable(tried=["torch import"], detail="  torch is not installed")
    return {"float16": torch.float16, "float32": torch.float32}[choice.dtype]
