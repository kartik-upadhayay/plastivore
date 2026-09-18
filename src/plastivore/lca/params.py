"""LCA parameters, each carrying its provenance.

Any parameter without a literature source enters as
`source="ASSUMPTION - not literature-derived"` and renders in amber with a
warning glyph.

Assumptions are legitimate in a scenario model: there is no published figure
for enzymatic depolymerisation of dyed polycotton at 50 C, because nobody has
done it at scale. An assumption that LOOKS like a citation is not legitimate,
and the amber is there so the difference is visible at a glance rather than on
inspection.

A coefficient with neither a citation nor an assumption label has no business
in the model. There is no third category, and `ParamRange` raises without one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from plastivore.config import PATHS
from plastivore.types import ParamRange


@dataclass(frozen=True)
class LcaParams:
    virgin_polyester_footprint: ParamRange
    ghg_reduction_enzymatic: ParamRange
    supply_chain_energy_reduction: ParamRange
    pretreatment_energy_penalty: ParamRange
    process_heating_penalty_per_degree: ParamRange
    draws: int
    seed: int
    model_version: str
    raw: dict[str, Any]

    @classmethod
    def load(cls, path: Path | None = None) -> LcaParams:
        p = path or PATHS.lca_params
        d = json.loads(p.read_text(encoding="utf-8"))
        params = d["parameters"]

        def mk(name: str) -> ParamRange:
            e = params[name]
            return ParamRange(
                name=name,
                low=float(e["low"]),
                high=float(e["high"]),
                unit=e["unit"],
                source=e["source"],
            )

        mc = d["monte_carlo"]
        return cls(
            virgin_polyester_footprint=mk("virgin_polyester_footprint"),
            ghg_reduction_enzymatic=mk("ghg_reduction_enzymatic"),
            supply_chain_energy_reduction=mk("supply_chain_energy_reduction"),
            pretreatment_energy_penalty=mk("pretreatment_energy_penalty"),
            process_heating_penalty_per_degree=mk(
                "process_heating_penalty_per_degree"
            ),
            draws=int(mc["draws"]),
            seed=int(mc["seed"]),
            model_version=d["model_version"],
            raw=d,
        )

    def all_ranges(self) -> list[ParamRange]:
        return [
            self.virgin_polyester_footprint,
            self.ghg_reduction_enzymatic,
            self.supply_chain_energy_reduction,
            self.pretreatment_energy_penalty,
            self.process_heating_penalty_per_degree,
        ]

    def assumptions(self) -> list[ParamRange]:
        """The ones that render in amber. Never silently folded in with the rest."""
        return [p for p in self.all_ranges() if p.is_assumption]

    def cited(self) -> list[ParamRange]:
        return [p for p in self.all_ranges() if not p.is_assumption]

    def excluded(self) -> dict[str, str]:
        """What is deliberately left out, and which way that biases the result.

        Excluding enzyme production burden makes this model OPTIMISTIC. Saying
        so first is cheaper than being asked.
        """
        return dict(self.raw["deliberately_excluded"])
