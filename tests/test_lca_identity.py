"""The published LCA headline is self-consistent, and that is a regression test.

If this breaks, the app and the submitted concept note have diverged -- the
one inconsistency a judge can catch with no domain knowledge at all, by
putting the PDF next to the screen.

    100,000 t/yr x (2.2-6.5 kg CO2e/kg) x (17-43% reduction)
      = 37,400 - 279,500 t CO2e/yr
"""

from __future__ import annotations

import pytest

from plastivore.lca.model import LcaModel
from plastivore.types import Interval


@pytest.fixture(scope="module")
def model():
    return LcaModel.load()


def test_headline_per_tonne_is_the_published_arithmetic(model):
    iv = model.headline_per_tonne()
    assert iv.low == pytest.approx(2.2 * 1000 * 0.17)  # 374
    assert iv.high == pytest.approx(6.5 * 1000 * 0.43)  # 2795
    assert iv.unit == "kg CO2e per tonne"


def test_headline_annual_is_the_published_arithmetic(model):
    iv = model.headline_annual(100_000.0)
    assert iv.low == pytest.approx(37_400.0)
    assert iv.high == pytest.approx(279_500.0)
    assert iv.unit == "t CO2e per year"


def test_per_tonne_and_annual_stay_consistent_with_each_other(model):
    """Both come from the same two parameters; they must not drift apart."""
    per_t = model.headline_per_tonne()
    annual = model.headline_annual(100_000.0)
    scale = 100_000.0 / 1000.0
    assert annual.low == pytest.approx(per_t.low * scale)
    assert annual.high == pytest.approx(per_t.high * scale)


def test_the_published_rounding_is_not_conservative_at_the_low_end(model):
    """Documents a real discrepancy rather than leaving it to be discovered.

    The concept note publishes 40,000-280,000. The arithmetic gives
    37,400-279,500. The high bound rounds up by 0.2%, which merely widens it.
    THE LOW BOUND ROUNDS UP BY 7.0%, which makes the published floor slightly
    STRONGER than the arithmetic supports.

    The app shows the computed interval. If a judge notices the PDF and the
    screen differ, the honest answer is that the PDF rounded.
    """
    iv = model.headline_annual(100_000.0)
    assert iv.low < 40_000.0, "computed floor is below the published 40,000"
    assert iv.high < 280_000.0, "computed ceiling is below the published 280,000"
    overstatement = (40_000.0 - iv.low) / iv.low
    assert overstatement == pytest.approx(0.0695, abs=0.002)


def test_monte_carlo_is_deterministic(model):
    """Fixed seed: a judge clicks twice and gets the same interval."""
    a = model.headline_per_tonne()
    b = model.headline_per_tonne()
    assert (a.p05, a.p50, a.p95) == (b.p05, b.p50, b.p95)


def test_percentiles_sit_inside_the_analytic_bounds(model):
    iv = model.headline_per_tonne()
    assert iv.low <= iv.p05 <= iv.p50 <= iv.p95 <= iv.high


def test_interval_has_no_midpoint(model):
    """[STRUCTURAL] A published range must never collapse to a point."""
    iv = model.headline_per_tonne()
    for name in ("midpoint", "mean", "centre", "center", "average"):
        with pytest.raises(AttributeError) as exc:
            getattr(iv, name)
        assert "deliberately" in str(exc.value)


def test_p50_is_not_the_midpoint_of_the_range(model):
    """p50 is a Monte Carlo median and is a different quantity."""
    iv = model.headline_per_tonne()
    naive_mid = (iv.low + iv.high) / 2.0
    assert abs(iv.p50 - naive_mid) > 100.0


def test_every_parameter_has_a_source_or_an_assumption_label(model):
    for p in model.params.all_ranges():
        assert p.source.strip(), f"{p.name} has no source"
    assumed = {p.name for p in model.params.assumptions()}
    cited = {p.name for p in model.params.cited()}
    assert assumed and cited, "both categories should be non-empty"
    assert assumed.isdisjoint(cited)
    # The two anchors must be cited, not assumed.
    assert "virgin_polyester_footprint" in cited
    assert "ghg_reduction_enzymatic" in cited


def test_caveats_are_non_empty_and_disclose_the_optimistic_bias(model):
    cav = model.caveats()
    assert cav
    joined = " ".join(cav).lower()
    assert "modelled, not measured" in joined
    assert "optimistic" in joined, "the direction of the exclusion bias must be stated"


