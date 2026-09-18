"""Candidate generation: single mutants and combinatorial variants.

PURE LAYER B. Never cached, never memoised.

COMBINATORIAL OUTPUT IS REQUIRED, not a flourish. FAST-PETase is five
substitutions and LCC-ICCG is four; single-mutant output alone does not meet
the concept note's spec.

THE ADDITIVITY ASSUMPTION. A combination's score is the SUM of its
single-mutant scores. This is a first-order model and it is labelled as an
assumption everywhere a combinatorial score is displayed.

Epistasis is real and we have a clean counterexample in our own benchmark:
the LCC-ICCG D238C-S283C disulfide, where each cysteine alone is neutral or
mildly destabilising and only the pair forms the bond. Additivity cannot
represent that. It is used because it is the only tractable first-order model
available without a model of pairwise interaction, and `is_epistatic_set` in
the benchmark exists so the assumption gets TESTED rather than assumed.

One mutation per position: a variant cannot carry two substitutions at the
same residue.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Iterable, Sequence

ADDITIVITY_CAVEAT = (
    "Combinatorial scores assume the single-mutant effects add. Epistasis is "
    "real - the LCC-ICCG D238C-S283C disulfide is a counterexample in our own "
    "benchmark - so this is a first-order approximation, not a prediction of "
    "the combination's behaviour."
)


@dataclass(frozen=True)
class Candidate:
    """One design candidate: one or more substitutions on a scaffold."""

    mutations: tuple[str, ...]
    positions: tuple[int, ...]
    esm_score: float
    mpnn_score: float
    min_triad_distance_A: float
    burial: float
    is_combination: bool = False
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def n_mutations(self) -> int:
        return len(self.mutations)

    @property
    def label(self) -> str:
        return " / ".join(self.mutations)


def generate_singles(
    *,
    positions: Iterable[int],
    sequence_at,
    esm_score,
    mpnn_score,
    geometry_at,
    alphabet: str = "ACDEFGHIKLMNPQRSTVWY",
) -> list[Candidate]:
    """Every substitution at every position in `positions`.

    `positions` is the COVERAGE INTERSECTION, computed by the caller: only
    positions where every selected objective is defined. Candidates outside it
    are dropped by the caller and counted, never scored on a partial axis.
    """
    out: list[Candidate] = []
    for pos in positions:
        wt = sequence_at(pos)
        if wt not in alphabet:
            continue
        g = geometry_at(pos)
        for mt in alphabet:
            if mt == wt:
                continue
            out.append(
                Candidate(
                    mutations=(f"{wt}{pos}{mt}",),
                    positions=(pos,),
                    esm_score=esm_score(pos, mt),
                    mpnn_score=mpnn_score(pos, mt),
                    min_triad_distance_A=g["min_triad_distance_A"],
                    burial=g["burial"],
                )
            )
    return out


def generate_combinations(
    singles: Sequence[Candidate],
    *,
    pool_size: int = 24,
    sizes: Sequence[int] = (2, 3, 5),
    max_per_size: int = 400,
    rank_by=lambda c: c.esm_score,
) -> list[Candidate]:
    """Assemble combinations from the strongest single mutants.

    Sizes default to 2, 3 and 5 because that is what the literature actually
    built: LCC-ICCG is a 4-mutation variant containing a 2-mutation disulfide,
    ThermoPETase is 3, FAST-PETase is 5.

    Scores ADD. See the module docstring.
    """
    pool = sorted(singles, key=rank_by, reverse=True)[:pool_size]
    out: list[Candidate] = []

    for size in sizes:
        if size < 2 or size > len(pool):
            continue
        made = 0
        for combo in itertools.combinations(pool, size):
            positions = tuple(c.positions[0] for c in combo)
            if len(set(positions)) != size:
                continue  # one mutation per position
            out.append(
                Candidate(
                    mutations=tuple(c.mutations[0] for c in combo),
                    positions=positions,
                    esm_score=sum(c.esm_score for c in combo),
                    mpnn_score=sum(c.mpnn_score for c in combo),
                    # The combination is as close to the triad as its closest
                    # member, and as buried as its most buried member: a
                    # variant is only as safe as its riskiest substitution.
                    min_triad_distance_A=min(c.min_triad_distance_A for c in combo),
                    burial=max(c.burial for c in combo),
                    is_combination=True,
                    warnings=(ADDITIVITY_CAVEAT,),
                )
            )
            made += 1
            if made >= max_per_size:
                break
    return out


def variant_sequence(base: str, mutations: Sequence[str], *, offset: int) -> str:
    """Apply substitutions to a sequence. Asserts each wild-type residue.

    `offset` maps an author residue number to a 0-based index into `base`.
    The wild-type check is not defensive programming: a mismatch means the
    numbering is wrong, and applying the mutation anyway would produce a
    plausible sequence for the wrong protein.
    """
    chars = list(base)
    for mut in mutations:
        wt, mt, pos = mut[0], mut[-1], int(mut[1:-1])
        i = pos - offset
        if not (0 <= i < len(chars)):
            raise IndexError(
                f"mutation {mut} maps to index {i}, outside a sequence of "
                f"length {len(chars)} (offset {offset})"
            )
        if chars[i] != wt:
            raise ValueError(
                f"mutation {mut} expects {wt} at position {pos} but the "
                f"sequence has {chars[i]}. The numbering is wrong; applying it "
                f"anyway would build a plausible sequence for the wrong protein."
            )
        chars[i] = mt
    return "".join(chars)
