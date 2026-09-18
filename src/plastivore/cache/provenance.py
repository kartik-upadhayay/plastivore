"""Provenance records for every cached value.

When a judge asks "is this hardcoded?", the answer is a button. This module is
what the button reads.

Per entry: cache key, tier, model identifier, model parameters, computation
duration, timestamp, and the sha256 of the VALUE. The value hash is what makes
verification meaningful -- without it, verification could only confirm that a
file exists, not that it still holds what it held.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from plastivore.cache.store import CacheStore
from plastivore.types import CacheEntry


@dataclass
class ProvenanceLog:
    """A read-only view over the cache, shaped for the provenance panel."""

    store: CacheStore

    def entries(self) -> list[CacheEntry]:
        out: list[CacheEntry] = []
        for row in self.store.entries():
            out.append(
                CacheEntry(
                    key=row["key"],
                    tier=row["tier"],
                    scorer=row["scorer"],
                    scorer_version=row["scorer_version"],
                    model_id=row["model_id"],
                    model_params=_as_dict(row["model_params"]),
                    duration_ms=row["duration_ms"],
                    created_at=row["created_at"],
                    value_sha256=row["value_sha256"],
                    byte_length=row["byte_length"],
                )
            )
        return out

    def summary(self) -> dict[str, Any]:
        """What the fixed header chip shows.

        `LAYER A - CACHED (n entries)` in amber, on every screen and therefore
        in every photograph anyone takes.
        """
        entries = self.entries()
        return {
            "tier": "A",
            "entry_count": len(entries),
            "scorers": sorted({e.scorer for e in entries}),
            "total_bytes": sum(e.byte_length for e in entries),
            "oldest": min((e.created_at for e in entries), default=None),
            "newest": max((e.created_at for e in entries), default=None),
        }

    def verify(self) -> dict[str, Any]:
        """Rehash every blob against its recorded hash.

        Backs POST /api/provenance/verify and the global Verify-integrity
        button.
        """
        problems = self.store.verify_integrity()
        return {
            "checked": self.store.count(),
            "problems": problems,
            "ok": not problems,
        }


def _as_dict(blob: str) -> dict[str, Any]:
    """model_params is stored as repr(dict). Never eval it."""
    try:
        import ast

        parsed = ast.literal_eval(blob)
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, SyntaxError):
        return {}