def test_scenario_is_never_above_the_headline(model):
    """Conditioning on a real feedstock can only reduce the achievable saving."""
    from plastivore.cli import load_spec
    from plastivore.config import PATHS

    spec, _ = load_spec(PATHS.presets / "panipat.json")
    head = model.headline_per_tonne()
    scen = model.scenario_per_tonne(spec, recoverable_fraction=1.0)
    assert scen.high <= head.high + 1e-9
    assert scen.low <= head.low + 1e-9


def test_scenario_scales_linearly_with_recoverable_fraction(model):
    from plastivore.cli import load_spec
    from plastivore.config import PATHS

    spec, _ = load_spec(PATHS.presets / "panipat.json")
    full = model.scenario_per_tonne(spec, recoverable_fraction=1.0)
    half = model.scenario_per_tonne(spec, recoverable_fraction=0.5)
    assert half.low == pytest.approx(full.low * 0.5)
    assert half.high == pytest.approx(full.high * 0.5)


def test_annual_scaling_does_not_resample(model):
    """scale_to_annual is exact arithmetic, not a second Monte Carlo."""
    per_t = Interval(low=100.0, high=200.0, unit="kg CO2e per tonne",
                     p05=110.0, p50=150.0, p95=190.0)
    annual = LcaModel.scale_to_annual(per_t, 100_000.0)
    assert annual.low == pytest.approx(10_000.0)
    assert annual.high == pytest.approx(20_000.0)
    assert annual.p50 == pytest.approx(15_000.0)


# --------------------------------------------------------------------------
# The spread decomposition is EXACT, so it can be asserted rather than eyeballed
# --------------------------------------------------------------------------


def test_the_spread_decomposition_multiplies_back_to_the_interval():
    """Every parameter ratio, multiplied together, IS the interval's width.

    This is why the tornado needs no central case: the alternative - varying
    one parameter around a reference - would require inventing a reference,
    and Interval deliberately has no midpoint.
    """
    from plastivore.lca.model import LcaModel
    from plastivore.types import FeedstockSpec, Pretreatment

    m = LcaModel.load()
    for spec in (
        FeedstockSpec(),
        FeedstockSpec(process_temp_c=72.0, pretreatment=Pretreatment.AMORPHISED),
        FeedstockSpec(process_temp_c=85.0, pretreatment=Pretreatment.MILLED),
    ):
        iv = m.scenario_per_tonne(spec, recoverable_fraction=0.4)
        rows = m.spread_decomposition(spec, recoverable_fraction=0.4)
        product = 1.0
        for r in rows:
            product *= r["spread_ratio"]
        assert product == pytest.approx(iv.high / iv.low, rel=1e-9)
        assert sum(r["share_of_spread"] for r in rows) == pytest.approx(1.0, rel=1e-9)


def test_the_decomposition_does_not_depend_on_the_recoverable_fraction():
    """It cancels. Stating that is better than leaving it off the chart."""
    from plastivore.lca.model import LcaModel
    from plastivore.types import FeedstockSpec

    m = LcaModel.load()
    a = m.spread_decomposition(FeedstockSpec(), recoverable_fraction=0.05)
    b = m.spread_decomposition(FeedstockSpec(), recoverable_fraction=0.95)
    assert [r["spread_ratio"] for r in a] == [r["spread_ratio"] for r in b]


def test_pretreatment_contributes_nothing_when_there_is_no_pretreatment():
    from plastivore.lca.model import LcaModel
    from plastivore.types import FeedstockSpec, Pretreatment

    m = LcaModel.load()
    none = {r["name"]: r for r in
            m.spread_decomposition(FeedstockSpec(), recoverable_fraction=1.0)}
    amor = {r["name"]: r for r in m.spread_decomposition(
        FeedstockSpec(pretreatment=Pretreatment.AMORPHISED), recoverable_fraction=1.0)}
    assert none["pretreatment_energy_penalty"]["inactive"] is True
    assert none["pretreatment_energy_penalty"]["share_of_spread"] == 0.0
    assert amor["pretreatment_energy_penalty"]["share_of_spread"] > 0.0


def test_most_of_the_width_comes_from_the_literature_not_from_our_assumptions():
    """A real, checkable property of the model, and the honest headline."""
    from plastivore.lca.model import LcaModel
    from plastivore.types import FeedstockSpec

    rows = LcaModel.load().spread_decomposition(
        FeedstockSpec(), recoverable_fraction=1.0
    )
    published = sum(r["share_of_spread"] for r in rows if not r["is_assumption"])
    assert published > 0.9, (
        f"only {published:.1%} of the interval width is inherited from published "
        f"ranges; the claim in the carbon panel would no longer hold"
    )
