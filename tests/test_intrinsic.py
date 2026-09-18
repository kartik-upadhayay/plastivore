"""Layer A intrinsics, end to end on the real models.

Uses the REAL cache at var/, deliberately: the first run is a live scan and
warms exactly what the demo needs warm, and every run after it is a cache hit.
That also makes this the test that exercises the cache in the shape the app
actually uses.

Slow on a cold cache (one ESM-2 scan, about 7 s plus model load). Fast after.
"""

from __future__ import annotations

import os
import time

import numpy as np
import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from plastivore.models.esm import CANONICAL_AA, percentile_of  # noqa: E402
from plastivore.registry import scaffolds  # noqa: E402
from plastivore.score.intrinsic import GEOMETRY_ROWS, IntrinsicScorer  # noqa: E402

SCAFFOLD = "ispetase_wt"

#: Measured by the dry run and reproduced exactly by the ported scanner.
FAST_PETASE_PERCENTILES = {
    "S121E": 59.2,
    "N233K": 86.3,
    "R224Q": 89.8,
    "D186H": 90.1,
    "R280A": 97.5,
}


@pytest.fixture(scope="module")
def scorer():
    return IntrinsicScorer()


# --------------------------------------------------------------------------
# ESM-2
# --------------------------------------------------------------------------


def test_esm_matrix_shape_covers_290_positions(scorer):
    lp = scorer.esm_log_probs(SCAFFOLD)
    assert lp.shape == (290, 20)
    assert lp.shape[0] * 19 == 5510, "290 x 19 = the dry run's 5,510 mutants"


def test_esm_rows_are_log_probabilities(scorer):
    lp = scorer.esm_log_probs(SCAFFOLD)
    # These are 20 canonical columns out of a 33-token vocabulary, so they do
    # NOT sum to 1. They must still all be negative log-probabilities.
    assert np.all(lp < 0.0)
    assert np.all(np.isfinite(lp))


def test_second_call_is_a_cache_hit(scorer):
    """Layer A resident means a slider move touches no model at all."""
    scorer.esm_log_probs(SCAFFOLD)  # ensure warm
    t0 = time.perf_counter()
    lp = scorer.esm_log_probs(SCAFFOLD)
    elapsed = time.perf_counter() - t0
    assert lp.shape == (290, 20)
    assert elapsed < 1.0, f"cache hit took {elapsed:.2f}s; it should be trivial"


@pytest.mark.parametrize("mutation,expected", sorted(FAST_PETASE_PERCENTILES.items()))
def test_fast_petase_percentiles_reproduce_the_dry_run(scorer, mutation, expected):
    """The measured numbers, reproduced through the production path."""
    s = scaffolds.get(SCAFFOLD)
    lp = scorer.esm_log_probs(SCAFFOLD)

    all_scores = []
    for i, wt in enumerate(s.esm_sequence):
        if wt not in CANONICAL_AA:
            continue
        wt_lp = lp[i, CANONICAL_AA.index(wt)]
        for j, mt in enumerate(CANONICAL_AA):
            if mt != wt:
                all_scores.append(float(lp[i, j] - wt_lp))

    wt, pos, mt = mutation[0], int(mutation[1:-1]), mutation[-1]
    score = scorer.esm_mutation_score(SCAFFOLD, pos, mt)
    assert s.esm_sequence[s.esm_index(pos)] == wt, "wild-type residue must match"

    pct = percentile_of(all_scores, score)
    assert pct == pytest.approx(expected, abs=0.15), (
        f"{mutation}: {pct:.1f}% against the measured {expected}%"
    )


def test_r280a_is_the_one_positive_score(scorer):
    """CORRECTS a stated caveat.

    The planning handoff said "all five ESM-2 scores are negative". Measured,
    four are negative and R280A is POSITIVE (about +1.42): ESM-2 considers
    alanine more likely than arginine at 280. The honest caveat is that the
    RANKING carries the information, not the sign -- which is still true, and
    is why it is worth stating correctly rather than approximately.
    """
    scores = {
        m: scorer.esm_mutation_score(SCAFFOLD, int(m[1:-1]), m[-1])
        for m in FAST_PETASE_PERCENTILES
    }
    negative = [m for m, v in scores.items() if v < 0]
    positive = [m for m, v in scores.items() if v > 0]
    assert len(negative) == 4, f"expected 4 negative, got {sorted(negative)}"
    assert positive == ["R280A"], f"expected only R280A positive, got {positive}"
    assert scores["R280A"] > 1.0


# --------------------------------------------------------------------------
# ProteinMPNN
# --------------------------------------------------------------------------


def test_mpnn_matrix_covers_the_265_resolved_residues(scorer):
    lp = scorer.mpnn_log_probs(SCAFFOLD)
    assert lp.shape == (265, 21)


def test_mpnn_mutation_score_runs(scorer):
    # S121E is within the resolved range, so both objectives can score it.
    v = scorer.mpnn_mutation_score(SCAFFOLD, 121, "E")
    assert np.isfinite(v)


# --------------------------------------------------------------------------
# Coverage asymmetry -- the reason the Pareto front must intersect
# --------------------------------------------------------------------------


def test_coverage_differs_between_objectives(scorer):
    cov = scorer.covered_positions(SCAFFOLD)
    esm, mpnn = cov["esm2_masked_marginal"], cov["mpnn_unconditional"]
    assert len(esm) == 290
    assert len(mpnn) == 262, "265 resolved minus the 3 LEH tag residues"
    assert mpnn < esm, "MPNN coverage must be a subset of ESM coverage"
    assert len(esm - mpnn) == 28, "positions ESM can score and MPNN cannot"


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------


def test_geometry_block_shape_and_rows(scorer):
    block = scorer.geometry_block(SCAFFOLD)
    assert block.shape == (len(GEOMETRY_ROWS), 265)
    assert GEOMETRY_ROWS[0] == "author_num"
    assert int(block[0, 0]) == 29


def test_geometry_for_a_triad_residue(scorer):
    g = scorer.geometry_for(SCAFFOLD, 160)
    assert g["author_num"] == 160
    assert g["min_triad_distance_A"] == pytest.approx(0.0)
    assert 0.0 <= g["burial"] <= 1.0
