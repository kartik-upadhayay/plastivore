"""Versions. One of these dictionaries is load-bearing for scientific honesty.

###########################################################################
#                                                                         #
#   CHANGING A SCORING FUNCTION WITHOUT BUMPING ITS VERSION HERE IS THE    #
#   ONE WAY TO MAKE THE CACHE LIE.                                        #
#                                                                         #
#   Every entry in SCORER_VERSIONS participates in that scorer's cache     #
#   key. Change the arithmetic and leave the string alone, and stale       #
#   values are served as if they were current: silently, with no error,    #
#   and with a provenance overlay that truthfully reports a timestamp      #
#   while the number underneath is wrong.                                 #
#                                                                         #
#   Nothing breaks. Nothing warns. The demo shows numbers that do not      #
#   correspond to the code that is running.                                #
#                                                                         #
#   If you touch a scoring function, bump its version in the same edit.    #
#                                                                         #
###########################################################################
"""

from __future__ import annotations

APP_VERSION = "0.1.0"

#: Bump when any on-disk schema changes shape. Recorded in export manifests so
#: an exported CSV stays re-derivable months later.
SCHEMA_VERSION = "1"

#: Version string per scoring function. Participates in the cache key.
#:
#: Layer A entries (cacheable, pure functions of sequence/structure/weights):
#:     esm2_masked_marginal, mpnn_unconditional, geometry
#: Layer B entries (never cached) are versioned anyway, because they are
#: recorded in the run manifest and a judge may ask what produced a number.
SCORER_VERSIONS: dict[str, str] = {
    # ---- Layer A: intrinsic, cacheable -----------------------------------
    "esm2_masked_marginal": "1.0.0",
    "mpnn_unconditional": "1.0.0",
    "geometry": "1.0.0",
    # ---- Layer B: derived, never cached ----------------------------------
    "stability_proxy": "1.0.0",
    "active_site": "1.0.0",
    "feedstock_fit": "1.0.0",
    "pareto": "1.0.0",
    "lca_monte_carlo": "1.0.0",
    "combine": "1.0.0",
}

#: Which scorers may write to the Layer A cache at all. Anything not listed
#: here is Layer B by construction, and `cache.store` refuses it.
LAYER_A_SCORERS: frozenset[str] = frozenset(
    {"esm2_masked_marginal", "mpnn_unconditional", "geometry"}
)

#: Model identifiers and the parameters that change their output. These belong
#: in the cache key too: a value computed under different model parameters is a
#: different value, and serving one for the other is the cache lying.
MODEL_IDS: dict[str, str] = {
    "esm2": "facebook/esm2_t33_650M_UR50D",
    "mpnn": "ProteinMPNN/vanilla_model_weights/v_48_020.pt",
}

#: ProteinMPNN is pinned to this upstream commit; recorded in NOTICE.
MPNN_PIN = "8907e6671bfbfc92303b5f79c4b5e6ce47cdef57"


def scorer_version(name: str) -> str:
    """Version string for `name`, or raise -- never a silent default.

    A missing entry returning "0.0.0" would be a cache key that does not
    change when the scorer does, which is precisely the failure this module
    exists to prevent.
    """
    try:
        return SCORER_VERSIONS[name]
    except KeyError:
        raise KeyError(
            f"no SCORER_VERSIONS entry for {name!r}. Add one before using it "
            f"in a cache key. Known scorers: {sorted(SCORER_VERSIONS)}"
        ) from None


def is_layer_a(name: str) -> bool:
    """True if `name` is allowed to write to the Layer A cache."""
    return name in LAYER_A_SCORERS
