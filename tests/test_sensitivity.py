"""Does the engine actually respond to the judge's sliders?

The question this file exists to answer came from watching the demo: the
headline variant, and therefore the two numbers a judge reads off the screen
first (min Ca-Ca to the triad, and burial), did not move when the sliders
moved. Three separate causes were found, and each one has a test here.

1. THE LEAD WAS AN ACCIDENT. `select_top_k` ordered front 1 by crowding
   distance, and NSGA-II gives every front's boundary points infinity. With
   two objectives that is two tied candidates, and `np.lexsort` is stable, so
   the tie fell to whichever happened to sit earlier in the candidate array.
   The headline variant was therefore an EXTREME of the trade-off, picked by
   array order. That is not a rule anybody could defend to a judge, and the
   scatter plot made it worse by ringing a different point as the knee.

2. THE FIT AXIS UNDERFLOWS. `thermal_match` is a Gaussian, so at 95 C every
   candidate scores about 2e-08 and the ranking is decided by floating-point
   dust while the screen reads `0.0000`. A confident leader on a collapsed
   axis is the single most falsifiable thing this app could show.

3. THREE SLIDERS CANNOT REORDER ANYTHING, and that is CORRECT. pH, particle
   size and PET fraction enter `fit` as candidate-independent multipliers, so
   they scale every candidate equally and no ordering can change for any
   value. The model has no per-variant pH chemistry, and inventing one to make
   the demo look livelier would be inventing a mechanism. The fix is to say so
   on the screen, not to fake it.
"""

from __future__ import annotations

import numpy as np
import pytest

from plastivore.cli import run_design
from plastivore.config import PATHS
from plastivore.score.feedstock import FIT_VIABILITY_FLOOR, FeedstockModel
from plastivore.score.pareto import pareto, select_top_k
from plastivore.types import FeedstockSpec

# Candidate-side inputs. `fit` can see exactly two properties of a candidate,
# so a grid over both is a complete probe of what a slider can do to ranking.
_DESIGNABILITY = [-6.0, -2.0, 0.0, 1.5, 4.0]
_TRIAD_DIST_A = [3.0, 6.0, 9.0, 13.73, 22.0]
_PAIRS = [(d, t) for d in _DESIGNABILITY for t in _TRIAD_DIST_A]


def _fits(model: FeedstockModel, spec: FeedstockSpec) -> np.ndarray:
    return np.array(
        [model.fit(spec, designability=d, triad_distance_A=t) for d, t in _PAIRS]
    )


@pytest.fixture(scope="module")
def model() -> FeedstockModel:
    return FeedstockModel.load()


@pytest.fixture(scope="module")
def design_base() -> dict:
    return run_design("ispetase_wt", FeedstockSpec(), top_k=5)


@pytest.fixture(scope="module")
def design_hot() -> dict:
    return run_design("ispetase_wt", FeedstockSpec(process_temp_c=95.0), top_k=5)


# --------------------------------------------------------------------------
# 1. The lead is a stated rule, not an artefact of array order
# --------------------------------------------------------------------------


def test_the_shortlist_leads_with_the_knee_not_a_boundary_point():
    """PV-001 must be the knee whenever front 1 has one.

    The knee is the point furthest from the line joining the extremes: the
    best available trade-off. A boundary point is by definition the most
    lopsided choice on the front.
    """
    rng = np.random.default_rng(20260919)
    obj = rng.normal(size=(200, 2))
    res = pareto(obj, higher_is_better=[True, True])
    assert res.knee_index is not None, "fixture must produce a knee"

    chosen = select_top_k(res, 5)
    assert int(chosen[0]) == int(res.knee_index)


def test_the_knee_appears_exactly_once_in_the_shortlist():
    """Promoting the knee must not duplicate it further down the list."""
    rng = np.random.default_rng(4)
    obj = rng.normal(size=(200, 2))
    res = pareto(obj, higher_is_better=[True, True])
    chosen = select_top_k(res, 12)

    assert len({int(i) for i in chosen}) == len(chosen)
    assert list(chosen).count(res.knee_index) == 1


def test_selection_still_prefers_front_one_after_the_knee():
    rng = np.random.default_rng(11)
    obj = rng.normal(size=(300, 2))
    res = pareto(obj, higher_is_better=[True, True])
    chosen = select_top_k(res, 6)

    front1 = int((res.ranks == 1).sum())
    assert all(res.ranks[i] == 1 for i in chosen[: min(6, front1)])


def test_a_front_with_no_knee_falls_back_to_crowding():
    """Two-point fronts have no knee. The old rule must still apply."""
    obj = np.array([[1.0, 0.0], [0.0, 1.0]])
    res = pareto(obj, higher_is_better=[True, True])
    assert res.knee_index is None
    assert sorted(int(i) for i in select_top_k(res, 2)) == [0, 1]


# --------------------------------------------------------------------------
# 2. A collapsed fit axis is declared, not ranked
# --------------------------------------------------------------------------


