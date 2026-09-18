"""Paths, device preferences and tolerances.

Paths resolve relative to the REPOSITORY ROOT, never to the working directory.
`run.ps1`, the CLI and pytest are all invoked from different places, and a
path that depends on where you happened to be standing is a bug that only
shows up in front of an audience.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

#: Markers that identify the repository root.
_ROOT_MARKERS = ("pyproject.toml", "CLAUDE.md", ".git")


def find_repo_root(start: Path | None = None) -> Path:
    """Walk upward until a repository marker is found."""
    here = (start or Path(__file__).resolve()).resolve()
    for candidate in (here, *here.parents):
        if any((candidate / m).exists() for m in _ROOT_MARKERS):
            return candidate
    raise RuntimeError(
        f"cannot locate the PLASTIVORE repository root from {here}. "
        f"Looked for {_ROOT_MARKERS}."
    )


ROOT = find_repo_root()


@dataclass(frozen=True)
class Paths:
    root: Path = ROOT

    # --- committed data ---------------------------------------------------
    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def structures(self) -> Path:
        return self.data / "structures"

    @property
    def scaffold_library(self) -> Path:
        return self.data / "scaffolds" / "library.json"

    @property
    def benchmark(self) -> Path:
        return self.data / "benchmark" / "known_variants.v1.jsonl"

    @property
    def benchmark_sha256(self) -> Path:
        return Path(str(self.benchmark) + ".sha256")

    @property
    def benchmark_meta(self) -> Path:
        return Path(str(self.benchmark) + ".meta.json")

    @property
    def gate_criterion(self) -> Path:
        return self.data / "gate_criterion.json"

    @property
    def presets(self) -> Path:
        return self.data / "presets"

    @property
    def lca_params(self) -> Path:
        return self.data / "lca_params.json"

    # --- vendored ---------------------------------------------------------
    @property
    def proteinmpnn(self) -> Path:
        return self.root / "ProteinMPNN"

    @property
    def mpnn_checkpoint(self) -> Path:
        return self.proteinmpnn / "vanilla_model_weights" / "v_48_020.pt"

    @property
    def web(self) -> Path:
        return self.root / "web"

    # --- gitignored runtime scratch; entirely regenerable -----------------
    @property
    def var(self) -> Path:
        return self.root / "var"

    @property
    def cache_db(self) -> Path:
        return self.var / "cache.db"

    @property
    def blobs(self) -> Path:
        return self.var / "blobs"

    @property
    def exports(self) -> Path:
        return self.var / "exports"

    @property
    def logs(self) -> Path:
        return self.var / "logs"

    # --- test fixtures ----------------------------------------------------
    @property
    def mpnn_fixture(self) -> Path:
        return self.root / "tests" / "fixtures" / "mpnn" / "6eqe_unconditional.npz"

    def ensure_var(self) -> None:
        """Create the runtime scratch tree. Nothing in it is precious."""
        for p in (self.var, self.blobs, self.exports, self.logs):
            p.mkdir(parents=True, exist_ok=True)


PATHS = Paths()


# --------------------------------------------------------------------------
# Model weights
# --------------------------------------------------------------------------


def hf_cache_root() -> Path:
    """Where ESM-2 weights live. HF_HOME wins if set, else the default."""
    if env := os.environ.get("HF_HOME"):
        return Path(env) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def esm2_cache_path() -> Path:
    return hf_cache_root() / "models--facebook--esm2_t33_650M_UR50D"


def offline_enforced() -> bool:
    """True when HF_HUB_OFFLINE is set. `run.ps1` sets it."""
    return os.environ.get("HF_HUB_OFFLINE", "") not in ("", "0", "false", "False")


# --------------------------------------------------------------------------
# Device ladder and tolerances
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DeviceConfig:
    """Applied at REQUEST time on measured free VRAM, not at import time.

    Free VRAM at import says nothing about free VRAM when a request arrives
    with a browser and a projector also running.
    """

    cuda_batch_full: int = 8
    cuda_batch_reduced: int = 2
    #: Below this much free VRAM, drop to the reduced batch.
    reduced_batch_free_gib: float = 3.0
    cpu_batch: int = 1
    #: Never degrade silently. Each rung announces itself in the UI.
    announce_degradation: bool = True


DEVICE = DeviceConfig()


@dataclass(frozen=True)
class Tolerances:
    """Numerical tolerances, stated rather than implied.

    `recompute_max_abs_delta` is what the recompute flow reports against.
    fp16 GPU reductions are not bit-deterministic under all conditions, and
    claiming exactness invites a falsification we would lose. The one place
    bit-identity IS claimed is tests/test_mpnn_parity.py, where it was
    measured at 0.0 against the committed fixture.
    """

    recompute_max_abs_delta: float = 1e-3
    #: The MPNN parity test asserts exact equality; this is deliberate.
    mpnn_parity_exact: bool = True


TOL = Tolerances()


# --------------------------------------------------------------------------
# Server
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    #: One global semaphore serialises ALL GPU access. Not an optimisation:
    #: two concurrent ESM-2 scans would exhaust 8 GiB of VRAM. A judge
    #: clicking twice must queue, not crash.
    gpu_concurrency: int = 1
    #: Ring buffer of recent SSE events, so a reconnect can replay via
    #: Last-Event-ID. A projector cable knocked loose mid-scan should not
    #: lose the run.
    sse_replay_buffer: int = 512
    layer_b_target_ms: float = 150.0


SERVER = ServerConfig()
