"""Freeze the benchmark, or verify an existing freeze.

    python scripts/freeze_benchmark.py            # freeze, or verify if frozen
    python scripts/freeze_benchmark.py --verify    # verify only, never write

Writes, beside the benchmark:
    known_variants.v1.jsonl.sha256      bare lowercase hex, LF
    known_variants.v1.jsonl.meta.json   counts, provenance, verify commands

REFUSES, with a non-zero exit, if the benchmark has changed since it was
frozen. It will not rewrite a .sha256 to match altered data -- that would
turn the freeze proof into a rubber stamp. If the benchmark must change it
becomes v2: new file, new protocol, new tag, an entry in
memory/DECISIONS.md, and both results reported.

Per D-015 no commit hash is recorded, so any later history rewrite (for
instance correcting the author identity) cannot make these artefacts look
tampered with. Ordering is proven by COMMIT ANCESTRY resolved at verify
time from paths, not by recorded hashes and not by dates -- every Phase 0
commit shares a date, so dates alone prove nothing.

stdlib only. No network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "data" / "benchmark" / "known_variants.v1.jsonl"
PROTOCOL = "docs/science/benchmark-protocol.md"
CRITERION = "data/gate_criterion.json"
BENCH_REL = "data/benchmark/known_variants.v1.jsonl"

# Paths that must NOT exist in the tree at the freeze commit. If any does,
# the benchmark cannot be shown to predate the code that scores against it.
SCORER_PATTERNS = ("src/plastivore/score/", "src/plastivore/validation/enrichment.py")

REQUIRED_FIELDS = {
    "entry_id", "scaffold_id", "mutations", "numbering", "label",
    "evidence", "effect_direction", "effect_magnitude",
    "source_doi", "source_note", "is_epistatic_set",
}
VALID_LABELS = {"beneficial", "neutral", "deleterious"}
VALID_NUMBERING = {"pdb_author", "uniprot"}

VERIFY_COMMANDS = [
    "# 1. the benchmark file has not changed since it was frozen",
    "python scripts/freeze_benchmark.py --verify",
    "",
    "# 2. the protocol and the pass criterion were committed BEFORE the data",
    f"git log --diff-filter=A --format='%ad %s' --date=short -- {PROTOCOL}",
    f"git log --diff-filter=A --format='%ad %s' --date=short -- {CRITERION}",
    f"git log --diff-filter=A --format='%ad %s' --date=short -- {BENCH_REL}",
    "",
    "# 3. ancestry, which is what actually proves the ordering.",
    "#    Resolves commits from paths at verify time, so no hash is recorded",
    "#    and a history rewrite cannot invalidate it. Exit 0 means ordered.",
    f"git merge-base --is-ancestor "
    f"$(git log --diff-filter=A --format=%H -- {PROTOCOL}) "
    f"$(git log --diff-filter=A --format=%H -- {BENCH_REL})",
    "",
    "# 4. no scoring code existed in the tree when the benchmark was frozen.",
    "#    Prints nothing. That silence is the proof.",
    "git ls-tree -r --name-only benchmark-frozen-v1 "
    "| grep -E 'plastivore/score/|validation/enrichment'",
]


def die(msg: str) -> "None":
    print(f"\nREFUSED: {msg}", file=sys.stderr)
    raise SystemExit(1)


def git(*args: str) -> str | None:
    try:
        out = subprocess.run(
            ("git", *args), cwd=ROOT, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def check_canonical_bytes(raw: bytes) -> list[str]:
    """Protocol section 1.9. The hash is over raw bytes, so format IS content."""
    problems = []
    if raw[:3] == b"\xef\xbb\xbf":
        problems.append("UTF-8 BOM present; protocol 1.9 requires no BOM")
    if b"\r" in raw:
        problems.append(
            "CR byte present; protocol 1.9 requires LF. Check .gitattributes -- "
            "a CRLF checkout changes the hash and makes a frozen file look tampered with"
        )
    if not raw.endswith(b"\n"):
        problems.append("no trailing newline; protocol 1.9 requires one")
    if raw.endswith(b"\n\n"):
        problems.append("blank line at end of file; protocol 1.9 allows no blank lines")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        problems.append(f"not valid UTF-8: {exc}")
    return problems


def check_entries(raw: bytes) -> tuple[list[dict], list[str]]:
    problems: list[str] = []
    rows: list[dict] = []
    for n, line in enumerate(raw.decode("utf-8").split("\n"), start=1):
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"line {n}: not valid JSON: {exc}")
            continue
        rows.append(row)

        missing = REQUIRED_FIELDS - set(row)
        if missing:
            problems.append(f"line {n}: missing field(s) {sorted(missing)}")
        extra = set(row) - REQUIRED_FIELDS
        if extra:
            problems.append(f"line {n}: unexpected field(s) {sorted(extra)}")
        if row.get("label") not in VALID_LABELS:
            problems.append(f"line {n}: label {row.get('label')!r} not in {sorted(VALID_LABELS)}")
        # Protocol 1.4: explicit, never implied, never defaulted.
        if row.get("numbering") not in VALID_NUMBERING:
            problems.append(
                f"line {n}: numbering {row.get('numbering')!r} not explicit; "
                f"protocol 1.4 requires one of {sorted(VALID_NUMBERING)}"
            )
        if not row.get("source_doi"):
            problems.append(f"line {n}: no source_doi; protocol 1.2(a) requires one")
        if not row.get("mutations"):
            problems.append(f"line {n}: empty mutations")
        muts = row.get("mutations") or []
        if len(muts) > 1 and not row.get("is_epistatic_set"):
            problems.append(
                f"line {n}: {len(muts)} mutations but is_epistatic_set is false; "
                "protocol 1.6 requires multi-mutation entries to be flagged"
            )

    ids = [r.get("entry_id") for r in rows]
    if ids != sorted(ids):
        problems.append("entries are not sorted by entry_id; protocol 1.9")
    if len(ids) != len(set(ids)):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        problems.append(f"duplicate entry_id: {dupes}")

    # One entry per (scaffold, mutations): the primary test assumes independence.
    keys = [(r.get("scaffold_id"), tuple(r.get("mutations") or ())) for r in rows]
    if len(keys) != len(set(keys)):
        dupes = sorted({str(k) for k in keys if keys.count(k) > 1})
        problems.append(f"duplicate (scaffold_id, mutations), breaks independence: {dupes}")

    return rows, problems


def summarise(rows: list[dict]) -> dict:
    by_label = Counter(r["label"] for r in rows)
    by_scaffold = Counter(r["scaffold_id"] for r in rows)
    eligible = [
        r for r in rows
        if r["label"] == "beneficial"
        and r["scaffold_id"] == "ispetase_wt"
        and not r["is_epistatic_set"]
    ]
    return {
        "entry_count": len(rows),
        "by_label": dict(sorted(by_label.items())),
        "by_scaffold": dict(sorted(by_scaffold.items())),
        "epistatic_sets": sum(1 for r in rows if r["is_epistatic_set"]),
        "eligible_for_primary_test": len(eligible),
        "eligible_mutations": [r["mutations"][0] for r in eligible],
        "negatives_and_neutral_ispetase": sum(
            1 for r in rows
            if r["scaffold_id"] == "ispetase_wt" and r["label"] in ("deleterious", "neutral")
        ),
        "distinct_source_dois": sorted({r["source_doi"] for r in rows}),
    }


def freeze_ordering() -> dict:
    """Ordering evidence. Dates for display, ancestry for proof, no hashes."""
    def first_commit_date(path: str) -> str | None:
        out = git("log", "--diff-filter=A", "--format=%ad", "--date=short", "--", path)
        return out.splitlines()[-1] if out else None

    def first_commit(path: str) -> str | None:
        out = git("log", "--diff-filter=A", "--format=%H", "--", path)
        return out.splitlines()[-1] if out else None

    protocol_c, bench_c, criterion_c = (
        first_commit(PROTOCOL), first_commit(BENCH_REL), first_commit(CRITERION)
    )

    ordered = None
    if protocol_c and bench_c:
        # Resolved here, not recorded: an ancestry fact, not a hash.
        res = subprocess.run(
            ("git", "merge-base", "--is-ancestor", protocol_c, bench_c),
            cwd=ROOT, capture_output=True, text=True,
        )
        ordered = res.returncode == 0
    criterion_ordered = None
    if criterion_c and bench_c:
        res = subprocess.run(
            ("git", "merge-base", "--is-ancestor", criterion_c, bench_c),
            cwd=ROOT, capture_output=True, text=True,
        )
        criterion_ordered = res.returncode == 0

    scorers_at_freeze = None
    tree = git("ls-tree", "-r", "--name-only", "benchmark-frozen-v1")
    if tree is not None:
        scorers_at_freeze = [
            p for p in tree.splitlines()
            if any(pat in p for pat in SCORER_PATTERNS)
        ]

    return {
        "protocol_first_commit_date": first_commit_date(PROTOCOL),
        "criterion_first_commit_date": first_commit_date(CRITERION),
        "benchmark_first_commit_date": first_commit_date(BENCH_REL),
        "dates_alone_prove_nothing": (
            "Every Phase 0 commit shares one date. Ordering is proven by commit "
            "ancestry, below, not by these dates."
        ),
        "protocol_is_ancestor_of_benchmark": ordered,
        "criterion_is_ancestor_of_benchmark": criterion_ordered,
        "scorer_paths_present_at_freeze_tag": scorers_at_freeze,
        "commit_hash_recorded": False,
        "commit_hash_rationale": (
            "D-015. A recorded hash adds no evidential value and would break under "
            "any future history rewrite, making these artefacts look tampered with. "
            "Content hash plus ancestry is robust to that."
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true",
                    help="verify only; never write")
    args = ap.parse_args()

    if not BENCH.exists():
        die(f"benchmark not found at {BENCH}")

    raw = BENCH.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()

    sha_path = BENCH.with_suffix(BENCH.suffix + ".sha256")
    meta_path = BENCH.with_suffix(BENCH.suffix + ".meta.json")

    print(f"benchmark   {BENCH.relative_to(ROOT).as_posix()}")
    print(f"bytes       {len(raw)}")
    print(f"sha256      {digest}")

    fmt_problems = check_canonical_bytes(raw)
    rows, entry_problems = check_entries(raw)
    problems = fmt_problems + entry_problems

    if problems:
        print("\nFORMAT / SCHEMA PROBLEMS")
        for p in problems:
            print(f"  - {p}")
        die(f"{len(problems)} problem(s); refusing to freeze a non-canonical benchmark")

    print("format      canonical (no BOM, no CR, trailing newline, sorted, UTF-8)")
    print(f"schema      {len(rows)} entries, all fields present, numbering explicit")

    # The refusal that gives the freeze its meaning.
    if sha_path.exists():
        recorded = sha_path.read_text(encoding="utf-8").strip().lower()
        if recorded != digest:
            print(f"\nrecorded    {recorded}")
            print(f"actual      {digest}")
            die(
                "the benchmark has CHANGED since it was frozen.\n"
                "  This file is never edited after freezing, and this script will not\n"
                "  rewrite the .sha256 to match altered data -- that would turn the\n"
                "  freeze proof into a rubber stamp.\n"
                "  If the change is intended, it becomes v2: known_variants.v2.jsonl,\n"
                "  a v2 protocol, a new tag, an entry in memory/DECISIONS.md, and BOTH\n"
                "  results reported. See docs/science/benchmark-protocol.md."
            )
        print("freeze      MATCHES the recorded sha256")
    elif args.verify:
        die(f"no {sha_path.name}; the benchmark has never been frozen")
    else:
        print("freeze      not yet frozen -> writing sha256 and meta")

    summary = summarise(rows)
    print(f"entries     {summary['by_label']}")
    print(f"scaffolds   {summary['by_scaffold']}")
    print(f"eligible    {summary['eligible_for_primary_test']} "
          f"(min_eligible_n = 10 -> "
          f"{'satisfied' if summary['eligible_for_primary_test'] >= 10 else 'NOT MET'})")

    ordering = freeze_ordering()
    if ordering["protocol_is_ancestor_of_benchmark"] is False:
        die("the protocol commit is NOT an ancestor of the benchmark commit; "
            "the pre-registration ordering cannot be shown")
    if ordering["scorer_paths_present_at_freeze_tag"]:
        die("scoring code exists in the tree at benchmark-frozen-v1: "
            f"{ordering['scorer_paths_present_at_freeze_tag']}")

    anc = ordering["protocol_is_ancestor_of_benchmark"]
    print(f"ordering    protocol is ancestor of benchmark: {anc}")
    print(f"scorers     none present at benchmark-frozen-v1: "
          f"{ordering['scorer_paths_present_at_freeze_tag'] == []}")

    if args.verify:
        print("\nVERIFY OK")
        return

    sha_path.write_bytes((digest + "\n").encode("utf-8"))

    meta = {
        "benchmark_file": BENCH_REL,
        "benchmark_version": "v1",
        "sha256": digest,
        "byte_length": len(raw),
        "protocol": PROTOCOL,
        "criterion": CRITERION,
        "curation_notes": "data/benchmark/CURATION-NOTES.md",
        "tag": "benchmark-frozen-v1",
        **summary,
        "freeze_ordering": ordering,
        "verify_commands": VERIFY_COMMANDS,
        "never_edit": (
            "v1 is never edited. A change of data, method or threshold requires "
            "v2 with a new protocol and tag, recorded in memory/DECISIONS.md, with "
            "both results reported."
        ),
    }
    meta_path.write_bytes(
        (json.dumps(meta, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")
    )

    print(f"\nwrote       {sha_path.relative_to(ROOT).as_posix()}")
    print(f"wrote       {meta_path.relative_to(ROOT).as_posix()}")
    print("FROZEN")


if __name__ == "__main__":
    main()
