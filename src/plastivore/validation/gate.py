"""The gate: verdict, token, and the lock.

    POST /api/design RETURNS 409 WITHOUT A VALID CURRENT TOKEN.

Gate enforcement is an API INVARIANT, not a UI convention. A UI convention can
be removed by one careless edit to a template; a 409 cannot.

A TOKEN IS MINTED ONLY ON `PASS`. `FAIL` and `INCONCLUSIVE` mint nothing, so
the design path stays locked. That is the lock, and it is rehearsed once
during the demo: showing that the gate can actually block the app is what
proves it is real rather than decorative.

A token is invalidated by anything that changes what it attests to: the
benchmark hash, any entry in `SCORER_VERSIONS`, or the scaffold set. A token
that outlives its basis asserts a validation that no longer applies.

`INCONCLUSIVE` IS A REAL OUTCOME, not a polite failure. It means the benchmark
cannot resolve the question at this size, and it is decided by the GENERATED
POWER NOTE rather than by judgement - which is what stops it being reached for
as an escape.
"""

from __future__ import annotations

import json
import secrets
from functools import lru_cache
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import numpy as np

from plastivore import hashing
from plastivore.errors import GateNotPassed
from plastivore.registry import scaffolds
from plastivore.score.stability import (
    RANKING_STAND_IN,
    SignAgreement,
    ranking_stand_in_agreement,
    sign_agreement,
    stability_proxy,
)
from plastivore.types import BenchmarkVariant, Label, Verdict
from plastivore.validation.benchmark import Benchmark, FreezeProof, load_benchmark
from plastivore.validation.enrichment import (
    Criterion,
    EnrichmentResult,
    run_enrichment,
)
from plastivore.version import SCORER_VERSIONS


def _state_fingerprint(benchmark_sha256: str, scaffold_ids: list[str]) -> str:
    """Everything a token attests to. Any change invalidates it."""
    payload = {
        "benchmark_sha256": benchmark_sha256,
        "scorer_versions": dict(sorted(SCORER_VERSIONS.items())),
        "scaffolds": sorted(scaffold_ids),
    }
    return hashing.sha256_bytes(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )


@dataclass(frozen=True)
class GateToken:
    token: str
    verdict: str
    minted_at: str
    fingerprint: str

    def is_valid(self, *, benchmark_sha256: str, scaffold_ids: list[str]) -> bool:
        if self.verdict != Verdict.PASS.value:
            return False
        return self.fingerprint == _state_fingerprint(benchmark_sha256, scaffold_ids)

    def as_dict(self) -> dict[str, Any]:
        return {
            "token": self.token,
            "verdict": self.verdict,
            "minted_at": self.minted_at,
            "fingerprint": self.fingerprint,
        }



@lru_cache(maxsize=4)
def stability_status(scaffold_id: str = "ispetase_wt") -> dict[str, Any]:
    """The two sign-agreement rates, without the permutation test.

    `run_design` quotes these in its caveats, so the number a shortlist ships
    with is MEASURED rather than written down. Cached because it is a pure
    function of the frozen benchmark, the frozen weights and a Layer A tensor -
    nothing about a feedstock reaches it.

    Returns the proxy's rate on its claimed axis, the ranking stand-in's rate
    on the same entries, and the threshold both are judged against.
    """
    from plastivore.score.stability import CLAIM_THRESHOLD

    g = run_gate(scaffold_id)
    def _rate(sa):
        if sa is None:
            return None
        d = sa.by_axis.get("thermostability")
        return None if d is None else d
    return {
        "threshold": CLAIM_THRESHOLD,
        "proxy": _rate(g.stability),
        "ranking_stand_in": _rate(g.ranking_stand_in),
        "what_ranks": RANKING_STAND_IN,
    }


