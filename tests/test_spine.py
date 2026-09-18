"""Phase 3's go/no-go, as a test.

    If the spine is not green, everything after it is theatre.

The single most important assertion in this file is that CHANGING ONE
FEEDSTOCK NUMBER CHANGES THE RANKING. If that fails, the central claim made to
judges is false and nothing built afterwards matters.

The second most important is that identical inputs produce an identical
ranking but a DIFFERENT elapsed time. Identical timings would be the
signature of a lookup table.
"""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from plastivore.cli import apply_overrides, load_spec, run_design  # noqa: E402
from plastivore.config import PATHS  # noqa: E402
from plastivore.score.pareto import (  # noqa: E402
    crowding_distance,
    non_dominated_sort,
    pareto,
    select_top_k,
)
from plastivore.types import Interval  # noqa: E402


@pytest.fixture(scope="module")
def spec():
    s, _ = load_spec(PATHS.presets / "panipat.json")
    return s


@pytest.fixture(scope="module")
def baseline(spec):
    return run_design("ispetase_wt", spec, top_k=10)


def _labels(out) -> list[str]:
    return [r["candidate"].label for r in out["shortlist"]]


# --------------------------------------------------------------------------
# THE GO/NO-GO
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("process_temp_c", 70.0),
        ("crystallinity_pct", 15.0),
        ("dye_load_pct_owf", 0.0),
    ],
)
def test_changing_one_feedstock_number_changes_the_ranking(spec, baseline, field, value):
    """THE central claim. If this fails, stop and fix it before anything else."""
    changed = run_design("ispetase_wt", apply_overrides(spec, [f"{field}={value}"]),
                         top_k=10)
    assert _labels(changed) != _labels(baseline), (
        f"changing {field} to {value} left the top 10 identical. The feedstock "
        f"is not reaching the scoring path, and the demo's central claim is false."
    )


def test_identical_inputs_give_an_identical_ranking(spec, baseline):
    again = run_design("ispetase_wt", spec, top_k=10)
    assert _labels(again) == _labels(baseline)


def test_identical_inputs_give_a_different_elapsed_time(spec):
    """No memoisation on the Layer B path, by design. The jitter is evidence."""
    a = run_design("ispetase_wt", spec, top_k=10)
    b = run_design("ispetase_wt", spec, top_k=10)
    assert a["layer_b_ms"] > 0 and b["layer_b_ms"] > 0
    assert a["layer_b_ms"] != b["layer_b_ms"], (
        "two runs took exactly the same time to the microsecond, which is the "
        "signature of a cached answer rather than a recomputed one"
    )


def test_feedstock_fit_responds_to_every_adjustable_field(spec):
    """Every field is judge-adjustable, so every field must do something."""
    from plastivore.score.feedstock import FeedstockModel

    fm = FeedstockModel.load()
    base = fm.fit(spec, designability=0.5, triad_distance_A=8.0)
    for field, value in [
        ("crystallinity_pct", 5.0),
        ("dye_load_pct_owf", 9.0),
        ("blend_pet_fraction", 0.2),
        ("process_temp_c", 85.0),
        ("process_ph", 5.0),
        ("particle_size_mm", 0.2),
    ]:
        moved = fm.fit(
            apply_overrides(spec, [f"{field}={value}"]),
            designability=0.5,
            triad_distance_A=8.0,
        )
        assert moved != pytest.approx(base), f"{field} does not affect the fit score"


def test_wild_type_ispetase_dies_at_the_glass_transition(spec):
    """A scientific sanity check, not just a numerical one.

    IsPETase wild type has Tm 46.8 C. Raising the process temperature to PET's
    glass transition should collapse its fit -- which is exactly why this field
    engineers for thermostability and why LCC-ICCG is run at 72 C instead.
    """
    from plastivore.score.feedstock import FeedstockModel

    fm = FeedstockModel.load()
    at_50 = fm.fit(spec, designability=0.5, triad_distance_A=8.0)
    at_70 = fm.fit(
        apply_overrides(spec, ["process_temp_c=70"]),
        designability=0.5,
        triad_distance_A=8.0,
    )
    assert at_70 < at_50 / 5.0, "the wild-type scaffold should not survive 70 C"


def test_designability_shifts_the_effective_optimum(spec):
    """The variant-by-spec interaction that makes the RANKING move, not just scores."""
    from plastivore.score.feedstock import FeedstockModel

    fm = FeedstockModel.load()
    weak = fm.effective_topt_c(-3.0)
    strong = fm.effective_topt_c(+3.0)
    assert strong > weak + 5.0, "designability must move the effective optimum"


