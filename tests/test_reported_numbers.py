"""Are the numbers on the screen actually true?

Every test here re-derives a displayed number from the underlying data by a
DIFFERENT PATH than the one that produced it - the deposited coordinates, the
cached log-probability tensors, the frozen benchmark file - and compares. A
test that calls the same function back would only prove the function is
deterministic.

This exists because three defects reached the screen without raising: a
selection rule that pinned the lead to an accident of array order, a plot that
rounded away the digits proving its own sort, and six sliders whose thumbs
disagreed with the model they were driving. None of those threw. All of them
were visible in the numbers.
"""

from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pytest

from plastivore.cli import run_design
from plastivore.config import PATHS
from plastivore.models.esm import CANONICAL_AA
from plastivore.registry import scaffolds
from plastivore.score.intrinsic import GEOMETRY_ROWS, IntrinsicScorer
from plastivore.types import FeedstockSpec


@pytest.fixture(scope="module")
def scaffold():
    return scaffolds.get("ispetase_wt")


@pytest.fixture(scope="module")
def scorer():
    return IntrinsicScorer()


@pytest.fixture(scope="module")
def geometry(scorer):
    gb = scorer.geometry_block("ispetase_wt")
    return {
        int(gb[0, i]): {n: float(gb[r, i]) for r, n in enumerate(GEOMETRY_ROWS)}
        for i in range(gb.shape[1])
    }


@pytest.fixture(scope="module")
def design():
    return run_design("ispetase_wt", FeedstockSpec(), top_k=10)


# --------------------------------------------------------------------------
# The two numbers a judge reads first
# --------------------------------------------------------------------------


def test_triad_distance_is_the_real_distance_to_the_real_triad(
    design, scaffold, geometry
):
    """`min Cα–Cα to triad` must come from the structure, per position."""
    triad = set(scaffold.scaffold.catalytic_triad.values())
    assert triad, "the scaffold record must name a catalytic triad"

    for r in design["shortlist"]:
        c = r["candidate"]
        per_pos = [
            geometry[p]["min_triad_distance_A"]
            for p in c.positions
            if p in geometry and "min_triad_distance_A" in geometry[p]
        ]
        if not per_pos:
            continue
        assert math.isclose(min(per_pos), c.min_triad_distance_A, abs_tol=1e-4), (
            f"{c.label} reports {c.min_triad_distance_A:.3f} A but its "
            f"positions give {[round(x, 3) for x in per_pos]}"
        )


def test_burial_belongs_to_one_of_the_variants_own_positions(design, geometry):
    """A multi-mutant shows ONE burial, so it must be a real position's value.

    Averaging would produce a number that describes no residue, and it would
    look exactly as plausible.
    """
    for r in design["shortlist"]:
        c = r["candidate"]
        per_pos = [
            geometry[p]["burial"] for p in c.positions
            if p in geometry and "burial" in geometry[p]
        ]
        if not per_pos:
            continue
        assert any(math.isclose(b, c.burial, abs_tol=1e-4) for b in per_pos), (
            f"{c.label} reports burial {c.burial:.4f}, which is not any of "
            f"{[round(b, 4) for b in per_pos]}"
        )


def test_every_mutation_names_the_actual_wild_type_residue(design, scaffold):
    """`S121E` claiming a serine that is not there would poison everything."""
    for r in design["shortlist"]:
        for m in r["candidate"].mutations:
            wt, pos = m[0], int(m[1:-1])
            actual = scaffold.esm_sequence[scaffold.esm_index(pos)]
            assert actual == wt, f"{m} claims {wt} at {pos}; sequence has {actual}"


