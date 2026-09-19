"""Feedstock fit. PURE LAYER B.

Every input to this module is judge-adjustable, so NOTHING here is cached and
NOTHING here is memoised. That is deliberate and must not be "optimised": set
crystallinity to 42, then back to 30, and the timing differs slightly. That
jitter is evidence, not a defect.

WHAT THIS IS. A monotonic, transparent scoring function that orders candidate
variants for a given operating point, on a dimensionless 0-1 scale.

WHAT THIS IS NOT. A kinetic model. It predicts no rate, no conversion, no
yield and no titre. No number it produces is a physical quantity with units.

Almost every coefficient is an ASSUMPTION, labelled as one in
`data/feedstock_model.json` and rendered in amber. The DIRECTIONS are
defensible - crystalline domains are inaccessible, cotton is not a substrate,
enzymes die above their optimum, dye fouls surfaces - and the magnitudes are
assumed.

TWO VARIANT-BY-SPEC INTERACTIONS, and they are the reason the RANKING moves
rather than merely the scores:

  1. A variant's designability shifts its effective optimum temperature, so
     raising the process temperature re-orders the shortlist toward variants
     the structure tolerates.
  2. A mutation close to the active site is penalised more heavily under
     fouling conditions, so raising dye load or crystallinity re-orders the
     shortlist away from substrate-facing mutations.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from plastivore.config import PATHS
from plastivore.types import FeedstockSpec, ObjectiveScore, Pretreatment

CAVEAT = (
    "Dimensionless fit score, not a rate or a yield. Most coefficients are "
    "assumptions, not literature-derived; the directions are supported, the "
    "magnitudes are not. Phase 3 uses ProteinMPNN designability as a stand-in "
    "for thermostability - designability given structure, NOT catalytic "
    "activity and NOT free energy."
)


# Below this fit, the operating point is outside the process window and the
# RANKING IS MEANINGLESS. `fit` is used as the recoverable fraction in the
# carbon model, so a best-of-field below 1e-3 means the process recovers under
# 0.1% of the feedstock: the carbon figure is then a property of the process,
# not of the variant, and the differences left between candidates are smaller
# than the floor itself.
#
# This exists because `thermal_match` is a Gaussian. At 95 C every candidate
# scores about 2e-08, the fit column reads `0.0000`, and the non-dominated sort
# happily ranks what is left - which is floating-point dust. Presenting a
# confident leader on a collapsed axis is the most falsifiable thing this app
# could do, so it declares the collapse instead.
FIT_VIABILITY_FLOOR = 1e-3

# The relative perturbation used to ask "can this slider change the CHOICE?".
# Small, because the question is structural: either a term factorises out of
# the ranking or it does not, and any perturbation reveals which.
_PROBE: dict[str, tuple[str, float, float]] = {
    # field: (units, additive delta, upper clamp)
    "crystallinity_pct": ("%", 8.0, 100.0),
    "dye_load_pct_owf": ("% owf", 1.0, float("inf")),
    "blend_pet_fraction": ("", -0.15, 1.0),
    "process_temp_c": ("C", 6.0, float("inf")),
    "process_ph": ("", 0.6, float("inf")),
    "particle_size_mm": ("mm", 1.5, float("inf")),
}

# What each slider does to the OUTCOME, whether or not it can change the
# CHOICE. A panel that only said "this one does nothing" would be worse than
# no panel: every one of these six moves the recovered fraction and therefore
# the carbon interval.
_EFFECT: dict[str, str] = {
    "crystallinity_pct": (
        "Sets how much of the polymer is physically reachable, and near the "
        "active site also drives fouling."
    ),
    "dye_load_pct_owf": (
        "Fouls the enzyme surface, and weighs more heavily on substitutions "
        "close to the active site than on distal ones."
    ),
    "blend_pet_fraction": (
        "A yield ceiling. Cotton is not a substrate, so non-PET mass caps "
        "recovery no matter which variant runs."
    ),
    "process_temp_c": (
        "Moves the reactor relative to each variant's own predicted optimum, "
        "so it changes which variant is the right one."
    ),
    "process_ph": (
        "Scales the whole field by one factor. It changes how much you "
        "recover, not which variant recovers it."
    ),
    "particle_size_mm": (
        "Surface area available to the enzyme. Scales the whole field by one "
        "factor."
    ),
}

_LABEL: dict[str, str] = {
    "crystallinity_pct": "crystallinity",
    "dye_load_pct_owf": "dye load",
    "blend_pet_fraction": "PET fraction",
    "process_temp_c": "process temperature",
    "process_ph": "process pH",
    "particle_size_mm": "particle size",
}


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


@dataclass(frozen=True)
class FeedstockModel:
    """Coefficients, loaded once from disk. The MODEL is fixed; its INPUTS are not.

    Loading the coefficients is not caching a result: these are constants of
    the scoring function, exactly like the model weights in Layer A. Nothing
    derived from a `FeedstockSpec` is retained anywhere in this class.
    """

    tg_c: float
    crystallinity_decay_k: float
    tg_softening: float
    particle_size_k: float
    scaffold_topt_c: float
    topt_shift_per_designability: float
    above_optimum_width_c: float
    below_optimum_width_c: float
    dye_load_k: float
    ph_optimum: float
    ph_width: float
    active_site_shell_A: float
    active_site_fouling_weight: float
    model_version: str
    raw: dict[str, Any]

    @classmethod
    def load(cls, path: Path | None = None) -> FeedstockModel:
        p = path or (PATHS.data / "feedstock_model.json")
        d = json.loads(p.read_text(encoding="utf-8"))
        acc, th, ch, vi = (
            d["accessibility"],
            d["thermal"],
            d["chemical"],
            d["variant_interaction"],
        )
        return cls(
            tg_c=d["physical_anchors"]["pet_glass_transition_c"]["value"],
            crystallinity_decay_k=acc["crystallinity_decay_k"]["value"],
            tg_softening=acc["tg_softening"]["value"],
            particle_size_k=acc["particle_size_k"]["value"],
            scaffold_topt_c=th["scaffold_topt_c"]["value"],
            topt_shift_per_designability=th["topt_shift_per_designability"]["value"],
            above_optimum_width_c=th["above_optimum_width_c"]["value"],
            below_optimum_width_c=th["below_optimum_width_c"]["value"],
            dye_load_k=ch["dye_load_k"]["value"],
            ph_optimum=ch["ph_optimum"]["value"],
            ph_width=ch["ph_width"]["value"],
            active_site_shell_A=vi["active_site_shell_A"]["value"],
            active_site_fouling_weight=vi["active_site_fouling_weight"]["value"],
            model_version=d["model_version"],
            raw=d,
        )

    def assumption_count(self) -> int:
        """How many coefficients carry no citation. Shown in amber in the UI."""
        n = 0
        for section in ("accessibility", "thermal", "chemical", "variant_interaction"):
            for entry in self.raw[section].values():
                if str(entry.get("source", "")).startswith("ASSUMPTION"):
                    n += 1
        return n

    # ------------------------------------------------------------------
    # Spec-only terms
    # ------------------------------------------------------------------

    def tg_relief(self, spec: FeedstockSpec) -> float:
        """How much of the crystallinity penalty the process temperature buys back.

        Chain mobility rises sharply near the glass transition, which is why
        amorphised flake is run at about 72 C. The effect is real; the size of
        the relief is assumed.
        """
        onset = self.tg_c - 25.0
        frac = _clamp((spec.process_temp_c - onset) / 25.0)
        return self.tg_softening * frac

    def accessibility(self, spec: FeedstockSpec) -> float:
        """How much substrate the enzyme can physically reach. Spec only.

        `blend_pet_fraction` multiplies DIRECTLY rather than entering a
        penalty: cotton is not a substrate, so the non-PET mass is a yield
        ceiling, not an inefficiency.

        Pretreatment deliberately does NOT reduce crystallinity here. The
        spec's `crystallinity_pct` already describes the feedstock as it
        enters the reactor; discounting it again for pretreatment would
        double-count. Pretreatment costs energy, and that cost lands in the
        LCA instead.
        """
        cryst = spec.crystallinity_pct / 100.0
        effective = cryst * (1.0 - self.tg_relief(spec))
        crystallinity_term = math.exp(-self.crystallinity_decay_k * effective)
        size_term = 1.0 / (1.0 + self.particle_size_k * spec.particle_size_mm)
        return crystallinity_term * size_term * spec.blend_pet_fraction

    # ------------------------------------------------------------------
    # Variant-by-spec interactions
    # ------------------------------------------------------------------

    @staticmethod
    def normalise_designability(mpnn_score: float) -> float:
        """Squash a log-ratio onto -1..1 so it can shift a temperature.

        `tanh(x / 3)` rather than a linear scale: a very large log-ratio
        should not buy an unbounded temperature shift, and the scale is
        arbitrary, so it is bounded and stated.
        """
        return math.tanh(mpnn_score / 3.0)

    def effective_topt_c(self, designability: float) -> float:
        """Where this variant's optimum sits. THE interaction that matters."""
        return self.scaffold_topt_c + self.topt_shift_per_designability * (
            self.normalise_designability(designability)
        )

    def thermal_match(self, spec: FeedstockSpec, designability: float) -> float:
        """Asymmetric fall-off around the variant's effective optimum.

        Deliberately asymmetric: running an enzyme cold makes it slow, running
        it hot makes it dead. The asymmetry is the defensible part; the widths
        are assumptions.
        """
        d_t = spec.process_temp_c - self.effective_topt_c(designability)
        width = self.above_optimum_width_c if d_t > 0 else self.below_optimum_width_c
        return math.exp(-((d_t / width) ** 2))

    def chemical_tolerance(
        self, spec: FeedstockSpec, triad_distance_A: float | None
    ) -> float:
        """Dye fouling and pH, with a proximity interaction.

        A mutation close to the active site is substrate-facing, so fouling
        conditions weigh on it more heavily than on a distal surface mutation.
        This is the second interaction that moves the ranking.
        """
        dye_term = math.exp(-self.dye_load_k * spec.dye_load_pct_owf)
        ph_term = math.exp(
            -(((spec.process_ph - self.ph_optimum) / self.ph_width) ** 2)
        )

        fouling_term = 1.0
        if triad_distance_A is not None and math.isfinite(triad_distance_A):
            proximity = _clamp(1.0 - triad_distance_A / self.active_site_shell_A)
            severity = 0.5 * _clamp(spec.dye_load_pct_owf / 5.0) + 0.5 * _clamp(
                spec.crystallinity_pct / 100.0
            )
            fouling_term = 1.0 - self.active_site_fouling_weight * proximity * severity

        return dye_term * ph_term * fouling_term

    # ------------------------------------------------------------------
    # The score
    # ------------------------------------------------------------------

    def fit(
        self,
        spec: FeedstockSpec,
        *,
        designability: float,
        triad_distance_A: float | None,
    ) -> float:
        """0-1. Higher is better. Dimensionless, and not a rate."""
        return (
            self.accessibility(spec)
            * self.thermal_match(spec, designability)
            * self.chemical_tolerance(spec, triad_distance_A)
        )

    def objective(
        self,
        spec: FeedstockSpec,
        *,
        designability: float,
        triad_distance_A: float | None,
        percentile: float | None = None,
    ) -> ObjectiveScore:
        return ObjectiveScore(
            name="feedstock_fit",
            raw=self.fit(
                spec,
                designability=designability,
                triad_distance_A=triad_distance_A,
            ),
            percentile=percentile,
            higher_is_better=True,
            caveat=CAVEAT,
        )

    def explain(
        self,
        spec: FeedstockSpec,
        *,
        designability: float,
        triad_distance_A: float | None,
    ) -> dict[str, float]:
        """Term-by-term breakdown, so a judge can see what is driving a score."""
        return {
            "accessibility": self.accessibility(spec),
            "thermal_match": self.thermal_match(spec, designability),
            "chemical_tolerance": self.chemical_tolerance(spec, triad_distance_A),
            "effective_topt_c": self.effective_topt_c(designability),
            "tg_relief": self.tg_relief(spec),
            "fit": self.fit(
                spec,
                designability=designability,
                triad_distance_A=triad_distance_A,
            ),
        }


