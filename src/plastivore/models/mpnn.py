"""ProteinMPNN, in-process.

Uses the call site recorded verbatim in memory/ENVIRONMENT.md, which was
measured to produce output BIT-IDENTICAL to the vendored CLI
(max abs delta = 0.0) in 0.573 s. Because the pass is sub-second, structure
scoring runs live per request rather than being precomputed.

Four traps, all already paid for. Every one of them fails SILENTLY:

  * `augment_eps` defaults to 0.05, which adds Gaussian coordinate noise.
    Left at the default the output is non-deterministic, THE CACHE LIES, and
    the recompute demonstration -- the most persuasive thing in the demo --
    fails on stage. It must be 0.0.

  * `k_neighbors` comes from `checkpoint['num_edges']` (= 48 for v_48_020).
    Never hardcode it; it differs between checkpoints.

  * `StructureDatasetPDB` defaults to `max_length=100`, which SILENTLY
    DISCARDS a 265-residue protein, leaving an empty dataset that presents to
    the caller as "no structure found". Pass 20000 and assert len == 1.

  * `tied_featurize` returns 20 values and `residue_idx` is index 11 of the
    tail. Unpack deliberately, never by guessing.

The vendored runner `protein_mpnn_run.py` also has a Windows path bug
(`file_path.rfind("/")` returns -1), which running in-process avoids
entirely. `parse_PDB` has the same bug family, so paths are passed as POSIX.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from plastivore.config import PATHS
from plastivore.errors import ModelWeightsMissing
from plastivore.models.device import DeviceChoice, choose_device
from plastivore.version import MODEL_IDS, MPNN_PIN

#: ProteinMPNN's alphabet: 20 canonical amino acids plus X, hence 21 columns.
MPNN_ALPHABET = "ACDEFGHIKLMNPQRSTVWYX"

#: Model hyperparameters. These are the checkpoint's architecture, not
#: choices: changing one silently produces a different model.
MPNN_ARCH = dict(
    ca_only=False,
    num_letters=21,
    node_features=128,
    edge_features=128,
    hidden_dim=128,
    num_encoder_layers=3,
    num_decoder_layers=3,
)

#: NON-NEGOTIABLE. At the library default of 0.05 the cache lies.
AUGMENT_EPS = 0.0

#: `tied_featurize` returns exactly this many values, and `residue_idx` sits
#: at this absolute index. Both asserted at call time: the planning note said
#: "index 11 of the tail", which is pssm_log_odds_all, and passing that in
#: fails deep inside gather_edges far from the actual mistake.
_TIED_FEATURIZE_ARITY = 20
_IDX_RESIDUE_IDX = 12


@dataclass
class MPNNResult:
    """Unconditional per-position log-probabilities from the structure."""

    log_p: np.ndarray  # [1, L, 21]
    sequence_indices: np.ndarray  # [L]
    mask: np.ndarray
    author_nums: tuple[int, ...]
    model_id: str
    checkpoint_pin: str
    k_neighbors: int
    augment_eps: float
    device: str
    duration_s: float
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def n_positions(self) -> int:
        return int(self.log_p.shape[1])

    def log_probs_2d(self) -> np.ndarray:
        """(L, 21), dropping the leading batch dimension."""
        return self.log_p[0]

    def score(self, index: int, mutant: str, wild_type: str) -> float:
        """log P(mutant) - log P(wild type) at a position, given the backbone.

        This measures DESIGNABILITY GIVEN STRUCTURE, not catalytic activity.
        It is a proxy and is labelled as one everywhere it appears.
        """
        lp = self.log_p[0, index]
        return float(lp[MPNN_ALPHABET.index(mutant)] - lp[MPNN_ALPHABET.index(wild_type)])


def _ensure_importable() -> None:
    root = PATHS.proteinmpnn
    if not (root / "protein_mpnn_utils.py").exists():
        raise ModelWeightsMissing(
            model_id="ProteinMPNN", expected_path=str(root / "protein_mpnn_utils.py")
        )
    p = str(root)
    if p not in sys.path:
        sys.path.insert(0, p)


class MPNNScorer:
    """Lazily loaded, in-process, reusable across requests."""

    def __init__(self, checkpoint: Path | None = None) -> None:
        self.checkpoint = checkpoint or PATHS.mpnn_checkpoint
        self._model: Any = None
        self._k_neighbors: int | None = None
        self._device: str | None = None

    def load(self, choice: DeviceChoice | None = None) -> DeviceChoice:
        choice = choose_device() if choice is None else choice
        # MPNN runs in fp32; it is small and this keeps it deterministic.
        device = "cuda" if choice.device == "cuda" else "cpu"
        if self._model is not None and self._device == device:
            return choice

        if not self.checkpoint.exists():
            raise ModelWeightsMissing(
                model_id=MODEL_IDS["mpnn"], expected_path=str(self.checkpoint)
            )

        _ensure_importable()
        import torch
        from protein_mpnn_utils import ProteinMPNN  # type: ignore

        ckpt = torch.load(
            self.checkpoint, map_location=device, weights_only=False
        )
        # From the checkpoint, never hardcoded: it differs between checkpoints.
        self._k_neighbors = int(ckpt["num_edges"])

        model = ProteinMPNN(
            **MPNN_ARCH,
            augment_eps=AUGMENT_EPS,
            k_neighbors=self._k_neighbors,
        )
        model.load_state_dict(ckpt["model_state_dict"])
        self._model = model.to(device).eval()
        self._device = device
        return choice

    def score_structure(
        self,
        pdb_path: Path | str,
        chain: str = "A",
        *,
        choice: DeviceChoice | None = None,
    ) -> MPNNResult:
        """Unconditional log-probabilities for one chain of one structure."""
        choice = self.load(choice)
        _ensure_importable()

        import torch
        from protein_mpnn_utils import (  # type: ignore
            StructureDatasetPDB,
            parse_PDB,
            tied_featurize,
        )

        device = self._device
        # parse_PDB has the same Windows path bug family as the runner
        # (`biounit.rfind("/")`), so hand it a POSIX path.
        posix = Path(pdb_path).as_posix()

        t0 = time.perf_counter()
        pdb = parse_PDB(posix, ca_only=False)

        # max_length defaults to 100, which SILENTLY DISCARDS a 265-residue
        # protein and presents as "no structure found". Assert, do not trust.
        dataset = StructureDatasetPDB(pdb, truncate=None, max_length=20000)
        if len(dataset) != 1:
            raise ValueError(
                f"expected exactly 1 structure in the dataset, got {len(dataset)}. "
                f"StructureDatasetPDB silently discards chains longer than its "
                f"max_length; it was set to 20000 here, so an empty dataset "
                f"means something else is wrong with {posix}."
            )

        batch = [dataset[0]]
        chain_dict = {pdb[0]["name"]: ([chain], [])}

        featurized = tied_featurize(
            batch, device, chain_dict, None, None, None, None, None, ca_only=False
        )
        # tied_featurize returns 20 values. Unpacked by ABSOLUTE INDEX with
        # assertions rather than by star-unpacking and counting, because
        # counting is what went wrong: the planning note recorded residue_idx
        # as "index 11 of the tail", which is pssm_log_odds_all. Feeding that
        # in raises deep inside gather_edges with a dimension mismatch, far
        # from the actual mistake.
        #
        # The real order, from protein_mpnn_utils.py:
        #   0 X_out  1 S  2 mask  3 lengths  4 chain_M  5 chain_encoding_all
        #   6 letter_list_list  7 visible_list_list  8 masked_list_list
        #   9 masked_chain_length_list_list  10 chain_M_pos  11 omit_AA_mask
        #   12 residue_idx  13 dihedral_mask  ...  19 tied_beta
        if len(featurized) != _TIED_FEATURIZE_ARITY:
            raise ValueError(
                f"tied_featurize returned {len(featurized)} values, expected "
                f"{_TIED_FEATURIZE_ARITY}. The vendored ProteinMPNN is pinned "
                f"at {MPNN_PIN}; if it changed, re-derive these indices from "
                f"its return statement rather than guessing."
            )
        X, S, mask, lengths, chain_M, chain_encoding_all = featurized[:6]
        residue_idx = featurized[_IDX_RESIDUE_IDX]

        if residue_idx.dim() != 2 or residue_idx.shape[:2] != S.shape[:2]:
            raise ValueError(
                f"residue_idx has shape {tuple(residue_idx.shape)}, expected "
                f"{tuple(S.shape[:2])}. Wrong element of the tied_featurize "
                f"tuple -- it must be index {_IDX_RESIDUE_IDX}."
            )

        with torch.no_grad():
            log_p = self._model.unconditional_probs(
                X, mask, residue_idx, chain_encoding_all
            )

        if device == "cuda":
            torch.cuda.synchronize()
        elapsed = time.perf_counter() - t0

        author_nums: tuple[int, ...] = ()
        try:
            from plastivore.registry.structures import parse_pdb_chain

            author_nums = tuple(
                r.author_num for r in parse_pdb_chain(pdb_path, chain)
            )
        except Exception:  # pragma: no cover - annotation only
            author_nums = ()

        return MPNNResult(
            log_p=log_p.detach().cpu().numpy(),
            sequence_indices=S.detach().cpu().numpy()[0],
            mask=mask.detach().cpu().numpy()[0],
            author_nums=author_nums,
            model_id=MODEL_IDS["mpnn"],
            checkpoint_pin=MPNN_PIN,
            k_neighbors=int(self._k_neighbors or 0),
            augment_eps=AUGMENT_EPS,
            device=device or "cpu",
            duration_s=elapsed,
            meta={
                "mode": "unconditional",
                "alphabet": MPNN_ALPHABET,
                "chain": chain,
            },
        )