def test_the_esm_score_is_the_sum_of_its_own_log_ratios(design, scaffold, scorer):
    """Recomputed straight from the cached tensor, not from the generator."""
    lp = scorer.esm_log_probs("ispetase_wt")
    for r in design["shortlist"]:
        c = r["candidate"]
        total = 0.0
        for m in c.mutations:
            wt, pos, mt = m[0], int(m[1:-1]), m[-1]
            i = scaffold.esm_index(pos)
            total += float(
                lp[i, CANONICAL_AA.index(mt)] - lp[i, CANONICAL_AA.index(wt)]
            )
        assert math.isclose(total, c.esm_score, rel_tol=1e-6, abs_tol=1e-5), (
            f"{c.label} reports {c.esm_score:.5f}, tensor gives {total:.5f}"
        )


def test_the_percentile_is_a_percentile_of_the_field_it_names(design):
    """`99.7 pct` has to mean 99.7% of the candidates that were actually scored."""
    shortlist = design["shortlist"]
    for r in shortlist:
        assert 0.0 <= r["esm_percentile"] <= 100.0
    # Higher score, higher percentile. A percentile that does not track its own
    # statistic is worse than no percentile.
    ordered = sorted(shortlist, key=lambda r: r["candidate"].esm_score)
    pcts = [r["esm_percentile"] for r in ordered]
    assert pcts == sorted(pcts), f"percentile does not track the score: {pcts}"


# --------------------------------------------------------------------------
# The enrichment statistic, whose null is 50 BY CONSTRUCTION
# --------------------------------------------------------------------------


def test_the_enrichment_statistic_is_the_mean_of_its_own_per_entry_values():
    """T is a within-position percentile, so the null is exactly 50.

    That is the whole reason for choosing it: no null model has to be argued
    for, because a uniform rank among the 19 substitutions at a position
    averages 50 by definition. If T ever stops being that mean, the claim
    about the null silently stops holding.
    """
    from plastivore.validation.gate import run_gate

    g = run_gate()
    enr = g.enrichment
    per = list(getattr(enr, "per_entry_percentile", []) or [])
    assert per, "the enrichment must publish its per-entry percentiles"

    mean = sum(per) / len(per)
    assert math.isclose(mean, enr.t_observed, rel_tol=1e-9), (
        f"T is {enr.t_observed}, but the mean of its own entries is {mean}"
    )
    assert all(0.0 <= p <= 100.0 for p in per)


def test_the_permutation_p_value_respects_its_own_floor():
    """A permutation test cannot report a p below 1/(draws+1)."""
    from plastivore.validation.gate import run_gate

    enr = run_gate().enrichment
    draws = getattr(enr, "draws", 10000)
    floor = 1.0 / (draws + 1)
    assert enr.p_value >= floor - 1e-15, (
        f"p={enr.p_value} is below the floor {floor} this test can resolve"
    )
    assert 0.0 <= enr.p_value <= 1.0


def test_the_benchmark_on_disk_is_the_benchmark_being_reported():
    """The count and the hash must describe the file that is actually read."""
    from plastivore.validation.gate import run_gate

    path = PATHS.data / "benchmark" / "known_variants.v1.jsonl"
    raw = path.read_bytes()
    n_lines = sum(1 for line in raw.splitlines() if line.strip())

    g = run_gate()
    assert g.benchmark_sha256 == hashlib.sha256(raw).hexdigest()
    assert g.benchmark_entry_count == n_lines

    # And every line carries a DOI, because an entry without a source is an
    # assertion, not a benchmark.
    for line in raw.splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        assert entry.get("source_doi"), (
            f"benchmark entry {entry.get('entry_id')} has no source_doi"
        )
        assert entry.get("mutations"), (
            f"benchmark entry {entry.get('entry_id')} names no mutations"
        )


def test_the_stability_proxy_is_still_reported_as_not_supported():
    """It fails its own validation, and the app says so on the front page.

    If the verdict ever flips because a coefficient moved, the honesty claim
    has to be revisited deliberately rather than silently inherited.
    """
    from plastivore.validation.gate import run_gate

    st = run_gate().stability
    assert st is not None
    assert st.claim_supported is False, (
        "the stability proxy now claims support; the copy that says it fails "
        "its own validation must be revisited"
    )
    assert "NOT SUPPORTED" in st.verdict_text