def test_the_viability_floor_is_a_recoverable_fraction_not_a_round_number():
    """The floor has to mean something physical, so it is pinned here.

    `fit` is used as the recoverable fraction in the carbon model. Below the
    floor the process recovers under 0.1 % of the feedstock, and at that point
    the carbon result is a property of the process, not of the variant.
    """
    assert FIT_VIABILITY_FLOOR == pytest.approx(1e-3)


def test_fit_really_does_underflow_at_high_temperature(model):
    """The premise of the guard. If this ever stops being true, drop it."""
    hot = _fits(model, FeedstockSpec(process_temp_c=95.0))
    assert hot.max() < FIT_VIABILITY_FLOOR
    # And the spread is smaller still, which is what makes the ranking dust.
    assert hot.max() - hot.min() < FIT_VIABILITY_FLOOR


def test_a_run_outside_the_process_window_says_so(design_hot):
    axis = design_hot["fit_axis"]

    assert axis["viable"] is False
    assert axis["best_fit"] < FIT_VIABILITY_FLOOR
    # The caveat is the part a judge reads.
    assert any("process window" in c.lower() for c in design_hot["caveats"]), (
        "a collapsed fit axis must be stated in the caveats"
    )


def test_a_run_inside_the_process_window_is_marked_viable(design_base):
    assert design_base["fit_axis"]["viable"] is True
    assert design_base["fit_axis"]["best_fit"] >= FIT_VIABILITY_FLOOR
    assert not any(
        "process window" in c.lower() for c in design_base["caveats"]
    )


# --------------------------------------------------------------------------
# 3. Which sliders can reorder, stated honestly
# --------------------------------------------------------------------------

# A knob that multiplies every candidate's fit by the same number cannot
# change any ordering, for any value. This is a property of the model, so it
# is asserted directly rather than sampled.
_PURE_MULTIPLIERS = {
    "process_ph": [5.0, 6.5, 9.5, 11.0],
    "particle_size_mm": [0.1, 5.0, 12.0, 25.0],
    "blend_pet_fraction": [0.2, 0.5, 0.8, 1.0],
}

_INTERACTING = {
    "process_temp_c": [30.0, 40.0, 60.0, 75.0],
    "dye_load_pct_owf": [1.0, 3.0, 6.0, 10.0],
    "crystallinity_pct": [5.0, 50.0, 75.0, 95.0],
}


@pytest.mark.parametrize(("knob", "values"), list(_PURE_MULTIPLIERS.items()))
def test_a_pure_multiplier_cannot_reorder_candidates(model, knob, values):
    base = _fits(model, FeedstockSpec())
    for v in values:
        moved = _fits(model, FeedstockSpec(**{knob: v}))
        ratio = moved / base
        assert np.allclose(ratio, ratio[0], rtol=1e-9), (
            f"{knob} is documented as a pure multiplier but does not scale "
            f"every candidate equally at {v}"
        )
        assert np.array_equal(np.argsort(-moved), np.argsort(-base))


@pytest.mark.parametrize(("knob", "values"), list(_INTERACTING.items()))
def test_an_interacting_knob_does_not_scale_every_candidate_equally(
    model, knob, values
):
    """The complement: these knobs touch a per-variant term, so the ratio moves."""
    base = _fits(model, FeedstockSpec())
    moved_ratios = []
    for v in values:
        r = _fits(model, FeedstockSpec(**{knob: v})) / base
        moved_ratios.append(not np.allclose(r, r[0], rtol=1e-9))
    assert any(moved_ratios), (
        f"{knob} is documented as interacting but behaves as a pure multiplier"
    )


def test_the_response_names_which_sliders_can_move_the_ranking(design_base):
    sens = design_base["ranking_sensitivity"]
    by_field = {row["field"]: row for row in sens}

    for field in _PURE_MULTIPLIERS:
        assert by_field[field]["can_reorder"] is False, (
            f"{field} scales every candidate equally, so the response must "
            f"not imply it can change the choice"
        )
    for field in _INTERACTING:
        assert field in by_field

    # Every row has to say what it DOES do, or the panel is just a list of
    # things that do not work.
    assert all(row["effect"] for row in sens)


def test_every_spec_field_that_reaches_the_scorer_is_accounted_for(design_base):
    """No slider may be missing from the panel.

    A slider the panel does not mention is the one a judge will move.
    """
    named = {row["field"] for row in design_base["ranking_sensitivity"]}
    assert named == set(_PURE_MULTIPLIERS) | set(_INTERACTING)


def test_temperature_actually_changes_the_leading_variant():
    """The end-to-end version of the complaint. This is the regression."""
    cold = run_design("ispetase_wt", FeedstockSpec(process_temp_c=35.0), top_k=5)
    warm = run_design("ispetase_wt", FeedstockSpec(process_temp_c=65.0), top_k=5)

    assert (
        cold["shortlist"][0]["candidate"].label
        != warm["shortlist"][0]["candidate"].label
    ), "moving the temperature across the optimum must change the lead"


# --------------------------------------------------------------------------
# The PLOT has to keep the digits that prove the sort
# --------------------------------------------------------------------------