def pretreatment_is_energetic(spec: FeedstockSpec) -> bool:
    """Whether the LCA should charge a pretreatment energy penalty."""
    return spec.pretreatment is not Pretreatment.NONE


# --------------------------------------------------------------------------
# Which sliders can change the CHOICE, as opposed to the OUTCOME
# --------------------------------------------------------------------------


def ranking_sensitivity(
    model: FeedstockModel,
    spec: FeedstockSpec,
    probes: Sequence[tuple[float, float | None]],
) -> list[dict[str, Any]]:
    """For each judge-adjustable field: can it reorder these candidates?

    WHY THIS EXISTS. Three of the six numeric fields enter `fit` as
    candidate-independent multipliers - pH, particle size and PET fraction all
    factor straight out of the comparison. Multiplying every candidate's score
    by the same positive number cannot change any ordering, for any value, so
    those three sliders are incapable of changing which variant wins. They
    change how much you recover, which is a different question.

    That is CORRECT, not a bug: this model has no per-variant pH chemistry,
    and inventing one so the demo looked livelier would be inventing a
    mechanism. What was wrong was letting the screen imply otherwise.

    THE TEST IS EXACT, NOT SAMPLED. Perturb the field, then ask whether
    fit(perturbed)/fit(base) is the same number for every candidate. If it is,
    the field factorised and no reordering is possible. This is a property of
    the scoring function, so one perturbation settles it.

    `probes` is the candidate side of `fit` - (designability, triad distance)
    pairs. Pass the front, not the whole field: the answer is local, because
    the fouling interaction only bites on candidates inside the active-site
    shell, and a front sitting entirely outside it genuinely is insensitive to
    dye load. Saying so is more use to a judge than a static table would be.
    """
    base = [
        model.fit(spec, designability=d, triad_distance_A=t) for d, t in probes
    ]
    rows: list[dict[str, Any]] = []

    for field, (units, delta, hi) in _PROBE.items():
        moved = replace(
            spec, **{field: min(hi, max(0.0, getattr(spec, field) + delta))}
        )
        after = [
            model.fit(moved, designability=d, triad_distance_A=t)
            for d, t in probes
        ]

        # A ratio needs a non-zero denominator, and an underflowed axis has
        # none. `viable` on the response carries that case; here it means
        # "cannot tell", which is reported as no reordering rather than as a
        # promise of one.
        ratios = [a / b for a, b in zip(after, base) if b > 0.0]
        if len(ratios) < 2:
            factorises = True
        else:
            first = ratios[0]
            factorises = all(
                math.isclose(r, first, rel_tol=1e-9) for r in ratios
            )

        rows.append(
            {
                "field": field,
                "label": _LABEL[field],
                "units": units,
                "can_reorder": not factorises,
                "effect": _EFFECT[field],
            }
        )

    return rows
