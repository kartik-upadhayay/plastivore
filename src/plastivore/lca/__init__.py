"""Life-cycle translation. A SCENARIO MODEL, not an ISO 14040/14044 assessment.

No practitioner review, no full inventory, no allocation study. Every output
is an `Interval`, and `Interval` has no midpoint.
"""

from plastivore.lca.model import LcaModel, headline_annual, headline_per_tonne
from plastivore.lca.params import LcaParams

__all__ = ["LcaModel", "LcaParams", "headline_annual", "headline_per_tonne"]
