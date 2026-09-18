"""Domain-specific input validation.

An error that says only "invalid input" is not doing its job: the person
reading it does not write code, and the person pasting a sequence at a demo is
usually a judge who wants to see it break.

So every rejection names the problem SPECIFICALLY:

  * a non-canonical residue is reported with its POSITION and CHARACTER;
  * a nucleotide sequence is identified as DNA or RNA rather than rejected as
    "bad protein";
  * FASTA headers are accepted, because that is what people actually paste;
  * a length outside the tested band is reported with an ESTIMATED SCAN TIME,
    so a long sequence does not look like a hang.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from plastivore.hashing import CANONICAL_AA, canonical_sequence

#: Measured on this machine: 290 positions in 7.4 s at batch 8 on an
#: RTX 5050. Used only to set expectations, never as a promise.
SECONDS_PER_POSITION = 7.4 / 290.0

#: What it costs to get the model onto the GPU when it is not already there.
#: Measured at 7.89 s on a cold page cache and 3.44 s on a warm one, so the
#: upper end is quoted.
#:
#: THIS USED TO BE LEFT OUT OF THE ESTIMATE, and the panel told a judge "about
#: 3 s" for a 129-residue sequence that then took 8.5 s. A stated expectation
#: is only worth something if it is met, so the load is quoted whenever the
#: model is not resident, and dropped the moment it is.
MODEL_LOAD_SECONDS = 8.0

#: Below this, ESM-2 has very little context and the scan is near-meaningless.
MIN_LENGTH = 20

#: Above this the scan is slow enough to warrant a warning, not a refusal.
SOFT_MAX_LENGTH = 1200

#: Above this we refuse: an 8 GiB card will not survive it.
HARD_MAX_LENGTH = 4000

#: Ambiguity and stop codes that appear in real FASTA files.
KNOWN_NON_CANONICAL = {
    "X": "unknown or any residue",
    "B": "aspartate or asparagine (ambiguous)",
    "Z": "glutamate or glutamine (ambiguous)",
    "J": "leucine or isoleucine (ambiguous)",
    "U": "selenocysteine",
    "O": "pyrrolysine",
    "*": "stop codon",
    "-": "alignment gap",
    ".": "alignment gap",
}

_NUCLEOTIDE_LETTERS = set("ACGTUN")


@dataclass
class SequenceValidation:
    ok: bool
    sequence: str
    length: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    detected: str = "protein"
    estimated_scan_seconds: float = 0.0
    model_resident: bool = False
    header: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "length": self.length,
            "errors": self.errors,
            "warnings": self.warnings,
            "detected": self.detected,
            "estimated_scan_seconds": round(self.estimated_scan_seconds, 1),
            "model_resident": self.model_resident,
            "header": self.header,
        }


def _extract_header(raw: str) -> str | None:
    for line in raw.splitlines():
        if line.lstrip().startswith(">"):
            return line.lstrip()[1:].strip() or None
    return None


def looks_like_nucleotides(seq: str) -> str | None:
    """Return 'DNA', 'RNA' or None.

    A judge pasting a gene should be TOLD it is a gene, not handed a list of
    invalid residues. Short sequences are exempt because a genuine peptide can
    easily be all-ACGT by chance.
    """
    if len(seq) < 30:
        return None
    letters = set(seq)
    if not letters <= _NUCLEOTIDE_LETTERS:
        return None
    frac = sum(1 for ch in seq if ch in _NUCLEOTIDE_LETTERS) / len(seq)
    if frac < 0.95:
        return None
    has_t, has_u = "T" in letters, "U" in letters
    if has_u and not has_t:
        return "RNA"
    return "DNA"


def validate_sequence(
    raw: str, *, model_resident: bool = False
) -> SequenceValidation:
    """Validate a pasted sequence. Never raises; reports.

    `model_resident` says whether ESM-2 is already on the GPU. It changes only
    the estimate, and it changes it honestly in both directions.
    """
    header = _extract_header(raw)
    seq = canonical_sequence(raw)
    n = len(seq)

    load = 0.0 if model_resident else MODEL_LOAD_SECONDS
    v = SequenceValidation(
        ok=False,
        sequence=seq,
        length=n,
        header=header,
        estimated_scan_seconds=n * SECONDS_PER_POSITION + load,
    )
    v.model_resident = model_resident

    if n == 0:
        v.errors.append("The sequence is empty after removing FASTA headers and whitespace.")
        return v

    nt = looks_like_nucleotides(seq)
    if nt:
        v.detected = nt
        v.errors.append(
            f"This looks like {nt}, not protein: {n} characters, all of them "
            f"nucleotide letters. PLASTIVORE scores PROTEIN sequences. "
            f"Translate it first, or paste the amino-acid sequence."
        )
        return v

    # Non-canonical residues, reported with position AND character.
    bad: list[tuple[int, str]] = [
        (i + 1, ch) for i, ch in enumerate(seq) if ch not in CANONICAL_AA
    ]
    if bad:
        shown = bad[:8]
        detail = ", ".join(
            f"{ch!r} at position {pos}"
            + (f" ({KNOWN_NON_CANONICAL[ch]})" if ch in KNOWN_NON_CANONICAL else "")
            for pos, ch in shown
        )
        more = f" and {len(bad) - len(shown)} more" if len(bad) > len(shown) else ""
        v.errors.append(
            f"{len(bad)} non-canonical residue(s): {detail}{more}. "
            f"ESM-2 scores the 20 canonical amino acids; anything else has no "
            f"substitution to rank."
        )
        return v

    if n < MIN_LENGTH:
        v.errors.append(
            f"Only {n} residues. Below about {MIN_LENGTH} the language model "
            f"has too little context for a masked-marginal scan to mean much."
        )
        return v

    if n > HARD_MAX_LENGTH:
        v.errors.append(
            f"{n} residues is beyond what this machine can scan. The GPU has "
            f"8 GiB, and the estimated scan time would be about "
            f"{v.estimated_scan_seconds / 60:.0f} minutes. Refused rather than "
            f"started and abandoned."
        )
        return v

    if n > SOFT_MAX_LENGTH:
        v.warnings.append(
            f"{n} residues is longer than anything this has been tested on. "
            f"Estimated scan time about {v.estimated_scan_seconds:.0f} s."
        )

    if model_resident:
        v.warnings.append(
            f"{n} positions, {n * 19:,} single mutants. Estimated scan time "
            f"{v.estimated_scan_seconds:.0f} s on the GPU. The model is "
            f"already resident, so this is compute only."
        )
    else:
        v.warnings.append(
            f"{n} positions, {n * 19:,} single mutants. Estimated scan time "
            f"{v.estimated_scan_seconds:.0f} s on the GPU, of which about "
            f"{MODEL_LOAD_SECONDS:.0f} s is getting ESM-2 onto the card for "
            f"the first time. The next scan drops that."
        )
    v.ok = True
    return v


def known_answer(sequence_sha256: str) -> str | None:
    """Is this a scaffold we already have?

    The known-answer guard. If a pasted sequence hashes to a scaffold already
    in the library, SAY SO rather than faking a wait. Staging a 7-second
    progress bar over a cache hit would be precisely the dishonesty the
    architecture exists to prevent.
    """
    from plastivore.registry import scaffolds

    for sid in scaffolds.ids():
        s = scaffolds.get(sid)
        from plastivore import hashing

        if hashing.sequence_sha256(s.esm_sequence) == sequence_sha256:
            return sid
        if hashing.sequence_sha256(s.numbering.sequence) == sequence_sha256:
            return sid
    return None