# --------------------------------------------------------------------------
# Carbon
# --------------------------------------------------------------------------


def test_the_annual_figure_is_the_per_tonne_figure_times_the_throughput(design):
    scale = design["spec"].throughput_t_per_yr / 1000.0     # kg -> t
    for r in design["shortlist"]:
        pt, an = r["co2e_per_tonne"], r["co2e_annual"]
        assert math.isclose(an.low, pt.low * scale, rel_tol=1e-9)
        assert math.isclose(an.high, pt.high * scale, rel_tol=1e-9)


def test_every_carbon_interval_is_ordered(design):
    for r in design["shortlist"]:
        assert r["co2e_per_tonne"].low <= r["co2e_per_tonne"].high
        assert r["co2e_annual"].low <= r["co2e_annual"].high


def test_the_tornado_factorises_exactly(design):
    """The spread is a product of independent factors, so the shares are exact.

    This is why the LCA panel needs no central case: nothing has to be
    linearised around a midpoint the model does not have.
    """
    from plastivore.lca.model import LcaModel

    lca = LcaModel.load()
    # The decomposition is conditioned on the fit of the variant being shown,
    # exactly as the Impact screen conditions it.
    rows = lca.spread_decomposition(
        design["spec"], recoverable_fraction=design["shortlist"][0]["fit"]
    )
    shares = [r["share_of_spread"] for r in rows]
    assert math.isclose(sum(shares), 1.0, abs_tol=1e-9), (
        f"shares sum to {sum(shares)}, not 1"
    )

    # Each share is that factor's log-ratio over the total log-ratio. An
    # INACTIVE factor (a pretreatment that is switched off) has ratio 1 and
    # therefore share 0 - it is listed so the panel cannot quietly drop a
    # parameter, not because it contributes.
    total_log = sum(math.log(r["spread_ratio"]) for r in rows
                    if r["spread_ratio"] > 0)
    assert total_log > 0
    for r in rows:
        if r["spread_ratio"] <= 1.0:
            assert math.isclose(r["share_of_spread"], 0.0, abs_tol=1e-12), (
                f"{r['name']} contributes no spread but claims "
                f"{r['share_of_spread']}"
            )
            continue
        want = math.log(r["spread_ratio"]) / total_log
        assert math.isclose(want, r["share_of_spread"], abs_tol=1e-9), (
            f"{r['name']} claims {r['share_of_spread']:.6f}, exact is {want:.6f}"
        )


# --------------------------------------------------------------------------
# The shortlist is what it says it is
# --------------------------------------------------------------------------


def test_the_shortlist_is_ordered_by_front(design):
    ranks = [r["pareto_rank"] for r in design["shortlist"]]
    assert ranks == sorted(ranks), f"a worse front sits above a better one: {ranks}"


def test_nothing_on_front_one_is_dominated(design):
    """The claim the whole Results screen rests on, checked at full precision."""
    obj = design["objectives"]
    ranks = design["pareto"].ranks
    f1 = np.flatnonzero(ranks == 1)
    for i in f1:
        better = (obj[:, 0] >= obj[i, 0]) & (obj[:, 1] >= obj[i, 1])
        strict = (obj[:, 0] > obj[i, 0]) | (obj[:, 1] > obj[i, 1])
        assert not np.any(better & strict), (
            f"candidate {i} is on front 1 but is dominated"
        )


def test_no_shortlisted_variant_mutates_the_catalytic_triad(design, scaffold):
    triad = set(scaffold.scaffold.catalytic_triad.values())
    for r in design["shortlist"]:
        hit = triad & set(r["candidate"].positions)
        assert not hit, f"{r['candidate'].label} mutates catalytic {sorted(hit)}"


def test_variant_ids_are_sequential_and_unique(design):
    ids = [r["variant_id"] for r in design["shortlist"]]
    assert ids == [f"PV-{i:03d}" for i in range(1, len(ids) + 1)]


