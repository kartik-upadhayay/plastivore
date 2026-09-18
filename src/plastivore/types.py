"""Data schemas.

Three constraints in this module are STRUCTURAL: they exist so that a category
of mistake becomes impossible rather than merely discouraged. They are marked
[STRUCTURAL] and must not be relaxed for convenience.

  1. `Interval` has no midpoint, and asking for one raises with an
     explanation. A published range must never collapse to a point.
  2. `ObjectiveScore` requires a non-empty caveat, so the caveat travels with
     the number instead of living somewhere a late edit can delete.
  3. `FeedstockSpec.field_names()` is the SOURCE OF TRUTH for cache-pollution
     detection. Adding a field here automatically extends the check.

stdlib only -- dataclasses, not pydantic. Nothing here needs a validation
framework, and not having one is one less thing to fail at the venue.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from enum import Enum
from typing import Any


# --------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------


class Label(str, Enum):
    BENEFICIAL = "beneficial"
    NEUTRAL = "neutral"
    DELETERIOUS = "deleterious"


class Numbering(str, Enum):
    """Explicit, never implied. The field most likely to be wrong by omission."""

    PDB_AUTHOR = "pdb_author"
    UNIPROT = "uniprot"


class Verdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"


class ActiveSiteZone(str, Enum):
    TRIAD = "triad"  # hard-vetoed
    FIRST_SHELL = "first_shell"  # flagged and penalised, not vetoed
    OTHER = "other"


class Polymer(str, Enum):
    PET = "PET"
    POLYCOTTON = "polycotton"
    OTHER = "other"


class Pretreatment(str, Enum):
    NONE = "none"
    AMORPHISED = "amorphised"
    MILLED = "milled"
    DYE_STRIPPED = "dye_stripped"


# --------------------------------------------------------------------------
# Interval  [STRUCTURAL]
# --------------------------------------------------------------------------


_FORBIDDEN_CENTRAL = frozenset(
    {"midpoint", "mid", "middle", "centre", "center", "mean", "average", "avg"}
)


@dataclass(frozen=True, slots=False)
class Interval:
    """A range, reported as a range.

    [STRUCTURAL] There is deliberately NO midpoint property, and asking for one
    raises with an explanation rather than an opaque AttributeError.

    The virgin polyester footprint is 2.2-6.5 kg CO2e/kg. A midpoint of 4.35 is
    a number no source supports, and once such a number exists in a type it
    eventually reaches a slide. `p50` is present because a Monte Carlo genuinely
    produces one, and it is NOT the midpoint of a range.

    `fmt.interval()` in the frontend renders `low - high` and is the only
    formatter permitted to touch this.
    """

    low: float
    high: float
    unit: str
    p05: float | None = None
    p50: float | None = None
    p95: float | None = None

    def __post_init__(self) -> None:
        if self.high < self.low:
            raise ValueError(
                f"Interval high ({self.high}) < low ({self.low}); "
                f"a range must be ordered"
            )

    def __getattr__(self, name: str) -> Any:
        # Only called when normal attribute lookup fails.
        if name.lower() in _FORBIDDEN_CENTRAL:
            raise AttributeError(
                f"Interval has no {name!r}, deliberately.\n"
                f"  This is {self.low}-{self.high} {self.unit}. Collapsing a "
                f"published range to a single number invents precision that no "
                f"source supports.\n"
                f"  Render it as an interval. If you genuinely need the Monte "
                f"Carlo median, that is `p50`, and it is not the midpoint of a "
                f"range.\n"
                f"  See docs/product/honesty-charter.md."
            )
        raise AttributeError(f"{type(self).__name__!r} has no attribute {name!r}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "low": self.low,
            "high": self.high,
            "unit": self.unit,
            "p05": self.p05,
            "p50": self.p50,
            "p95": self.p95,
        }


# --------------------------------------------------------------------------
# ParamRange -- LCA inputs
# --------------------------------------------------------------------------


ASSUMPTION = "ASSUMPTION - not literature-derived"


@dataclass(frozen=True)
class ParamRange:
    """One LCA input, with its provenance.

    Any parameter without a literature source enters with
    `source=ASSUMPTION` and renders in amber with a warning glyph. Assumptions
    are legitimate in a scenario model; an assumption that LOOKS like a
    citation is not.
    """

    name: str
    low: float
    high: float
    unit: str
    source: str

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError(
                f"ParamRange {self.name!r} has no source. A coefficient with "
                f"neither a citation nor an explicit ASSUMPTION label has no "
                f"business in the model. Use ParamRange.assumption() if it is "
                f"an assumption."
            )
        if self.high < self.low:
            raise ValueError(f"ParamRange {self.name!r}: high < low")

    @property
    def is_assumption(self) -> bool:
        return self.source.startswith("ASSUMPTION")

    @classmethod
    def assumption(cls, name: str, low: float, high: float, unit: str,
                   note: str = "") -> ParamRange:
        src = ASSUMPTION + (f": {note}" if note else "")
        return cls(name=name, low=low, high=high, unit=unit, source=src)


# --------------------------------------------------------------------------
# ObjectiveScore  [STRUCTURAL]
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ObjectiveScore:
    """One axis a variant is scored on.

    [STRUCTURAL] `caveat` is required and must be non-empty. The caveat travels
    with the number.

    A caveat stored anywhere other than on the score itself can be dropped by a
    late UI edit, and the number then appears unqualified. Because it is a
    field, any renderer that has the score has the caveat in hand.

    Every score here is a proxy, and a proxy presented as a measurement is the
    misrepresentation this project exists to avoid.
    """

    name: str
    raw: float
    percentile: float | None
    higher_is_better: bool
    caveat: str

    def __post_init__(self) -> None:
        if not self.caveat or not self.caveat.strip():
            raise ValueError(
                f"ObjectiveScore {self.name!r} has an empty caveat.\n"
                f"  The caveat travels with the number -- that is the point of "
                f"the field. Every objective in this project is a proxy:\n"
                f"    stability proxy -> arbitrary units, never kcal/mol\n"
                f"    MPNN            -> designability given structure, NOT "
                f"catalytic activity\n"
                f"  See docs/product/honesty-charter.md."
            )
        if self.percentile is not None and not (0.0 <= self.percentile <= 100.0):
            raise ValueError(
                f"ObjectiveScore {self.name!r}: percentile {self.percentile} "
                f"outside 0-100"
            )


# --------------------------------------------------------------------------
# FeedstockSpec  [STRUCTURAL]
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class FeedstockSpec:
    """The judge-adjustable input.

    EVERY field is judge-adjustable, therefore every field is Layer B and
    nothing derived from this is ever cached or memoised.

    [STRUCTURAL] `field_names()` is the source of truth for cache-pollution
    detection. `cache.store` reads it off this class rather than from a
    hand-maintained list, so adding a field here automatically extends the
    check. A hand-maintained list would drift, and the drift would be silent.
    """

    polymer: Polymer = Polymer.PET
    crystallinity_pct: float = 30.0
    dye_load_pct_owf: float = 0.0
    blend_pet_fraction: float = 1.0
    process_temp_c: float = 50.0
    process_ph: float = 8.0
    particle_size_mm: float = 1.0
    pretreatment: Pretreatment = Pretreatment.NONE
    throughput_t_per_yr: float = 100_000.0

    def __post_init__(self) -> None:
        if not 0.0 <= self.crystallinity_pct <= 100.0:
            raise ValueError(f"crystallinity_pct {self.crystallinity_pct} outside 0-100")
        if not 0.0 <= self.blend_pet_fraction <= 1.0:
            raise ValueError(f"blend_pet_fraction {self.blend_pet_fraction} outside 0-1")
        if self.dye_load_pct_owf < 0.0:
            raise ValueError(f"dye_load_pct_owf {self.dye_load_pct_owf} is negative")
        if self.throughput_t_per_yr <= 0.0:
            raise ValueError(f"throughput_t_per_yr must be positive")

    @classmethod
    def field_names(cls) -> frozenset[str]:
        """[STRUCTURAL] Source of truth for cache-pollution detection."""
        return frozenset(f.name for f in fields(cls))

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for f in fields(self):
            v = getattr(self, f.name)
            out[f.name] = v.value if isinstance(v, Enum) else v
        return out


# --------------------------------------------------------------------------
# Scaffold and structure
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Scaffold:
    """A characterised wild-type enzyme with a solved structure.

    `author_offset` is derived and asserted PER SCAFFOLD. That it is 0 for
    6EQE is a coincidence of that deposition, not a fact about PDB files --
    8GU5 is the same protein numbered 2-264 and its triad does not type-check
    at 160/206/237.
    """

    id: str
    display_name: str
    organism: str
    uniprot: str | None  # reference and citation only; NEVER used for numbering
    sequence: str
    sequence_sha256: str
    author_offset: int
    pdb_id: str
    pdb_path: str
    chain: str
    pdb_sha256: str
    structure_coverage: tuple[int, int]
    excluded_author_nums: tuple[int, ...]
    catalytic_triad: dict[str, int]
    oxyanion_hole: tuple[int, ...]
    topt_c: float | None
    tm_c: float | None
    provenance: tuple[str, ...]
    verified: bool
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.provenance:
            raise ValueError(
                f"scaffold {self.id!r} has no citation. An entry without one is "
                f"not an entry (docs/science/scaffold-curation.md)."
            )


@dataclass(frozen=True)
class Residue:
    """One resolved residue, as parsed from the structure."""

    author_num: int
    icode: str
    one_letter: str
    three_letter: str
    ca: tuple[float, float, float]

    @property
    def key(self) -> tuple[int, str]:
        """Insertion codes are part of the identity, not noise."""
        return (self.author_num, self.icode)


# --------------------------------------------------------------------------
# Benchmark
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class BenchmarkVariant:
    entry_id: str
    scaffold_id: str
    mutations: tuple[str, ...]
    numbering: Numbering
    label: Label
    evidence: str
    effect_direction: str
    effect_magnitude: str | None
    source_doi: str
    source_note: str
    is_epistatic_set: bool

    def __post_init__(self) -> None:
        if not self.mutations:
            raise ValueError(f"{self.entry_id}: empty mutations")
        if len(self.mutations) > 1 and not self.is_epistatic_set:
            raise ValueError(
                f"{self.entry_id}: {len(self.mutations)} mutations but "
                f"is_epistatic_set is False. Protocol 1.6 requires "
                f"multi-mutation entries to be flagged, so they are excluded "
                f"from the per-mutation analysis."
            )
        if not self.source_doi:
            raise ValueError(f"{self.entry_id}: no source_doi (protocol 1.2a)")

    @staticmethod
    def parse_mutation(mut: str) -> tuple[str, int, str]:
        """'S160A' -> ('S', 160, 'A'). Raises on anything else."""
        if len(mut) < 3 or not mut[0].isalpha() or not mut[-1].isalpha():
            raise ValueError(f"malformed mutation {mut!r}; expected like 'S160A'")
        wt, mt, pos = mut[0].upper(), mut[-1].upper(), mut[1:-1]
        if not pos.isdigit():
            raise ValueError(f"malformed mutation {mut!r}; position {pos!r} not numeric")
        return wt, int(pos), mt


# --------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RankedVariant:
    variant_id: str
    scaffold_id: str
    mutations: tuple[str, ...]
    full_sequence: str
    objectives: tuple[ObjectiveScore, ...]
    pareto_rank: int
    crowding_distance: float
    distance_to_triad_A: float | None
    burial: float | None
    active_site_flag: ActiveSiteZone
    lca: Interval | None
    warnings: tuple[str, ...] = ()

    @property
    def vetoed(self) -> bool:
        """Vetoed candidates are not dropped from the response.

        They appear in a collapsed row with the reason, so the veto count is
        visible. A filter nobody can see is indistinguishable from a filter
        that does not exist.
        """
        return self.active_site_flag is ActiveSiteZone.TRIAD


@dataclass(frozen=True)
class CacheEntry:
    key: str
    tier: str  # "A"
    scorer: str
    scorer_version: str
    model_id: str | None
    model_params: dict[str, Any]
    duration_ms: float
    created_at: str
    value_sha256: str
    byte_length: int


@dataclass
class DesignResponse:
    """What POST /api/design returns.

    `caveats` is required and NON-EMPTY, server-emitted, and the results
    renderer refuses to render if it is empty. That makes scientific honesty
    structurally impossible to drop in a late UI edit.
    """

    variants: list[RankedVariant]
    dropped_for_coverage: int
    vetoed: list[RankedVariant]
    caveats: list[str]
    layer_b_ms: float
    provenance: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.caveats or not any(c.strip() for c in self.caveats):
            raise ValueError(
                "DesignResponse.caveats is empty.\n"
                "  It is required, non-empty and server-emitted, and the "
                "results renderer refuses to render without it.\n"
                "  Results never ship unqualified."
            )
