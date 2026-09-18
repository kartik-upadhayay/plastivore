"""PLASTIVORE exception types.

Every exception here exists because a specific SILENT failure was identified
and deliberately made loud. That is the whole design rule of this module:

    A wrong answer delivered confidently is the worst outcome available.

So each one carries the specifics in its message. `NumberingMismatch` names
every disagreeing position; `ModelWeightsMissing` names the path it looked in.
An exception whose message is only "failed" is not doing its job, because the
person reading it does not write code.
"""

from __future__ import annotations


class PlastivoreError(Exception):
    """Base for everything this project raises deliberately."""


# --------------------------------------------------------------------------
# The live/cached boundary
# --------------------------------------------------------------------------


class CachePollutionError(PlastivoreError):
    """A feedstock-dependent value tried to reach the Layer A cache.

    The silent failure this replaces: an answer to a judge's question gets
    cached, the demo's central claim quietly becomes false, and nothing
    anywhere reports a problem.

    Nobody sets out to do this. What happens is that someone adds `feedstock`
    to a helper's signature for convenience, three calls below a `@cached`
    function, and the cache key starts including it. This raises at the call.
    """

    def __init__(self, *, offenders: list[str], func: str, detail: str = "") -> None:
        self.offenders = offenders
        self.func = func
        listed = ", ".join(sorted(offenders))
        super().__init__(
            f"refusing to cache {func}(): feedstock-dependent argument(s) "
            f"reached the Layer A cache -> {listed}\n"
            f"{detail}\n"
            f"  Layer A is a pure function of (sequence, structure, model "
            f"weights, model parameters) and NOTHING else.\n"
            f"  Layer B is anything downstream of a judge-adjustable input. It "
            f"is recomputed every request, never cached and never memoised.\n"
            f"  Caching a model's forward pass over a fixed sequence is "
            f"engineering. Caching an answer to a judge's question is fraud.\n"
            f"  See docs/architecture/03-live-cached-boundary.md"
        )


# --------------------------------------------------------------------------
# Structure and numbering -- the highest-consequence silent failure
# --------------------------------------------------------------------------


class NumberingMismatch(PlastivoreError):
    """Author numbering disagrees with the structure.

    The silent failure this replaces: every mutation is applied to the wrong
    residue, producing a complete, well-formed, confidently presented set of
    results that is wrong -- INCLUDING the validation gate, which would then
    report a number that means nothing.

    Aligning 6EQE to its UniProt record was measured to yield 10.6% identity
    and a plausible-looking wrong map, with no error and no warning. So this
    names every disagreeing position rather than returning a best effort.
    """

    def __init__(
        self,
        *,
        scaffold: str,
        disagreements: list[tuple[int, str, str]],
        context: str = "",
    ) -> None:
        self.scaffold = scaffold
        self.disagreements = disagreements
        lines = [
            f"  position {pos}: expected {expected!r}, structure has {found!r}"
            for pos, expected, found in disagreements
        ]
        shown = "\n".join(lines[:40])
        more = (
            f"\n  ... and {len(lines) - 40} more"
            if len(lines) > 40
            else ""
        )
        super().__init__(
            f"numbering map for {scaffold!r} does not match the structure: "
            f"{len(disagreements)} disagreeing position(s)\n"
            f"{shown}{more}\n"
            f"{context}\n"
            f"  Residue numbers come from the STRUCTURE, never from aligning to "
            f"UniProt.\n"
            f"  author_offset is derived and asserted PER SCAFFOLD; that it is 0 "
            f"for 6EQE is a coincidence of that deposition, not a general fact.\n"
            f"  See docs/architecture/06-decisions/ADR-001-numbering-authority.md"
        )


class StructureCoverageError(PlastivoreError):
    """A requested position has no resolved coordinates.

    The silent failure this replaces: an objective computed on absent data.
    Imputing a value for an unresolved position would invent data; dropping it
    without reporting would be silent data loss. So it is reported.
    """

    def __init__(self, *, scaffold: str, positions: list[int], coverage: tuple[int, int]) -> None:
        self.scaffold = scaffold
        self.positions = positions
        self.coverage = coverage
        super().__init__(
            f"{scaffold!r}: {len(positions)} position(s) outside resolved "
            f"structural coverage {coverage[0]}-{coverage[1]}: "
            f"{sorted(positions)[:20]}\n"
            f"  Unresolved residues have no coordinates, so no structural "
            f"objective can be computed for them.\n"
            f"  The Pareto front is computed over the INTERSECTION of positions "
            f"where all selected objectives are defined, and the number of "
            f"candidates dropped for lack of coverage is reported, not hidden."
        )