def test_plot_precision_follows_the_axis_range_not_a_fixed_decimal():
    """Rounding the scatter to a flat 5 dp destroyed the hot end.

    The feedstock-fit axis spans 0.08-0.40 at 50 C and 0-0.00048 at 78 C. A
    fixed 5 dp collapsed 2,003 points onto 48 distinct values there, so the
    plot drew horizontal stripes and front-1 markers that are genuinely
    ordered arrived at the browser tied - which reads as a broken sort.
    """
    from plastivore.api.routes import _plot_dp

    wide = [0.0755, 0.2, 0.3974]
    narrow = [9.1e-07, 2e-4, 4.789e-4]

    assert _plot_dp(wide) < _plot_dp(narrow), (
        "a narrower axis must be rounded more finely, not identically"
    )
    # Four orders of magnitude narrower is at least three more decimals.
    assert _plot_dp(narrow) >= _plot_dp(wide) + 3


def test_plot_precision_never_ties_two_front_one_points():
    """The front is the claim, so it never loses resolution to rounding."""
    from plastivore.api.routes import _plot_dp

    # Two front-1 values that a coarse rounding would merge.
    values = [0.30364, 0.35, 0.40989123, 0.40989456]
    front = [0.40989123, 0.40989456]
    dp = _plot_dp(values, front)
    assert len({round(v, dp) for v in front}) == 2, (
        "two distinct front-1 points must not round onto each other"
    )


def test_plot_precision_tolerates_a_degenerate_axis():
    """All-equal, empty and non-finite inputs must not loop or raise."""
    from plastivore.api.routes import _plot_dp

    assert _plot_dp([]) > 0
    assert _plot_dp([0.5, 0.5, 0.5]) > 0
    assert _plot_dp([1.0, 2.0], [7.0, 7.0]) <= 12    # a genuine tie, not a bug


# --------------------------------------------------------------------------
# The column that explains the order
# --------------------------------------------------------------------------


def _shortlist(**kw):
    return run_design("ispetase_wt", FeedstockSpec(**kw), top_k=20)["shortlist"]


def test_balance_falls_all_the_way_down_and_is_never_blank():
    """The property the column exists for, and the one it failed before.

    Distance from the knee line was exact and read as broken: both ends of the
    front sit ON that line, so the shortlist fell 89 and then 0, with nothing
    between, and rows past front 1 had no value at all. A ranking column that
    hits zero or goes blank looks like a defect whatever the geometry says.
    """
    for kw in ({}, dict(process_temp_c=45.0, dye_load_pct_owf=6.0)):
        vals = [r["balance_pct"] for r in _shortlist(**kw)]
        assert None not in vals, "every row must carry a score"
        assert vals == sorted(vals, reverse=True), (
            f"balance must fall down the table, got {[round(v, 1) for v in vals]}"
        )


def test_balance_bottoms_out_at_fifty_not_at_zero():
    """An extreme is a real option, just a lopsided one.

    It is exactly as far from the ideal corner as from the opposite one, so
    the coefficient is 0.5 there by construction. That is a floor with a
    meaning, where zero reads as "worthless".
    """
    vals = [r["balance_pct"] for r in _shortlist()]
    assert min(vals) >= 49.9, f"floor should be 50, got {min(vals):.1f}"
    assert max(vals) <= 100.0


def test_every_shortlisted_row_is_non_dominated():
    """Front 1 only. A blank in a ranked table reads as missing data.

    Topping up from front 2 to fill a row count meant shipping rows that
    something else beat on BOTH objectives, with an empty score beside them.
    """
    out = run_design("ispetase_wt", FeedstockSpec(), top_k=20)
    assert all(r["pareto_rank"] == 1 for r in out["shortlist"])
    assert len(out["shortlist"]) <= int(out["pareto"].front1_indices.size)


def test_a_row_below_may_beat_the_leader_on_a_single_axis():
    """The whole reason a balance column had to exist.

    If it never happened the order would look obvious. It happens constantly,
    because that is what a non-dominated front IS - and without the column
    there is nothing on screen to account for it.
    """
    rows = _shortlist()
    lead = rows[0]
    better_somewhere = [
        r for r in rows[1:]
        if r["candidate"].esm_score > lead["candidate"].esm_score
        or r["fit"] > lead["fit"]
    ]
    assert better_somewhere, "check the front is really a front"
    for r in better_somewhere:
        assert not (
            r["candidate"].esm_score > lead["candidate"].esm_score
            and r["fit"] > lead["fit"]
        ), f"{r['variant_id']} dominates the leader; the sort is wrong"


def test_the_knee_is_flagged_but_is_not_promised_the_first_row():
    """It leads in two of the five shipped presets, and that is the honest state.

    The knee answers "where is the sharpest corner of the trade-off". The
    table answers "which row first". Those are different questions, so the
    copy must not claim the knee always wins - it used to, and it was wrong
    three times out of five.
    """
    rows = _shortlist()
    assert sum(1 for r in rows if r["is_knee"]) <= 1

    src = (PATHS.root / "web" / "js" / "panels" / "results.js").read_text(
        encoding="utf-8"
    )
    assert "which is why it leads" not in src, (
        "the why-block must not claim the knee always leads"
    )
    assert "different question" in src, (
        "it must say what the knee is instead"
    )
