"""The order sheet: CSV, FASTA and a run manifest.

WHAT THIS IS FOR. Everything upstream of here is a screen. This is the part
somebody can act on: a file a lab could put in front of a synthesis vendor.
That is exactly why it is the most dangerous thing in the project. A screen
carries its caveats in the layout around it; a CSV pasted into an ordering
portal carries nothing at all unless the file itself carries it.

So three rules shape this module.

  1. THE CAVEAT TRAVELS WITH THE SEQUENCE. Every FASTA description line says
     the sequence is a computational prediction with no wet-lab validation.
     The FASTA is the file that gets pasted into an order form, so it is the
     one that has to survive being separated from everything else.

  2. NO NUMBER GAINS PRECISION ON THE WAY OUT. The carbon figure is an
     interval in the model and it is two columns here. There is no mean, no
     midpoint, no "expected" column, and `test_export.py` fails if one ever
     appears - the same rule `fmt.js` and `Interval.__getattr__` enforce on
     the other two surfaces.

  3. THE MANIFEST IS WHAT MAKES THE CSV TRUSTWORTHY. On its own a table of
     mutations is an assertion. Beside a manifest naming the scaffold hash,
     the benchmark hash, the gate verdict, every scorer version and the exact
     feedstock, it is a claim somebody can go and check.

DETERMINISM. The CSV and the FASTA are byte-identical for the same design, so
their hashes mean something. Everything that varies between runs - the clock,
the elapsed milliseconds - lives in the manifest and nowhere else.

ENCODING. UTF-8 with NO BOM, LF line endings, and the CSV is deliberately
ASCII-only: no degree sign, no subscript two, no en dash. Excel's CSV import
still guesses the encoding of a BOM-less file on some installs, and a mangled
header is the kind of thing nobody notices until a vendor quotes for the wrong
construct. Units go in the column names, spelled out.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from plastivore.score.combine import variant_sequence
from plastivore.version import APP_VERSION, SCORER_VERSIONS

# The CSV contract. Units are IN THE COLUMN NAME, because a number whose unit
# lives in a separate document is a number that will eventually be read wrong.
CSV_COLUMNS: tuple[str, ...] = (
    "variant_id",
    "mutations",
    "n_mutations",
    "is_knee",
    "pareto_rank",
    "on_front_boundary",
    "active_site_zone",
    "min_triad_dist_A",
    "burial_0_to_1",
    "esm2_masked_marginal_raw",
    # The sum divided by the number of substitutions. Shipped beside the
    # sum because the sum GROWS WITH n by construction, so comparing a
    # two-mutant with a five-mutant on it alone is comparing lengths.
    "esm2_per_substitution_mean",
    "esm2_masked_marginal_percentile",
    "feedstock_fit_raw_0_to_1",
    "co2e_per_tonne_low_kg",
    "co2e_per_tonne_high_kg",
    "co2e_annual_low_t",
    "co2e_annual_high_t",
    "warnings",
    "protein_sequence",
)

# Anything that would collapse an interval to a single number. The export is
# the third surface where this rule has to hold, after `fmt.js` and
# `Interval.__getattr__`, and it is the surface where a breach would leave the
# building.
FORBIDDEN_COLUMN_WORDS = (
    "mean", "midpoint", "mid_", "_mid", "centre", "center", "average",
    "expected", "typical", "best_estimate",
)

# THE ONE COLUMN ALLOWED TO CARRY A BANNED WORD, named rather than excused.
#
# The ban exists to stop an INTERVAL being collapsed into a single number: the
# virgin polyester footprint is 2.2-6.5 kg CO2e/kg, and a midpoint of 4.35 is a
# figure no source supports. This column is not that. It is a SUM OVER n
# SUBSTITUTIONS DIVIDED BY n - one number in, one number out, no range
# anywhere - and it is the only fair way to compare a two-mutant against a
# five-mutant, because the sum grows with n by construction.
#
# It sits here, as an explicit exception with its reason attached, rather than
# being renamed to slip past the word list. Dodging a tripwire by rewording is
# how a tripwire stops working; the list keeps its teeth for everything else.
INTERVAL_WORD_EXEMPT: frozenset[str] = frozenset({
    "esm2_per_substitution_mean",
})

FASTA_WRAP = 60

_NOT_VALIDATED = (
    "computational prediction, no wet-lab validation, not a measurement"
)


@dataclass(frozen=True)
class Bundle:
    """The three files, in memory, with their hashes."""

    csv_text: str
    fasta_text: str
    manifest: dict[str, Any]
    run_id: str
    csv_sha256: str = ""
    fasta_sha256: str = ""
    files: dict[str, Path] = field(default_factory=dict)

    @property
    def manifest_text(self) -> str:
        return json.dumps(self.manifest, indent=2, sort_keys=False) + "\n"

    def preview_rows(self, n: int = 3) -> list[dict[str, str]]:
        """The first `n` data rows, for the export panel to render inline.

        The panel shows the REAL first rows of the REAL file rather than a
        mock-up, so what a judge sees on screen is what is on disk.
        """
        reader = csv.DictReader(io.StringIO(self.csv_text))
        out: list[dict[str, str]] = []
        for i, row in enumerate(reader):
            if i >= n:
                break
            out.append(dict(row))
        return out


# --------------------------------------------------------------------------
# The three files
# --------------------------------------------------------------------------


def _sequence_for(design: dict, candidate: Any) -> str:
    """The full variant sequence, or '' if the numbering will not support it.

    `variant_sequence` asserts the wild-type residue at every position and
    raises if one disagrees. That raise is the point: a silent mismatch would
    emit a plausible sequence for the wrong protein, and a vendor would
    synthesise it.
    """
    s = design["scaffold"]
    base = s.esm_sequence
    # `esm_index` maps an author number to a 0-based index; the offset is what
    # that mapping implies for position 1.
    first = s.numbering.residues[0].author_num
    offset = first - s.esm_index(first)
    return variant_sequence(base, candidate.mutations, offset=offset)


def _fmt(x: Any, dp: int) -> str:
    """A fixed-precision field, or empty. Never a rounded-to-tidy number."""
    if x is None:
        return ""
    if isinstance(x, bool):
        return "true" if x else "false"
    try:
        return f"{float(x):.{dp}f}"
    except (TypeError, ValueError):
        return str(x)


def render_csv(design: dict) -> str:
    """One row per shortlisted variant, in shortlist order."""
    buf = io.StringIO(newline="")
    # `lineterminator` is set explicitly: csv defaults to CRLF, and mixing
    # that with the LF everything else here writes would make the file's hash
    # depend on which writer touched it last.
    w = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(CSV_COLUMNS)

    for r in design["shortlist"]:
        c = r["candidate"]
        pt, an = r["co2e_per_tonne"], r["co2e_annual"]
        w.writerow([
            r["variant_id"],
            ";".join(c.mutations),
            c.n_mutations,
            "true" if r["is_knee"] else "false",
            r["pareto_rank"],
            "true" if r["crowding"] == float("inf") else "false",
            r["active_site_zone"],
            _fmt(c.min_triad_distance_A, 3),
            _fmt(c.burial, 4),
            _fmt(c.esm_score, 5),
            _fmt(c.esm_score / c.n_mutations, 5),
            _fmt(r["esm_percentile"], 2),
            _fmt(r["fit"], 8),
            _fmt(pt.low, 3),
            _fmt(pt.high, 3),
            _fmt(an.low, 3),
            _fmt(an.high, 3),
            ";".join(c.warnings),
            _sequence_for(design, c),
        ])

    text = buf.getvalue()
    _assert_ascii(text, "CSV")
    return text


def render_fasta(design: dict) -> str:
    """One record per variant, each carrying its own warning.

    The description line is not decoration. This is the file somebody pastes
    into a synthesis portal, and at that moment it is the only thing left
    saying the sequence was never made.
    """
    s = design["scaffold"]
    out: list[str] = []
    for r in design["shortlist"]:
        c = r["candidate"]
        seq = _sequence_for(design, c)
        header = (
            f">{r['variant_id']} {s.scaffold.pdb_id}_{s.scaffold.chain}"
            f" mutations={'/'.join(c.mutations)}"
            f" len={len(seq)}"
            f" | {_NOT_VALIDATED}"
        )
        out.append(header)
        for i in range(0, len(seq), FASTA_WRAP):
            out.append(seq[i:i + FASTA_WRAP])
    text = "\n".join(out) + "\n"
    _assert_ascii(text, "FASTA")
    return text


def build_manifest(
    design: dict,
    *,
    csv_sha256: str,
    fasta_sha256: str,
    gate: Any = None,
    run_id: str = "",
) -> dict[str, Any]:
    """Everything needed to reproduce the two files beside it, and to check them.

    A manifest that only described the run would be a log. This one names the
    INPUTS that determine the output - scorer versions, the scaffold's hash,
    the benchmark's hash, the exact feedstock - so the question "would I get
    this same CSV" has an answer that does not require trusting us.
    """
    s = design["scaffold"]
    spec = design["spec"]
    pareto = design["pareto"]
    vet = design["vetoes"]

    manifest: dict[str, Any] = {
        "run_id": run_id,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "app_version": APP_VERSION,
        "what_this_is": (
            "A PRIORITISED HYPOTHESIS LIST from a computational search. "
            "No variant here has been expressed, purified or assayed. "
            "Nothing in this bundle is a measurement."
        ),
        "scaffold": {
            "id": s.id,
            "display_name": s.scaffold.display_name,
            "organism": s.scaffold.organism,
            "uniprot": s.scaffold.uniprot,
            "pdb_id": s.scaffold.pdb_id,
            "chain": s.scaffold.chain,
            # BOTH hashes, because they pin different things. The coordinates
            # decide every geometric column in the CSV; the sequence decides
            # every exported protein_sequence. A bundle that pinned only one
            # of them could be reproduced from the wrong half.
            "structure_sha256": s.scaffold.pdb_sha256,
            "sequence_sha256": s.scaffold.sequence_sha256,
            "structure_coverage": list(s.scaffold.structure_coverage),
            "catalytic_triad": dict(s.scaffold.catalytic_triad),
            "verified": s.scaffold.verified,
            "provenance": list(s.scaffold.provenance),
        },
        "scorers": dict(SCORER_VERSIONS),
        "feedstock": spec.as_dict(),
        "search": {
            "proposed": design["n_proposed"],
            "ranked": design["n_candidates"],
            "single_mutants": design["n_singles"],
            "combinations": design["n_combinations"],
            "fronts": pareto.n_fronts,
            "front1_size": int(pareto.front1_indices.size),
            "dropped_for_coverage": pareto.dropped_for_coverage,
            "dropped_reasons": dict(pareto.dropped_reasons),
            "vetoed": vet.vetoed,
            "veto_reasons": dict(vet.reasons),
            "first_shell_flagged": vet.first_shell,
        },
        "selection_rule": (
            "Every row is on FRONT 1: non-dominated, meaning nothing else "
            "beats it on both objectives at once. Rows are ordered by "
            "closeness to the ideal point (Hwang and Yoon's TOPSIS "
            "coefficient), where 1.0 would be best on both axes "
            "simultaneously - unreachable by any real candidate - and 0.5 is "
            "a candidate as far from that ideal as from its opposite. "
            "Nothing from front 2 or below appears here. The KNEE, the "
            "sharpest corner of the trade-off, is flagged where it falls; it "
            "is a suggestion about shape rather than a ranking, so it is not "
            "always the first row."
        ),
        "fit_axis": design["fit_axis"],
        "ranking_sensitivity": design["ranking_sensitivity"],
        "caveats": list(design["caveats"]),
        "files": {
            "shortlist.csv": {"sha256": csv_sha256},
            "shortlist.fasta": {"sha256": fasta_sha256},
        },
        "timing_ms": {
            "layer_b_total": design["layer_b_ms"],
            "stages": dict(design["stage_ms"]),
        },
    }

    if gate is not None:
        manifest["validation_gate"] = {
            "overall": getattr(getattr(gate, "overall", None), "value", None)
            or str(getattr(gate, "overall", "")),
            "benchmark_sha256": getattr(gate, "benchmark_sha256", None),
            "benchmark_entry_count": getattr(gate, "benchmark_entry_count", None),
            "token_fingerprint": getattr(
                getattr(gate, "token", None), "fingerprint", None
            ),
            "note": (
                "The design endpoint returns 409 without a server-minted "
                "token, so this bundle could not have been produced without "
                "the gate passing first."
            ),
        }

    return manifest


# --------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _assert_ascii(text: str, what: str) -> None:
    try:
        text.encode("ascii")
    except UnicodeEncodeError as exc:
        bad = text[exc.start:exc.end]
        raise ValueError(
            f"{what} contains the non-ASCII character {bad!r} at {exc.start}. "
            f"This file is written without a BOM, and some spreadsheet imports "
            f"guess the encoding of a BOM-less file - a mangled header is the "
            f"kind of thing nobody notices until a vendor quotes for the wrong "
            f"construct. Put units in the column name in plain letters."
        ) from exc


def build_bundle(design: dict, *, gate: Any = None) -> Bundle:
    """The three artefacts in memory. Nothing is written."""
    csv_text = render_csv(design)
    fasta_text = render_fasta(design)
    csv_sha, fasta_sha = _sha(csv_text), _sha(fasta_text)

    # The run id is derived from the CONTENT, not from the clock. Two runs of
    # the same feedstock produce the same id, which is what makes it useful
    # for saying "this is the same order sheet as yesterday's".
    run_id = _sha(csv_text + fasta_text)[:12]

    return Bundle(
        csv_text=csv_text,
        fasta_text=fasta_text,
        manifest=build_manifest(
            design,
            csv_sha256=csv_sha,
            fasta_sha256=fasta_sha,
            gate=gate,
            run_id=run_id,
        ),
        run_id=run_id,
        csv_sha256=csv_sha,
        fasta_sha256=fasta_sha,
    )


def write_bundle(design: dict, out_dir: Path, *, gate: Any = None) -> Bundle:
    """Write the three files under `out_dir/<run_id>/` and return the bundle.

    Files are written with `newline=""` and explicit LF, so the bytes on disk
    are the bytes that were hashed. On Windows the default translation would
    turn every LF into CRLF and every hash in the manifest would be wrong
    about the file sitting next to it.
    """
    b = build_bundle(design, gate=gate)
    target = Path(out_dir) / b.run_id
    target.mkdir(parents=True, exist_ok=True)

    written: dict[str, Path] = {}
    for name, text in (
        ("shortlist.csv", b.csv_text),
        ("shortlist.fasta", b.fasta_text),
        ("run_manifest.json", b.manifest_text),
    ):
        p = target / name
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        written[name] = p

    return Bundle(
        csv_text=b.csv_text,
        fasta_text=b.fasta_text,
        manifest=b.manifest,
        run_id=b.run_id,
        csv_sha256=b.csv_sha256,
        fasta_sha256=b.fasta_sha256,
        files=written,
    )