class ScaffoldNotVerified(PlastivoreError):
    """A scaffold failed validation and is therefore not admitted.

    An entry that cannot be verified is DROPPED, not shipped with
    `verified: false`. A missing scaffold is an absence anyone can see; an
    unverified one produces plausible garbage that nobody can see.
    """

    def __init__(self, *, scaffold: str, reason: str) -> None:
        self.scaffold = scaffold
        super().__init__(
            f"scaffold {scaffold!r} is not admitted to the library: {reason}\n"
            f"  See docs/science/scaffold-curation.md. An entry that cannot be "
            f"verified is dropped, not shipped with verified: false."
        )


# --------------------------------------------------------------------------
# Models and devices
# --------------------------------------------------------------------------


class ModelWeightsMissing(PlastivoreError):
    """Model weights are not in the local cache.

    The silent failure this replaces: a quiet network fetch on a machine that
    is supposed to be offline, or a crash at the venue with an unhelpful
    message. Venue wifi is not a dependency, so this names the exact path it
    expected and does not reach out.
    """

    def __init__(self, *, model_id: str, expected_path: str) -> None:
        self.model_id = model_id
        self.expected_path = expected_path
        super().__init__(
            f"weights for {model_id!r} are not in the local cache.\n"
            f"  expected at: {expected_path}\n"
            f"  PLASTIVORE never silently reaches the network for weights: the "
            f"shipping path is entirely offline and scripts/preflight.py "
            f"asserts it.\n"
            f"  Restore the cache while internet is available, not at the venue."
        )


class DeviceUnavailable(PlastivoreError):
    """The device ladder ran out of options.

    Never degrade silently. Each rung of the ladder announces itself; this is
    what it raises when there is no rung left.
    """

    def __init__(self, *, tried: list[str], detail: str = "") -> None:
        self.tried = tried
        super().__init__(
            f"no usable compute device. Tried, in order: {' -> '.join(tried)}\n"
            f"{detail}\n"
            f"  The ladder is CUDA fp16 batch 8 -> batch 2 (under 3 GiB free) "
            f"-> CPU fp32 batch 1 with a loud banner -> cached-only mode with "
            f"live buttons disabled AND labelled as disabled."
        )


# --------------------------------------------------------------------------
# The gate
# --------------------------------------------------------------------------


class GateNotPassed(PlastivoreError):
    """A design was requested without a valid current gate token.

    The silent failure this replaces: novel predictions displayed with no
    validation behind them.

    Gate enforcement is an API INVARIANT, not a UI convention: POST /api/design
    returns 409 without a valid token. A UI convention can be removed by one
    careless edit to a template; a 409 cannot.
    """

    def __init__(self, *, reason: str, overall: str | None = None) -> None:
        self.reason = reason
        self.overall = overall
        super().__init__(
            f"design refused: {reason}"
            + (f" (last gate verdict: {overall})" if overall else "")
            + "\n  The pipeline must demonstrably enrich for known beneficial "
            "mutations above a random-mutant baseline BEFORE any novel "
            "prediction is displayed.\n"
            "  Run the gate first. If it failed, that is a real result and it "
            "is reported as one -- the design panel stays locked."
        )


class BenchmarkIntegrityError(PlastivoreError):
    """The frozen benchmark does not match its recorded hash.

    v1 is never edited after freezing. If the benchmark must change it becomes
    v2, with a new protocol, a new tag, an entry in memory/DECISIONS.md, and
    both results reported.
    """

    def __init__(self, *, expected: str, actual: str, path: str) -> None:
        super().__init__(
            f"benchmark integrity check failed for {path}\n"
            f"  recorded sha256: {expected}\n"
            f"  actual sha256:   {actual}\n"
            f"  The benchmark has changed since it was frozen. The .sha256 is "
            f"NEVER edited to match altered data -- that would turn the freeze "
            f"proof into a rubber stamp.\n"
            f"  See docs/science/benchmark-protocol.md."
        )
