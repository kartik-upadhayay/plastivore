"""Active-site protection. PURE LAYER B.

    Catalytic triad mutations are HARD-VETOED, and the count is SHOWN.
    First shell is FLAGGED AND PENALISED, not vetoed.

Why vetoed rather than heavily penalised: a large enough gain on another axis
could still surface a penalised triad mutation, and proposing a mutation of the
catalytic serine is a credibility-ending error in front of anyone who knows
serine hydrolases. A veto cannot be outvoted.

Why the first shell is NOT vetoed: it is where real activity gains often come
from, so vetoing it would remove exactly the interesting designs.

Why the veto COUNT is displayed rather than the candidates silently filtered:
a filter nobody can see is indistinguishable from a filter that does not
exist. "3 candidates vetoed: catalytic residue" is evidence of domain
knowledge; a shorter list with no explanation is not.

ProteinMPNN will happily propose mutating the catalytic serine to something
that packs better, because it measures designability, not catalysis. This
module exists because of that.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from plastivore.types import ActiveSiteZone

#: CA-CA radius, in angstrom, inside which a residue counts as first shell.
FIRST_SHELL_A = 6.0

#: Multiplicative penalty defined for a first-shell mutation. Not a veto.
#:
#: DELIBERATELY NOT APPLIED IN run_design. `score/feedstock.py` already carries
#: a CONTINUOUS active-site proximity term - fouling weighs more heavily on a
#: substrate-facing mutation - so multiplying by this discrete factor as well
#: would penalise the same effect twice. It is kept because the first-shell
#: classification it belongs to is real and is reported per variant.
FIRST_SHELL_PENALTY = 0.6

VETO_REASON = "catalytic residue"


@dataclass(frozen=True)
class ActiveSiteVerdict:
    zone: ActiveSiteZone
    vetoed: bool
    reason: str | None
    penalty: float
    min_triad_distance_A: float | None

    @property
    def is_first_shell(self) -> bool:
        return self.zone is ActiveSiteZone.FIRST_SHELL


def classify_position(
    author_num: int,
    *,
    triad: dict[str, int],
    min_triad_distance_A: float | None,
    oxyanion_hole: Sequence[int] = (),
) -> ActiveSiteVerdict:
    """Where a single position sits relative to the active site."""
    if author_num in set(triad.values()):
        return ActiveSiteVerdict(
            zone=ActiveSiteZone.TRIAD,
            vetoed=True,
            reason=VETO_REASON,
            penalty=0.0,
            min_triad_distance_A=min_triad_distance_A,
        )

    if author_num in set(oxyanion_hole):
        # Second only to the triad in sensitivity. Vetoed on the same grounds
        # when annotated -- but `oxyanion_hole` is deliberately EMPTY in the
        # library until a citation is found, so this branch is currently
        # unreachable and says so rather than pretending to protect something.
        return ActiveSiteVerdict(
            zone=ActiveSiteZone.TRIAD,
            vetoed=True,
            reason="oxyanion hole",
            penalty=0.0,
            min_triad_distance_A=min_triad_distance_A,
        )

    if (
        min_triad_distance_A is not None
        and min_triad_distance_A == min_triad_distance_A  # not NaN
        and min_triad_distance_A < FIRST_SHELL_A
    ):
        return ActiveSiteVerdict(
            zone=ActiveSiteZone.FIRST_SHELL,
            vetoed=False,
            reason=f"first shell, {min_triad_distance_A:.1f} A from the triad",
            penalty=FIRST_SHELL_PENALTY,
            min_triad_distance_A=min_triad_distance_A,
        )

    return ActiveSiteVerdict(
        zone=ActiveSiteZone.OTHER,
        vetoed=False,
        reason=None,
        penalty=1.0,
        min_triad_distance_A=min_triad_distance_A,
    )


def classify_candidate(
    positions: Iterable[int],
    *,
    triad: dict[str, int],
    min_triad_distance_A: float | None,
    oxyanion_hole: Sequence[int] = (),
) -> ActiveSiteVerdict:
    """A multi-mutation candidate is as risky as its riskiest substitution.

    One vetoed position vetoes the whole variant: a combination containing a
    triad knockout is a dead enzyme regardless of what its other four
    substitutions do.
    """
    verdicts = [
        classify_position(
            p,
            triad=triad,
            min_triad_distance_A=min_triad_distance_A,
            oxyanion_hole=oxyanion_hole,
        )
        for p in positions
    ]
    for v in verdicts:
        if v.vetoed:
            return v
    shells = [v for v in verdicts if v.is_first_shell]
    if shells:
        return shells[0]
    return verdicts[0] if verdicts else ActiveSiteVerdict(
        zone=ActiveSiteZone.OTHER,
        vetoed=False,
        reason=None,
        penalty=1.0,
        min_triad_distance_A=min_triad_distance_A,
    )


@dataclass
class VetoReport:
    """What the results panel shows above the collapsed row."""

    total: int
    vetoed: int
    first_shell: int
    reasons: dict[str, int]

    def summary(self) -> str:
        if not self.vetoed:
            return "0 candidates vetoed"
        parts = ", ".join(f"{r} ({n})" for r, n in sorted(self.reasons.items()))
        return f"{self.vetoed} candidates vetoed: {parts}"


def veto_report(verdicts: Sequence[ActiveSiteVerdict]) -> VetoReport:
    reasons: dict[str, int] = {}
    vetoed = 0
    first_shell = 0
    for v in verdicts:
        if v.vetoed:
            vetoed += 1
            key = v.reason or "unspecified"
            reasons[key] = reasons.get(key, 0) + 1
        elif v.is_first_shell:
            first_shell += 1
    return VetoReport(
        total=len(verdicts),
        vetoed=vetoed,
        first_shell=first_shell,
        reasons=reasons,
    )