@dataclass
class GateResult:
    overall: Verdict
    conditions: dict[str, dict[str, Any]]
    failed_conditions: list[str]
    enrichment: EnrichmentResult
    freeze_proof: FreezeProof
    stability: SignAgreement | None
    benchmark_sha256: str
    benchmark_entry_count: int
    criterion_version: str
    token: GateToken | None
    scaffold_id: str
    reason: str
    caveats: list[str] = field(default_factory=list)
    # `stability` above is the proxy UNDER TEST. This is the stand-in the
    # shortlist actually leans on, measured the same way on the same entries -
    # because validating one function while ranking on another reports a
    # failure about nothing that ships.
    ranking_stand_in: SignAgreement | None = None

    @property
    def passed(self) -> bool:
        return self.overall is Verdict.PASS

    @property
    def design_locked(self) -> bool:
        """Anything other than PASS locks the design panel."""
        return not self.passed

    def as_dict(self) -> dict[str, Any]:
        return {
            "overall": self.overall.value,
            "reason": self.reason,
            "conditions": self.conditions,
            "failed_conditions": self.failed_conditions,
            "design_locked": self.design_locked,
            "benchmark_sha256": self.benchmark_sha256,
            "benchmark_entry_count": self.benchmark_entry_count,
            "criterion_version": self.criterion_version,
            "scaffold_id": self.scaffold_id,
            "freeze_proof": self.freeze_proof.as_dict(),
            "enrichment": self.enrichment.as_dict(),
            "stability_sign_agreement": (
                self.stability.as_dict() if self.stability else None
            ),
            # Reported separately and never merged with the line above: one is
            # the proxy under test, the other is the stand-in the shortlist
            # leans on, and they do not score the same.
            "ranking_stand_in": (
                {"what": RANKING_STAND_IN, **self.ranking_stand_in.as_dict()}
                if self.ranking_stand_in else None
            ),
            "token": self.token.as_dict() if self.token else None,
            "caveats": self.caveats,
        }


def _decide(
    enr: EnrichmentResult, c: Criterion
) -> tuple[Verdict, dict[str, dict[str, Any]], list[str], str]:
    """The pre-registered verdict rules. No judgement, no discretion."""
    conditions = {
        "i": {
            "description": f"p <= {c.alpha}",
            "value": enr.p_value,
            "threshold": c.alpha,
            "met": bool(enr.p_value <= c.alpha),
        },
        "ii": {
            "description": f"T >= {c.t_min}",
            "value": enr.t_observed,
            "threshold": c.t_min,
            "met": bool(enr.t_observed >= c.t_min),
        },
        "iii": {
            "description": f"bootstrap 95% CI lower bound > {c.ci_lower_min}",
            "value": enr.ci_low,
            "threshold": c.ci_lower_min,
            "met": bool(enr.ci_low > c.ci_lower_min),
        },
    }
    failed = [k for k, v in conditions.items() if not v["met"]]

    if enr.n_eligible < c.min_eligible_n:
        return (
            Verdict.INCONCLUSIVE,
            conditions,
            failed,
            f"only {enr.n_eligible} eligible entries, below the pre-registered "
            f"minimum of {c.min_eligible_n}",
        )

    if not failed:
        return (
            Verdict.PASS,
            conditions,
            failed,
            f"all three pre-registered conditions met: p = {enr.p_value:.4f}, "
            f"T = {enr.t_observed:.1f}, CI lower = {enr.ci_low:.1f}",
        )

    # Underpowered? Absence of evidence is not evidence of absence, and the
    # generated power note is what tells the two apart.
    if enr.minimum_detectable_effect > c.t_min:
        return (
            Verdict.INCONCLUSIVE,
            conditions,
            failed,
            f"conditions {failed} not met, AND this benchmark could not have "
            f"detected the pre-registered minimum effect of T = {c.t_min} even "
            f"if it were real (minimum detectable effect at 80% power is "
            f"T = {enr.minimum_detectable_effect:.1f})",
        )

    # Adequately powered and still not passing. Including the case that
    # separates real pre-registration from theatre.
    if conditions["i"]["met"] and not conditions["ii"]["met"]:
        return (
            Verdict.FAIL,
            conditions,
            failed,
            f"statistically detectable (p = {enr.p_value:.4f}) but BELOW the "
            f"pre-registered minimum useful effect: T = {enr.t_observed:.1f} "
            f"< {c.t_min}. Not promoted to a pass by lowering the bar "
            f"afterwards.",
        )

    return (
        Verdict.FAIL,
        conditions,
        failed,
        f"conditions {failed} not met, and the benchmark was adequately "
        f"powered to detect the pre-registered minimum effect "
        f"(minimum detectable effect T = {enr.minimum_detectable_effect:.1f} "
        f"<= {c.t_min})",
    )


