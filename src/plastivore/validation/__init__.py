"""The validation gate. The centrepiece, and never cut.

The pipeline must demonstrably enrich for known beneficial mutations above a
random-mutant baseline BEFORE any novel prediction is displayed.

Gate enforcement is an API INVARIANT, not a UI convention: `POST /api/design`
returns 409 without a valid current token. A UI convention can be removed by
one careless edit to a template; a 409 cannot.

The pass criterion was frozen in `data/gate_criterion.json` BEFORE the
benchmark data existed. Nothing in this package re-derives it.
"""

from plastivore.validation.benchmark import (
    Benchmark,
    FreezeProof,
    load_benchmark,
)
from plastivore.validation.enrichment import EnrichmentResult, run_enrichment
from plastivore.validation.gate import GateResult, GateToken, run_gate

__all__ = [
    "Benchmark",
    "FreezeProof",
    "load_benchmark",
    "EnrichmentResult",
    "run_enrichment",
    "GateResult",
    "GateToken",
    "run_gate",
]
