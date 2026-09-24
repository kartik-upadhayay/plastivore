"""The order sheet is the one artefact that leaves the building.

A screen carries its caveats in the layout around it. A CSV pasted into a
synthesis portal carries nothing at all unless the file itself carries it, so
the rules that are conventions elsewhere are contracts here.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import pathlib

import pytest

from plastivore.cli import run_design
from plastivore.export import CSV_COLUMNS, build_bundle, write_bundle
from plastivore.export.ordersheet import (
    FORBIDDEN_COLUMN_WORDS,
    INTERVAL_WORD_EXEMPT,
)
from plastivore.types import FeedstockSpec


@pytest.fixture(scope="module")
def design():
    return run_design("ispetase_wt", FeedstockSpec(), top_k=5)


@pytest.fixture(scope="module")
def bundle(design):
    return build_bundle(design)


@pytest.fixture(scope="module")
def rows(bundle):
    return list(csv.DictReader(io.StringIO(bundle.csv_text)))


# --------------------------------------------------------------------------
# The interval rule, on the surface where a breach would leave the building
# --------------------------------------------------------------------------


def test_no_column_collapses_an_interval_to_one_number():
    """The third surface for this rule, after fmt.js and Interval.__getattr__.

    The virgin polyester footprint is 2.2-6.5 kg CO2e/kg. A midpoint of 4.35
    is a number no source supports, and once it exists in a spreadsheet it
    reaches a slide.
    """
    for col in CSV_COLUMNS:
        if col in INTERVAL_WORD_EXEMPT:
            continue        # named exception, justified at its definition
        low = col.lower()
        for bad in FORBIDDEN_COLUMN_WORDS:
            assert bad not in low, f"column {col!r} collapses an interval"


def test_the_carbon_figure_is_exported_as_two_columns(rows):
    for r in rows:
        lo = float(r["co2e_per_tonne_low_kg"])
        hi = float(r["co2e_per_tonne_high_kg"])
        assert lo <= hi
        assert float(r["co2e_annual_low_t"]) <= float(r["co2e_annual_high_t"])


def test_every_unit_is_in_its_own_column_name():
    """A number whose unit lives in another document gets read wrong."""
    for col in ("co2e_per_tonne_low_kg", "co2e_per_tonne_high_kg",
                "co2e_annual_low_t", "co2e_annual_high_t",
                "min_triad_dist_A", "burial_0_to_1",
                "feedstock_fit_raw_0_to_1"):
        assert col in CSV_COLUMNS


# --------------------------------------------------------------------------
# The caveat has to travel with the sequence
# --------------------------------------------------------------------------


def test_every_fasta_record_says_it_was_never_made(bundle, design):
    """The FASTA is what gets pasted into an ordering form.

    At that moment it is the only thing left saying this is a prediction.
    """
    headers = [ln for ln in bundle.fasta_text.splitlines() if ln.startswith(">")]
    assert len(headers) == len(design["shortlist"])
    for h in headers:
        low = h.lower()
        assert "no wet-lab validation" in low
        assert "not a measurement" in low


def test_the_manifest_says_what_the_bundle_is_before_anything_else(bundle):
    what = bundle.manifest["what_this_is"].lower()
    assert "hypothesis" in what
    assert "nothing in this bundle is a measurement" in what
    assert "expressed" in what or "assayed" in what


def test_the_manifest_carries_the_servers_caveats(bundle, design):
    assert bundle.manifest["caveats"] == list(design["caveats"])
    assert bundle.manifest["caveats"], "a bundle with no caveats is not shippable"


def test_the_manifest_names_the_selection_rule(bundle):
    """`PV-001` has to explain itself outside the app too."""
    rule = bundle.manifest["selection_rule"].lower()
    assert "knee" in rule
    assert "trade-off" in rule or "trade off" in rule


# --------------------------------------------------------------------------
# Reproducibility
# --------------------------------------------------------------------------


def test_the_manifest_names_everything_that_determines_the_output(bundle):
    m = bundle.manifest
    assert m["scorers"], "scorer versions decide the numbers"
    assert m["scaffold"]["pdb_id"]
    assert m["scaffold"]["structure_sha256"], "the coordinates must be pinned"
    assert m["scaffold"]["sequence_sha256"], "the sequence must be pinned too"
    assert m["feedstock"], "the spec is the whole Layer B input"
    assert m["search"]["ranked"] > 0


def test_the_hashes_in_the_manifest_describe_the_files_beside_them(bundle):
    assert bundle.manifest["files"]["shortlist.csv"]["sha256"] == (
        hashlib.sha256(bundle.csv_text.encode("utf-8")).hexdigest()
    )
    assert bundle.manifest["files"]["shortlist.fasta"]["sha256"] == (
        hashlib.sha256(bundle.fasta_text.encode("utf-8")).hexdigest()
    )


def test_the_same_design_exports_byte_identical_files(design):
    """Otherwise the hashes are decoration.

    Everything that varies between runs - the clock, the elapsed milliseconds -
    lives in the manifest and nowhere else.
    """
    a, b = build_bundle(design), build_bundle(design)
    assert a.csv_text == b.csv_text
    assert a.fasta_text == b.fasta_text
    assert a.run_id == b.run_id


def test_a_different_feedstock_gives_a_different_run_id(design):
    other = run_design(
        "ispetase_wt", FeedstockSpec(process_temp_c=35.0), top_k=5
    )
    assert build_bundle(design).run_id != build_bundle(other).run_id


# --------------------------------------------------------------------------
# The sequence is the dangerous field
# --------------------------------------------------------------------------


def test_the_exported_sequence_actually_carries_the_mutations(rows, design):
    """A plausible sequence for the wrong protein is the worst possible bug.

    Checked here rather than trusted: every substitution must be present at
    its own position, and the rest of the chain must be untouched.
    """
    base = design["scaffold"].esm_sequence
    s = design["scaffold"]
    first = s.numbering.residues[0].author_num
    offset = first - s.esm_index(first)

    for r in rows:
        seq = r["protein_sequence"]
        assert len(seq) == len(base), "a substitution must not change the length"
        moved = set()
        for m in r["mutations"].split(";"):
            wt, pos, mt = m[0], int(m[1:-1]), m[-1]
            i = pos - offset
            assert base[i] == wt, f"{m} does not name the wild-type residue"
            assert seq[i] == mt, f"{m} is not present in the exported sequence"
            moved.add(i)
        for i, (a, b) in enumerate(zip(base, seq)):
            if i not in moved:
                assert a == b, f"position {i} changed but no mutation names it"


def test_the_sequence_is_plain_uppercase_protein(rows):
    ok = set("ACDEFGHIKLMNPQRSTVWY")
    for r in rows:
        assert set(r["protein_sequence"]) <= ok, "a non-standard residue got out"


# --------------------------------------------------------------------------
# Encoding and shape
# --------------------------------------------------------------------------


def test_the_files_are_ascii_so_no_import_can_mangle_them(bundle):
    """Written without a BOM, and some spreadsheet imports guess from there."""
    bundle.csv_text.encode("ascii")
    bundle.fasta_text.encode("ascii")


def test_line_endings_are_lf_everywhere(bundle):
    """csv defaults to CRLF; mixing it with LF makes the hash depend on the writer."""
    assert "\r" not in bundle.csv_text
    assert "\r" not in bundle.fasta_text
    assert "\r" not in bundle.manifest_text


def test_the_csv_header_is_the_published_contract(bundle):
    first = bundle.csv_text.splitlines()[0]
    assert first == ",".join(CSV_COLUMNS)


def test_one_row_per_shortlisted_variant(rows, design):
    assert len(rows) == len(design["shortlist"])
    assert [r["variant_id"] for r in rows] == [
        v["variant_id"] for v in design["shortlist"]
    ]


def test_exactly_one_row_is_marked_the_knee(rows):
    assert sum(1 for r in rows if r["is_knee"] == "true") == 1
    assert rows[0]["is_knee"] == "true", "the knee leads the file as it leads the table"


def test_the_preview_is_the_real_first_rows(bundle, rows):
    """The panel renders the file, not a mock-up of it."""
    preview = bundle.preview_rows(3)
    assert len(preview) == min(3, len(rows))
    for got, want in zip(preview, rows):
        assert got == want


def test_written_files_match_their_hashes_on_disk(design, tmp_path):
    """On Windows the default newline translation would break every hash."""
    b = write_bundle(design, tmp_path)
    csv_path = b.files["shortlist.csv"]
    raw = csv_path.read_bytes()
    assert b"\r\n" not in raw, "LF was translated to CRLF on the way to disk"
    assert hashlib.sha256(raw).hexdigest() == b.csv_sha256

    fasta = b.files["shortlist.fasta"].read_bytes()
    assert hashlib.sha256(fasta).hexdigest() == b.fasta_sha256

    manifest = json.loads(b.files["run_manifest.json"].read_text(encoding="utf-8"))
    assert manifest["files"]["shortlist.csv"]["sha256"] == b.csv_sha256


def test_the_bundle_lands_in_a_folder_named_by_its_content(design, tmp_path):
    b = write_bundle(design, tmp_path)
    assert b.files["shortlist.csv"].parent.name == b.run_id
    assert sorted(p.name for p in b.files["shortlist.csv"].parent.iterdir()) == [
        "run_manifest.json", "shortlist.csv", "shortlist.fasta",
    ]


def test_the_interval_word_exemption_stays_narrow_and_justified():
    """An exception list is only safe while it is small and argued.

    One column is allowed to say "mean": the per-substitution mean, which is a
    sum divided by a count rather than an interval collapsed to a midpoint. If
    this list ever grows, the word ban has stopped being a tripwire.
    """
    assert INTERVAL_WORD_EXEMPT == {"esm2_per_substitution_mean"}
    assert all(c in CSV_COLUMNS for c in INTERVAL_WORD_EXEMPT)

    src = (
        pathlib.Path(__file__).resolve().parents[1]
        / "src" / "plastivore" / "export" / "ordersheet.py"
    ).read_text(encoding="utf-8")
    block = src.split("INTERVAL_WORD_EXEMPT")[0][-1200:]
    assert "not that" in block.lower() or "is not" in block.lower(), (
        "the exemption must carry the reason it is not an interval collapse"
    )


def test_the_per_substitution_mean_is_the_sum_over_n(rows):
    """The column has to be what its name says, on every row."""
    for r in rows:
        total = float(r["esm2_masked_marginal_raw"])
        n = int(r["n_mutations"])
        assert abs(float(r["esm2_per_substitution_mean"]) - total / n) < 1e-4