# --------------------------------------------------------------------------
# What the spine must print
# --------------------------------------------------------------------------


def test_shortlist_has_two_objectives_a_rank_and_an_interval(baseline):
    assert len(baseline["shortlist"]) == 10
    for r in baseline["shortlist"]:
        assert isinstance(r["co2e_per_tonne"], Interval)
        assert r["pareto_rank"] >= 1
        assert np.isfinite(r["candidate"].esm_score)
        assert 0.0 <= r["fit"] <= 1.0


def test_coverage_intersection_is_reported_not_hidden(baseline):
    assert baseline["esm_positions"] == 290
    assert baseline["mpnn_positions"] == 262
    assert baseline["intersection"] == 262
    # 28 ESM-only positions x 19 substitutions.
    assert baseline["pareto"].dropped_for_coverage == 28 * 19
    assert baseline["pareto"].dropped_reasons


def test_combinatorial_variants_are_generated(baseline):
    """FAST-PETase is 5 substitutions; single-mutant output does not meet spec."""
    assert baseline["n_combinations"] > 0
    sizes = {r["candidate"].n_mutations for r in baseline["shortlist"]}
    assert max(sizes) > 1


def test_every_covered_position_is_proposed_then_the_triad_is_vetoed(baseline):
    """Generation is exhaustive; the ACTIVE-SITE VETO is what narrows it.

    262 covered positions x 19 substitutions are proposed, and the 3 x 19
    substitutions at the catalytic triad are then removed before ranking. The
    arithmetic is asserted rather than the final number alone, so the veto
    cannot silently stop being applied.
    """
    proposed_singles = 262 * 19
    vetoed = 3 * 19
    assert baseline["n_proposed"] == proposed_singles + baseline["n_combinations"]
    assert baseline["vetoes"].vetoed == vetoed
    assert baseline["n_singles"] == proposed_singles - vetoed
    assert baseline["n_candidates"] == baseline["n_proposed"] - vetoed


def test_caveats_are_server_emitted_and_non_empty(baseline):
    assert baseline["caveats"]
    joined = " ".join(baseline["caveats"]).lower()
    assert "no wet-lab validation" in joined
    assert "designability" in joined
    assert "additive" in joined, "the additivity bias must be disclosed"


def test_layer_b_is_fast_enough_to_feel_live(baseline):
    """Not the 150 ms target yet, but it must stay in interactive territory."""
    assert baseline["layer_b_ms"] < 1000.0, (
        f"Layer B took {baseline['layer_b_ms']:.0f} ms; a slider move must feel live"
    )


# --------------------------------------------------------------------------
# Pareto machinery
# --------------------------------------------------------------------------


def test_non_dominated_sort_on_a_known_case():
    obj = np.array([[2.0, 2.0], [2.0, 1.0], [1.0, 2.0], [1.0, 1.0], [0.0, 0.0]])
    assert non_dominated_sort(obj, [True, True]).tolist() == [1, 2, 2, 3, 4]


def test_lower_is_better_objectives_are_oriented():
    obj = np.array([[1.0], [2.0], [3.0]])
    assert non_dominated_sort(obj, [False]).tolist() == [1, 2, 3]
    assert non_dominated_sort(obj, [True]).tolist() == [3, 2, 1]


def test_all_equal_candidates_share_front_one():
    obj = np.ones((5, 2))
    assert non_dominated_sort(obj, [True, True]).tolist() == [1] * 5


def test_nan_is_refused_rather_than_ranked():
    obj = np.array([[1.0, 2.0], [np.nan, 1.0]])
    with pytest.raises(ValueError) as exc:
        pareto(obj, [True, True])
    assert "dropped" in str(exc.value).lower()


def test_crowding_gives_boundary_points_infinity():
    obj = np.array([[0.0, 3.0], [1.0, 2.0], [2.0, 1.0], [3.0, 0.0]])
    ranks = non_dominated_sort(obj, [True, True])
    crowd = crowding_distance(obj, ranks, [True, True])
    assert np.isinf(crowd).sum() >= 2
    assert np.isfinite(crowd).any()


def test_select_top_k_prefers_front_one():
    obj = np.array([[3.0, 0.0], [0.0, 3.0], [1.0, 1.0], [0.5, 0.5]])
    res = pareto(obj, [True, True])
    chosen = select_top_k(res, 2)
    assert set(res.ranks[chosen]) == {1}


def test_knee_is_on_front_one_or_absent():
    obj = np.array([[0.0, 3.0], [1.0, 2.5], [2.0, 1.0], [3.0, 0.0]])
    res = pareto(obj, [True, True])
    if res.knee_index is not None:
        assert res.ranks[res.knee_index] == 1
