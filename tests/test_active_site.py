"""The active-site veto, and the fact that it is actually applied.

THE POINT OF THIS FILE: `score/active_site.py` was written, documented and
then never called. Nothing mutating the catalytic serine reached the top of the
shortlist, but only because ESM-2 scores such a substitution very badly - the
protection was luck, not enforcement, and luck is exactly what a hard veto
exists to replace.

So the central test here is not that the classifier works. It is that
`run_design` REMOVES what the classifier vetoes, and REPORTS how many.
"""

from __future__ import annotations

import os
import re

import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from plastivore.score.active_site import (  # noqa: E402
    FIRST_SHELL_A,
    VETO_REASON,
    classify_candidate,
    classify_position,
    veto_report,
)
from plastivore.types import ActiveSiteZone  # noqa: E402

TRIAD = {"S": 160, "D": 206, "H": 237}
MUT = re.compile(r"^[A-Z](\d+)[A-Z]$")


def positions_of(mutations) -> set[int]:
    return {int(MUT.match(m).group(1)) for m in mutations}


# --------------------------------------------------------------------------
# Classification
# --------------------------------------------------------------------------


@pytest.mark.parametrize("pos", [160, 206, 237])
def test_every_triad_residue_is_vetoed(pos):
    v = classify_position(pos, triad=TRIAD, min_triad_distance_A=0.0)
    assert v.vetoed is True
    assert v.zone is ActiveSiteZone.TRIAD
    assert v.reason == VETO_REASON
    assert v.penalty == 0.0


def test_first_shell_is_flagged_but_never_vetoed():
    """The first shell is where real activity gains come from."""
    v = classify_position(88, triad=TRIAD, min_triad_distance_A=FIRST_SHELL_A - 0.5)
    assert v.vetoed is False
    assert v.is_first_shell is True
    assert "first shell" in v.reason
    assert 0.0 < v.penalty < 1.0


def test_a_distal_position_is_unremarkable():
    v = classify_position(59, triad=TRIAD, min_triad_distance_A=18.4)
    assert (v.vetoed, v.zone, v.reason, v.penalty) == (
        False, ActiveSiteZone.OTHER, None, 1.0
    )


def test_the_boundary_is_strictly_inside_the_shell():
    inside = classify_position(88, triad=TRIAD, min_triad_distance_A=FIRST_SHELL_A - 1e-9)
    on_it = classify_position(88, triad=TRIAD, min_triad_distance_A=FIRST_SHELL_A)
    assert inside.is_first_shell is True
    assert on_it.is_first_shell is False


def test_an_unresolved_distance_does_not_silently_become_first_shell():
    """`None` means unknown. Unknown must not be treated as close."""
    v = classify_position(300, triad=TRIAD, min_triad_distance_A=None)
    assert v.is_first_shell is False
    assert v.vetoed is False


def test_a_combination_is_as_risky_as_its_riskiest_substitution():
    """Four good substitutions plus a triad knockout is a dead enzyme."""
    v = classify_candidate(
        [59, 127, 169, 206], triad=TRIAD, min_triad_distance_A=14.2
    )
    assert v.vetoed is True
    assert v.reason == VETO_REASON


def test_the_oxyanion_branch_is_unreachable_while_the_annotation_is_empty():
    """`oxyanion_hole` is deliberately empty until a citation exists."""
    from plastivore.registry import scaffolds

    s = scaffolds.get("ispetase_wt")
    assert tuple(s.scaffold.oxyanion_hole) == ()
    # Supplied explicitly, the branch does fire - so the protection is real
    # code waiting on a citation, not an empty promise.
    v = classify_position(87, triad=TRIAD, min_triad_distance_A=4.0,
                          oxyanion_hole=(87,))
    assert v.vetoed is True
    assert v.reason == "oxyanion hole"


def test_veto_report_counts_by_reason():
    verdicts = [
        classify_position(p, triad=TRIAD, min_triad_distance_A=d)
        for p, d in [(160, 0.0), (206, 0.0), (88, 4.1), (59, 18.4)]
    ]
    r = veto_report(verdicts)
    assert (r.total, r.vetoed, r.first_shell) == (4, 2, 1)
    assert r.reasons == {VETO_REASON: 2}
    assert r.summary() == "2 candidates vetoed: catalytic residue (2)"


def test_summary_is_explicit_when_nothing_was_vetoed():
    assert veto_report([]).summary() == "0 candidates vetoed"


# --------------------------------------------------------------------------
# THE ONE THAT MATTERS: the pipeline honours it
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def design():
    from plastivore.cli import run_design
    from plastivore.types import FeedstockSpec

    return run_design("ispetase_wt", FeedstockSpec(), top_k=250)


def test_no_shortlisted_variant_touches_the_catalytic_triad(design):
    triad = set(TRIAD.values())
    offenders = [
        r["variant_id"]
        for r in design["shortlist"]
        if positions_of(r["candidate"].mutations) & triad
    ]
    assert offenders == [], (
        f"variants mutating the catalytic triad reached the shortlist: {offenders}"
    )


def test_the_veto_removed_exactly_the_triad_substitutions(design):
    """3 triad positions x 19 substitutions, and nothing else."""
    v = design["vetoes"]
    assert v.vetoed == 3 * 19 == 57
    assert v.reasons == {VETO_REASON: 57}
    assert design["n_candidates"] == design["n_proposed"] - 57


def test_the_counts_describe_what_was_ranked_not_what_was_proposed(design):
    assert design["n_singles"] + design["n_combinations"] == design["n_candidates"]
    assert design["n_singles"] < design["n_proposed"]


def test_the_veto_count_reaches_the_caveats(design):
    """A filter nobody can see is indistinguishable from one that is absent."""
    joined = " ".join(design["caveats"])
    assert "57 candidates vetoed" in joined
    assert "catalytic residue" in joined


def test_the_first_shell_penalty_is_documented_as_not_applied(design):
    """It would double-count the continuous proximity term in feedstock.py."""
    joined = " ".join(design["caveats"])
    assert "first shell" in joined
    assert "double-count" in joined
    assert design["vetoes"].first_shell > 0


def test_every_shortlisted_row_carries_its_zone(design):
    allowed = {z.value for z in ActiveSiteZone}
    for r in design["shortlist"]:
        assert r["active_site_zone"] in allowed
        assert r["active_site_zone"] != ActiveSiteZone.TRIAD.value
