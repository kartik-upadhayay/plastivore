"""The stability proxy. ARBITRARY UNITS. NEVER kcal/mol.

    This is a burial-weighted, structure-conditioned log-likelihood with
    biophysical penalties. It is NOT a free energy, there is NO force field
    behind it, and it is never called a ddG.

    ITS ONLY QUANTITATIVE CLAIM IS ITS SIGN-AGREEMENT RATE ON THE BENCHMARK.

The mockups said `Stability ΔΔG (kcal/mol)`. That was placeholder text and it
does not ship. Presenting a log-likelihood as a free energy invites "which
force field?", which is the question that loses the room to anyone who knows
the field - and deservedly so, because we would have no answer.

A calibrated ddG would need a force field (FoldX, Rosetta) or a large
experimental training set. Neither is present, and inventing a calibration
would manufacture precision that does not exist. Sign agreement against
published effect directions is a claim we can actually support.

UNITS ARE `a.u.` EVERYWHERE THIS SURFACES.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from plastivore.types import ObjectiveScore

UNITS = "a.u."

CAVEAT = (
    "Stability proxy in ARBITRARY UNITS - a burial-weighted, "
    "structure-conditioned log-likelihood with biophysical penalties. Not a "
    "free energy, not a ddG, and never kcal/mol: there is no force field "
    "behind it. Its only quantitative claim is its sign-agreement rate on the "
    "frozen benchmark."
)

#: Residues that carry formal charge at physiological pH.
CHARGED = frozenset("DEKR")

#: Rough side-chain volumes, cubic angstrom. Used only for a RELATIVE
#: penalty on large volume change at buried positions; no absolute claim.
VOLUME = {
    "G": 60.1, "A": 88.6, "S": 89.0, "C": 108.5, "D": 111.1, "P": 112.7,
    "N": 114.1, "T": 116.1, "E": 138.4, "V": 140.0, "Q": 143.8, "H": 153.2,
    "M": 162.9, "I": 166.7, "L": 166.7, "K": 168.6, "R": 173.4, "F": 189.9,
    "Y": 193.6, "W": 227.8,
}

# --- penalty weights. ALL ASSUMPTIONS, in arbitrary units. ----------------
W_BURIAL = 1.0          # how much burial amplifies the structural term
W_BURIED_CHARGE = 2.0   # desolvating a charge into a buried site
W_PROLINE = 1.5         # proline disrupts backbone hydrogen bonding
W_GLYCINE_LOSS = 0.4    # glycine often sits where backbone flexibility matters
W_VOLUME = 1.2          # per 100 cubic angstrom of change, scaled by burial


@dataclass(frozen=True)
class StabilityBreakdown:
    """Term by term, so a judge can see what drove the number."""

    structural_term: float
    buried_charge_penalty: float
    proline_penalty: float
    glycine_penalty: float
    volume_penalty: float
    total: float
    burial: float

    def as_dict(self) -> dict[str, float]:
        return dict(self.__dict__)


def stability_proxy(
    *,
    mpnn_score: float,
    burial: float,
    wild_type: str,
    mutant: str,
) -> StabilityBreakdown:
    """Burial-weighted structural log-likelihood, minus biophysical penalties.

    Positive means the structure tolerates the substitution better than the
    wild-type residue; negative means worse. THE SIGN IS THE CLAIM. The
    magnitude is in arbitrary units and is not comparable to anything outside
    this project.
    """
    b = max(0.0, min(1.0, burial))

    # Buried positions tolerate change less well, so the structural signal
    # weighs more heavily there.
    structural = mpnn_score * (1.0 + W_BURIAL * b)

    buried_charge = (
        -W_BURIED_CHARGE * b
        if mutant in CHARGED and wild_type not in CHARGED
        else 0.0
    )
    proline = -W_PROLINE * (0.5 + 0.5 * b) if mutant == "P" and wild_type != "P" else 0.0
    glycine = -W_GLYCINE_LOSS if wild_type == "G" and mutant != "G" else 0.0

    dv = abs(VOLUME.get(mutant, 140.0) - VOLUME.get(wild_type, 140.0))
    volume = -W_VOLUME * b * (dv / 100.0)

    total = structural + buried_charge + proline + glycine + volume
    return StabilityBreakdown(
        structural_term=structural,
        buried_charge_penalty=buried_charge,
        proline_penalty=proline,
        glycine_penalty=glycine,
        volume_penalty=volume,
        total=total,
        burial=b,
    )


def objective(
    *,
    mpnn_score: float,
    burial: float,
    wild_type: str,
    mutant: str,
    percentile: float | None = None,
) -> ObjectiveScore:
    return ObjectiveScore(
        name="stability_proxy",
        raw=stability_proxy(
            mpnn_score=mpnn_score,
            burial=burial,
            wild_type=wild_type,
            mutant=mutant,
        ).total,
        percentile=percentile,
        higher_is_better=True,
        caveat=CAVEAT,
    )


#: The axis the proxy actually claims to track.
CLAIMED_AXIS = "thermostability"

#: Below this, the proxy's own sanity check has not been met on its claimed
#: axis. 0.5 is chance for a sign test, so this is a low bar deliberately.
CLAIM_THRESHOLD = 0.60


@dataclass
class SignAgreement:
    """The proxy's ONLY quantitative claim.

    Reported per assay axis, because the benchmark mixes them: the beneficial
    class was measured on thermostability and the deleterious/neutral classes
    on room-temperature hydrolytic activity. A single pooled rate would look
    stronger than it is, which is precisely why it is not reported alone.
    """

    n: int
    agreed: int
    rate: float
    by_axis: dict[str, dict[str, float]]
    caveat: str

    @property
    def claimed_axis_rate(self) -> float | None:
        d = self.by_axis.get(CLAIMED_AXIS)
        return None if d is None else d["rate"]

    @property
    def claim_supported(self) -> bool | None:
        """Is the proxy's own stated claim met on the axis it claims?

        `None` when the claimed axis has no entries. `False` is a REAL
        NEGATIVE RESULT and is reported as one, not softened: the stability
        proxy makes exactly one quantitative claim, and this is it.
        """
        r = self.claimed_axis_rate
        return None if r is None else bool(r >= CLAIM_THRESHOLD)

    @property
    def verdict_text(self) -> str:
        r = self.claimed_axis_rate
        if r is None:
            return "no entries on the claimed axis; the claim is untested"
        if r >= CLAIM_THRESHOLD:
            return (
                f"sign agreement on {CLAIMED_AXIS} is {r:.1%}, above the "
                f"{CLAIM_THRESHOLD:.0%} bar the proxy sets for itself"
            )
        return (
            f"NOT SUPPORTED: sign agreement on {CLAIMED_AXIS} is {r:.1%}, "
            f"which is at or near the 50% chance level for a sign test. The "
            f"stability proxy makes exactly one quantitative claim and this "
            f"benchmark does not support it. The proxy must not be presented "
            f"as validated, and any ranking that leans on it inherits this."
        )

    def as_dict(self) -> dict:
        return {
            "n": self.n,
            "agreed": self.agreed,
            "rate": self.rate,
            "by_axis": self.by_axis,
            "claimed_axis": CLAIMED_AXIS,
            "claimed_axis_rate": self.claimed_axis_rate,
            "claim_supported": self.claim_supported,
            "verdict_text": self.verdict_text,
            "caveat": self.caveat,
        }


# --------------------------------------------------------------------------
# THE QUANTITY THE RANKING ACTUALLY USES
# --------------------------------------------------------------------------
#
# `stability_proxy` is validated and reported, and it is NOT what the shortlist
# leans on. The ranking's thermostability stand-in is the RAW ProteinMPNN
# log-ratio, which `FeedstockModel.effective_topt_c` uses to shift each
# variant's predicted optimum temperature. Validating one function while
# ranking on another is how a measured failure ends up describing nothing that
# ships, so this measures the one that ships.
#
# `scripts/ablate_stability.py` established the numbers: raw MPNN agrees on
# 8/14 published thermostability directions (57.1%), the full proxy on 7/14
# (50.0%), and NO combination of the five weights clears the proxy's own 60%
# threshold. Three of the four penalties change nothing at all on this
# benchmark; the volume penalty is the only one that moves the number, and it
# moves it down. Six of the seven failures have a NEGATIVE MPNN score where the
# published effect was stabilising - which is ProteinMPNN measuring
# designability rather than free energy, exactly as its own caveat says.

RANKING_STAND_IN = "raw ProteinMPNN log-ratio (FeedstockModel.effective_topt_c)"


def ranking_stand_in_agreement(
    records: Sequence[tuple[str, str, float]],
) -> SignAgreement:
    """Sign agreement for the stand-in the SHORTLIST uses.

    Same test, same entries, same threshold as `sign_agreement`; the only
    difference is that the value passed in is the raw MPNN score rather than
    the penalised proxy. Kept as its own function so the two can never be
    quietly conflated in a report.
    """
    return sign_agreement(records)


def sign_agreement(
    records: Sequence[tuple[str, str, float]],
) -> SignAgreement:
    """`records` is (axis, expected_direction, proxy_value).

    `expected_direction` is 'increase' or 'decrease'. Agreement means a
    positive proxy for an increase, or a negative proxy for a decrease. A
    proxy of exactly zero counts as disagreement rather than being discarded.
    """
    agreed = 0
    per_axis: dict[str, list[bool]] = {}
    for axis, direction, value in records:
        ok = (value > 0.0) if direction == "increase" else (value < 0.0)
        agreed += int(ok)
        per_axis.setdefault(axis, []).append(ok)

    n = len(records)
    by_axis = {
        axis: {
            "n": float(len(v)),
            "agreed": float(sum(v)),
            "rate": float(sum(v) / len(v)) if v else float("nan"),
        }
        for axis, v in per_axis.items()
    }

    return SignAgreement(
        n=n,
        agreed=agreed,
        rate=(agreed / n) if n else float("nan"),
        by_axis=by_axis,
        caveat=(
            "Reported per assay axis because the benchmark mixes them. The "
            "proxy is only claimed to track THERMOSTABILITY; agreement against "
            "the activity-measured entries is reported for completeness and "
            "should not be read as validation of the proxy against activity."
        ),
    )
