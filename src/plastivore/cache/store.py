"""The Layer A cache, and the mechanism that keeps Layer B out of it.

    Caching a model's forward pass over a fixed sequence is engineering.
    Caching an answer to a judge's question is fraud.

That distinction is only credible if a mechanism enforces it, because under
deadline pressure a convention gets broken by accident. Two mechanisms:

  1. `detect_pollution()` inspects BOUND ARGUMENTS and raises
     `CachePollutionError` if a `FeedstockSpec`, or any feedstock field name,
     appears. Field names are read off `FeedstockSpec` itself, never a
     hand-maintained list, so adding a field extends the check automatically.
     A hand-maintained list would drift, and the drift would be silent.

  2. `CacheStore.put()` performs the same check on the key parts, so the
     decorator is not the only guard. Calling put() directly is not a way in.

There is NO memoisation anywhere on the Layer B path, by design. Set
crystallinity to 42, then back to 30, and `layer_b_ms` differs slightly. That
jitter is evidence, not a defect. Do not optimise it away.
"""

from __future__ import annotations

import functools
import inspect
import io
import sqlite3
import threading
import time
from dataclasses import is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from plastivore import hashing, version
from plastivore.config import PATHS
from plastivore.errors import CachePollutionError
from plastivore.types import FeedstockSpec

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    key             TEXT PRIMARY KEY,
    tier            TEXT NOT NULL,
    scorer          TEXT NOT NULL,
    scorer_version  TEXT NOT NULL,
    model_id        TEXT,
    model_params    TEXT NOT NULL,
    duration_ms     REAL NOT NULL,
    created_at      TEXT NOT NULL,
    value_sha256    TEXT NOT NULL,
    byte_length     INTEGER NOT NULL,
    blob_path       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entries_scorer ON entries(scorer);
