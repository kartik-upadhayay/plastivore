"""The scaffold library validates at load time and drops what it cannot verify.

An entry that cannot be verified is DROPPED, not shipped with
`verified: false`. A missing scaffold is an absence anyone can see; an
unverified one produces plausible garbage that nobody can see.
"""

from __future__ import annotations

import json

import pytest

from plastivore.config import PATHS
from plastivore.errors import ScaffoldNotVerified
from plastivore.registry import scaffolds


@pytest.fixture()
def raw_entry():
    doc = json.loads(PATHS.scaffold_library.read_text(encoding="utf-8"))
    return doc["scaffolds"][0]


def _write(tmp_path, entry):
    p = tmp_path / "library.json"
    p.write_text(json.dumps({"schema_version": "1", "scaffolds": [entry]}),
                 encoding="utf-8")
    return p


def test_the_reference_scaffold_is_unchanged_by_the_library_growing():
    """Phase 8 grew the library. 6EQE's hand-curated entry did NOT move.

    It is the entry every other one was aligned to, and the benchmark is
    curated in its author numbering, so a derivation overwriting it would be
    circular. Its wider `esm_span` is deliberate too: the positions ESM-2 can
    score but ProteinMPNN cannot are what the app reports as dropped for
    coverage, and narrowing it would make that disclosure vanish by making the
    number zero.
    """
    scaffolds.load_library.cache_clear()
    s = scaffolds.get("ispetase_wt").scaffold
    assert s.verified is True
    assert s.catalytic_triad == {"S": 160, "D": 206, "H": 237}
    assert s.structure_coverage == (29, 290)
    assert s.excluded_author_nums == (291, 292, 293)
    assert len(s.provenance) >= 1
    assert scaffolds.get("ispetase_wt").esm_span == (1, 290)


def test_the_library_holds_six_to_eight_verified_entries():
    """The Phase 8 target. Six to eight, every one asserted at load."""
    scaffolds.load_library.cache_clear()
    lib = scaffolds.load_library()
    assert 6 <= len(lib) <= 8, f"library holds {len(lib)}"
    assert "ispetase_wt" in lib, "the reference must stay in the library"
    for sid, ls in lib.items():
        assert ls.scaffold.verified is True, f"{sid} is not verified"
        assert ls.scaffold.provenance, f"{sid} has no citation (criterion 4)"


def test_every_triad_type_checks_against_its_own_structure():
    """Criterion 2, re-asserted here rather than trusted from the file.

    The serine position must be a serine IN THAT STRUCTURE'S OWN NUMBERING.
    8GU5 is the case that matters: it is the same protein as 6EQE under
    different author numbering, and its triad is S134/D180/H211. A library
    that assumed a residue number means the same thing twice would put the
    veto on the wrong residues and propose mutating a live catalytic serine.
    """
    scaffolds.load_library.cache_clear()
    for sid, ls in scaffolds.load_library().items():
        by_num = {r.author_num: r.one_letter for r in ls.numbering.residues}
        for letter, pos in ls.scaffold.catalytic_triad.items():
            assert by_num.get(pos) == letter, (
                f"{sid} declares {letter}{pos} but the structure has "
                f"{by_num.get(pos)} there"
            )


def test_the_same_protein_under_two_numberings_is_not_confused():
    """6EQE and 8GU5 are both IsPETase wild type. Their triads differ by 26."""
    scaffolds.load_library.cache_clear()
    lib = scaffolds.load_library()
    if "ispetase_wt_alt" not in lib:
        pytest.skip("the alternative-numbering entry is not in the library")
    a = lib["ispetase_wt"].scaffold.catalytic_triad
    b = lib["ispetase_wt_alt"].scaffold.catalytic_triad
    assert a != b, "two depositions of one protein must not share a numbering"
    assert {a[k] - b[k] for k in ("S", "D", "H")} == {26}


def test_uniprot_is_recorded_but_author_offset_is_the_verified_field():
    s = scaffolds.get("ispetase_wt").scaffold
    # Confirmed from the 6EQE DBREF records, which map PDB 1-290 to UniProt
    # 1-290. A property of THIS deposition, not a general fact.
    assert s.uniprot == "A0A0K8P6T7"
    assert s.author_offset == 0


def test_a_structure_hash_mismatch_is_refused(tmp_path, raw_entry):
    bad = dict(raw_entry, pdb_sha256="0" * 64)
    scaffolds.load_library.cache_clear()
    with pytest.raises(ScaffoldNotVerified) as exc:
        scaffolds.load_library(_write(tmp_path, bad))
    assert "hash mismatch" in str(exc.value)
    scaffolds.load_library.cache_clear()


def test_an_entry_without_a_citation_is_refused(tmp_path, raw_entry):
    bad = dict(raw_entry, provenance=[])
    scaffolds.load_library.cache_clear()
    with pytest.raises(ScaffoldNotVerified) as exc:
        scaffolds.load_library(_write(tmp_path, bad))
    assert "citation" in str(exc.value)
    scaffolds.load_library.cache_clear()


def test_an_entry_without_a_triad_is_refused(tmp_path, raw_entry):
    bad = dict(raw_entry, catalytic_triad={})
    scaffolds.load_library.cache_clear()
    with pytest.raises(ScaffoldNotVerified) as exc:
        scaffolds.load_library(_write(tmp_path, bad))
    assert "catalytic triad" in str(exc.value)
    scaffolds.load_library.cache_clear()


def test_a_wrong_triad_is_dropped_not_degraded(tmp_path, raw_entry):
    """The key behaviour: it raises rather than returning verified: false."""
    bad = dict(raw_entry, catalytic_triad={"S": 161, "D": 206, "H": 237})
    scaffolds.load_library.cache_clear()
    with pytest.raises(ScaffoldNotVerified) as exc:
        scaffolds.load_library(_write(tmp_path, bad))
    assert "numbering map failed to assert" in str(exc.value)
    assert "position 161" in str(exc.value)
    scaffolds.load_library.cache_clear()


def test_an_entry_marked_unverified_is_refused(tmp_path, raw_entry):
    """The dropping rule, enforced literally.

    There is no partial admission. A library may not contain an entry marked
    unverified, because such an entry produces plausible garbage rather than
    an error -- which is strictly worse than the scaffold being absent.
    """
    bad = dict(raw_entry, verified=False)
    scaffolds.load_library.cache_clear()
    with pytest.raises(ScaffoldNotVerified) as exc:
        scaffolds.load_library(_write(tmp_path, bad))
    assert "dropped, not shipped with verified: false" in str(exc.value)
    scaffolds.load_library.cache_clear()


def test_sequence_matches_the_structure(raw_entry):
    s = scaffolds.get("ispetase_wt")
    assert s.scaffold.sequence == s.numbering.sequence
    assert len(s.scaffold.sequence) == 265
    assert s.scaffold.sequence.endswith("LEH")
