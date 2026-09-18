"""Server-side application state.

Holds the one `IntrinsicScorer`, the job registry, and the CURRENT GATE
TOKEN. The token lives on the SERVER, not in the client: a token the browser
could mint would not be a lock.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from plastivore.api.jobs import JobRegistry
from plastivore.config import SERVER
from plastivore.errors import GateNotPassed
from plastivore.registry import scaffolds
from plastivore.score.intrinsic import IntrinsicScorer
from plastivore.validation.benchmark import Benchmark, load_benchmark
from plastivore.validation.gate import GateResult, GateToken, require_token, run_gate


@dataclass
class AppState:
    scorer: IntrinsicScorer = field(default_factory=IntrinsicScorer)
    jobs: JobRegistry = field(
        default_factory=lambda: JobRegistry(gpu_concurrency=SERVER.gpu_concurrency)
    )
    gate_result: GateResult | None = None
    benchmark: Benchmark | None = None
    warm_seconds: float | None = None
    warm_detail: dict[str, Any] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _live_scanner: Any = None
    _scanner_lock: threading.Lock = field(default_factory=threading.Lock)

    # ------------------------------------------------------------------
    # The live scanner
    # ------------------------------------------------------------------

    @property
    def esm_model_resident(self) -> bool:
        """Is ESM-2 already on the card?

        Only the estimate depends on this, and it must not lie in either
        direction: quoting compute-only time for a load that has not happened
        yet breaks the promise, and quoting the load again once the model is
        resident wastes the judge's patience.
        """
        sc = self._live_scanner
        return sc is not None and getattr(sc, "_model", None) is not None

    def live_scanner(self) -> Any:
        """ONE scanner for the whole process.

        `ESM2Scanner` is documented as reusable across requests, and a handler
        that builds a fresh one per request pays 3.4-7.9 s of model load every
        single time. Reused, a repeat scan of 129 positions is 1.9 s instead of
        8.5 s.
        """
        from plastivore.models.esm import ESM2Scanner

        with self._scanner_lock:
            if self._live_scanner is None:
                self._live_scanner = ESM2Scanner()
            return self._live_scanner

    # ------------------------------------------------------------------
    # Warm-up
    # ------------------------------------------------------------------

    def warm(self, *, scaffold_id: str = "ispetase_wt", verbose: bool = True) -> None:
        """Load everything BEFORE the server starts listening.

        ESM-2 cold start is 21.5 s on this machine (7.6-8.6 s warm). Paying
        that on the first judge interaction would be twenty seconds of silence
        with no explanation, so it is paid here, while nobody is watching.
        """
        t0 = time.perf_counter()
        steps: dict[str, float] = {}

        def step(name: str, fn) -> None:
            s = time.perf_counter()
            fn()
            steps[name] = round(time.perf_counter() - s, 2)
            if verbose:
                print(f"  {name:<28} {steps[name]:>6.2f} s", flush=True)

        if verbose:
            print("Warming up before listening:", flush=True)

        step("scaffold library", lambda: scaffolds.load_library())
        step("benchmark + freeze proof", self._load_benchmark)
        step("ESM-2 matrix (Layer A)", lambda: self.scorer.esm_log_probs(scaffold_id))
        step("ProteinMPNN matrix (Layer A)", lambda: self.scorer.mpnn_log_probs(scaffold_id))
        step("geometry (Layer A)", lambda: self.scorer.geometry_block(scaffold_id))

        self.warm_seconds = round(time.perf_counter() - t0, 2)
        self.warm_detail = steps
        if verbose:
            print(f"  {'total':<28} {self.warm_seconds:>6.2f} s", flush=True)

    def _load_benchmark(self) -> None:
        self.benchmark = load_benchmark()

    # ------------------------------------------------------------------
    # The gate
    # ------------------------------------------------------------------

    def run_gate(self, scaffold_id: str = "ispetase_wt") -> GateResult:
        with self._lock:
            self.gate_result = run_gate(scaffold_id, benchmark=self.benchmark)
            return self.gate_result

    @property
    def token(self) -> GateToken | None:
        return self.gate_result.token if self.gate_result else None

    def assert_gate(self, presented: str | None) -> None:
        """The lock. Raises `GateNotPassed`, which the router renders as 409.

        The presented token must match the one the SERVER minted. A client
        cannot mint its own, and a stale one fails the fingerprint check.
        """
        token = self.token
        if token is None:
            raise GateNotPassed(
                reason=(
                    "no gate has been run in this session, so there is no "
                    "token. POST /api/gate/run first"
                ),
                overall=(
                    self.gate_result.overall.value if self.gate_result else None
                ),
            )
        if presented != token.token:
            raise GateNotPassed(
                reason=(
                    "the presented token does not match the one this server "
                    "minted. Tokens are minted server-side on PASS only"
                ),
                overall=token.verdict,
            )
        require_token(
            token,
            benchmark_sha256=(self.benchmark.sha256 if self.benchmark else ""),
            scaffold_ids=scaffolds.ids(),
        )

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    def health(self) -> dict[str, Any]:
        """Everything preflight checks, reported honestly.

        If it says CPU, the UI is required to show a red banner: an answer the
        judge believes came from the GPU when it did not is a
        misrepresentation.
        """
        from plastivore.cache.provenance import ProvenanceLog
        from plastivore.config import esm2_cache_path, offline_enforced
        from plastivore.models.device import describe_devices

        prov = ProvenanceLog(self.scorer.store).summary()
        gate = self.gate_result
        return {
            "ok": True,
            "offline_enforced": offline_enforced(),
            "weights": {
                "esm2_cache": str(esm2_cache_path()),
                "esm2_present": esm2_cache_path().exists(),
            },
            "device": describe_devices(),
            "warm_seconds": self.warm_seconds,
            "warm_detail": self.warm_detail,
            "layer_a": prov,
            "scaffolds": scaffolds.ids(),
            "benchmark": {
                "sha256": self.benchmark.sha256 if self.benchmark else None,
                "entries": len(self.benchmark.entries) if self.benchmark else 0,
                "freeze_proof_holds": (
                    self.benchmark.freeze_proof.holds if self.benchmark else None
                ),
            },
            "gate": {
                "has_run": gate is not None,
                "verdict": gate.overall.value if gate else None,
                "design_locked": gate.design_locked if gate else True,
                "token_minted": bool(self.token),
            },
            "jobs": {"recent": len(self.jobs.recent())},
        }
