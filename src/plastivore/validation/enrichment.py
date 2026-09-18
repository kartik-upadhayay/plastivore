"""The enrichment statistics, exactly as pre-registered.

NOTHING IN THIS MODULE MAY BE RE-DERIVED. Every constant here comes from
`data/gate_criterion.json`, which was committed BEFORE the benchmark data
existed and before this file existed. Changing a threshold or a test here,
rather than in a v2 criterion with a new tag, would make the pre-registration
worthless.

THE PRIMARY STATISTIC is `T`, the mean WITHIN-POSITION percentile of the known
beneficial substitutions.

    pct(p, a) = 100 * |{b != a, b != wt : score(b) < score(a)}| / 18
                with midranks for ties

Null expectation is **exactly 50**, and not by assumption: averaging over all
19 substitutions at a position gives percentiles 0, 100/18, ..., 100, whose
mean is 50. That is why this statistic was chosen - the null value is known a
priori rather than estimated from data.

WHY WITHIN-POSITION AND NOT GLOBAL. Known beneficial mutations sit at
positions that tolerate substitution, because those are the positions
engineers target and where experiments succeed. A global percentile therefore
partly measures POSITIONAL TOLERANCE rather than our ranking, and is inflated.
Holding the position fixed tests only whether we picked the right SUBSTITUTION
at a position already known to be interesting. That is the harder question.

Both baselines are computed and reported. Only the position-matched one gates.

The dry run's 84.6% is a GLOBAL percentile at n=5. It is not comparable to `T`
and is deliberately not used as a threshold anywhere.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

import numpy as np

from plastivore.config import PATHS

#: Normal quantile for 80% power, one-sided. Used only in the power note.
Z_POWER_80 = 0.8416212335729143


@dataclass(frozen=True)
class Criterion:
    """The frozen pass criterion. Loaded, never inlined."""

    alpha: float
    t_min: float
    ci_lower_min: float
    min_eligible_n: int
    draws: int
    seed: int
    target_power: float
    method_label: str
    raw: dict[str, Any]

    @classmethod
    def load(cls, path=None) -> Criterion:
        d = json.loads(
            (path or PATHS.gate_criterion).read_text(encoding="utf-8")
        )
        req = {c["id"]: c for c in d["verdict_rules"]["PASS"]["requires_all"]}
        return cls(
            alpha=float(req["i"]["threshold"]),
            t_min=float(req["ii"]["threshold"]),
            ci_lower_min=float(req["iii"]["threshold"]),
            min_eligible_n=int(d["eligibility"]["min_eligible_n"]),
            draws=int(d["primary_test"]["draws"]),
            seed=int(d["primary_test"]["seed"]),
            target_power=float(d["power_note"]["target_power"]),
            method_label=d["primary_test"]["method_label"],
            raw=d,
        )


def within_position_percentiles(scores: np.ndarray) -> np.ndarray:
    """Percentile of each substitution among the OTHER 18 at its position.

    `scores` holds the 19 non-wild-type substitutions at one position.
    Returns 19 percentiles on 0-100, using midranks for ties.

    The mean of the returned array is exactly 50 when there are no ties, which
    is what makes the null value of `T` known a priori.
    """
    s = np.asarray(scores, dtype=np.float64)
    n = s.size
    below = (s[:, None] > s[None, :]).sum(axis=1)
    tied = (s[:, None] == s[None, :]).sum(axis=1) - 1  # exclude self
    return 100.0 * (below + 0.5 * tied) / (n - 1)


@dataclass
class EnrichmentResult:
    """Everything the gate panel shows, whatever the verdict."""

    n_eligible: int
    excluded: dict[str, int]
    entry_ids: list[str]
    mutations: list[str]

    t_observed: float
    per_entry_percentile: list[float]
    p_value: float
    method_label: str
    null_distribution: np.ndarray
    ci_low: float
    ci_high: float

    top_decile_enrichment: float
    top_decile_null_expectation: float

    t_global: float
    per_entry_global_percentile: list[float]

    power_note: str
    minimum_detectable_effect: float
    null_mean: float
    null_sd: float
    critical_value: float

    auroc: float | None
    n_negatives: int
    recovery: dict[int, float]
    ablation: dict[str, float]

    caveats: list[str] = field(default_factory=list)
    #: The full substitution as published, e.g. "S121E". A DISPLAY LABEL only:
    #: the recovered-mutations panel has to name what it recovered, and
    #: `mutations` above carries just the mutant residue. It carries no effect
    #: size, so the page still cannot assemble the result the server computed.
    entry_labels: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = {
            k: v
            for k, v in self.__dict__.items()
            if k != "null_distribution"
        }
        d["null_histogram"] = np.histogram(
            self.null_distribution, bins=40
        )[0].tolist()
        d["null_bin_edges"] = np.histogram(
            self.null_distribution, bins=40
        )[1].tolist()
        return d


def run_enrichment(
    *,
    eligible_positions: Sequence[int],
    eligible_mutants: Sequence[str],
    entry_ids: Sequence[str],
    excluded: dict[str, int],
    position_scores: Callable[[int], tuple[list[str], np.ndarray]],
    negative_scores: Sequence[float],
    all_single_scores: np.ndarray,
    observed_raw_scores: Sequence[float],
    ablation_scores: dict[str, list[float]] | None = None,
    criterion: Criterion | None = None,
) -> EnrichmentResult:
    """Run the pre-registered primary test and everything reported beside it.

    `position_scores(pos)` returns the 19 non-wild-type substitutions at that
    position and their primary-objective scores, in matching order.
    """
    c = criterion or Criterion.load()
    n = len(eligible_positions)

    # ---- observed statistic ------------------------------------------
    pct_options: list[np.ndarray] = []
    observed_pct: list[float] = []
    for pos, mt in zip(eligible_positions, eligible_mutants):
        letters, scores = position_scores(pos)
        pcts = within_position_percentiles(scores)
        pct_options.append(pcts)
        observed_pct.append(float(pcts[letters.index(mt)]))

    t_obs = float(np.mean(observed_pct)) if n else float("nan")

    # ---- position-matched randomisation ------------------------------
    # Replace each entry's substitution with one drawn uniformly from the 19
    # AT THE SAME POSITION. This is the baseline that controls the positional
    # confound: both sets then share the positional distribution, and the only
    # remaining difference is which amino acid was chosen.
    rng = np.random.default_rng(c.seed)
    if n:
        options = np.vstack(pct_options)  # (n_entries, 19)
        # One uniform draw per entry per replicate. Drawing an INDEX into the
        # 19 options is exactly "replace the substitution with a random one at
        # the same position", and it is far cheaper than re-ranking each time.
        idx = rng.integers(0, options.shape[1], size=(c.draws, n))
        null_t = options[np.arange(n)[None, :], idx].mean(axis=1)
    else:
        options = np.zeros((0, 19))
        null_t = np.zeros(0)

    p_value = (
        float((1 + int((null_t >= t_obs).sum())) / (1 + c.draws)) if n else float("nan")
    )

    # ---- bootstrap ----------------------------------------------------
    boot_rng = np.random.default_rng(c.seed)
    obs = np.asarray(observed_pct, dtype=np.float64)
    if n:
        boot_idx = boot_rng.integers(0, n, size=(c.draws, n))
        boot_t = obs[boot_idx].mean(axis=1)
        ci_low, ci_high = (float(x) for x in np.percentile(boot_t, [2.5, 97.5]))
    else:
        ci_low = ci_high = float("nan")

    # ---- reported effect size (non-gating) ----------------------------
    # Coarse at this n -- each entry moves it by about 0.8x -- which is why it
    # is reported rather than gated on.
    top_decile = float(np.mean(obs >= 90.0)) / 0.10 if n else float("nan")
    exact_null = 2.0 / 19.0  # pct >= 90 selects the top 2 of 19

    # ---- global baseline (reported, non-gating) -----------------------
    all_scores = np.asarray(all_single_scores, dtype=np.float64)
    global_pct = [
        100.0 * float((all_scores < v).mean()) for v in observed_raw_scores
    ]
    t_global = float(np.mean(global_pct)) if global_pct else float("nan")

    # ---- generated power note -----------------------------------------
    # Normal approximation on the SAMPLING DISTRIBUTION OF A MEAN, justified
    # by the central limit theorem even though the per-entry percentiles are
    # not themselves normal. Stated, not hidden.
    null_mean = float(null_t.mean()) if n else float("nan")
    null_sd = float(null_t.std(ddof=1)) if n else float("nan")
    crit = float(np.percentile(null_t, 100 * (1 - c.alpha))) if n else float("nan")
    mde = crit + Z_POWER_80 * null_sd if n else float("nan")

    # The note has to say two DIFFERENT things, because conflating them is how
    # a reader ends up thinking "not adequately powered" contradicts a pass.
    #   (a) could this benchmark have detected a MARGINAL effect at T_min?
    #   (b) was the effect actually observed large enough to be detected?
    powered_for_min = mde <= c.t_min
    detected = t_obs >= crit if n else False

    if powered_for_min:
        adequacy = (
            f"This benchmark IS adequately powered to detect the pre-registered "
            f"minimum useful effect of T = {c.t_min:.1f}."
        )
    else:
        adequacy = (
            f"This benchmark is NOT adequately powered to detect an effect as "
            f"small as the pre-registered minimum of T = {c.t_min:.1f}: it "
            f"would need a true effect of about T = {mde:.1f} to find one "
            f"reliably. A NON-SIGNIFICANT result here would therefore mean "
            f"'underpowered', not 'no effect'."
        )

    if detected:
        outcome = (
            f" The observed T = {t_obs:.1f} is above the critical value "
            f"regardless, so the effect present in this data was large enough "
            f"to detect even at this sample size. Being underpowered for a "
            f"marginal effect does not weaken a large one that was found."
        )
    else:
        outcome = (
            f" The observed T = {t_obs:.1f} did not clear the critical value."
        )

    power_note = (
        f"At the realised n of {n}, under the empirical null from "
        f"{c.draws:,} position-matched draws (mean {null_mean:.1f}, "
        f"sd {null_sd:.1f}), the one-sided critical value at alpha = "
        f"{c.alpha} is T = {crit:.1f}, and the minimum detectable effect at "
        f"{c.target_power:.0%} power is T = {mde:.1f}. {adequacy}{outcome} "
        f"Normal approximation on the sampling distribution of the mean."
    )

    # ---- AUROC (floor test, non-gating) -------------------------------
    auroc = None
    neg = np.asarray(negative_scores, dtype=np.float64)
    pos = np.asarray(observed_raw_scores, dtype=np.float64)
    if neg.size and pos.size:
        greater = (pos[:, None] > neg[None, :]).sum()
        ties = (pos[:, None] == neg[None, :]).sum()
        auroc = float((greater + 0.5 * ties) / (pos.size * neg.size))

    # ---- recovery (non-gating) ----------------------------------------
    recovery: dict[int, float] = {}
    if all_scores.size and pos.size:
        order = np.argsort(-all_scores)
        ranked = all_scores[order]
        for k in (10, 50):
            if ranked.size >= k:
                cutoff = ranked[k - 1]
                recovery[k] = float(np.mean(pos >= cutoff))

    # ---- ablation (non-gating) ----------------------------------------
    ablation: dict[str, float] = {}
    for name, per_entry in (ablation_scores or {}).items():
        ablation[name] = float(np.mean(per_entry)) if per_entry else float("nan")

    caveats = [
        "The primary objective was declared singular IN ADVANCE. Every other "
        "objective reported here is exploratory and does not gate.",
        "AUROC against the triad knockouts is a FLOOR TEST, not evidence of "
        "fine-grained discrimination: catalytic residues are hyper-conserved, "
        "so a sequence-likelihood model is expected to score their "
        "substitution very low. This caveat was pre-registered before the "
        "result was known.",
        "The benchmark MIXES ASSAY AXES. The beneficial class rests on "
        "thermostability; the deleterious and neutral classes rest on "
        "room-temperature hydrolytic activity on the wild-type background. "
        "The primary test therefore asks whether the scoring ranks mutations "
        "that measurably improved INDUSTRIAL FITNESS above random "
        "substitutions at the same positions. That is weaker than a single "
        "uniform assay would support, and it is the honest description of "
        "what this benchmark can answer.",
        "The known set is a sample of PUBLISHED beneficial mutations, which is "
        "a sample of successful experiments. That biases enrichment upward, "
        "and the position-matched baseline does not control it.",
        f"The global baseline (T = {t_global:.1f}) does NOT control the "
        f"positional confound and is reported for contrast only.",
    ]

    return EnrichmentResult(
        n_eligible=n,
        excluded=dict(excluded),
        entry_ids=list(entry_ids),
        mutations=[f"{m}" for m in eligible_mutants],
        t_observed=t_obs,
        per_entry_percentile=observed_pct,
        p_value=p_value,
        method_label=c.method_label,
        null_distribution=null_t,
        ci_low=ci_low,
        ci_high=ci_high,
        top_decile_enrichment=top_decile,
        top_decile_null_expectation=exact_null,
        t_global=t_global,
        per_entry_global_percentile=global_pct,
        power_note=power_note,
        minimum_detectable_effect=mde,
        null_mean=null_mean,
        null_sd=null_sd,
        critical_value=crit,
        auroc=auroc,
        n_negatives=int(neg.size),
        recovery=recovery,
        ablation=ablation,
        caveats=caveats,
    )
