"""ProteinMPNN in-process must reproduce the vendored CLI, bit for bit.

THIS TEST MAY NOT BE SKIPPED OR MARKED XFAIL TO MAKE A BUILD PASS.

Bit-identity was measured once during planning (max abs delta = 0.0 against
the CLI's .npz). That measurement is worthless unless something keeps
re-checking it -- which is why the .npz stopped being dry-run output and
became `tests/fixtures/mpnn/6eqe_unconditional.npz`, a committed fixture.

This is the ONE place in the project where exactness is claimed. Everywhere
else -- notably the recompute flow -- reports `max_abs_delta` against a stated
tolerance, because fp16 GPU reductions are not bit-deterministic under all
conditions and claiming exactness invites a falsification we would lose.

It also guards the three silent traps: augment_eps must be 0.0 (at the
library default of 0.05 the output is noisy and the cache lies), k_neighbors
must come from the checkpoint, and the dataset must actually contain the
protein rather than having silently discarded it.
"""

from __future__ import annotations

import numpy as np
import pytest

from plastivore.config import PATHS
from plastivore.models import mpnn as mpnn_mod
from plastivore.models.mpnn import AUGMENT_EPS, MPNN_ALPHABET, MPNNScorer


@pytest.fixture(scope="module")
def fixture_npz():
    if not PATHS.mpnn_fixture.exists():
        pytest.fail(
            f"reference fixture missing: {PATHS.mpnn_fixture}. "
            f"It is committed; do not regenerate it -- a test that generates "
            f"its own expected value proves nothing."
        )
    return np.load(PATHS.mpnn_fixture, allow_pickle=False)


@pytest.fixture(scope="module")
def result():
    scorer = MPNNScorer()
    return scorer.score_structure(PATHS.structures / "6eqe.pdb", "A")


# --------------------------------------------------------------------------
# The parity claim
# --------------------------------------------------------------------------


def test_shape_matches_the_fixture(result, fixture_npz):
    assert result.log_p.shape == fixture_npz["log_p"].shape == (1, 265, 21)


def test_log_probs_are_bit_identical_to_the_cli(result, fixture_npz):
    """max abs delta must be exactly 0.0. This is the one exactness claim."""
    delta = np.abs(result.log_p - fixture_npz["log_p"]).max()
    assert delta == 0.0, (
        f"max abs delta {delta!r} against the committed CLI output. "
        f"Refactoring the model call has changed the numbers. Check "
        f"augment_eps (must be 0.0) and k_neighbors (must come from the "
        f"checkpoint) before anything else."
    )


def test_sequence_indices_match_the_fixture(result, fixture_npz):
    assert np.array_equal(result.sequence_indices, fixture_npz["S"])


def test_mask_matches_the_fixture(result, fixture_npz):
    assert np.array_equal(result.mask, fixture_npz["mask"])


# --------------------------------------------------------------------------
# The three silent traps
# --------------------------------------------------------------------------


def test_augment_eps_is_zero(result):
    """At the library default of 0.05 the output is noisy and the cache lies."""
    assert AUGMENT_EPS == 0.0
    assert result.augment_eps == 0.0


def test_k_neighbors_comes_from_the_checkpoint(result):
    """48 for v_48_020, read from checkpoint['num_edges'], never hardcoded."""
    assert result.k_neighbors == 48


def test_the_protein_was_not_silently_discarded(result):
    """StructureDatasetPDB defaults to max_length=100 and drops 265 residues."""
    assert result.n_positions == 265


def test_determinism_two_runs_agree_exactly(result):
    """With augment_eps = 0.0 this is a pure function. Without it, it is not."""
    again = MPNNScorer().score_structure(PATHS.structures / "6eqe.pdb", "A")
    assert np.abs(again.log_p - result.log_p).max() == 0.0


# --------------------------------------------------------------------------
# Sanity of the values themselves
# --------------------------------------------------------------------------


def test_rows_are_log_probabilities(result):
    """Each position's 21 values should exponentiate to about 1."""
    probs = np.exp(result.log_probs_2d())
    sums = probs.sum(axis=1)
    assert np.allclose(sums, 1.0, atol=1e-4), f"row sums range {sums.min()}-{sums.max()}"


def test_alphabet_has_21_letters():
    assert len(MPNN_ALPHABET) == 21
    assert MPNN_ALPHABET.endswith("X")


def test_metadata_records_the_pin_and_mode(result):
    assert result.meta["mode"] == "unconditional"
    assert result.checkpoint_pin == mpnn_mod.MPNN_PIN
    assert result.checkpoint_pin.startswith("8907e66")