def run_gate(
    scaffold_id: str = "ispetase_wt",
    *,
    benchmark: Benchmark | None = None,
    criterion: Criterion | None = None,
) -> GateResult:
    """Run the pre-registered gate. Reports whatever it finds."""
    from plastivore.models.esm import CANONICAL_AA
    from plastivore.score.intrinsic import IntrinsicScorer

    c = criterion or Criterion.load()
    bench = benchmark or load_benchmark()
    s = scaffolds.get(scaffold_id)
    scorer = IntrinsicScorer()

    lp_esm = scorer.esm_log_probs(scaffold_id)
    lp_mpnn = scorer.mpnn_log_probs(scaffold_id)
    geo = scorer.geometry_block(scaffold_id)

    esm_lo, esm_hi = s.esm_span
    covered = set(range(esm_lo, esm_hi + 1))
    mpnn_row = {r.author_num: i for i, r in enumerate(s.numbering.residues)}
    burial_of = {int(geo[0, i]): float(geo[3, i]) for i in range(geo.shape[1])}

    def position_scores(pos: int) -> tuple[list[str], np.ndarray]:
        """The 19 non-wild-type substitutions at `pos`, and their scores."""
        i = s.esm_index(pos)
        wt = s.esm_sequence[i]
        letters = [a for a in CANONICAL_AA if a != wt]
        wt_lp = lp_esm[i, CANONICAL_AA.index(wt)]
        vals = np.array(
            [lp_esm[i, CANONICAL_AA.index(a)] - wt_lp for a in letters],
            dtype=np.float64,
        )
        return letters, vals

    def esm_raw(pos: int, mt: str) -> float:
        i = s.esm_index(pos)
        wt = s.esm_sequence[i]
        return float(
            lp_esm[i, CANONICAL_AA.index(mt)] - lp_esm[i, CANONICAL_AA.index(wt)]
        )

    eligible, excluded = bench.eligible(
        scaffold_id=scaffold_id, covered_positions=covered
    )
    positions, mutants, ids, labels = [], [], [], []
    for e in eligible:
        _wt, pos, mt = BenchmarkVariant.parse_mutation(e.mutations[0])
        positions.append(pos)
        mutants.append(mt)
        ids.append(e.entry_id)
        labels.append(e.mutations[0])

    observed_raw = [esm_raw(p, m) for p, m in zip(positions, mutants)]

    # Every single mutant over the ESM span, for the global baseline and
    # for recovery.
    all_scores: list[float] = []
    for pos in range(esm_lo, esm_hi + 1):
        _letters, vals = position_scores(pos)
        all_scores.extend(vals.tolist())
    all_scores_arr = np.asarray(all_scores, dtype=np.float64)

    negatives = bench.negatives(scaffold_id=scaffold_id)
    neg_raw: list[float] = []
    for e in negatives:
        _wt, pos, mt = BenchmarkVariant.parse_mutation(e.mutations[0])
        if pos in covered:
            neg_raw.append(esm_raw(pos, mt))

    # ---- ablation (reported, non-gating) -----------------------------
    from plastivore.models.mpnn import MPNN_ALPHABET
    from plastivore.validation.enrichment import within_position_percentiles

    def mpnn_position_pcts(pos: int, mt: str) -> float | None:
        i = mpnn_row.get(pos)
        if i is None:
            return None
        wt = s.numbering.residues[i].one_letter
        letters = [a for a in MPNN_ALPHABET[:20] if a != wt]
        wt_lp = lp_mpnn[i, MPNN_ALPHABET.index(wt)]
        vals = np.array(
            [lp_mpnn[i, MPNN_ALPHABET.index(a)] - wt_lp for a in letters],
            dtype=np.float64,
        )
        pcts = within_position_percentiles(vals)
        return float(pcts[letters.index(mt)]) if mt in letters else None

    esm_pcts_for_ablation = []
    mpnn_pcts_for_ablation = []
    for pos, mt in zip(positions, mutants):
        letters, vals = position_scores(pos)
        esm_pcts_for_ablation.append(
            float(within_position_percentiles(vals)[letters.index(mt)])
        )
        v = mpnn_position_pcts(pos, mt)
        if v is not None:
            mpnn_pcts_for_ablation.append(v)

    enr = run_enrichment(
        eligible_positions=positions,
        eligible_mutants=mutants,
        entry_ids=ids,
        excluded=excluded,
        position_scores=position_scores,
        negative_scores=neg_raw,
        all_single_scores=all_scores_arr,
        observed_raw_scores=observed_raw,
        ablation_scores={
            "esm_only": esm_pcts_for_ablation,
            "mpnn_only": mpnn_pcts_for_ablation,
        },
        criterion=c,
    )
    enr.entry_labels = labels

    # ---- stability sign agreement (reported, non-gating) --------------
    records: list[tuple[str, str, float]] = []
    stand_in_records: list[tuple[str, str, float]] = []
    for e in bench.entries:
        if e.scaffold_id != scaffold_id or e.is_epistatic_set:
            continue
        wt, pos, mt = BenchmarkVariant.parse_mutation(e.mutations[0])
        i = mpnn_row.get(pos)
        if i is None or mt not in MPNN_ALPHABET:
            continue
        mp = float(
            lp_mpnn[i, MPNN_ALPHABET.index(mt)]
            - lp_mpnn[i, MPNN_ALPHABET.index(wt)]
        )
        proxy = stability_proxy(
            mpnn_score=mp,
            burial=burial_of.get(pos, 0.0),
            wild_type=wt,
            mutant=mt,
        ).total
        axis = (
            "thermostability" if e.label is Label.BENEFICIAL else "hydrolytic activity"
        )
        if e.effect_direction in ("increase", "decrease"):
            records.append((axis, e.effect_direction, proxy))
            # The same entry, scored by the quantity the ranking uses.
            stand_in_records.append((axis, e.effect_direction, mp))
    stability = sign_agreement(records) if records else None
    stand_in = (
        ranking_stand_in_agreement(stand_in_records) if stand_in_records else None
    )

    verdict, conditions, failed, reason = _decide(enr, c)

    token = None
    if verdict is Verdict.PASS:
        token = GateToken(
            token=secrets.token_urlsafe(24),
            verdict=verdict.value,
            minted_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            fingerprint=_state_fingerprint(bench.sha256, scaffolds.ids()),
        )

    caveats = list(enr.caveats)

    # A negative result on a non-gating test is still a negative result, and
    # it goes at the TOP of the caveats rather than at the bottom of a list
    # nobody reads to the end of.
    if stability is not None and stability.claim_supported is False:
        caveats.insert(
            0,
            "STABILITY PROXY: CLAIM NOT SUPPORTED. "
            + stability.verdict_text
            + " This does not affect the gate verdict, which rests only on the "
            "primary enrichment test, but it means the stability axis is "
            "unvalidated and must be described that way wherever it appears.",
        )

    if not bench.freeze_proof.holds:
        caveats.insert(
            0,
            "THE FREEZE PROOF COULD NOT BE VERIFIED in this working copy. The "
            "benchmark hash still matches, but commit ancestry could not be "
            "checked - a shallow clone or a missing tag will do this. Do not "
            "present the freeze proof as verified until it is.",
        )

    return GateResult(
        overall=verdict,
        conditions=conditions,
        failed_conditions=failed,
        enrichment=enr,
        freeze_proof=bench.freeze_proof,
        stability=stability,
        ranking_stand_in=stand_in,
        benchmark_sha256=bench.sha256,
        benchmark_entry_count=len(bench.entries),
        criterion_version=c.raw.get("criterion_version", "v1"),
        token=token,
        scaffold_id=scaffold_id,
        reason=reason,
        caveats=caveats,
    )


def require_token(
    token: GateToken | None, *, benchmark_sha256: str, scaffold_ids: list[str]
) -> None:
    """The lock. Raises `GateNotPassed`, which the API renders as 409."""
    if token is None:
        raise GateNotPassed(reason="no gate token; run the gate first")
    if not token.is_valid(
        benchmark_sha256=benchmark_sha256, scaffold_ids=scaffold_ids
    ):
        raise GateNotPassed(
            reason=(
                "gate token is not valid for the current state. It is "
                "invalidated by a change to the benchmark hash, to any entry "
                "in SCORER_VERSIONS, or to the scaffold set. A token that "
                "outlives its basis asserts a validation that no longer applies"
            ),
            overall=token.verdict,
        )
