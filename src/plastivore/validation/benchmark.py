"""Loading the frozen benchmark, and proving it was frozen.

The benchmark's integrity is checked on every load against the committed
`.sha256`. A mismatch raises rather than warns: if the file has changed, every
number computed from it is about a different benchmark than the one the
protocol was written for.

THE FREEZE PROOF rests on two things, and deliberately not on a commit hash:

  * the file's sha256, which shows it has not changed, and
  * COMMIT ANCESTRY, which shows the protocol and criterion were committed
    before the data.

Ancestry rather than dates because every Phase 0 commit shares one date, so
dates alone prove nothing. No commit hash is recorded anywhere (D-015), so a
later history rewrite cannot make these artefacts look tampered with.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from plastivore import hashing
from plastivore.config import PATHS
from plastivore.errors import BenchmarkIntegrityError
from plastivore.types import BenchmarkVariant, Label, Numbering

PROTOCOL_PATH = "docs/science/benchmark-protocol.md"
CRITERION_PATH = "data/gate_criterion.json"
BENCHMARK_PATH = "data/benchmark/known_variants.v1.jsonl"
SCORER_PATTERNS = ("src/plastivore/score/", "src/plastivore/validation/enrichment.py")
FREEZE_TAG = "benchmark-frozen-v1"


@dataclass(frozen=True)
class FreezeProof:
    """Evidence that the benchmark could not have been tuned to pass."""

    benchmark_sha256: str
    entry_count: int
    protocol_first_commit_date: str | None
    criterion_first_commit_date: str | None
    benchmark_first_commit_date: str | None
    protocol_is_ancestor: bool | None
    criterion_is_ancestor: bool | None
    scorers_present_at_freeze: list[str] | None
    verify_commands: list[str]
    commit_hash_recorded: bool = False

    @property
    def holds(self) -> bool:
        """True only when every leg of the proof is affirmatively verified.

        `None` means the check could not be run (no git, or a shallow copy),
        and that is NOT treated as success. An unverifiable proof is not a
        proof.
        """
        return bool(
            self.protocol_is_ancestor
            and self.criterion_is_ancestor
            and self.scorers_present_at_freeze == []
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "benchmark_sha256": self.benchmark_sha256,
            "entry_count": self.entry_count,
            "protocol_first_commit_date": self.protocol_first_commit_date,
            "criterion_first_commit_date": self.criterion_first_commit_date,
            "benchmark_first_commit_date": self.benchmark_first_commit_date,
            "protocol_is_ancestor_of_benchmark": self.protocol_is_ancestor,
            "criterion_is_ancestor_of_benchmark": self.criterion_is_ancestor,
            "scorer_paths_present_at_freeze_tag": self.scorers_present_at_freeze,
            "dates_alone_prove_nothing": (
                "Every Phase 0 commit shares one date. Ordering is proven by "
                "commit ancestry, not by these dates."
            ),
            "commit_hash_recorded": self.commit_hash_recorded,
            "holds": self.holds,
            "verify_commands": self.verify_commands,
        }


def _git(*args: str) -> str | None:
    try:
        r = subprocess.run(
            ("git", *args), cwd=PATHS.root, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _first_commit(path: str) -> str | None:
    out = _git("log", "--diff-filter=A", "--format=%H", "--", path)
    return out.splitlines()[-1] if out else None


def _first_commit_date(path: str) -> str | None:
    out = _git("log", "--diff-filter=A", "--format=%ad", "--date=short", "--", path)
    return out.splitlines()[-1] if out else None


def _is_ancestor(a: str | None, b: str | None) -> bool | None:
    if not a or not b:
        return None
    try:
        r = subprocess.run(
            ("git", "merge-base", "--is-ancestor", a, b),
            cwd=PATHS.root,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return r.returncode == 0


def build_freeze_proof(sha256: str, entry_count: int) -> FreezeProof:
    protocol_c = _first_commit(PROTOCOL_PATH)
    criterion_c = _first_commit(CRITERION_PATH)
    bench_c = _first_commit(BENCHMARK_PATH)

    tree = _git("ls-tree", "-r", "--name-only", FREEZE_TAG)
    scorers = (
        [p for p in tree.splitlines() if any(s in p for s in SCORER_PATTERNS)]
        if tree is not None
        else None
    )

    return FreezeProof(
        benchmark_sha256=sha256,
        entry_count=entry_count,
        protocol_first_commit_date=_first_commit_date(PROTOCOL_PATH),
        criterion_first_commit_date=_first_commit_date(CRITERION_PATH),
        benchmark_first_commit_date=_first_commit_date(BENCHMARK_PATH),
        protocol_is_ancestor=_is_ancestor(protocol_c, bench_c),
        criterion_is_ancestor=_is_ancestor(criterion_c, bench_c),
        scorers_present_at_freeze=scorers,
        verify_commands=[
            "python scripts/freeze_benchmark.py --verify",
            f"git log --diff-filter=A --format='%ad %s' --date=short -- {PROTOCOL_PATH}",
            f"git log --diff-filter=A --format='%ad %s' --date=short -- {BENCHMARK_PATH}",
            f"git merge-base --is-ancestor "
            f"$(git log --diff-filter=A --format=%H -- {PROTOCOL_PATH}) "
            f"$(git log --diff-filter=A --format=%H -- {BENCHMARK_PATH})",
            f"git ls-tree -r --name-only {FREEZE_TAG} "
            f"| grep -E 'plastivore/score/|validation/enrichment'",
        ],
    )


@dataclass
class Benchmark:
    entries: list[BenchmarkVariant]
    sha256: str
    freeze_proof: FreezeProof
    meta: dict[str, Any] = field(default_factory=dict)

    def by_label(self, label: Label) -> list[BenchmarkVariant]:
        return [e for e in self.entries if e.label is label]

    @property
    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in self.entries:
            out[e.label.value] = out.get(e.label.value, 0) + 1
        return out

    def eligible(
        self, *, scaffold_id: str, covered_positions: set[int]
    ) -> tuple[list[BenchmarkVariant], dict[str, int]]:
        """Entries admissible to the PRIMARY test, plus every exclusion reason.

        Criterion, verbatim: entries labelled beneficial, with
        primary-objective coverage at the mutated position, EXCLUDING epistatic
        sets. Epistatic sets are excluded by protocol 1.6 because scoring them
        as independent singles would count a correct understanding of the
        chemistry as two errors.

        Exclusions are COUNTED AND REPORTED, never silently dropped.
        """
        keep: list[BenchmarkVariant] = []
        excluded: dict[str, int] = {}

        def drop(reason: str) -> None:
            excluded[reason] = excluded.get(reason, 0) + 1

        for e in self.entries:
            if e.scaffold_id != scaffold_id:
                drop(f"different scaffold ({e.scaffold_id}); not in the library yet")
                continue
            if e.label is not Label.BENEFICIAL:
                drop(f"label is {e.label.value}, not beneficial")
                continue
            if e.is_epistatic_set:
                drop("epistatic set; excluded from the per-mutation test (protocol 1.6)")
                continue
            positions = [BenchmarkVariant.parse_mutation(m)[1] for m in e.mutations]
            if any(p not in covered_positions for p in positions):
                drop("position outside primary-objective coverage")
                continue
            keep.append(e)

        return keep, excluded

    def negatives(self, *, scaffold_id: str) -> list[BenchmarkVariant]:
        """Deliberate negatives and neutrals, for AUROC.

        Without these the benchmark can measure recovery but CANNOT measure
        discrimination, and 'mean percentile 84.6%' has nothing to be better
        than.
        """
        return [
            e
            for e in self.entries
            if e.scaffold_id == scaffold_id
            and e.label in (Label.DELETERIOUS, Label.NEUTRAL)
            and not e.is_epistatic_set
        ]


def load_benchmark(path: Path | None = None, *, verify: bool = True) -> Benchmark:
    """Load and verify. A hash mismatch RAISES; it is never a warning."""
    p = path or PATHS.benchmark
    raw = p.read_bytes()
    digest = hashing.sha256_bytes(raw)

    if verify:
        sha_path = Path(str(p) + ".sha256")
        if sha_path.exists():
            recorded = sha_path.read_text(encoding="utf-8").strip().lower()
            if recorded != digest:
                raise BenchmarkIntegrityError(
                    expected=recorded, actual=digest, path=str(p)
                )

    entries: list[BenchmarkVariant] = []
    for line in raw.decode("utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        entries.append(
            BenchmarkVariant(
                entry_id=d["entry_id"],
                scaffold_id=d["scaffold_id"],
                mutations=tuple(d["mutations"]),
                numbering=Numbering(d["numbering"]),
                label=Label(d["label"]),
                evidence=d["evidence"],
                effect_direction=d["effect_direction"],
                effect_magnitude=d["effect_magnitude"],
                source_doi=d["source_doi"],
                source_note=d["source_note"],
                is_epistatic_set=bool(d["is_epistatic_set"]),
            )
        )

    meta_path = Path(str(p) + ".meta.json")
    meta = (
        json.loads(meta_path.read_text(encoding="utf-8"))
        if meta_path.exists()
        else {}
    )

    return Benchmark(
        entries=entries,
        sha256=digest,
        freeze_proof=build_freeze_proof(digest, len(entries)),
        meta=meta,
    )
