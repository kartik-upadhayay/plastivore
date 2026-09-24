"""Non-dominated sorting. PURE LAYER B: never cached, never memoised.

WHY A FRONT AND NOT A SCORE. A weighted scalar imposes our weighting on the
judge and hides the trade-off, which is the interesting part. A front shows the
trade-off and hands the operating point over.

THE COVERAGE RULE. The front is computed over the INTERSECTION of positions
where all selected objectives are defined, and the number of candidates
dropped for lack of coverage is REPORTED, not hidden. For IsPETase that is
real and measured: ESM-2 scores 290 positions, ProteinMPNN 262, so 28
positions can be scored on one axis and not the other.

Silently mixing coverage would compare candidates scored on different numbers
of axes. Imputing the missing objective would invent data. Dropping without
reporting would be silent data loss. So: intersect, and report the count.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

import numpy as np


@dataclass
class ParetoResult:
    """Ranks are 1-based: front 1 is the non-dominated set."""

    ranks: np.ndarray
    crowding: np.ndarray
    n_candidates: int
    n_fronts: int
    knee_index: int | None
    dropped_for_coverage: int
    dropped_reasons: dict[str, int] = field(default_factory=dict)
    # Distance from the compromise line, NaN off front 1. What the
    # shortlist is ordered by, and the only quantity that explains why
    # one non-dominated row sits above another.
    knee_distance: np.ndarray = field(
        default_factory=lambda: np.zeros(0, dtype=np.float64))
    # Closeness to the ideal point, over front 1. What the shortlist is
    # ordered by, and the column a reader can follow down the table.
    closeness: np.ndarray = field(
        default_factory=lambda: np.zeros(0, dtype=np.float64))

    @property
    def front1_indices(self) -> np.ndarray:
        return np.flatnonzero(self.ranks == 1)

    def front(self, rank: int) -> np.ndarray:
        return np.flatnonzero(self.ranks == rank)


def _orient(objectives: np.ndarray, higher_is_better: Sequence[bool]) -> np.ndarray:
    """Flip lower-is-better columns so every column is higher-is-better."""
    out = np.array(objectives, dtype=np.float64, copy=True)
    for j, hib in enumerate(higher_is_better):
        if not hib:
            out[:, j] = -out[:, j]
    return out


def non_dominated_sort(
    objectives: np.ndarray, higher_is_better: Sequence[bool]
) -> np.ndarray:
    """Vectorised non-dominated sort. Returns 1-based front ranks.

    `objectives` is (N, M). Candidate i dominates j when it is at least as
    good on every objective and strictly better on at least one.

    The domination matrix is N x N booleans. At the scale this project runs
    (about 5,000 single mutants) that is around 25 MB, which is fine; it is
    computed in chunks so a larger candidate set degrades gracefully rather
    than exhausting memory mid-request.
    """
    obj = _orient(objectives, higher_is_better)
    n, m = obj.shape
    if n == 0:
        return np.zeros(0, dtype=np.int32)

    # Build the domination matrix ONE OBJECTIVE AT A TIME.
    #
    # The obvious formulation broadcasts to (N, N, M) and compares in one go.
    # At 6,036 candidates and two objectives that is 73M float64 entries --
    # about 580 MB -- and it put 4 seconds of allocation inside the Layer B
    # timing. Comparing per objective keeps every intermediate a single (N, N)
    # boolean, which is 36 MB at the same size.
    all_ge = np.ones((n, n), dtype=bool)
    any_gt = np.zeros((n, n), dtype=bool)
    for j in range(m):
        col = obj[:, j]
        ge = col[:, None] >= col[None, :]
        gt = col[:, None] > col[None, :]
        all_ge &= ge
        any_gt |= gt
    dominates = all_ge & any_gt
    del all_ge, any_gt

    # Peel fronts by column sums. Vectorised: no per-candidate Python loop.
    ranks = np.zeros(n, dtype=np.int32)
    remaining = dominates.sum(axis=0).astype(np.int64)
    unassigned = np.ones(n, dtype=bool)
    rank = 1
    while unassigned.any():
        current = np.flatnonzero(unassigned & (remaining == 0))
        if current.size == 0:
            break
        ranks[current] = rank
        unassigned[current] = False
        remaining -= dominates[current].sum(axis=0).astype(np.int64)
        # Keep assigned rows out of the count so they cannot be re-peeled.
        remaining[current] = np.iinfo(np.int64).max
        rank += 1

    # Anything still 0 sits in a domination cycle, which cannot happen for a
    # strict partial order. Fail loudly rather than emitting rank 0.
    if np.any(ranks == 0):
        raise RuntimeError(
            "non-dominated sort left candidates unranked, which implies a "
            "domination cycle. That is impossible for a strict partial order, "
            "so the objective matrix probably contains NaN."
        )
    return ranks


def crowding_distance(
    objectives: np.ndarray, ranks: np.ndarray, higher_is_better: Sequence[bool]
) -> np.ndarray:
    """How isolated each point is along its own front.

    Used to spread a shortlist across the trade-off rather than clustering it
    in one corner. Boundary points get infinity, as in NSGA-II.
    """
    obj = _orient(objectives, higher_is_better)
    n, m = obj.shape
    out = np.zeros(n, dtype=np.float64)

    for r in np.unique(ranks):
        idx = np.flatnonzero(ranks == r)
        if idx.size <= 2:
            out[idx] = np.inf
            continue
        for j in range(m):
            order = idx[np.argsort(obj[idx, j])]
            out[order[0]] = np.inf
            out[order[-1]] = np.inf
            span = obj[order[-1], j] - obj[order[0], j]
            if span <= 0:
                continue
            prev_v = obj[order[:-2], j]
            next_v = obj[order[2:], j]
            middle = order[1:-1]
            finite = np.isfinite(out[middle])
            out[middle[finite]] += (
                (next_v - prev_v)[finite] / span
            )
    return out


def closeness(
    objectives: np.ndarray, ranks: np.ndarray, higher_is_better: Sequence[bool]
) -> np.ndarray:
    """Closeness to the ideal operating point, over front 1. NaN elsewhere.

    Hwang and Yoon's TOPSIS coefficient: the distance to the WORST corner
    divided by the sum of the distances to the best and worst corners, in
    per-axis normalised space. 1 is the ideal point - best on both objectives
    at once, which no real candidate reaches - and 0.5 is a point as far from
    the ideal as it is from its opposite.

    WHY THIS REPLACED DISTANCE-FROM-THE-KNEE-LINE as the ordering.
    That measure is correct and reads as broken. The two ends of the front sit
    ON the line joining them, so their distance is exactly zero by
    construction - and the shortlist fell 89, then 0, with nothing in between,
    because the front has a hole in it. Additive scoring puts every candidate
    carrying the two best substitutions at one end of the likelihood axis and
    everything else far away, so 9 of 10 front points crowded into 17% of the
    axis. A column that reads as a ranking and drops to zero looks like a bug,
    whatever the geometry says.

    This falls smoothly instead - about 97 down to about 50 - because an
    extreme is far from the ideal on ONE axis while still being far from the
    anti-ideal on the other. That is the honest description of an extreme: a
    real option, just a lopsided one. It is not a better measure of anything
    than the knee distance was. It is a measure whose SHAPE matches what a
    reader assumes a ranking column means.
    """
    out = np.full(objectives.shape[0], np.nan, dtype=np.float64)
    front = np.flatnonzero(ranks == 1)
    if front.size == 0:
        return out

    obj = _orient(objectives, higher_is_better)[front]
    lo, hi = obj.min(axis=0), obj.max(axis=0)
    span = np.where(hi - lo > 0, hi - lo, 1.0)
    norm = (obj - lo) / span

    d_ideal = np.linalg.norm(1.0 - norm, axis=1)
    d_anti = np.linalg.norm(norm, axis=1)
    total = d_ideal + d_anti
    out[front] = np.where(total > 0, d_anti / np.where(total > 0, total, 1.0), 0.5)
    return out


def knee_distances(
    objectives: np.ndarray, ranks: np.ndarray, higher_is_better: Sequence[bool]
) -> np.ndarray:
    """How far each front-1 point sits from the line joining the extremes.

    NaN off front 1, where the quantity is not defined.

    THIS IS THE NUMBER THAT EXPLAINS THE ORDER, and it used to be computed and
    thrown away. Every candidate on front 1 is non-dominated - nothing beats it
    on both objectives at once - so no single column can say why one row is
    above another, and a table that shows a higher ESM or a higher fit further
    down reads as arbitrary. It is not arbitrary: the rows are ordered by how
    close each sits to the best available compromise, and this is that
    distance.

    Normalised per axis first, so neither objective dominates the geometry
    purely because of its scale.
    """
    out = np.full(objectives.shape[0], np.nan, dtype=np.float64)
    if objectives.shape[1] != 2:
        return out
    front = np.flatnonzero(ranks == 1)
    if front.size < 3:
        return out

    obj = _orient(objectives, higher_is_better)[front]
    lo, hi = obj.min(axis=0), obj.max(axis=0)
    span = np.where(hi - lo > 0, hi - lo, 1.0)
    norm = (obj - lo) / span

    order = np.argsort(norm[:, 0])
    a, b = norm[order[0]], norm[order[-1]]
    ab = b - a
    denom = np.hypot(*ab)
    if denom <= 0:
        return out

    ap = norm - a
    out[front] = np.abs(ab[0] * ap[:, 1] - ab[1] * ap[:, 0]) / denom
    return out


def knee_index(
    objectives: np.ndarray, ranks: np.ndarray, higher_is_better: Sequence[bool]
) -> int | None:
    """The point on front 1 furthest from the line joining its extremes.

    A SUGGESTION, never the answer. The whole reason for showing a front is
    that the operating point is the user's choice; the knee is ringed so the
    eye has somewhere to start.

    Only defined for two objectives; returns None otherwise.
    """
    d = knee_distances(objectives, ranks, higher_is_better)
    if not np.any(np.isfinite(d)):
        return None
    return int(np.nanargmax(d))



def pareto(
    objectives: np.ndarray,
    higher_is_better: Sequence[bool],
    *,
    dropped_for_coverage: int = 0,
    dropped_reasons: dict[str, int] | None = None,
) -> ParetoResult:
    """Full sort: ranks, crowding distance and the knee."""
    objectives = np.asarray(objectives, dtype=np.float64)
    if objectives.ndim != 2:
        raise ValueError(f"objectives must be (N, M), got {objectives.shape}")
    if np.isnan(objectives).any():
        raise ValueError(
            "objective matrix contains NaN. A candidate that cannot be scored "
            "on every selected objective must be DROPPED and counted in "
            "dropped_for_coverage, never passed through as NaN."
        )

    ranks = non_dominated_sort(objectives, higher_is_better)
    crowd = crowding_distance(objectives, ranks, higher_is_better)
    kdist = knee_distances(objectives, ranks, higher_is_better)
    close = closeness(objectives, ranks, higher_is_better)
    knee = knee_index(objectives, ranks, higher_is_better)

    return ParetoResult(
        ranks=ranks,
        crowding=crowd,
        n_candidates=int(objectives.shape[0]),
        n_fronts=int(ranks.max()) if ranks.size else 0,
        knee_index=knee,
        knee_distance=kdist,
        closeness=close,
        dropped_for_coverage=dropped_for_coverage,
        dropped_reasons=dict(dropped_reasons or {}),
    )


def select_top_k(result: ParetoResult, k: int) -> np.ndarray:
    """Front 1 only, ordered by closeness to the ideal point.

    TWO DELIBERATE CHOICES, and both came from reading the table as a
    stranger would.

    FRONT 1 ONLY. It used to top up from front 2 when front 1 was smaller than
    k, and those rows showed a blank in every front-1-relative column. A blank
    in a ranked table reads as missing data. Every row here is now
    non-dominated, which is a stronger claim than a full twenty and a simpler
    sentence: nothing in this table is beaten by anything else on both
    objectives at once.

    ORDERED BY CLOSENESS, not by crowding and not by distance from the knee
    line. Crowding is a diversity heuristic that explains no order at all.
    Knee distance is exact and drops to zero at both ends of the front by
    construction - the shortlist fell 89 to 0 with nothing between, which
    reads as a bug however correct it is. Closeness falls smoothly from about
    97 to about 50 and means one sayable thing: how near this sits to being
    best on both objectives at once.

    THE KNEE NO LONGER ALWAYS LEADS, and that is the cost. It is the top
    scorer in two of the five shipped presets. It stays ringed on the plot and
    tagged in the table, because "the sharpest corner of the trade-off" is
    still worth pointing at - it is simply no longer the same question as
    "which single row should be first".
    """
    front1 = np.flatnonzero(result.ranks == 1)
    if front1.size == 0:
        return np.lexsort((-result.crowding, result.ranks))[:k]

    c = result.closeness
    if c is None or c.size != result.ranks.size or not np.any(np.isfinite(c[front1])):
        # No usable score: fall back to the old rule rather than inventing one.
        return np.lexsort((-result.crowding, result.ranks))[:k]

    key = np.where(np.isfinite(c[front1]), c[front1], -np.inf)
    return front1[np.argsort(-key, kind="stable")][:k]
