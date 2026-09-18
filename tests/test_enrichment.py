"""The enrichment statistics, checked against hand-computable cases.

The primary statistic's null value is 50 BY CONSTRUCTION, not by assumption,
and that is worth proving rather than asserting: averaging over all 19
substitutions at a position gives percentiles 0, 100/18, ..., 100, whose mean
is exactly 50.
"""

from __future__ import annotations

import numpy as np
import pytest

from plastivore.validation.enrichment import (
    Criterion,
    within_position_percentiles,
)


def test_percentiles_span_zero_to_one_hundred():
    scores = np.arange(19, dtype=float)
    p = within_position_percentiles(scores)
    assert p.min() == pytest.approx(0.0)
    assert p.max() == pytest.approx(100.0)
    assert p.size == 19


def test_the_null_value_is_exactly_fifty_by_construction():
    """This is why the statistic was chosen: no estimated null."""
    for n in (19, 5, 40):
        p = within_position_percentiles(np.arange(n, dtype=float))
        assert p.mean() == pytest.approx(50.0), f"n={n}"


def test_best_and_worst_and_median():
    scores = np.array([10.0, 20.0, 30.0])
    p = within_position_percentiles(scores)
    assert p[2] == pytest.approx(100.0)  # best of 3
    assert p[1] == pytest.approx(50.0)  # median
    assert p[0] == pytest.approx(0.0)  # worst


def test_ties_use_midranks():
    """All equal means every entry sits at the middle, not at the top."""
    p = within_position_percentiles(np.ones(19))
    assert np.allclose(p, 50.0)


def test_partial_ties():
    scores = np.array([1.0, 1.0, 2.0])
    p = within_position_percentiles(scores)
    # The two tied values: 0 below, 1 tied -> 100 * 0.5 / 2 = 25
    assert p[0] == pytest.approx(25.0)
    assert p[1] == pytest.approx(25.0)
    assert p[2] == pytest.approx(100.0)


def test_rank_order_is_preserved():
    rng = np.random.default_rng(0)
    scores = rng.normal(size=19)
    p = within_position_percentiles(scores)
    assert np.array_equal(np.argsort(scores), np.argsort(p))


# --------------------------------------------------------------------------
# The frozen criterion is loaded, never inlined
# --------------------------------------------------------------------------


def test_criterion_matches_the_frozen_file():
    c = Criterion.load()
    assert c.alpha == 0.05
    assert c.t_min == 60.0
    assert c.ci_lower_min == 50.0
    assert c.min_eligible_n == 10
    assert c.draws == 10_000
    assert c.seed == 20260918
    assert c.target_power == 0.80
    assert "position-matched randomisation" in c.method_label
    assert "one-sided" in c.method_label


def test_criterion_declares_a_single_primary_objective():
    """Testing several and reporting the best inflates the false-positive rate."""
    c = Criterion.load()
    po = c.raw["primary_objective"]
    assert po["id"] == "esm2_masked_marginal"
    assert po["declared_singular_in_advance"] is True


def test_criterion_records_that_p_below_alpha_with_small_T_is_a_fail():
    """The case that separates real pre-registration from theatre."""
    c = Criterion.load()
    text = c.raw["verdict_rules"]["FAIL"]["explicitly_includes"]
    assert "p <= 0.05" in text and "T < 60" in text
    assert "NOT promoted" in text


def test_auroc_is_declared_non_gating_with_a_pre_registered_caveat():
    c = Criterion.load()
    entries = {e["test"]: e["note"] for e in c.raw["reported_not_gating"]}
    auroc = next(v for k, v in entries.items() if "AUROC" in k)
    assert "FLOOR TEST" in auroc
    assert "hyper-conserved" in auroc
