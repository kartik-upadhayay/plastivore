"""The scaffold library.

Validation happens at LOAD TIME, not lazily, so a bad entry fails at startup
rather than mid-demo.

    An entry that cannot be verified is DROPPED, not shipped with
    `verified: false`.

A missing scaffold is an absence anyone can see. An unverified one produces
plausible garbage that nobody can see, which is strictly worse. See
docs/science/scaffold-curation.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from plastivore import hashing
from plastivore.config import PATHS
from plastivore.errors import (
    NumberingMismatch,
    ScaffoldNotVerified,
    StructureCoverageError,
)
from plastivore.registry.structures import (
    NumberingMap,
    assert_seqres_consistent,
    build_numbering_map,
    parse_pdb_chain,
    parse_seqres,
)
from plastivore.types import Scaffold

REQUIRED_KEYS = {
    "id", "display_name", "organism", "uniprot", "author_offset",
    "pdb_id", "pdb_path", "chain", "pdb_sha256", "structure_coverage",
    "excluded_author_nums", "catalytic_triad", "oxyanion_hole",
    "topt_c", "tm_c", "provenance", "verified",
    "seqres_offset", "esm_span",
}


@dataclass(frozen=True)
class LoadedScaffold:
    """A scaffold whose numbering map has been asserted against its structure.

    Two sequences, for two models, covering different numbers of positions:

      `full_sequence` -- every residue in the crystallised construct, from
        SEQRES. For 6EQE that is 298, including the `LEHHHHHH` tag.

      `esm_sequence` -- the span ESM-2 scores, `esm_span` in author numbering.
        For IsPETase that is 1-290, the UniProt record: 290 positions, which
        is where the dry run's 5,510 single mutants (290 x 19) come from.
        The tag is excluded; scoring an expression tag would be meaningless.

      `numbering.sequence` -- the 265 residues with resolved coordinates,
        which is all ProteinMPNN can see.

    290 against 265 is exactly the coverage asymmetry the Pareto front has to
    handle by intersecting, and by reporting how many candidates it dropped.
    """

    scaffold: Scaffold
    numbering: NumberingMap
    full_sequence: str
    esm_sequence: str
    esm_span: tuple[int, int]
    seqres_offset: int

    @property
    def id(self) -> str:
        return self.scaffold.id

    def esm_index(self, author_num: int) -> int:
        """Index into `esm_sequence` for an author residue number."""
        lo, hi = self.esm_span
        if not lo <= author_num <= hi:
            raise StructureCoverageError(
                scaffold=self.id, positions=[author_num], coverage=self.esm_span
            )
        return author_num - lo

    def esm_author_num(self, index: int) -> int:
        """The inverse: author residue number for an `esm_sequence` index."""
        return index + self.esm_span[0]


def _validate_entry(raw: dict) -> None:
    missing = REQUIRED_KEYS - set(raw)
    if missing:
        raise ScaffoldNotVerified(
            scaffold=raw.get("id", "<no id>"),
            reason=f"missing required field(s): {sorted(missing)}",
        )
    if not raw.get("provenance"):
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason="no citation. An entry without one is not an entry (curation rule 4)",
        )
    if not raw.get("catalytic_triad"):
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason=(
                "no annotated catalytic triad. Without it score/active_site.py "
                "cannot veto, and a pipeline that can propose mutating a "
                "catalytic serine is not shippable (curation rule 3)"
            ),
        )
    if not raw.get("verified"):
        # The dropping rule, enforced literally. There is no partial
        # admission: a library may not contain an entry marked unverified,
        # because such an entry produces plausible garbage rather than an
        # error. The loader then RE-PROVES it below rather than taking this
        # field's word for it.
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason=(
                "entry is marked verified: false. An entry that cannot be "
                "verified is dropped, not shipped with verified: false "
                "(docs/science/scaffold-curation.md)"
            ),
        )


def _load_one(raw: dict, root: Path) -> LoadedScaffold:
    _validate_entry(raw)

    pdb_path = root / raw["pdb_path"]
    if not pdb_path.exists():
        raise ScaffoldNotVerified(
            scaffold=raw["id"], reason=f"structure file not found: {pdb_path}"
        )

    # A re-downloaded PDB is NOT assumed identical to the one curated against.
    actual = hashing.sha256_file(pdb_path)
    if actual != raw["pdb_sha256"]:
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason=(
                f"structure file hash mismatch.\n"
                f"    recorded: {raw['pdb_sha256']}\n"
                f"    actual:   {actual}\n"
                f"  pdb_sha256 is part of the Layer A cache key, so this must "
                f"be resolved deliberately, never silently."
            ),
        )

    residues = parse_pdb_chain(pdb_path, raw["chain"])

    # Third independent numbering check, and the source of the full-length
    # sequence ESM-2 scores -- read from the file, never fetched, never aligned.
    full_sequence = parse_seqres(pdb_path, raw["chain"])
    seqres_offset = int(raw["seqres_offset"])
    try:
        assert_seqres_consistent(
            full_sequence,
            residues,
            scaffold_id=raw["id"],
            seqres_offset=seqres_offset,
        )
    except NumberingMismatch as exc:
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason=f"SEQRES disagrees with the ATOM records:\n{exc}",
        ) from exc

    esm_lo, esm_hi = (int(x) for x in raw["esm_span"])
    esm_sequence = full_sequence[
        esm_lo - seqres_offset : esm_hi - seqres_offset + 1
    ]
    if len(esm_sequence) != esm_hi - esm_lo + 1:
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason=(
                f"esm_span {raw['esm_span']} does not fit inside SEQRES "
                f"(length {len(full_sequence)}, offset {seqres_offset})"
            ),
        )

    try:
        nmap = build_numbering_map(
            residues,
            scaffold_id=raw["id"],
            expected_sequence=raw.get("sequence"),
            triad=raw["catalytic_triad"],
            excluded_author_nums=tuple(raw["excluded_author_nums"]),
            author_offset=int(raw["author_offset"]),
            coverage=tuple(raw["structure_coverage"]),
        )
    except NumberingMismatch as exc:
        # Do not degrade to verified: false. Drop it.
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason=f"numbering map failed to assert:\n{exc}",
        ) from exc

    sequence = nmap.sequence
    seq_hash = hashing.sha256_bytes(sequence.encode("ascii"))
    if raw.get("sequence_sha256") and raw["sequence_sha256"] != seq_hash:
        raise ScaffoldNotVerified(
            scaffold=raw["id"],
            reason=(
                f"sequence hash mismatch: recorded {raw['sequence_sha256']}, "
                f"parsed {seq_hash}"
            ),
        )

    scaffold = Scaffold(
        id=raw["id"],
        display_name=raw["display_name"],
        organism=raw["organism"],
        uniprot=raw["uniprot"],
        sequence=sequence,
        sequence_sha256=seq_hash,
        author_offset=int(raw["author_offset"]),
        pdb_id=raw["pdb_id"],
        pdb_path=raw["pdb_path"],
        chain=raw["chain"],
        pdb_sha256=raw["pdb_sha256"],
        structure_coverage=tuple(raw["structure_coverage"]),
        excluded_author_nums=tuple(raw["excluded_author_nums"]),
        catalytic_triad=dict(raw["catalytic_triad"]),
        oxyanion_hole=tuple(raw["oxyanion_hole"]),
        topt_c=raw["topt_c"],
        tm_c=raw["tm_c"],
        provenance=tuple(raw["provenance"]),
        verified=True,  # it got here, so the map asserted
        notes=raw.get("notes", ""),
    )
    return LoadedScaffold(
        scaffold=scaffold,
        numbering=nmap,
        full_sequence=full_sequence,
        esm_sequence=esm_sequence,
        esm_span=(esm_lo, esm_hi),
        seqres_offset=seqres_offset,
    )


@lru_cache(maxsize=1)
def load_library(path: Path | None = None) -> dict[str, LoadedScaffold]:
    """Load and assert every scaffold. Raises on the first bad entry."""
    lib_path = path or PATHS.scaffold_library
    if not lib_path.exists():
        raise FileNotFoundError(
            f"scaffold library not found at {lib_path}. "
            f"Phase 1 ships IsPETase only; the library grows in Phase 8."
        )
    raw = json.loads(lib_path.read_text(encoding="utf-8"))
    entries = raw["scaffolds"] if isinstance(raw, dict) else raw

    loaded: dict[str, LoadedScaffold] = {}
    for entry in entries:
        ls = _load_one(entry, PATHS.root)
        if ls.id in loaded:
            raise ScaffoldNotVerified(
                scaffold=ls.id, reason="duplicate scaffold id in the library"
            )
        loaded[ls.id] = ls
    return loaded


def get(scaffold_id: str) -> LoadedScaffold:
    lib = load_library()
    try:
        return lib[scaffold_id]
    except KeyError:
        raise KeyError(
            f"no scaffold {scaffold_id!r}. Available: {sorted(lib)}"
        ) from None


def ids() -> list[str]:
    return sorted(load_library())
