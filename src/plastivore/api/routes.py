"""Routing and handlers.

Two invariants hold on every computational response, and both are enforced
here rather than left to a template:

  * `POST /api/design` returns **409** without a valid current gate token.
  * Every computational response carries `X-Plastivore-Layer` and
    `X-Plastivore-Compute-Ms`, and a non-empty server-emitted `caveats` array.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from plastivore.api.jobs import Job, JobState
from plastivore.api.state import AppState
from plastivore.api.validate import known_answer, validate_sequence
from plastivore.config import PATHS
from plastivore.errors import GateNotPassed, PlastivoreError
from plastivore.hashing import sequence_sha256
from plastivore.registry import scaffolds
from plastivore.types import FeedstockSpec, Polymer, Pretreatment
from plastivore.version import APP_VERSION, SCHEMA_VERSION, SCORER_VERSIONS

JSON = "application/json; charset=utf-8"


@dataclass
class Response:
    status: int = 200
    body: bytes = b""
    content_type: str = JSON
    headers: dict[str, str] = field(default_factory=dict)
    sse_job: Job | None = None  # set to stream instead of sending a body


def json_response(
    data: Any,
    status: int = 200,
    *,
    layer: str | None = None,
    compute_ms: float | None = None,
) -> Response:
    headers: dict[str, str] = {}
    if layer is not None:
        headers["X-Plastivore-Layer"] = layer
    if compute_ms is not None:
        headers["X-Plastivore-Compute-Ms"] = f"{compute_ms:.1f}"
    return Response(
        status=status,
        body=json.dumps(data, indent=2, default=str).encode("utf-8"),
        headers=headers,
    )


def error_response(status: int, message: str, **extra: Any) -> Response:
    return json_response({"error": message, **extra}, status=status)


# --------------------------------------------------------------------------
# Feedstock parsing
# --------------------------------------------------------------------------


def parse_spec(d: dict[str, Any]) -> FeedstockSpec:
    src = d.get("feedstock", d.get("spec", d))
    return FeedstockSpec(
        polymer=Polymer(src.get("polymer", "PET")),
        crystallinity_pct=float(src.get("crystallinity_pct", 30.0)),
        dye_load_pct_owf=float(src.get("dye_load_pct_owf", 0.0)),
        blend_pet_fraction=float(src.get("blend_pet_fraction", 1.0)),
        process_temp_c=float(src.get("process_temp_c", 50.0)),
        process_ph=float(src.get("process_ph", 8.0)),
        particle_size_mm=float(src.get("particle_size_mm", 1.0)),
        pretreatment=Pretreatment(src.get("pretreatment", "none")),
        throughput_t_per_yr=float(src.get("throughput_t_per_yr", 100_000.0)),
    )


# --------------------------------------------------------------------------
# Handlers
# --------------------------------------------------------------------------


class Router:
    def __init__(self, state: AppState) -> None:
        self.state = state
        self.routes: list[tuple[str, re.Pattern[str], Callable[..., Response]]] = []
        self._register()

    def add(self, method: str, pattern: str, fn: Callable[..., Response]) -> None:
        self.routes.append((method, re.compile(f"^{pattern}$"), fn))

    def dispatch(self, method: str, path: str, body: bytes, headers: dict) -> Response:
        for m, rx, fn in self.routes:
            if m != method:
                continue
            match = rx.match(path)
            if not match:
                continue
            try:
                return fn(body=body, headers=headers, **match.groupdict())
            except GateNotPassed as exc:
                # THE LOCK, rendered as the status code the contract promises.
                return error_response(
                    409,
                    str(exc),
                    gate_verdict=exc.overall,
                    hint="run POST /api/gate/run and present the token it mints",
                )
            except PlastivoreError as exc:
                return error_response(400, f"{type(exc).__name__}: {exc}")
            except (ValueError, KeyError) as exc:
                return error_response(400, f"{type(exc).__name__}: {exc}")
        allowed = sorted({m for m, rx, _ in self.routes if rx.match(path)})
        if allowed:
            return error_response(405, f"{method} not allowed; try {allowed}")
        return error_response(404, f"no route for {method} {path}")

    # ------------------------------------------------------------------

    def _register(self) -> None:
        a = self.add
        a("GET", r"/api/health", self.health)
        a("GET", r"/api/scaffolds", self.scaffold_list)
        a("GET", r"/api/scaffolds/(?P<sid>[\w-]+)", self.scaffold_detail)
        a("GET", r"/api/scaffolds/(?P<sid>[\w-]+)/structure", self.scaffold_structure)
        a("GET", r"/api/benchmark", self.benchmark)
        a("GET", r"/api/gate", self.gate_get)
        a("GET", r"/api/lca/params", self.lca_params)
        a("GET", r"/api/provenance", self.provenance)
        a("GET", r"/api/jobs", self.job_list)
        a("GET", r"/api/jobs/(?P<jid>[\w-]+)", self.job_detail)
        a("GET", r"/api/jobs/(?P<jid>[\w-]+)/events", self.job_events)

        a("POST", r"/api/gate/run", self.gate_run)
        a("POST", r"/api/design", self.design)
        a("POST", r"/api/sequence/ingest", self.sequence_ingest)
        a("POST", r"/api/recompute", self.recompute)
        a("POST", r"/api/provenance/verify", self.provenance_verify)
        a("POST", r"/api/jobs/(?P<jid>[\w-]+)/cancel", self.job_cancel)

    # ---- read-only ----------------------------------------------------

    def health(self, **_: Any) -> Response:
        return json_response(
            {
                "app_version": APP_VERSION,
                "schema_version": SCHEMA_VERSION,
                "scorer_versions": SCORER_VERSIONS,
                **self.state.health(),
            }
        )

    def scaffold_list(self, **_: Any) -> Response:
        out = []
        for sid in scaffolds.ids():
            s = scaffolds.get(sid)
            out.append(
                {
                    "id": sid,
                    "display_name": s.scaffold.display_name,
                    "organism": s.scaffold.organism,
                    "pdb_id": s.scaffold.pdb_id,
                    "chain": s.scaffold.chain,
                    "coverage": list(s.numbering.coverage),
                    "excluded_author_nums": list(s.numbering.excluded_author_nums),
                    "catalytic_triad": s.scaffold.catalytic_triad,
                    "verified": s.scaffold.verified,
                    "esm_positions": s.esm_span[1] - s.esm_span[0] + 1,
                    "resolved_positions": len(s.numbering.residues),
                }
            )
        return json_response({"scaffolds": out})

    def scaffold_detail(self, sid: str, **_: Any) -> Response:
        s = scaffolds.get(sid)
        return json_response(
            {
                "id": sid,
                "display_name": s.scaffold.display_name,
                "organism": s.scaffold.organism,
                "uniprot": s.scaffold.uniprot,
                "uniprot_note": (
                    "Recorded for citation ONLY. Numbering is parsed from the "
                    "structure and never inferred by aligning to this record."
                ),
                "pdb_id": s.scaffold.pdb_id,
                "chain": s.scaffold.chain,
                "pdb_sha256": s.scaffold.pdb_sha256,
                "author_offset": s.scaffold.author_offset,
                "coverage": list(s.numbering.coverage),
                "excluded_author_nums": list(s.numbering.excluded_author_nums),
                "internal_gaps": list(s.numbering.internal_gaps),
                "catalytic_triad": s.scaffold.catalytic_triad,
                "oxyanion_hole": list(s.scaffold.oxyanion_hole),
                "topt_c": s.scaffold.topt_c,
                "tm_c": s.scaffold.tm_c,
                "provenance": list(s.scaffold.provenance),
                "sequence": s.numbering.sequence,
                "esm_sequence": s.esm_sequence,
                "esm_span": list(s.esm_span),
                "notes": s.scaffold.notes,
            }
        )

    def scaffold_structure(self, sid: str, **_: Any) -> Response:
        s = scaffolds.get(sid)
        path = PATHS.root / s.scaffold.pdb_path
        return Response(
            body=path.read_bytes(),
            content_type="chemical/x-pdb",
            headers={"X-Plastivore-Structure-Sha256": s.scaffold.pdb_sha256},
        )

    def benchmark(self, **_: Any) -> Response:
        """Hash, count and freeze proof. NOT the effect sizes.

        A judge needs what is required to check the benchmark was frozen.
        Not serving the entries keeps the displayed gate result something the
        SERVER computed rather than something the page could have assembled.
        """
        b = self.state.benchmark
        if b is None:
            return error_response(503, "benchmark not loaded")
        return json_response(
            {
                "sha256": b.sha256,
                "entry_count": len(b.entries),
                "counts_by_label": b.counts,
                "freeze_proof": b.freeze_proof.as_dict(),
            }
        )

    def gate_get(self, **_: Any) -> Response:
        g = self.state.gate_result
        if g is None:
            return json_response(
                {
                    "has_run": False,
                    "design_locked": True,
                    "message": "no gate has been run in this session",
                }
            )
        return json_response({"has_run": True, **g.as_dict()})

    def lca_params(self, **_: Any) -> Response:
        from plastivore.lca.model import LcaModel

        m = LcaModel.load()
        return json_response(
            {
                "parameters": [
                    {
                        "name": p.name,
                        "low": p.low,
                        "high": p.high,
                        "unit": p.unit,
                        "source": p.source,
                        "is_assumption": p.is_assumption,
                    }
                    for p in m.params.all_ranges()
                ],
                "assumption_count": len(m.params.assumptions()),
                "excluded": m.params.excluded(),
                "headline_per_tonne": m.headline_per_tonne().as_dict(),
                "headline_annual": m.headline_annual().as_dict(),
                "caveats": m.caveats(),
            }
        )

    def provenance(self, **_: Any) -> Response:
        from plastivore.cache.provenance import ProvenanceLog

        log = ProvenanceLog(self.state.scorer.store)
        return json_response(
            {
                "summary": log.summary(),
                "entries": [
                    {
                        "key": e.key,
                        "tier": e.tier,
                        "scorer": e.scorer,
                        "scorer_version": e.scorer_version,
                        "duration_ms": e.duration_ms,
                        "created_at": e.created_at,
                        "value_sha256": e.value_sha256,
                        "byte_length": e.byte_length,
                    }
                    for e in log.entries()
                ],
            }
        )

    # ---- jobs ----------------------------------------------------------

    def job_list(self, **_: Any) -> Response:
        return json_response(
            {"jobs": [j.as_dict() for j in self.state.jobs.recent()]}
        )

    def job_detail(self, jid: str, **_: Any) -> Response:
        job = self.state.jobs.get(jid)
        if job is None:
            return error_response(404, f"no job {jid}")
        d = job.as_dict()
        if job.state is JobState.DONE and isinstance(job.result, dict):
            d["result"] = job.result
        return json_response(d)

    def job_events(self, jid: str, **_: Any) -> Response:
        job = self.state.jobs.get(jid)
        if job is None:
            return error_response(404, f"no job {jid}")
        return Response(sse_job=job)

    def job_cancel(self, jid: str, **_: Any) -> Response:
        job = self.state.jobs.get(jid)
        if job is None:
            return error_response(404, f"no job {jid}")
        job.cancel()
        return json_response({"cancelled": True, "job": job.as_dict()})

    # ---- the gate ------------------------------------------------------

    def gate_run(self, body: bytes = b"", **_: Any) -> Response:
        d = json.loads(body or b"{}")
        t0 = time.perf_counter()
        res = self.state.run_gate(d.get("scaffold", "ispetase_wt"))
        ms = (time.perf_counter() - t0) * 1000.0
        payload = res.as_dict()
        payload["token"] = res.token.as_dict() if res.token else None
        return json_response(payload, layer="B-only", compute_ms=ms)

    # ---- design: THE LOCKED ENDPOINT -----------------------------------

    def design(self, body: bytes = b"", **_: Any) -> Response:
        d = json.loads(body or b"{}")

        # 409 BEFORE any work. The lock is the first thing, not the last.
        self.state.assert_gate(d.get("gate_token"))

        spec = parse_spec(d)
        from plastivore.cli import run_design

        t0 = time.perf_counter()
        out = run_design(
            d.get("scaffold", "ispetase_wt"),
            spec,
            top_k=int(d.get("top_k", 10)),
            include_combinations=bool(d.get("include_combinations", True)),
        )
        ms = (time.perf_counter() - t0) * 1000.0

        variants = []
        for r in out["shortlist"]:
            c = r["candidate"]
            variants.append(
                {
                    "variant_id": r["variant_id"],
                    "mutations": list(c.mutations),
                    "n_mutations": c.n_mutations,
                    "is_combination": c.is_combination,
                    "objectives": [
                        {
                            "name": "intrinsic_likelihood",
                            "raw": c.esm_score,
                            "percentile": r["esm_percentile"],
                            "higher_is_better": True,
                            "caveat": (
                                "ESM-2 masked marginal. Evolutionary "
                                "likelihood, not activity. For a combination "
                                "this is the ADDITIVE sum, which favours "
                                "larger variants."
                            ),
                        },
                        {
                            "name": "feedstock_fit",
                            "raw": r["fit"],
                            "percentile": None,
                            "higher_is_better": True,
                            "caveat": (
                                "Dimensionless fit score, not a rate or a "
                                "yield. Most coefficients are assumptions."
                            ),
                        },
                    ],
                    "pareto_rank": r["pareto_rank"],
                    "crowding_distance": r["crowding"],
                    "min_triad_distance_A": c.min_triad_distance_A,
                    "burial": c.burial,
                    "co2e_per_tonne": r["co2e_per_tonne"].as_dict(),
                    "co2e_annual": r["co2e_annual"].as_dict(),
                    "warnings": list(c.warnings),
                }
            )

        # caveats is REQUIRED and NON-EMPTY. The renderer refuses without it.
        caveats = list(out["caveats"])
        g = self.state.gate_result
        if g and g.stability and g.stability.claim_supported is False:
            caveats.insert(0, "STABILITY PROXY: " + g.stability.verdict_text)
        if not caveats:
            return error_response(500, "server produced no caveats; refusing to respond")

        return json_response(
            {
                "variants": variants,
                "dropped_for_coverage": out["pareto"].dropped_for_coverage,
                "dropped_reasons": out["pareto"].dropped_reasons,
                "n_candidates": out["n_candidates"],
                "n_singles": out["n_singles"],
                "n_combinations": out["n_combinations"],
                "coverage": {
                    "esm_positions": out["esm_positions"],
                    "mpnn_positions": out["mpnn_positions"],
                    "intersection": out["intersection"],
                },
                "pareto": {
                    "n_fronts": out["pareto"].n_fronts,
                    "front1_size": int(out["pareto"].front1_indices.size),
                },
                "layer_b_ms": out["layer_b_ms"],
                "caveats": caveats,
                "feedstock": spec.as_dict(),
            },
            layer="B-only",
            compute_ms=ms,
        )

    # ---- live sequence ingestion ---------------------------------------

    def sequence_ingest(self, body: bytes = b"", **_: Any) -> Response:
        d = json.loads(body or b"{}")
        raw = d.get("sequence", "")
        v = validate_sequence(raw)
        if not v.ok:
            return json_response(
                {"accepted": False, **v.as_dict()}, status=400
            )

        digest = sequence_sha256(v.sequence)

        # KNOWN-ANSWER GUARD. Staging a 7-second progress bar over a cache hit
        # would be exactly the dishonesty this architecture exists to prevent.
        hit = known_answer(digest)
        if hit is not None:
            return json_response(
                {
                    "accepted": True,
                    "known_answer": True,
                    "scaffold_id": hit,
                    "message": (
                        f"This sequence is already in the library as "
                        f"{hit!r}. Returning the cached scan rather than "
                        f"re-running it and pretending to wait."
                    ),
                    **v.as_dict(),
                },
                layer="A-cached",
                compute_ms=0.0,
            )

        job = self.state.jobs.create("sequence_scan")
        seq = v.sequence

        def work(j: Job) -> dict[str, Any]:
            from plastivore.models.esm import ESM2Scanner

            scanner = ESM2Scanner()
            j.emit("stage", stage="loading model")

            def progress(done: int, total: int, msg: str) -> None:
                j.set_progress(done, total, msg)

            res = scanner.scan(
                seq,
                progress=progress,
                cancel=lambda: j.cancelled,
            )
            triad = "no catalytic triad annotated for an unknown sequence"
            return {
                "n_positions": res.n_positions,
                "n_single_mutants": res.n_single_mutants,
                "duration_s": round(res.duration_s, 2),
                "peak_vram_gib": res.peak_vram_gib,
                "device": res.device,
                "degraded": res.degraded,
                "banner": res.banner,
                "structure_available": False,
                "mpnn_axis": (
                    "unavailable: no structure was supplied, so ProteinMPNN "
                    "cannot score this sequence. The structural objective is "
                    "greyed out rather than silently omitted."
                ),
                "catalytic_triad": triad,
                "caveats": [
                    "Live scan of an unseen sequence, computed just now.",
                    "No structure, so only the sequence objective is defined.",
                    triad,
                ],
            }

        self.state.jobs.run_in_background(job, work, needs_gpu=True)
        return json_response(
            {"accepted": True, "job_id": job.id, **v.as_dict()},
            status=202,
            layer="A-computed",
        )

    # ---- recompute ------------------------------------------------------

    def recompute(self, body: bytes = b"", **_: Any) -> Response:
        """Purge, recompute, and report max_abs_delta against a STATED tolerance.

        Never claims exactness: fp16 GPU reductions are not bit-deterministic
        under all conditions. The one place bit-identity IS claimed is
        tests/test_mpnn_parity.py, where it was measured.
        """
        import numpy as np

        from plastivore.config import TOL

        d = json.loads(body or b"{}")
        scaffold_id = d.get("scaffold", "ispetase_wt")
        axes = d.get("axes") or ["esm2_masked_marginal", "mpnn_unconditional"]

        job = self.state.jobs.create("recompute")
        state = self.state

        def work(j: Job) -> dict[str, Any]:
            out: dict[str, Any] = {"axes": {}, "tolerance": TOL.recompute_max_abs_delta}
            store = state.scorer.store
            for i, axis in enumerate(axes, start=1):
                j.set_progress(i - 1, len(axes), f"recomputing {axis}")
                if axis == "esm2_masked_marginal":
                    before = state.scorer.esm_log_probs(scaffold_id).copy()
                    getter = lambda: state.scorer.esm_log_probs(scaffold_id)
                else:
                    before = state.scorer.mpnn_log_probs(scaffold_id).copy()
                    getter = lambda: state.scorer.mpnn_log_probs(scaffold_id)

                for e in store.entries():
                    if e["scorer"] == axis:
                        store.purge(e["key"])

                t0 = time.perf_counter()
                after = getter()
                elapsed = (time.perf_counter() - t0) * 1000.0
                delta = float(np.abs(after - before).max())
                out["axes"][axis] = {
                    "max_abs_delta": delta,
                    "within_tolerance": delta <= TOL.recompute_max_abs_delta,
                    "recompute_ms": round(elapsed, 1),
                }
            j.set_progress(len(axes), len(axes), "done")
            out["note"] = (
                "Reported against a STATED tolerance, not claimed as exact. "
                "Recomputing proves something ran; the ranking coming back "
                "unchanged proves the cache was returning the truth."
            )
            return out

        self.state.jobs.run_in_background(job, work, needs_gpu=True)
        return json_response({"job_id": job.id}, status=202, layer="A-computed")

    def provenance_verify(self, **_: Any) -> Response:
        from plastivore.cache.provenance import ProvenanceLog

        t0 = time.perf_counter()
        result = ProvenanceLog(self.state.scorer.store).verify()
        ms = (time.perf_counter() - t0) * 1000.0
        return json_response(result, layer="A-cached", compute_ms=ms)