def test_the_same_feedstock_gives_a_bit_identical_ranking():
    """Determinism, which is what makes the timing jitter evidence rather than noise."""
    a = run_design("ispetase_wt", FeedstockSpec(), top_k=5)
    b = run_design("ispetase_wt", FeedstockSpec(), top_k=5)
    assert [r["candidate"].label for r in a["shortlist"]] == [
        r["candidate"].label for r in b["shortlist"]
    ]
    assert [r["fit"] for r in a["shortlist"]] == [r["fit"] for r in b["shortlist"]]


# --------------------------------------------------------------------------
# SHIP-CHECKLIST items 1-3: the unvalidated axis cannot be escaped
# --------------------------------------------------------------------------


def test_the_gate_measures_what_the_ranking_uses_not_only_the_proxy():
    """Validating one function while ranking on another proves nothing.

    `stability_proxy` is the thing under test and is NOT in the ranking path -
    it is imported only by the gate. The shortlist's thermostability stand-in
    is the raw ProteinMPNN log-ratio, via
    `FeedstockModel.effective_topt_c`. Both are now measured on the same
    entries, and they do not score the same.
    """
    from plastivore.validation.gate import run_gate

    g = run_gate()
    assert g.ranking_stand_in is not None, "the shipped stand-in must be measured"
    proxy = g.stability.by_axis["thermostability"]
    ranks = g.ranking_stand_in.by_axis["thermostability"]

    assert proxy["n"] == ranks["n"], "both must be scored on the same entries"
    # Neither clears the project's own bar. If either ever does, that is a
    # finding to be confirmed on held-out data, not a reason to delete this.
    from plastivore.score.stability import CLAIM_THRESHOLD

    assert proxy["rate"] < CLAIM_THRESHOLD
    assert ranks["rate"] < CLAIM_THRESHOLD

    d = g.as_dict()
    assert d["ranking_stand_in"]["what"], "the payload must name which quantity"


def test_no_shortlist_can_be_obtained_without_the_unvalidated_status(design):
    """SHIP-CHECKLIST item 1's acceptance, on the surface all three share.

    CLI, API and export all carry `caveats` verbatim, so a caveat here is a
    caveat everywhere. It must name the axis, say it is unvalidated, and quote
    the MEASURED rate rather than an adjective.
    """
    hits = [c for c in design["caveats"] if "THERMOSTABILITY AXIS IS UNVALIDATED" in c]
    assert len(hits) == 1, "exactly one, and it must be there"
    text = hits[0]

    assert "8/14" in text or "7/14" in text, "the caveat must carry the count"
    assert "%" in text, "and the rate"
    assert "60%" in text, "and the threshold it is judged against"
    assert "ablate_stability" in text, "and where the ablation lives"


def test_the_measured_rate_is_read_not_typed():
    """A number written into a string goes stale the moment the data moves."""
    src = (PATHS.root / "src" / "plastivore" / "cli.py").read_text(encoding="utf-8")
    body = src.split("def _stability_caveat(")[1].split("\ndef ")[0]
    assert "stability_status()" in body, "the rate must be read from the gate"
    for typed in ("57.1", "50.0", "8/14", "7/14"):
        assert typed not in body, (
            f"{typed!r} is hardcoded in the caveat; it must come from the "
            f"measurement so it cannot drift from the benchmark"
        )


def test_the_concept_note_no_longer_promises_a_ddg_module():
    """It is externally distributed, and the code declines to provide this.

    Every surviving mention must be a denial - "not a ddG" - rather than a
    promise.
    """
    html = (PATHS.root / "docs" / "product" / "concept-note.html").read_text(
        encoding="utf-8"
    )
    for line in html.splitlines():
        if "ΔΔG" not in line:
            continue
        low = line.lower()
        assert "not a" in low or "explicitly not" in low, (
            f"a bare ddG claim survives in the concept note: {line.strip()[:120]}"
        )

    # And the honest result is stated, not merely the absence of the claim.
    assert "does not meet this bar" in html
    assert "NOT SUPPORTED" in html
