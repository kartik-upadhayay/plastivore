"""PLASTIVORE - an AI enzyme-design engine for non-recyclable textile waste.

Read CLAUDE.md, then memory/STATE.md, before changing anything here.

Two rules this package exists to enforce, both of them mechanical rather than
conventional:

    Layer A is a pure function of (sequence, structure, model weights, model
    parameters) and nothing else. It may be cached. Layer B is anything
    downstream of a judge-adjustable input; it is recomputed every request and
    is never cached and never memoised.

    The structure file is the sole authority on residue numbering. Never infer
    it by aligning to UniProt.

Breaking either one does not raise an error by itself -- it produces confident,
well-formed, wrong answers. That is why `cache.store` and
`registry.structures` fail loudly instead.
"""

from plastivore.version import APP_VERSION, SCHEMA_VERSION, SCORER_VERSIONS

__version__ = APP_VERSION
__all__ = ["APP_VERSION", "SCHEMA_VERSION", "SCORER_VERSIONS", "__version__"]
