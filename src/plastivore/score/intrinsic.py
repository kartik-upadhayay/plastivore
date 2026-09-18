"""Layer A intrinsics: the ONLY module allowed to touch the cache.

Everything here is a pure function of *(sequence, structure, model weights,
model parameters)* and nothing else. No argument in this module is
judge-adjustable, which is exactly why these values may be cached at all.

Anything downstream of a `FeedstockSpec` belongs in Layer B, is recomputed
every request, and is never memoised. `@cached` and `CacheStore.put()` both
raise `CachePollutionError` if a feedstock value reaches them, so the rule is
enforced rather than merely documented.

The cache keys below include every input that changes the value: the sequence
or structure hash, the model identifier, and the model parameters that affect
output -- `augment_eps`, `k_neighbors`, dtype. Plus the scorer's version
string, from `SCORER_VERSIONS`. A dependency missing from a key means the
cache lies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from plastivore import hashing
from plastivore.cache.store import CacheStore, cached
from plastivore.models.device import DeviceChoice, choose_device
from plastivore.models.esm import CANONICAL_AA, ESM2Scanner, ScanResult
from plastivore.models.mpnn import AUGMENT_EPS, MPNN_ALPHABET, MPNNScorer
from plastivore.registry import scaffolds
from plastivore.registry.structures import geometry as compute_geometry
from plastivore.version import MODEL_IDS

#: Row order of the cached geometry block.
GEOMETRY_ROWS = (
    "author_num",
    "n_neighbors_8",
    "n_neighbors_10",
    "burial",
    "centroid_distance_A",
    "min_triad_distance_A",
)


@dataclass
class IntrinsicScorer:
    """Layer A access for one process.

    Models are loaded lazily and kept resident, so a slider move touches no
    model at all: Layer A is already in memory and only Layer B recomputes.
    """

    store: CacheStore | None = None
    _esm: ESM2Scanner | None = None
    _mpnn: MPNNScorer | None = None
    _last_esm: ScanResult | None = None

    def __post_init__(self) -> None:
        if self.store is None:
            self.store = CacheStore()
        if self._esm is None:
            self._esm = ESM2Scanner()
        if self._mpnn is None:
            self._mpnn = MPNNScorer()

    # ------------------------------------------------------------------
    # ESM-2 masked marginals
    # ------------------------------------------------------------------

    def esm_log_probs(
        self,
        scaffold_id: str,
        *,
        choice: DeviceChoice | None = None,
        progress: Any = None,
    ) -> np.ndarray:
        """(L, 20) masked-marginal log-probabilities over the ESM span.

        For IsPETase that is 290 positions -- the UniProt record read from
        SEQRES, never fetched and never aligned.
        """
        s = scaffolds.get(scaffold_id)
        choice = choice or choose_device()
        seq = s.esm_sequence

        @cached(
            "esm2_masked_marginal",
            store=self.store,
            exclude=frozenset({"sequence", "progress"}),
        )
        def _run(
            *,
            sequence: str,
            sequence_sha256: str,
            model_id: str,
            dtype: str,
            progress: Any,
        ) -> np.ndarray:
            res = self._esm.scan(sequence, choice=choice, progress=progress)
            self._last_esm = res
            return res.log_probs

        return _run(
            sequence=seq,
            sequence_sha256=hashing.sequence_sha256(seq),
            model_id=MODEL_IDS["esm2"],
            # dtype changes the numbers, so it changes the key.
            dtype=choice.dtype,
            progress=progress,
        )

    @property
    def last_esm_scan(self) -> ScanResult | None:
        """The most recent live scan, for provenance. None on a cache hit."""
        return self._last_esm

    # ------------------------------------------------------------------
    # ProteinMPNN unconditional probabilities
    # ------------------------------------------------------------------

    def mpnn_log_probs(
        self, scaffold_id: str, *, choice: DeviceChoice | None = None
    ) -> np.ndarray:
        """(L, 21) unconditional log-probabilities over the RESOLVED residues.

        265 positions for 6EQE, against ESM's 290. That asymmetry is real and
        is why the Pareto front intersects coverage and reports what it drops.
        """
        s = scaffolds.get(scaffold_id)

        @cached("mpnn_unconditional", store=self.store, exclude=frozenset({"pdb_path"}))
        def _run(
            *,
            pdb_path: str,
            structure_sha256: str,
            chain: str,
            model_id: str,
            mode: str,
            augment_eps: float,
        ) -> np.ndarray:
            res = self._mpnn.score_structure(pdb_path, chain, choice=choice)
            # k_neighbors comes from the checkpoint, so it is a property of
            # model_id rather than a free parameter; recorded for provenance.
            return res.log_probs_2d()

        return _run(
            pdb_path=str(s.scaffold.pdb_path),
            structure_sha256=s.scaffold.pdb_sha256,
            chain=s.scaffold.chain,
            model_id=MODEL_IDS["mpnn"],
            mode="unconditional",
            augment_eps=AUGMENT_EPS,
        )

    # ------------------------------------------------------------------
    # Structural geometry
    # ------------------------------------------------------------------

    def geometry_block(self, scaffold_id: str) -> np.ndarray:
        """(6, L) block of structural descriptors; rows are GEOMETRY_ROWS."""
        s = scaffolds.get(scaffold_id)

        @cached("geometry", store=self.store)
        def _run(*, structure_sha256: str, chain: str) -> np.ndarray:
            g = compute_geometry(s.numbering)
            return np.vstack(
                [
                    np.asarray(g.author_nums, dtype=np.float64),
                    g.n_neighbors_8.astype(np.float64),
                    g.n_neighbors_10.astype(np.float64),
                    g.burial.astype(np.float64),
                    g.centroid_distance_A.astype(np.float64),
                    g.min_triad_distance_A.astype(np.float64),
                ]
            )

        return _run(structure_sha256=s.scaffold.pdb_sha256, chain=s.scaffold.chain)

    def geometry_for(self, scaffold_id: str, author_num: int) -> dict[str, float]:
        block = self.geometry_block(scaffold_id)
        nums = block[0].astype(int).tolist()
        i = nums.index(author_num)
        return {name: float(block[r, i]) for r, name in enumerate(GEOMETRY_ROWS)}

    # ------------------------------------------------------------------
    # Per-mutation scores, still Layer A
    # ------------------------------------------------------------------

    def esm_mutation_score(
        self, scaffold_id: str, author_num: int, mutant: str
    ) -> float:
        """log P(mutant) - log P(wild type), masked marginal."""
        s = scaffolds.get(scaffold_id)
        lp = self.esm_log_probs(scaffold_id)
        i = s.esm_index(author_num)
        wt = s.esm_sequence[i]
        return float(
            lp[i, CANONICAL_AA.index(mutant)] - lp[i, CANONICAL_AA.index(wt)]
        )

    def mpnn_mutation_score(
        self, scaffold_id: str, author_num: int, mutant: str
    ) -> float:
        """log P(mutant) - log P(wild type), given the backbone.

        DESIGNABILITY GIVEN STRUCTURE, not catalytic activity. A proxy, and
        called one everywhere it appears.
        """
        s = scaffolds.get(scaffold_id)
        lp = self.mpnn_log_probs(scaffold_id)
        i = s.numbering.index_of(author_num)
        wt = s.numbering.residues[i].one_letter
        return float(
            lp[i, MPNN_ALPHABET.index(mutant)] - lp[i, MPNN_ALPHABET.index(wt)]
        )

    def covered_positions(self, scaffold_id: str) -> dict[str, set[int]]:
        """Which author positions each objective can actually score.

        The intersection of these is what the Pareto front is computed over,
        and the difference is what gets reported as dropped for coverage.
        """
        s = scaffolds.get(scaffold_id)
        lo, hi = s.esm_span
        return {
            "esm2_masked_marginal": set(range(lo, hi + 1)),
            "mpnn_unconditional": {
                r.author_num
                for r in s.numbering.residues
                if r.author_num not in s.numbering.excluded_author_nums
            },
        }
