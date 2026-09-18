"""Scoring.

`intrinsic.py` is the ONLY module in the project allowed to touch the cache.
One door in and out of Layer A means the boundary has one place to be enforced
and one place to be audited, and a grep for the cache import is a complete
audit.
"""

from plastivore.score.intrinsic import IntrinsicScorer

__all__ = ["IntrinsicScorer"]
