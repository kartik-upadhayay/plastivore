"""The carbon scenario model. PURE LAYER B.

Never cached, never memoised: every input is judge-adjustable.

TWO DIFFERENT QUANTITIES, kept apart on purpose.

  `headline_*`  The published arithmetic, with no feedstock conditioning:
                100,000 t/yr x (2.2-6.5 kg CO2e/kg) x (17-43%). This is the
                PLANT-SCALE POTENTIAL quoted in the concept note, and
                tests/test_lca_identity.py pins it. It is not what the app
                shows per variant.

  `scenario_*`  The same parameters, conditioned on an actual feedstock and
                an actual variant. Generally LOWER than the headline, because
                real feedstock is blended, crystalline and needs heating.

Collapsing the two would be the easy mistake: it would either inflate the
scenario to match a headline it cannot achieve, or quietly change the
published figure. They are separate functions and both are reported.

THE CONVERSION ASSUMPTION, stated plainly because it is the load-bearing one:
the dimensionless feedstock-fit score is interpreted as the MODELLED
RECOVERABLE MASS FRACTION. Part of it is definitional (cotton is not a
substrate, so it cannot be recovered) and part is assumed (how accessibility
and thermal match translate into conversion). It is an assumption, it is
labelled as one, and it is the reason every output here is an interval.

Monte Carlo uses a FIXED SEED, so a judge can click twice and get the same
interval. A scenario model whose output wanders on re-click looks broken even
when it is correct.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from plastivore.lca.params import LcaParams
from plastivore.types import FeedstockSpec, Interval, Pretreatment

#: Reactor heating is charged against the temperature rise above this.
AMBIENT_C = 25.0

#: kg per tonne.
KG_PER_TONNE = 1000.0

CAVEAT = (
    "Scenario model conditioned on the shortlist. Modelled, not measured. "
    "No wet-lab validation. Reported as an interval because the underlying "
    "parameters are published ranges, not point values."
)


def _interval(
    samples: np.ndarray, low: float, high: float, unit: str
) -> Interval:
    """Analytic bounds for low/high; Monte Carlo for the percentiles.

    `low` and `high` are the true extremes of the arithmetic, not the
    smallest and largest draws -- a finite sample never reaches a bound. p05,
    p50 and p95 describe the distribution inside them. `p50` is the Monte
    Carlo median and is NOT the midpoint of the range; `Interval` has no
    midpoint and raises if asked for one.
    """
    p05, p50, p95 = (float(x) for x in np.percentile(samples, [5, 50, 95]))
    return Interval(low=low, high=high, unit=unit, p05=p05, p50=p50, p95=p95)


@dataclass
class LcaModel:
    params: LcaParams

    @classmethod
    def load(cls) -> LcaModel:
        return cls(params=LcaParams.load())

    # ------------------------------------------------------------------
    # Penalty terms
    # ------------------------------------------------------------------

    def _heating_retained(self, spec: FeedstockSpec, rate: np.ndarray | float):
        """Fraction of the saving left after heating the reactor.

        Higher process temperature erodes the saving. This is the term that
        makes the carbon interval respond to the temperature slider, and its
        rate is an assumption.
        """
        rise = max(0.0, spec.process_temp_c - AMBIENT_C)
        return np.clip(1.0 - np.asarray(rate) * rise, 0.0, 1.0)

    def _pretreatment_retained(self, spec: FeedstockSpec, penalty: np.ndarray | float):
        """Amorphising or milling costs energy, charged only when it happens."""
        if spec.pretreatment is Pretreatment.NONE:
            return np.ones_like(np.asarray(penalty, dtype=float))
        return np.clip(1.0 - np.asarray(penalty), 0.0, 1.0)

    # ------------------------------------------------------------------
    # The published headline -- no feedstock conditioning
    # ------------------------------------------------------------------

    def headline_per_tonne(self) -> Interval:
        """kg CO2e avoided per tonne, unconditioned. 374-2,795."""
        v = self.params.virgin_polyester_footprint
        r = self.params.ghg_reduction_enzymatic
        rng = np.random.default_rng(self.params.seed)
        n = self.params.draws
        samples = (
            rng.uniform(v.low, v.high, n) * KG_PER_TONNE * rng.uniform(r.low, r.high, n)
        )
        return _interval(
            samples,
            low=v.low * KG_PER_TONNE * r.low,
            high=v.high * KG_PER_TONNE * r.high,
            unit="kg CO2e per tonne",
        )

    def headline_annual(self, throughput_t_per_yr: float = 100_000.0) -> Interval:
        """t CO2e avoided per year, unconditioned. 37,400-279,500 at 100,000 t/yr.

        THE CONCEPT NOTE'S 40,000-280,000 IS NOT THE CONSERVATIVE ROUNDING.
        The upper bound rounds outward, but the lower bound rounds UP by 7.0%,
        which narrows the interval and claims a higher guaranteed floor than
        the arithmetic supports. The app therefore shows the computed figures
        and never the rounded pair.
        """
        per_t = self.headline_per_tonne()
        scale = throughput_t_per_yr / KG_PER_TONNE  # kg/t -> t/yr
        rng = np.random.default_rng(self.params.seed)
        n = self.params.draws
        v = self.params.virgin_polyester_footprint
        r = self.params.ghg_reduction_enzymatic
        samples = (
            rng.uniform(v.low, v.high, n)
            * KG_PER_TONNE
            * rng.uniform(r.low, r.high, n)
            * scale
        )
        return _interval(
            samples,
            low=per_t.low * scale,
            high=per_t.high * scale,
            unit="t CO2e per year",
        )

    # ------------------------------------------------------------------
    # The conditioned scenario -- what the app shows per variant
    # ------------------------------------------------------------------

    def scenario_per_tonne(
        self, spec: FeedstockSpec, *, recoverable_fraction: float
    ) -> Interval:
        """kg CO2e avoided per tonne of THIS feedstock with THIS variant.

        `recoverable_fraction` is the feedstock-fit score, interpreted as the
        modelled recoverable mass fraction. See the module docstring: that
        interpretation is the load-bearing assumption of this model.
        """
        p = self.params
        rng = np.random.default_rng(p.seed)
        n = p.draws

        virgin = rng.uniform(
            p.virgin_polyester_footprint.low, p.virgin_polyester_footprint.high, n
        )
        reduction = rng.uniform(
            p.ghg_reduction_enzymatic.low, p.ghg_reduction_enzymatic.high, n
        )
        heat_rate = rng.uniform(
            p.process_heating_penalty_per_degree.low,
            p.process_heating_penalty_per_degree.high,
            n,
        )
        pre_pen = rng.uniform(
            p.pretreatment_energy_penalty.low, p.pretreatment_energy_penalty.high, n
        )

        frac = max(0.0, min(1.0, recoverable_fraction))
        samples = (
            virgin
            * KG_PER_TONNE
            * reduction
            * frac
            * self._heating_retained(spec, heat_rate)
            * self._pretreatment_retained(spec, pre_pen)
        )

        # Analytic extremes: output rises with virgin and reduction, falls
        # with either penalty, so the bounds pair the opposite extremes.
        heat_hi = float(self._heating_retained(
            spec, p.process_heating_penalty_per_degree.high))
        heat_lo = float(self._heating_retained(
            spec, p.process_heating_penalty_per_degree.low))
        pre_hi = float(self._pretreatment_retained(
            spec, p.pretreatment_energy_penalty.high))
        pre_lo = float(self._pretreatment_retained(
            spec, p.pretreatment_energy_penalty.low))

        low = (
            p.virgin_polyester_footprint.low
            * KG_PER_TONNE
            * p.ghg_reduction_enzymatic.low
            * frac
            * heat_hi
            * pre_hi
        )
        high = (
            p.virgin_polyester_footprint.high
            * KG_PER_TONNE
            * p.ghg_reduction_enzymatic.high
            * frac
            * heat_lo
            * pre_lo
        )
        return _interval(samples, low=low, high=high, unit="kg CO2e per tonne")

    def lifecycle_per_tonne(self) -> list[dict[str, Any]]:
        """The life-cycle comparison bars, as intervals.

        The mockup shows three bars: virgin PET 3,200 kg, mechanical recycling
        1,800 kg, enzymatic 380 kg. All three are invented, and the middle one
        is the problem: there is no defensible published figure for mechanical
        recycling of DYED, BLENDED textile shoddy, which is the feedstock this
        project is about. Inventing one would add apparent rigour and real
        error, so the row is present and marked NOT MODELLED instead.

        Virgin and enzymatic both come straight from the parameter ranges, so
        the arithmetic is a multiplication and the honesty is in the labels.
        """
        p = self.params
        v = p.virgin_polyester_footprint
        r = p.ghg_reduction_enzymatic
        virgin_lo, virgin_hi = v.low * KG_PER_TONNE, v.high * KG_PER_TONNE
        return [
            {
                "label": "Virgin polyester (fossil)",
                "interval": Interval(
                    low=virgin_lo, high=virgin_hi, unit="kg CO2e per tonne"
                ).as_dict(),
                "modelled": True,
                "ours": False,
                "source": v.source,
            },
            {
                "label": "Mechanical recycling",
                "interval": None,
                "modelled": False,
                "ours": False,
                "source": (
                    "NOT MODELLED. Published figures for mechanical recycling "
                    "describe clean bottle flake, not dyed cotton-blended "
                    "textile shoddy. Carrying one across would be a number "
                    "with a citation attached to the wrong material."
                ),
            },
            {
                "label": "Enzymatic route (modelled)",
                "interval": Interval(
                    low=virgin_lo * (1.0 - r.high),
                    high=virgin_hi * (1.0 - r.low),
                    unit="kg CO2e per tonne",
                ).as_dict(),
                "modelled": True,
                "ours": True,
                "source": r.source,
            },
        ]

    def spread_decomposition(
        self, spec: FeedstockSpec, *, recoverable_fraction: float
    ) -> list[dict[str, Any]]:
        """Which parameter is responsible for how much of the interval width.

        EXACT, not sampled, and it needs no reference point. The scenario is a
        product of independent factors, so `high / low` factorises into one
        ratio per parameter and those ratios multiply back to the total. That
        matters because the alternative - varying one parameter around a
        central case - would require inventing a central case, and this model
        has no midpoint by construction.

        `recoverable_fraction` cancels out of every ratio. It is the load-
        bearing assumption of the model but it contributes nothing to the
        WIDTH, and the panel says so rather than leaving it off the chart with
        no explanation.
        """
        p = self.params

        def ratio(hi: float, lo: float) -> float:
            return hi / lo if lo > 0 else float("inf")

        heat_lo_rate = float(self._heating_retained(
            spec, p.process_heating_penalty_per_degree.low))
        heat_hi_rate = float(self._heating_retained(
            spec, p.process_heating_penalty_per_degree.high))
        pre_lo_pen = float(self._pretreatment_retained(
            spec, p.pretreatment_energy_penalty.low))
        pre_hi_pen = float(self._pretreatment_retained(
            spec, p.pretreatment_energy_penalty.high))

        items = [
            ("virgin_polyester_footprint",
             ratio(p.virgin_polyester_footprint.high, p.virgin_polyester_footprint.low),
             p.virgin_polyester_footprint.is_assumption),
            ("ghg_reduction_enzymatic",
             ratio(p.ghg_reduction_enzymatic.high, p.ghg_reduction_enzymatic.low),
             p.ghg_reduction_enzymatic.is_assumption),
            ("process_heating_penalty_per_degree",
             ratio(heat_lo_rate, heat_hi_rate),
             p.process_heating_penalty_per_degree.is_assumption),
            ("pretreatment_energy_penalty",
             ratio(pre_lo_pen, pre_hi_pen),
             p.pretreatment_energy_penalty.is_assumption),
        ]

        total_log = sum(math.log(r) for _, r, _ in items if r > 0)
        out = []
        for name, r, is_assumption in items:
            share = (math.log(r) / total_log) if total_log > 0 and r > 0 else 0.0
            out.append({
                "name": name,
                "spread_ratio": r,
                "share_of_spread": share,
                "is_assumption": is_assumption,
                "inactive": abs(r - 1.0) < 1e-12,
            })
        out.sort(key=lambda d: -d["share_of_spread"])
        return out

    @staticmethod
    def scale_to_annual(per_tonne: Interval, throughput_t_per_yr: float) -> Interval:
        """kg CO2e per tonne -> t CO2e per year. Pure arithmetic, no resampling.

        Kept separate so a caller that already has the per-tonne interval does
        not re-run the Monte Carlo for the same variant. Scaling an interval by
        a positive constant is exact; resampling would only add noise.
        """
        scale = throughput_t_per_yr / KG_PER_TONNE
        return Interval(
            low=per_tonne.low * scale,
            high=per_tonne.high * scale,
            unit="t CO2e per year",
            p05=None if per_tonne.p05 is None else per_tonne.p05 * scale,
            p50=None if per_tonne.p50 is None else per_tonne.p50 * scale,
            p95=None if per_tonne.p95 is None else per_tonne.p95 * scale,
        )

    def scenario_annual(
        self, spec: FeedstockSpec, *, recoverable_fraction: float
    ) -> Interval:
        """t CO2e avoided per year at this spec's throughput."""
        per_t = self.scenario_per_tonne(spec, recoverable_fraction=recoverable_fraction)
        return self.scale_to_annual(per_t, spec.throughput_t_per_yr)

    # ------------------------------------------------------------------
    # Disclosure
    # ------------------------------------------------------------------

    def caveats(self) -> list[str]:
        """Server-emitted, non-empty. The renderer refuses an empty array."""
        n_assumed = len(self.params.assumptions())
        out = [
            CAVEAT,
            f"{n_assumed} of {len(self.params.all_ranges())} LCA parameters are "
            f"assumptions rather than literature-derived, and render in amber.",
            "The feedstock-fit score is interpreted as the modelled recoverable "
            "mass fraction. That interpretation is an assumption.",
            "Enzyme production burden, transport, end-of-life credits and capital "
            "emissions are excluded. Excluding enzyme production makes this "
            "estimate OPTIMISTIC.",
        ]
        return out


def headline_per_tonne() -> Interval:
    return LcaModel.load().headline_per_tonne()


def headline_annual(throughput_t_per_yr: float = 100_000.0) -> Interval:
    return LcaModel.load().headline_annual(throughput_t_per_yr)
