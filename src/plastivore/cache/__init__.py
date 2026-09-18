"""Layer A cache and provenance.

`score/intrinsic.py` is the ONLY module allowed to touch this package. One
door in and out of Layer A means the boundary has one place to be enforced and
one place to be audited, and a grep for this import is a complete audit.
"""

from plastivore.cache.store import CacheStore, cached, detect_pollution
from plastivore.cache.provenance import ProvenanceLog

__all__ = ["CacheStore", "cached", "detect_pollution", "ProvenanceLog"]