"""


# --------------------------------------------------------------------------
# Pollution detection
# --------------------------------------------------------------------------


def _feedstock_field_names() -> frozenset[str]:
    """[STRUCTURAL] Read off the class, never hand-maintained."""
    return FeedstockSpec.field_names()


def _scan_value(value: Any, path: str, offenders: list[str], depth: int = 0) -> None:
    """Look for a FeedstockSpec hiding anywhere inside an argument."""
    if depth > 6:
        return
    if isinstance(value, FeedstockSpec):
        offenders.append(f"{path} is a FeedstockSpec")
        return
    if is_dataclass(value) and not isinstance(value, type):
        for f in getattr(value, "__dataclass_fields__", {}):
            _scan_value(getattr(value, f, None), f"{path}.{f}", offenders, depth + 1)
        return
    if isinstance(value, dict):
        fields = _feedstock_field_names()
        for k, v in value.items():
            if isinstance(k, str) and k in fields:
                offenders.append(f"{path}[{k!r}] is a feedstock field name")
            _scan_value(v, f"{path}[{k!r}]", offenders, depth + 1)
        return
    if isinstance(value, (list, tuple, set, frozenset)):
        for i, v in enumerate(value):
            _scan_value(v, f"{path}[{i}]", offenders, depth + 1)


def detect_pollution(
    bound: dict[str, Any], *, exclude: frozenset[str] = frozenset()
) -> list[str]:
    """Return a description of every feedstock-dependent argument found.

    Checks three ways in, because all three have happened in real codebases:
      * an argument whose NAME is a feedstock field (`crystallinity_pct=...`)
      * an argument that IS a `FeedstockSpec`, including nested inside a
        dataclass, dict, list or tuple
      * a dict argument with a feedstock field name as a key
    """
    offenders: list[str] = []
    fields = _feedstock_field_names()
    for name, value in bound.items():
        if name in exclude or name in ("self", "cls"):
            continue
        if name in fields:
            offenders.append(f"parameter {name!r} is a feedstock field name")
        _scan_value(value, name, offenders)
    # Stable, de-duplicated, so the message reads the same every time.
    return sorted(set(offenders))


def _assert_clean(func_name: str, bound: dict[str, Any],
                  exclude: frozenset[str] = frozenset()) -> None:
    offenders = detect_pollution(bound, exclude=exclude)
    if offenders:
        raise CachePollutionError(
            offenders=offenders,
            func=func_name,
            detail=(
                "  Every FeedstockSpec field is judge-adjustable, so anything "
                "downstream of one is Layer B and is recomputed per request."
            ),
        )


# --------------------------------------------------------------------------
# The store
# --------------------------------------------------------------------------


class CacheStore:
    """SQLite metadata at var/cache.db, blobs at var/blobs/.

    Nothing in var/ is committed and nothing in it is precious. Deleting the
    whole directory costs one ESM-2 scan and one MPNN pass per scaffold --
    which is exactly what the recompute button does on purpose.
    """

    def __init__(self, db_path: Path | None = None, blob_dir: Path | None = None) -> None:
        self.db_path = db_path or PATHS.cache_db
        self.blob_dir = blob_dir or PATHS.blobs
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.blob_dir.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False plus an explicit lock, because
        # ThreadingHTTPServer gives every request its own thread and the
        # sqlite3 driver refuses a connection created in another one. The
        # lock, not the driver's check, is what keeps access serialised.
        # Cache operations are tiny, so serialising them costs nothing; the
        # GPU semaphore already serialises everything expensive.
        self._db_lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        with self._db_lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._db_lock:
            self._conn.close()

    def __enter__(self) -> CacheStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- writing -----------------------------------------------------------

    def put(
        self,
        key: str,
        value: bytes,
        *,
        scorer: str,
        key_parts: dict[str, Any] | None = None,
        model_id: str | None = None,
        model_params: dict[str, Any] | None = None,
        duration_ms: float = 0.0,
    ) -> str:
        """Store a Layer A value. Refuses anything feedstock-dependent.

        The check runs here as well as in the decorator, so that calling
        put() directly is not a way around the boundary.
        """
        if not version.is_layer_a(scorer):
            raise CachePollutionError(
                offenders=[f"scorer {scorer!r} is not a Layer A scorer"],
                func="CacheStore.put",
                detail=(
                    f"  Only {sorted(version.LAYER_A_SCORERS)} may write to the "
                    f"Layer A cache. Everything else is derived from a "
                    f"judge-adjustable input and is recomputed per request."
                ),
            )
        _assert_clean("CacheStore.put", dict(key_parts or {}))
        _assert_clean("CacheStore.put", dict(model_params or {}))

        digest = hashing.sha256_bytes(value)
        blob = self.blob_dir / f"{digest}.bin"
        if not blob.exists():
            blob.write_bytes(value)

        self._write(
            "INSERT OR REPLACE INTO entries (key, tier, scorer, scorer_version,"
            " model_id, model_params, duration_ms, created_at, value_sha256,"
            " byte_length, blob_path) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                key,
                "A",
                scorer,
                version.scorer_version(scorer),
                model_id,
                repr(dict(sorted((model_params or {}).items()))),
                float(duration_ms),
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                digest,
                len(value),
                blob.name,
            ),
        )
        return digest

    # -- thread-safe access ------------------------------------------------
    #
    # ThreadingHTTPServer gives every request its own thread, and a sqlite3
    # connection refuses use from a thread other than the one that created
    # it. The connection is opened with check_same_thread=False and EVERY
    # access goes through these two helpers, which hold the lock. Nothing
    # touches self._conn directly.

    def _query(self, sql: str, params: tuple = ()) -> list[tuple]:
        with self._db_lock:
            cur = self._conn.execute(sql, params)
            rows = cur.fetchall()
            self._last_description = cur.description
            return rows

    def _write(self, sql: str, params: tuple = ()) -> None:
        with self._db_lock:
            self._conn.execute(sql, params)
            self._conn.commit()

    # -- reading -----------------------------------------------------------

    def get(self, key: str) -> bytes | None:
        rows = self._query(
            "SELECT blob_path, value_sha256, byte_length FROM entries WHERE key = ?",
            (key,),
        )
        if not rows:
            return None
        row = rows[0]
        blob = self.blob_dir / row[0]
        if not blob.exists():
            # The metadata outlived its blob. Report a miss rather than
            # inventing a value; the caller recomputes.
            return None
        raw = blob.read_bytes()
        if hashing.sha256_bytes(raw) != row[1]:
            # A blob changed underneath its key. This is what
            # POST /api/provenance/verify exists to detect.
            return None
        return raw

    def has(self, key: str) -> bool:
        return self.get(key) is not None

    def entries(self) -> list[dict[str, Any]]:
        cols = [
            "key", "tier", "scorer", "scorer_version", "model_id",
            "model_params", "duration_ms", "created_at", "value_sha256",
            "byte_length",
        ]
        rows = self._query(
            f"SELECT {', '.join(cols)} FROM entries ORDER BY created_at"
        )
        return [dict(zip(cols, r)) for r in rows]

    def count(self) -> int:
        return int(self._query("SELECT COUNT(*) FROM entries")[0][0])

    def purge(self, key: str) -> bool:
        """Remove one entry and its blob. What 'Recompute from scratch' calls."""
        rows = self._query("SELECT blob_path FROM entries WHERE key = ?", (key,))
        if not rows:
            return False
        blob_name = rows[0][0]
        self._write("DELETE FROM entries WHERE key = ?", (key,))
        blob = self.blob_dir / blob_name
        still_used = self._query(
            "SELECT 1 FROM entries WHERE blob_path = ? LIMIT 1", (blob_name,)
        )
        if blob.exists() and not still_used:
            blob.unlink()
        return True

    def verify_integrity(self) -> list[dict[str, Any]]:
        """Rehash every blob against its recorded value_sha256.

        The global Verify-integrity button. The value hash is what makes this
        meaningful: without it, verification could only confirm a file exists.
        """
        problems: list[dict[str, Any]] = []
        for e in self.entries():
            rows = self._query(
                "SELECT blob_path FROM entries WHERE key = ?", (e["key"],)
            )
            row = rows[0] if rows else None
            if row is None:
                problems.append({"key": e["key"], "problem": "metadata vanished"})
                continue
            blob = self.blob_dir / row[0]
            if not blob.exists():
                problems.append({"key": e["key"], "problem": "blob missing"})
                continue
            actual = hashing.sha256_bytes(blob.read_bytes())
            if actual != e["value_sha256"]:
                problems.append(
                    {
                        "key": e["key"],
                        "problem": "blob changed underneath its key",
                        "recorded": e["value_sha256"],
                        "actual": actual,
                    }
                )
        return problems

    # -- numpy convenience -------------------------------------------------

    @staticmethod
    def encode_array(arr: Any) -> bytes:
        """Serialise a numpy array to .npy bytes."""
        import numpy as np

        buf = io.BytesIO()
        np.save(buf, np.asarray(arr), allow_pickle=False)
        return buf.getvalue()

    @staticmethod
    def decode_array(raw: bytes) -> Any:
        import numpy as np

        return np.load(io.BytesIO(raw), allow_pickle=False)


# --------------------------------------------------------------------------
# The decorator
# --------------------------------------------------------------------------


def cached(
    scorer: str,
    *,
    exclude: frozenset[str] = frozenset(),
    store: CacheStore | None = None,
) -> Callable:
    """Cache a Layer A computation, refusing anything feedstock-dependent.

    The cache key is built from every bound argument except `self`/`cls` and
    anything in `exclude`, plus the scorer's version string from
    `SCORER_VERSIONS` -- so changing a scorer's version invalidates its
    entries, and forgetting to change it is the one way to make the cache lie.

    The decorated function must return `bytes`, or a numpy array, which is
    encoded as `.npy`.
    """
    if not version.is_layer_a(scorer):
        raise ValueError(
            f"@cached({scorer!r}) is not a Layer A scorer. Only "
            f"{sorted(version.LAYER_A_SCORERS)} may be cached; everything else "
            f"is downstream of a judge-adjustable input and is recomputed per "
            f"request by design."
        )

    def decorate(func: Callable) -> Callable:
        sig = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            arguments = dict(bound.arguments)

            _assert_clean(func.__qualname__, arguments, exclude=exclude)

            key_parts = {
                k: v
                for k, v in arguments.items()
                if k not in exclude and k not in ("self", "cls")
            }
            key = hashing.cache_key(
                scorer, version.scorer_version(scorer), **key_parts
            )

            st = store or _default_store()
            hit = st.get(key)
            if hit is not None:
                return st.decode_array(hit) if _looks_npy(hit) else hit

            t0 = time.perf_counter()
            value = func(*args, **kwargs)
            elapsed = (time.perf_counter() - t0) * 1000.0

            raw = value if isinstance(value, bytes) else st.encode_array(value)
            st.put(
                key,
                raw,
                scorer=scorer,
                key_parts=key_parts,
                duration_ms=elapsed,
            )
            return value

        wrapper.cache_scorer = scorer  # type: ignore[attr-defined]
        return wrapper

    return decorate


def _looks_npy(raw: bytes) -> bool:
    return raw[:6] == b"\x93NUMPY"


_STORE: CacheStore | None = None


def _default_store() -> CacheStore:
    global _STORE
    if _STORE is None:
        _STORE = CacheStore()
    return _STORE


def reset_default_store() -> None:
    """Drop the process-wide store. Used by tests."""
    global _STORE
    if _STORE is not None:
        _STORE.close()
    _STORE = None
