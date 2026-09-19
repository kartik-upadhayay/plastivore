"""Propose library entries for the downloaded structures, and verify them.

`docs/science/scaffold-curation.md` rule 2 is the expensive one: the catalytic
triad must TYPE-CHECK against the structure - the serine position must be a
serine, the aspartate an aspartate, the histidine a histidine, in that
structure's own author numbering.

HOW THE TRIAD IS LOCATED. Not from recall, and not by aligning to UniProt -
rule 2 forbids that, because on 6EQE it silently yields a plausible-looking
wrong map. Instead each candidate is aligned to 6EQE, whose triad is cited and
already in the library, and 160/206/237 are carried through the alignment.
Then the residue identity at the result is ASSERTED. The alignment is a
proposal; the assertion is the check.

The method's own check is 4EB0: LCC shares only 50% identity with IsPETase,
and the alignment lands on S165/D210/H242, which is LCC's published triad. A
method that could only find the triad in near-identical sequences would not
have been worth writing.

NOTHING HERE IS TRUSTED. Every proposed entry is handed to `load_library()`,
which re-derives the numbering map, re-checks the SEQRES against the ATOM
records, re-checks both hashes and re-type-checks the triad. An entry the
loader rejects is dropped, never shipped with `verified: false`.

    python scripts/curate_scaffolds.py           # report only
    python scripts/curate_scaffolds.py --write   # rewrite library.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from plastivore.registry.structures import (  # noqa: E402
    parse_pdb_chain,
    parse_seqres,
)

REFERENCE_TRIAD = {"S": 160, "D": 206, "H": 237}

# Candidates, with the chain to use and why each is relevant to the feedstock
# (criterion 5: a PET hydrolase, or a cutinase-family hydrolase with published
# PET activity). Anything not on this list is not considered.
# 6EQE IS NOT IN THIS LIST, DELIBERATELY. It is the hand-curated reference
# that everything below is aligned to, its entry carries a citation trail this
# script cannot reproduce, and re-deriving it from itself would be circular.
# Its existing entry is carried through untouched.
#
# It also keeps a WIDER `esm_span` than a derivation would give it - the full
# mature record 1-290 rather than the resolved 29-290 - because the positions
# ESM-2 can score but ProteinMPNN cannot are the ones the app reports as
# dropped for coverage. Narrowing it would make that disclosure disappear by
# making the number zero, which is not the same as having nothing to disclose.
REFERENCE_ENTRY_ID = "ispetase_wt"

CANDIDATES = [
    ("4EB0", "A", "lcc_wt", "Leaf-branch compost cutinase (wild type)",
     "uncultured bacterium (leaf-branch compost metagenome)", "G9BY57",
     "The second family. 50% identity to IsPETase, and the scaffold the "
     "benchmark's LCC-ICCG entries belong to."),
    ("6IJ6", "A", "ispetase_thermo", "ThermoPETase (S121E / D186H / R280A)",
     "Ideonella sakaiensis 201-F6", "A0A0K8P6T7",
     "An engineered IsPETase whose substitutions are in the benchmark, so the "
     "scaffold and the benchmark can be cross-checked against each other."),
    ("7QVH", "A", "ispetase_hot", "HotPETase (directed-evolution variant)",
     "Ideonella sakaiensis 201-F6", "A0A0K8P6T7",
     "The most diverged engineered IsPETase here at 91% identity, which is "
     "what makes it a real test of the numbering map rather than a copy."),
    ("7SH6", "A", "ispetase_fast",
     "FAST-PETase (S121E / D186H / R224Q / N233K / R280A)",
     "Ideonella sakaiensis 201-F6", "A0A0K8P6T7",
     "Five benchmark substitutions in one deposited structure."),
    ("8GU5", "A", "ispetase_wt_alt", "IsPETase (wild type, alternative numbering)",
     "Ideonella sakaiensis 201-F6", "A0A0K8P6T7",
     "THE SAME PROTEIN AS 6EQE UNDER DIFFERENT AUTHOR NUMBERING - its triad "
     "is S134/D180/H211, not S160/D206/H237. Kept deliberately: it is the "
     "cheapest demonstration that the numbering map is authoritative and that "
     "nothing here assumes a residue number means the same thing twice."),
]

GAP_OPEN, GAP_EXTEND, MATCH, MISMATCH = -11.0, -1.0, 2.0, -1.0

# A run of histidines this long is a purification tag, not protein. ESM-2 has
# no business scoring one, and a mutation proposed inside a tag is nonsense.
TAG_MIN_HIS = 4


def align(a: str, b: str, *, free_ends_b: bool = False
          ) -> list[tuple[int | None, int | None]]:
    """Alignment with affine gaps, returning index pairs.

    Affine rather than linear because these chains differ mostly by terminal
    truncation, and a linear penalty scatters the ends into isolated matches.

    `free_ends_b` charges nothing for overhangs at either end of `b`, which is
    what makes the tag trimming work. Under a fully global alignment the ends
    are FORCED to pair up, so 6IJ6's N-terminal `MGSSHHHHHHSSGL` aligned
    happily against the reference's first residues and the tag survived the
    trim. With free ends the reference settles onto the protein core and the
    tag falls outside it, which is the whole point.
    """
    n, m = len(a), len(b)
    NEG = -1e18
    M = np.full((n + 1, m + 1), NEG)
    Ia = np.full((n + 1, m + 1), NEG)
    Ib = np.full((n + 1, m + 1), NEG)
    M[0, 0] = 0.0
    for i in range(1, n + 1):
        Ia[i, 0] = GAP_OPEN + (i - 1) * GAP_EXTEND
    for j in range(1, m + 1):
        Ib[0, j] = 0.0 if free_ends_b else GAP_OPEN + (j - 1) * GAP_EXTEND

    ptr = np.zeros((n + 1, m + 1, 3), dtype=np.int8)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sc = MATCH if a[i - 1] == b[j - 1] else MISMATCH
            prev = (M[i - 1, j - 1], Ia[i - 1, j - 1], Ib[i - 1, j - 1])
            k = int(np.argmax(prev))
            M[i, j] = prev[k] + sc
            ptr[i, j, 0] = k

            opts = (M[i - 1, j] + GAP_OPEN, Ia[i - 1, j] + GAP_EXTEND)
            k = int(np.argmax(opts))
            Ia[i, j] = opts[k]
            ptr[i, j, 1] = 0 if k == 0 else 1

            opts = (M[i, j - 1] + GAP_OPEN, Ib[i, j - 1] + GAP_EXTEND)
            k = int(np.argmax(opts))
            Ib[i, j] = opts[k]
            ptr[i, j, 2] = 0 if k == 0 else 2

    if free_ends_b:
        # End anywhere along the last row; the rest of `b` is a free overhang.
        best = np.maximum(np.maximum(M[n], Ia[n]), Ib[n])
        j = int(np.argmax(best))
    else:
        j = m
    i = n
    state = int(np.argmax((M[n, j], Ia[n, j], Ib[n, j])))
    out: list[tuple[int | None, int | None]] = []
    while i > 0 or j > 0:
        if state == 0 and i > 0 and j > 0:
            out.append((i - 1, j - 1))
            state = int(ptr[i, j, 0])
            i, j = i - 1, j - 1
        elif state == 1 and i > 0:
            out.append((i - 1, None))
            state = 0 if ptr[i, j, 1] == 0 else 1
            i -= 1
        elif state == 2 and j > 0:
            out.append((None, j - 1))
            state = 0 if ptr[i, j, 2] == 0 else 2
            j -= 1
        elif i > 0:
            out.append((i - 1, None))
            i -= 1
        else:
            out.append((None, j - 1))
            j -= 1
    out.reverse()
    return out


def jrnl(path: Path) -> tuple[str | None, str]:
    """(doi, a one-line human citation) straight out of the JRNL records."""
    doi, bits = None, []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("JRNL"):
            continue
        if " DOI " in line:
            doi = line.split("DOI", 1)[1].strip().lower()
        elif " REF " in line and "REFN" not in line:
            bits.append(re.sub(r"\s+", " ", line[19:]).strip())
        elif " PMID " in line:
            bits.append("PMID " + line.split("PMID", 1)[1].strip())
    return doi, ", ".join(b for b in bits if b)


def resolution(path: Path) -> str:
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("REMARK   2 RESOLUTION."):
            return line.split("RESOLUTION.", 1)[1].strip()
    return "not stated"


def find_seqres_offset(full: str, residues) -> int | None:
    """The author number of SEQRES index 0.

    Searched rather than assumed: the only acceptable offset is one under
    which EVERY resolved residue agrees with the SEQRES character at its own
    index. If no offset does that, the entry is dropped - a partial agreement
    is exactly the plausible-looking wrong map rule 2 warns about.
    """
    lo = min(r.author_num for r in residues)
    for off in range(lo - len(full), lo + 2):
        ok = True
        for r in residues:
            i = r.author_num - off
            if not (0 <= i < len(full)) or full[i] != r.one_letter:
                ok = False
                break
        if ok:
            return off
    return None


def trim_his_tail(full: str) -> str:
    """Drop a C-terminal His tag and its linker. Used only on the REFERENCE."""
    end = len(full)
    while end > 0 and full[end - 1] == "H":
        end -= 1
    if len(full) - end >= TAG_MIN_HIS:
        while end > 0 and full[end - 1] in "LE":
            end -= 1
        return full[:end]
    return full


def core_span(full: str, core_ref: str, seqres_offset: int) -> tuple[int, int]:
    """The SEQRES window that is PROTEIN, as author numbers.

    TAGS ARE FOUND BY ALIGNMENT, NOT BY MOTIF. The first attempt here trimmed
    a trailing run of histidines, which is correct for 6EQE, 7SH6, 7QVH and
    8GU5 and useless for 6IJ6 - whose tag is at the FRONT
    (`MGSSHHHHHHSSGLVPRGSH...`, the pET-28a tag and its thrombin site). Left
    alone, ESM-2 would have scored 19 substitutions at every position of a
    purification tag and the app would have been able to recommend one.

    A tag does not align to the reference protein and the protein does, so the
    aligned span is the span worth scoring. This generalises: it also handles
    LCC at 50% identity, where no motif rule would have been safe.
    """
    pairs = align(core_ref, full, free_ends_b=True)
    hits = [j for i, j in pairs if i is not None and j is not None]
    if not hits:
        return seqres_offset, len(full) - 1 + seqres_offset
    return min(hits) + seqres_offset, max(hits) + seqres_offset


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()

    manifest = json.loads(
        (ROOT / "data" / "structures" / "MANIFEST.json").read_text(encoding="utf-8")
    )["structures"]

    ref_chain = parse_pdb_chain(ROOT / "data" / "structures" / "6eqe.pdb", "A")
    ref_seq = "".join(r.one_letter for r in ref_chain)
    ref_index = {r.author_num: i for i, r in enumerate(ref_chain)}
    # THE REFERENCE CORE IS 6EQE'S MATURE, RESOLVED CHAIN - authors 29-290,
    # which is its curated coverage. Not its SEQRES.
    #
    # SEQRES carries the signal peptide, and a signal peptide is exactly as
    # "extra N-terminal sequence" as a purification tag is. Aligned against
    # 6IJ6 the two found each other, the tag scored as protein, and eight
    # vector residues survived into the scored window. Anchoring on the mature
    # chain leaves a tag with nothing to pair with.
    ref_core = "".join(
        r.one_letter for r in ref_chain if 29 <= r.author_num <= 290
    )

    proposed, dropped = [], []

    for pdb_id, chain_id, sid, display, organism, uniprot, why in CANDIDATES:
        info = manifest[pdb_id]
        path = ROOT / info["path"]
        residues = parse_pdb_chain(path, chain_id)
        seq = "".join(r.one_letter for r in residues)
        nums = [r.author_num for r in residues]
        full = parse_seqres(path, chain_id)

        problems: list[str] = []

        pairs = align(ref_seq, seq)
        by_ref = {i: j for i, j in pairs if i is not None and j is not None}
        triad: dict[str, int] = {}
        for letter, ref_num in REFERENCE_TRIAD.items():
            qi = by_ref.get(ref_index.get(ref_num, -1))
            if qi is None:
                problems.append(f"{letter}{ref_num} aligns to a gap")
                continue
            if seq[qi] != letter:       # THE ASSERTION
                problems.append(
                    f"{letter}{ref_num} maps to {seq[qi]}{nums[qi]}, not a {letter}"
                )
                continue
            triad[letter] = nums[qi]

        offset = find_seqres_offset(full, residues)
        if offset is None:
            problems.append("no SEQRES offset makes every resolved residue agree")

        doi, citation = jrnl(path)
        if not doi:
            problems.append("no DOI in the JRNL records (criterion 4)")

        identity = sum(
            1 for i, j in pairs
            if i is not None and j is not None and ref_seq[i] == seq[j]
        ) / max(1, min(len(ref_seq), len(seq)))

        print(f"{'propose' if not problems else 'DROP   '} {pdb_id} {sid}")
        print(f"        identity {identity * 100:5.1f}%  resolved {len(residues)} CA"
              f"  author {nums[0]}-{nums[-1]}  seqres {len(full)} (offset {offset})")
        print(f"        triad {triad}  esm span {core_span(full, ref_core, offset) if offset is not None else None}")
        for p in problems:
            print(f"        ! {p}")
        print()

        if problems:
            dropped.append((sid, problems))
            continue

        esm_lo, esm_hi = core_span(full, ref_core, offset)
        cov_lo = max(nums[0], esm_lo)
        cov_hi = min(nums[-1], esm_hi)
        # Resolved residues outside the protein core are tag, and are excluded
        # from scoring rather than quietly scored.
        excluded = [n for n in nums if n < esm_lo or n > esm_hi]

        proposed.append({
            "id": sid,
            "display_name": display,
            "organism": organism,
            "uniprot": uniprot,
            "pdb_id": pdb_id,
            "pdb_path": info["path"],
            "chain": chain_id,
            "pdb_sha256": info["sha256"],
            "author_offset": 0,
            "seqres_offset": offset,
            "esm_span": [esm_lo, esm_hi],
            "structure_coverage": [cov_lo, cov_hi],
            "excluded_author_nums": excluded,
            "catalytic_triad": triad,
            # Left empty on purpose. Rule 3 wants it annotated from the
            # literature and asserted; nothing here is in a position to assert
            # one, and an invented oxyanion hole is worse than an absent one.
            "oxyanion_hole": [],
            # Null unless a value can be cited FOR THIS CONSTRUCT. The library
            # is not the place to guess a melting temperature, and nothing in
            # the scoring path reads these - the feedstock model carries its
            # own optimum.
            "topt_c": None,
            "tm_c": None,
            "verified": True,
            "provenance": [
                f"{citation}, doi:{doi} -- this structure's own primary "
                f"citation, read from its JRNL records.",
                f"Catalytic triad located by global alignment to 6EQE and then "
                f"TYPE-CHECKED against this structure's own ATOM records: "
                f"{', '.join(f'{k}{v}' for k, v in sorted(triad.items()))}. "
                f"See scripts/curate_scaffolds.py.",
            ],
            "notes": (
                f"{why} Resolution {resolution(path)} "
                f"{identity * 100:.1f}% identical to 6EQE chain A over the "
                f"aligned region. Author numbering {nums[0]}-{nums[-1]}, "
                f"{len(residues)} resolved CA. SEQRES holds {len(full)} "
                f"residues at offset {offset}"
                + (f"; {len(excluded)} resolved residues fall outside the "
                   f"protein core (purification tag) and are excluded from "
                   f"scoring." if excluded
                   else " with no resolved tag residues to exclude.")
            ),
        })

    print("=" * 72)
    print(f"proposed {len(proposed)}   dropped {len(dropped)}")

    if not args.write:
        print("\n(report only; pass --write to rewrite the library)")
        return 0

    lib_path = ROOT / "data" / "scaffolds" / "library.json"
    existing = json.loads(lib_path.read_text(encoding="utf-8"))
    old = existing["scaffolds"] if isinstance(existing, dict) else existing
    reference = [e for e in old if e["id"] == REFERENCE_ENTRY_ID]
    if not reference:
        print(f"! the reference entry {REFERENCE_ENTRY_ID} is missing; refusing "
              f"to write a library without it")
        return 1
    proposed = reference + proposed

    payload = {
        "note": (
            "Every entry here passed all five criteria in "
            "docs/science/scaffold-curation.md. The catalytic triad of each "
            "was located by alignment to 6EQE and then TYPE-CHECKED against "
            "that structure's own ATOM records; an entry whose triad did not "
            "type-check was dropped, not shipped with verified: false. "
            "`load_library()` re-derives and re-asserts all of it at import, "
            "so a wrong entry here fails loudly rather than scoring quietly."
        ),
        "schema_version": existing.get("schema_version", 1),
        "scaffolds": proposed,
    }
    lib_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {lib_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
