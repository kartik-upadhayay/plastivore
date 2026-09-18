"""Structure parsing, numbering maps and geometry.

STDLIB + NUMPY ONLY. No DSSP, no external structural tooling.

THE STRUCTURE FILE IS THE SOLE AUTHORITY ON RESIDUE NUMBERING.

Never infer the mapping by aligning to a UniProt record. Aligning 6EQE to its
UniProt record was measured to yield 10.6% identity and a plausible-looking
wrong map, silently, because 6EQE carries a C-terminal LEH tag remnant and is
therefore not a contiguous window of the UniProt sequence.

An off-by-one here does not crash. It produces a complete, well-formed,
confidently presented set of results that is wrong -- including the validation
gate, which would report a number that means nothing. This is the
highest-consequence silent failure in the project, so this module fails loudly
instead: `build_numbering_map` raises `NumberingMismatch` naming EVERY
disagreeing position.

See docs/architecture/06-decisions/ADR-001-numbering-authority.md and D-005.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

from plastivore.errors import NumberingMismatch, StructureCoverageError
from plastivore.types import Numbering, Residue

THREE_TO_ONE: dict[str, str] = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C",
    "GLN": "Q", "GLU": "E", "GLY": "G", "HIS": "H", "ILE": "I",
    "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P",
    "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}

#: Standard three-letter code expected for each catalytic triad role.
TRIAD_EXPECTED = {"S": "S", "D": "D", "H": "H"}


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------


def parse_seqres(path: str | Path, chain: str = "A") -> str:
    """The full construct sequence from SEQRES records, one-letter.

    SEQRES lists every residue in the crystallised construct, including those
    with no resolved coordinates and any expression tag. For 6EQE chain A that
    is 298 residues: 1-290 are the UniProt record and 291-298 are `LEHHHHHH`.

    This is how the project gets a full-length sequence for ESM-2 WITHOUT
    touching the network and WITHOUT aligning anything. The dry run fetched it
    from UniProt over HTTP; the same sequence is already in the file.
    """
    out: list[str] = []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if line[:6] != "SEQRES":
            continue
        if len(line) < 20 or line[11] != chain:
            continue
        out.extend(THREE_TO_ONE.get(t, "X") for t in line[19:].split())
    if not out:
        raise ValueError(f"no SEQRES records for chain {chain!r} in {path}")
    return "".join(out)


def assert_seqres_consistent(
    seqres: str,
    residues: Sequence[Residue],
    *,
    scaffold_id: str,
    seqres_offset: int,
) -> None:
    """Assert SEQRES agrees with the ATOM records, at a DECLARED offset.

    `author_num = seqres_index + seqres_offset`, where the index is 0-based.
    For 6EQE the offset is 1; for a structure whose numbering starts at 36 it
    would be 36. It is DECLARED per scaffold and asserted here, never inferred
    -- inferring it would mean searching for the best alignment, which is the
    one operation this module refuses to perform.

    A third independent check, free, on top of the sequence comparison and the
    triad type-check.
    """
    disagreements: list[tuple[int, str, str]] = []
    for r in residues:
        idx = r.author_num - seqres_offset
        if not (0 <= idx < len(seqres)):
            disagreements.append((r.author_num, "<within SEQRES>", "<out of range>"))
            continue
        if seqres[idx] != r.one_letter:
            disagreements.append((r.author_num, seqres[idx], r.one_letter))

    if disagreements:
        raise NumberingMismatch(
            scaffold=scaffold_id,
            disagreements=disagreements,
            context=(
                f"  SEQRES disagrees with the ATOM records at "
                f"seqres_offset={seqres_offset}.\n"
                f"  author_num = seqres_index + seqres_offset, 0-based index.\n"
                f"  Do not search for an offset that fits -- that is alignment, "
                f"and alignment is how a plausible-looking wrong map gets built."
            ),
        )


def parse_pdb_chain(path: str | Path, chain: str = "A") -> list[Residue]:
    """Parse one chain's CA atoms, keeping AUTHOR residue numbers.

    Only `ATOM` records; `HETATM` is skipped, so ligands and waters cannot
    enter the sequence. Only the first `MODEL` is read. Alternate locations
    other than blank or "A" are skipped.

    INSERTION CODES ARE PRESERVED, not discarded. They are part of a residue's
    identity; silently dropping one would merge two residues and shift
    everything after it.
    """
    residues: list[Residue] = []
    seen: set[tuple[int, str]] = set()
    in_model = False
    saw_model = False

    text = Path(path).read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        rec = line[:6]
        if rec == "MODEL ":
            if saw_model:
                break  # second model; the first is enough
            saw_model = True
            in_model = True
            continue
        if rec == "ENDMDL":
            if in_model:
                break
            continue
        if rec != "ATOM  ":
            continue
        if len(line) < 54:
            continue
        if line[21] != chain:
            continue
        if line[12:16].strip() != "CA":
            continue
        if line[16] not in (" ", "A"):
            continue

        three = line[17:20].strip().upper()
        try:
            num = int(line[22:26])
        except ValueError:
            continue
        icode = line[26].strip()
        key = (num, icode)
        if key in seen:
            continue
        seen.add(key)

        try:
            xyz = (float(line[30:38]), float(line[38:46]), float(line[46:54]))
        except ValueError:
            continue

        residues.append(
            Residue(
                author_num=num,
                icode=icode,
                one_letter=THREE_TO_ONE.get(three, "X"),
                three_letter=three,
                ca=xyz,
            )
        )

    if not residues:
        raise ValueError(
            f"no CA atoms found for chain {chain!r} in {path}. "
            f"Check the chain identifier -- an empty parse must never be "
            f"mistaken for an empty protein."
        )
    return residues


# --------------------------------------------------------------------------
# Numbering map
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class NumberingMap:
    """The mapping between author residue numbers and sequence indices.

    This is an ORDERED LIST of (author_num, residue), not a range and not an
    offset. Gaps are real and are retained as gaps. A single integer offset is
    correct only when author numbering is contiguous, and it is contiguous in
    6EQE by coincidence -- which is exactly what makes an offset dangerous: it
    works on the scaffold used for development and fails silently on the next.
    """

    scaffold_id: str
    residues: tuple[Residue, ...]
    sequence: str
    coverage: tuple[int, int]
    excluded_author_nums: tuple[int, ...]
    author_offset: int
    triad: dict[str, int]

    @property
    def author_nums(self) -> tuple[int, ...]:
        return tuple(r.author_num for r in self.residues)

    @property
    def internal_gaps(self) -> tuple[int, ...]:
        present = set(self.author_nums)
        lo, hi = min(present), max(present)
        return tuple(n for n in range(lo, hi + 1) if n not in present)

    def index_of(self, author_num: int, icode: str = "") -> int:
        for i, r in enumerate(self.residues):
            if r.author_num == author_num and r.icode == icode:
                return i
        raise StructureCoverageError(
            scaffold=self.scaffold_id,
            positions=[author_num],
            coverage=self.coverage,
        )

    def residue_at(self, author_num: int, icode: str = "") -> Residue:
        return self.residues[self.index_of(author_num, icode)]

    def has(self, author_num: int, icode: str = "") -> bool:
        return any(
            r.author_num == author_num and r.icode == icode for r in self.residues
        )

    def to_author(self, position: int, numbering: Numbering) -> int:
        """Convert a literature position into author numbering.

        `author_num = uniprot_num + author_offset`. For 6EQE the offset is 0
        because author and UniProt numbering happen to coincide -- a property
        of that deposition, NOT a general fact. The offset is declared per
        scaffold and asserted, never assumed.
        """
        if numbering is Numbering.PDB_AUTHOR:
            return position
        return position + self.author_offset

    def in_coverage(self, author_num: int) -> bool:
        lo, hi = self.coverage
        return lo <= author_num <= hi and self.has(author_num)


def build_numbering_map(
    residues: Sequence[Residue],
    *,
    scaffold_id: str,
    expected_sequence: str | None = None,
    triad: dict[str, int] | None = None,
    excluded_author_nums: Iterable[int] = (),
    author_offset: int = 0,
    coverage: tuple[int, int] | None = None,
) -> NumberingMap:
    """Build and ASSERT the numbering map. Raises on any disagreement.

    Two independent checks, because they fail in different ways:

      1. If `expected_sequence` is given, every position must match. Catches a
         wholesale mismatch.

      2. If `triad` is given, each catalytic position must hold the right
         residue TYPE -- S160 must be a serine, D206 an aspartate, H237 a
         histidine. Three comparisons, and it catches an off-by-one
         immediately and independently of check 1.

    Both raise `NumberingMismatch` naming every disagreeing position rather
    than returning a best effort.
    """
    disagreements: list[tuple[int, str, str]] = []
    by_num: dict[int, Residue] = {}
    for r in residues:
        by_num.setdefault(r.author_num, r)

    sequence = "".join(r.one_letter for r in residues)

    # -- check 1: declared sequence -------------------------------------
    if expected_sequence is not None:
        exp = expected_sequence.strip().upper()
        if len(exp) != len(sequence):
            raise NumberingMismatch(
                scaffold=scaffold_id,
                disagreements=[(-1, f"length {len(exp)}", f"length {len(sequence)}")],
                context=(
                    f"  The declared sequence has {len(exp)} residues but the "
                    f"structure resolves {len(sequence)}.\n"
                    f"  Do not pad, trim or align to reconcile them -- that is "
                    f"how a plausible-looking wrong map gets built."
                ),
            )
        for r, expected_aa in zip(residues, exp):
            if r.one_letter != expected_aa:
                disagreements.append((r.author_num, expected_aa, r.one_letter))

    # -- check 2: catalytic triad type-check ----------------------------
    if triad:
        for role, pos in sorted(triad.items(), key=lambda kv: kv[1]):
            expected_aa = TRIAD_EXPECTED.get(role.upper(), role.upper())
            found = by_num.get(pos)
            if found is None:
                disagreements.append((pos, expected_aa, "<not resolved>"))
            elif found.one_letter != expected_aa:
                disagreements.append((pos, expected_aa, found.one_letter))

    if disagreements:
        raise NumberingMismatch(
            scaffold=scaffold_id,
            disagreements=disagreements,
            context=(
                "  The catalytic triad type-check is the cheapest tripwire "
                "there is: three comparisons that catch an off-by-one before "
                "it reaches a single score.\n"
                "  If the triad does not type-check, the numbering is wrong "
                "and every downstream number would be meaningless."
            ),
        )

    nums = sorted(by_num)
    excluded = tuple(sorted(set(excluded_author_nums)))
    if coverage is None:
        usable = [n for n in nums if n not in set(excluded)]
        coverage = (min(usable), max(usable))

    return NumberingMap(
        scaffold_id=scaffold_id,
        residues=tuple(residues),
        sequence=sequence,
        coverage=coverage,
        excluded_author_nums=excluded,
        author_offset=author_offset,
        triad=dict(triad or {}),
    )


def check_mutations(
    nmap: NumberingMap,
    mutations: Iterable[str],
    numbering: Numbering = Numbering.PDB_AUTHOR,
) -> None:
    """Assert every mutation's wild-type residue matches the structure.

    Protocol 1.4. `S160A` requires a serine at 160. A mutation whose wild-type
    residue disagrees means the numbering convention, the scaffold, or the
    entry itself is wrong -- and a guessed convention is worse than a missing
    entry, because it places mutations silently.
    """
    from plastivore.types import BenchmarkVariant

    disagreements: list[tuple[int, str, str]] = []
    for mut in mutations:
        wt, pos, _mt = BenchmarkVariant.parse_mutation(mut)
        author = nmap.to_author(pos, numbering)
        if not nmap.has(author):
            disagreements.append((author, wt, "<not resolved>"))
            continue
        found = nmap.residue_at(author).one_letter
        if found != wt:
            disagreements.append((author, wt, found))

    if disagreements:
        raise NumberingMismatch(
            scaffold=nmap.scaffold_id,
            disagreements=disagreements,
            context=(
                f"  Checked under numbering={numbering.value!r}.\n"
                f"  A mutation whose wild-type residue disagrees with the "
                f"structure is either on the wrong scaffold or in the wrong "
                f"numbering convention. Drop it; do not reinterpret it."
            ),
        )


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Geometry:
    """Per-residue structural descriptors. numpy only, no DSSP.

    `burial` is a NEIGHBOUR-COUNT PROXY, normalised to 0-1 across this
    structure. It is not solvent-accessible surface area and is never
    presented as one.
    """

    author_nums: tuple[int, ...]
    n_neighbors_8: np.ndarray
    n_neighbors_10: np.ndarray
    burial: np.ndarray
    centroid_distance_A: np.ndarray
    min_triad_distance_A: np.ndarray
    triad_distances: dict[str, np.ndarray]

    def for_author(self, author_num: int) -> dict[str, float]:
        i = self.author_nums.index(author_num)
        return {
            "n_neighbors_8": float(self.n_neighbors_8[i]),
            "n_neighbors_10": float(self.n_neighbors_10[i]),
            "burial": float(self.burial[i]),
            "centroid_distance_A": float(self.centroid_distance_A[i]),
            "min_triad_distance_A": float(self.min_triad_distance_A[i]),
        }


def geometry(nmap: NumberingMap) -> Geometry:
    """Neighbour counts at 8 and 10 A, a CA-depth proxy, and triad distances.

    All CA-based. A CA-only treatment is a real approximation and is described
    as one wherever these numbers surface.
    """
    coords = np.array([r.ca for r in nmap.residues], dtype=np.float64)
    n = coords.shape[0]

    diff = coords[:, None, :] - coords[None, :, :]
    dist_true = np.sqrt((diff * diff).sum(axis=-1))

    # Two views of the same matrix, because they answer different questions.
    # For NEIGHBOUR COUNTS a residue is not its own neighbour, so the diagonal
    # is excluded. For DISTANCE TO THE TRIAD the diagonal is a real answer:
    # a catalytic residue's distance to the catalytic triad is 0, and
    # reporting 8.2 A there -- its distance to the nearest OTHER triad member
    # -- would make a triad residue look like it sits outside the first shell.
    dist_nb = dist_true.copy()
    np.fill_diagonal(dist_nb, np.inf)

    n8 = (dist_nb <= 8.0).sum(axis=1).astype(np.int32)
    n10 = (dist_nb <= 10.0).sum(axis=1).astype(np.int32)

    span = float(n10.max() - n10.min())
    burial = (
        (n10 - n10.min()) / span if span > 0 else np.zeros(n, dtype=np.float64)
    ).astype(np.float64)

    centroid = coords.mean(axis=0)
    centroid_distance = np.sqrt(((coords - centroid) ** 2).sum(axis=1))

    triad_distances: dict[str, np.ndarray] = {}
    for role, pos in sorted(nmap.triad.items(), key=lambda kv: kv[1]):
        try:
            idx = nmap.index_of(pos)
        except StructureCoverageError:
            continue
        triad_distances[f"{role}{pos}"] = dist_true[:, idx].copy()

    if triad_distances:
        stacked = np.vstack(list(triad_distances.values()))
        min_triad = stacked.min(axis=0)
    else:
        # No annotated triad. NaN, not 0.0: "unknown" and "at the triad" are
        # different claims, and a silent 0.0 would read as the latter.
        min_triad = np.full(n, np.nan)

    return Geometry(
        author_nums=nmap.author_nums,
        n_neighbors_8=n8,
        n_neighbors_10=n10,
        burial=burial,
        centroid_distance_A=centroid_distance,
        min_triad_distance_A=min_triad,
        triad_distances=triad_distances,
    )
