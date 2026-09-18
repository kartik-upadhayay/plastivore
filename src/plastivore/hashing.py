"""Canonical hashing. One implementation, used everywhere.

A hash is only useful if two people computing it agree, so the
canonicalisation rules are part of the contract rather than an implementation
detail:

  * sequences are upper-cased and stripped of whitespace and FASTA headers
    before hashing, so the same protein pasted three different ways gives one
    hash -- which is what makes the known-answer guard work;
  * files are hashed as RAW BYTES, never as decoded text, so no line-ending
    translation can change a hash. The benchmark freeze proof depends on this.

stdlib only.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

#: The 20 canonical amino acids, one-letter.
CANONICAL_AA = frozenset("ACDEFGHIKLMNPQRSTVWY")


def sha256_bytes(raw: bytes) -> str:
    """sha256 of raw bytes, lowercase hex."""
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: str | Path) -> str:
    """sha256 of a file's RAW BYTES.

    Read in binary deliberately. Hashing decoded text would make the digest
    depend on the platform's line endings, and the benchmark freeze proof is a
    byte-level hash -- a CRLF checkout must not be able to make a frozen file
    look tampered with.
    """
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_sequence(seq: str) -> str:
    """Normalise a pasted protein sequence.

    Strips FASTA header lines, removes all whitespace, upper-cases. Does NOT
    validate: validation belongs in `api/validate.py`, which reports a
    non-canonical residue with its position and character rather than
    silently dropping it.
    """
    lines = [ln for ln in seq.splitlines() if not ln.lstrip().startswith(">")]
    return "".join("".join(lines).split()).upper()


def sequence_sha256(seq: str) -> str:
    """sha256 of the canonicalised sequence."""
    return sha256_bytes(canonical_sequence(seq).encode("ascii", errors="strict"))


def _stable(value: Any) -> Any:
    """Coerce to something json can serialise deterministically."""
    if isinstance(value, (str, int, bool, type(None))):
        return value
    if isinstance(value, float):
        # repr round-trips exactly for float; str() can lose digits on some
        # values. A cache key must not depend on formatting.
        return repr(value)
    if isinstance(value, (list, tuple)):
        return [_stable(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_stable(v) for v in value)
    if isinstance(value, dict):
        return {str(k): _stable(v) for k, v in sorted(value.items())}
    if isinstance(value, Path):
        return value.as_posix()
    raise TypeError(
        f"cannot build a stable cache key from {type(value).__name__}. "
        f"Cache keys must be built from primitives, so that the same inputs "
        f"always give the same key. Convert it explicitly at the call site."
    )


def cache_key(scorer: str, scorer_version: str, **parts: Any) -> str:
    """Build a Layer A cache key.

    The key must include EVERYTHING the value depends on. If a dependency is
    missing from the key, the cache lies: it returns a value computed under
    different conditions than the caller believes.

    For a Layer A tensor that means, at minimum: the sequence hash, the
    structure file hash and chain, the model id and revision, every model
    parameter that affects output (`augment_eps`, `k_neighbors`, dtype,
    `ca_only`), and the scorer's own version string.
    """
    payload = {
        "scorer": scorer,
        "scorer_version": scorer_version,
        "parts": _stable(parts),
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = sha256_bytes(blob.encode("utf-8"))
    return f"{scorer}-{scorer_version}-{digest[:32]}"


def short(digest: str, n: int = 12) -> str:
    """First `n` characters of a digest, for display only.

    Never use a shortened digest for comparison. Verification always compares
    the full hash.
    """
    return digest[:n]
