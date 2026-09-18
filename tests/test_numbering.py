"""Residue numbering, asserted against real coordinates.

THIS TEST MAY NOT BE SKIPPED OR MARKED XFAIL TO MAKE A BUILD PASS.

An off-by-one here does not crash. It places every mutation at the wrong
residue and produces a complete, well-formed, confidently presented set of
results that is wrong -- including the validation gate, which would then
report a number that means nothing.

It has TWO halves, and the second matters as much as the first:

  * 6EQE MUST PASS. The happy path.
  * 8GU5 under 6EQE numbering MUST RAISE. 8GU5 is the same protein numbered
    2-264; its triad does not type-check at 160/206/237. A test that only
    proves the happy path proves very little.

See ADR-001, D-005 and D-023.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from plastivore.config import PATHS
from plastivore.errors import NumberingMismatch
from plastivore.registry.structures import (
    build_numbering_map,
    check_mutations,
    geometry,
    parse_pdb_chain,
)
from plastivore.types import Numbering

TRIAD = {"S": 160, "D": 206, "H": 237}


@pytest.fixture(scope="module")
def eqe():
    return parse_pdb_chain(PATHS.structures / "6eqe.pdb", "A")


@pytest.fixture(scope="module")
def eqe_map(eqe):
    return build_numbering_map(
        eqe,
        scaffold_id="ispetase_wt",
        triad=TRIAD,
        excluded_author_nums=(291, 292, 293),
        author_offset=0,
    )


# --------------------------------------------------------------------------
# 6EQE -- the happy path, asserted against the real file
# --------------------------------------------------------------------------


def test_6eqe_parses_to_the_measured_shape(eqe):
    assert len(eqe) == 265, "6EQE chain A resolves 265 CA atoms"
    assert eqe[0].author_num == 29
    assert eqe[-1].author_num == 293


def test_6eqe_has_no_internal_gaps(eqe_map):
    assert eqe_map.internal_gaps == ()


def test_6eqe_tail_is_the_leh_tag_remnant(eqe_map):
    """291-293 really do read LEH. Confirmed, not assumed.

    This is why 6EQE is not a contiguous window of its UniProt record, and
    therefore why aligning to UniProt silently produced 10.6% identity.
    """
    tail = "".join(eqe_map.residue_at(n).one_letter for n in (291, 292, 293))
    assert tail == "LEH"
    assert eqe_map.excluded_author_nums == (291, 292, 293)


def test_6eqe_catalytic_triad_type_checks(eqe_map):
    assert eqe_map.residue_at(160).one_letter == "S"
    assert eqe_map.residue_at(206).one_letter == "D"
    assert eqe_map.residue_at(237).one_letter == "H"


def test_6eqe_coverage_is_29_to_290(eqe_map):
    assert eqe_map.coverage == (29, 290)
    assert eqe_map.in_coverage(29)
    assert eqe_map.in_coverage(290)
    assert not eqe_map.in_coverage(291), "the LEH remnant is outside coverage"


def test_6eqe_author_offset_is_zero_but_is_declared_not_derived(eqe_map):
    """0 is a coincidence of THIS deposition, not a fact about PDB files."""
    assert eqe_map.author_offset == 0
    assert eqe_map.to_author(160, Numbering.PDB_AUTHOR) == 160
    assert eqe_map.to_author(160, Numbering.UNIPROT) == 160


# --------------------------------------------------------------------------
# 8GU5 -- the negative case. This is the half that matters.
# --------------------------------------------------------------------------


def test_8gu5_is_the_same_protein_under_different_numbering():
    res = parse_pdb_chain(PATHS.structures / "8gu5.pdb", "A")
    nums = [r.author_num for r in res]
    assert min(nums) == 2 and max(nums) == 264, (
        "8GU5 numbers the same protein 2-264, not 29-293"
    )


def test_8gu5_under_6eqe_numbering_raises_and_names_every_position():
    """The whole point of the module, demonstrated on a real file."""
    res = parse_pdb_chain(PATHS.structures / "8gu5.pdb", "A")

    with pytest.raises(NumberingMismatch) as exc:
        build_numbering_map(res, scaffold_id="8gu5_wrong_numbering", triad=TRIAD)

    msg = str(exc.value)
    for pos in (160, 206, 237):
        assert f"position {pos}" in msg, f"must name position {pos}"
    assert exc.value.disagreements, "must carry the structured disagreements"
    assert len(exc.value.disagreements) == 3


def test_8gu5_triad_positions_actually_hold_the_wrong_residues():
    """Recorded explicitly so the failure is understood, not just observed."""
    res = parse_pdb_chain(PATHS.structures / "8gu5.pdb", "A")
    by_num = {r.author_num: r.one_letter for r in res}
    assert (by_num[160], by_num[206], by_num[237]) == ("D", "I", "D")


@pytest.mark.parametrize("offset", [0, 27, 28])
def test_no_naive_offset_recovers_the_8gu5_triad(offset):
    """A single global author_offset cannot fix this, which is the lesson.

    An offset is correct only when numbering is contiguous AND shifted. Here
    it is neither, and an offset-based map would place every mutation wrongly
    while raising nothing.
    """
    res = parse_pdb_chain(PATHS.structures / "8gu5.pdb", "A")
    by_num = {r.author_num: r.one_letter for r in res}
    got = tuple(by_num.get(p - offset) for p in (160, 206, 237))
    assert got != ("S", "D", "H"), f"offset {offset} unexpectedly matched"


# --------------------------------------------------------------------------
# Mutation checking against the frozen benchmark
# --------------------------------------------------------------------------


def _benchmark_rows():
    return [
        json.loads(line)
        for line in PATHS.benchmark.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_every_ispetase_benchmark_mutation_matches_6eqe(eqe_map):
    """All 27 IsPETase mutations in the frozen benchmark, protocol 1.4."""
    rows = [r for r in _benchmark_rows() if r["scaffold_id"] == "ispetase_wt"]
    assert rows, "benchmark has no IsPETase entries"

    checked = 0
    for row in rows:
        numbering = Numbering(row["numbering"])
        check_mutations(eqe_map, row["mutations"], numbering)  # raises on mismatch
        checked += len(row["mutations"])
    assert checked == 27


def test_a_wrong_wild_type_residue_is_rejected(eqe_map):
    # 160 is a serine, so claiming alanine must fail.
    with pytest.raises(NumberingMismatch) as exc:
        check_mutations(eqe_map, ["A160S"])
    assert "position 160" in str(exc.value)


def test_a_position_outside_coverage_is_rejected(eqe_map):
    with pytest.raises(NumberingMismatch):
        check_mutations(eqe_map, ["S999A"])


# --------------------------------------------------------------------------
# LCC -- the correction, proven against coordinates
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def lcc_map():
    res = parse_pdb_chain(PATHS.structures / "4eb0.pdb", "A")
    return build_numbering_map(res, scaffold_id="lcc_wt", author_offset=0)


def test_lcc_benchmark_entries_verify(lcc_map):
    """F243I / D238C / S283C / Y127G all match 4EB0."""
    check_mutations(lcc_map, ["F243I", "D238C", "S283C", "Y127G"])


def test_the_transposed_disulfide_is_rejected_on_the_correct_scaffold(lcc_map):
    """The planning handoff gave S238C-D283C. LCC has Asp238 and Ser283.

    Note this is caught only against the CORRECT scaffold: IsPETase genuinely
    has Ser238, so `S238C` passes there by coincidence. That is precisely why
    `scaffold_id` is mandatory on every benchmark entry.
    """
    with pytest.raises(NumberingMismatch):
        check_mutations(lcc_map, ["S238C"])
    with pytest.raises(NumberingMismatch):
        check_mutations(lcc_map, ["D283C"])


def test_s238c_passes_on_ispetase_by_coincidence(eqe_map):
    """Documents the trap rather than leaving it to be rediscovered."""
    assert eqe_map.residue_at(238).one_letter == "S"
    check_mutations(eqe_map, ["S238C"])  # passes here, and would be wrong


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------


def test_geometry_shapes_and_ranges(eqe_map):
    g = geometry(eqe_map)
    n = len(eqe_map.residues)
    assert g.n_neighbors_8.shape == (n,)
    assert g.n_neighbors_10.shape == (n,)
    assert g.burial.shape == (n,)
    assert 0.0 <= g.burial.min() and g.burial.max() <= 1.0
    # A 10 A shell must contain at least as many neighbours as an 8 A shell.
    assert np.all(g.n_neighbors_10 >= g.n_neighbors_8)


def test_triad_residues_are_zero_distance_from_the_triad(eqe_map):
    g = geometry(eqe_map)
    for pos in TRIAD.values():
        assert g.for_author(pos)["min_triad_distance_A"] == pytest.approx(0.0)


def test_triad_distances_are_reported_per_residue(eqe_map):
    g = geometry(eqe_map)
    assert set(g.triad_distances) == {"S160", "D206", "H237"}
    # The catalytic serine and histidine sit close together in a serine
    # hydrolase; this is a sanity check on the geometry, not a claim.
    i = eqe_map.index_of(160)
    assert g.triad_distances["H237"][i] < 15.0


def test_buried_and_exposed_residues_are_distinguishable(eqe_map):
    g = geometry(eqe_map)
    assert g.burial.max() > g.burial.min(), "burial must vary across a real fold"
    assert g.centroid_distance_A.min() < g.centroid_distance_A.max()
