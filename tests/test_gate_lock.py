"""The gate can actually block the app.

THIS TEST MAY NOT BE SKIPPED OR MARKED XFAIL TO MAKE A BUILD PASS.

    POST /api/design RETURNS 409 WITHOUT A VALID CURRENT TOKEN.

A gate that cannot block is decorative, and a decorative gate is worse than no
gate because it looks like evidence. This file asserts the lock holds in every
way it could be circumvented: no token, a token from a non-PASS verdict, and a
token whose basis has since changed.
"""

from __future__ import annotations

import os
from dataclasses import replace

import numpy as np
import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from plastivore.errors import GateNotPassed  # noqa: E402
from plastivore.types import Verdict  # noqa: E402
from plastivore.validation.enrichment import Criterion, EnrichmentResult  # noqa: E402
from plastivore.validation.gate import (  # noqa: E402
    GateToken,
    _decide,
    _state_fingerprint,
    require_token,
    run_gate,
)

SCAFFOLDS = ["ispetase_wt"]
SHA = "d6ea8defbd6fe6026430cb6e32cddacf3171753b280ee15803c6ada999c2d781"


def _enr(**kw) -> EnrichmentResult:
    """A minimal EnrichmentResult for exercising the verdict rules."""
    base = dict(
        n_eligible=14,
        excluded={},
        entry_ids=[],
        mutations=[],
        t_observed=81.0,
        per_entry_percentile=[],
        p_value=0.0001,
        method_label="test",
        null_distribution=np.zeros(10),
        ci_low=71.0,
        ci_high=91.0,
        top_decile_enrichment=5.0,
        top_decile_null_expectation=0.105,
        t_global=81.0,
        per_entry_global_percentile=[],
        power_note="",
        minimum_detectable_effect=70.0,
        null_mean=50.0,
        null_sd=8.0,
        critical_value=63.0,
        auroc=0.8,
        n_negatives=11,
        recovery={},
        ablation={},
    )
    base.update(kw)
    return EnrichmentResult(**base)


@pytest.fixture(scope="module")
def criterion():
    return Criterion.load()


# --------------------------------------------------------------------------
# The lock
# --------------------------------------------------------------------------


def test_no_token_is_refused():
    with pytest.raises(GateNotPassed) as exc:
        require_token(None, benchmark_sha256=SHA, scaffold_ids=SCAFFOLDS)
    assert "run the gate first" in str(exc.value)


def test_a_valid_pass_token_is_accepted():
    tok = GateToken(
        token="x",
        verdict=Verdict.PASS.value,
        minted_at="now",
        fingerprint=_state_fingerprint(SHA, SCAFFOLDS),
    )
    require_token(tok, benchmark_sha256=SHA, scaffold_ids=SCAFFOLDS)  # no raise


@pytest.mark.parametrize("verdict", [Verdict.FAIL.value, Verdict.INCONCLUSIVE.value])
def test_a_token_from_a_non_pass_verdict_is_refused(verdict):
    """FAIL and INCONCLUSIVE mint nothing; a forged one must still be refused."""
    tok = GateToken(
        token="x",
        verdict=verdict,
        minted_at="now",
        fingerprint=_state_fingerprint(SHA, SCAFFOLDS),
    )
    with pytest.raises(GateNotPassed):
        require_token(tok, benchmark_sha256=SHA, scaffold_ids=SCAFFOLDS)


def test_a_token_is_invalidated_by_a_benchmark_change():
    tok = GateToken("x", Verdict.PASS.value, "now", _state_fingerprint(SHA, SCAFFOLDS))
    with pytest.raises(GateNotPassed) as exc:
        require_token(tok, benchmark_sha256="0" * 64, scaffold_ids=SCAFFOLDS)
    assert "no longer applies" in str(exc.value)


def test_a_token_is_invalidated_by_a_scaffold_set_change():
    tok = GateToken("x", Verdict.PASS.value, "now", _state_fingerprint(SHA, SCAFFOLDS))
    with pytest.raises(GateNotPassed):
        require_token(
            tok, benchmark_sha256=SHA, scaffold_ids=SCAFFOLDS + ["lcc_wt"]
        )


def test_a_token_is_invalidated_by_a_scorer_version_change(monkeypatch):
    """Bumping a scorer version must retire every token that predates it."""
    tok = GateToken("x", Verdict.PASS.value, "now", _state_fingerprint(SHA, SCAFFOLDS))
    import plastivore.validation.gate as gate_mod

    bumped = dict(gate_mod.SCORER_VERSIONS)
    bumped["esm2_masked_marginal"] = "9.9.9"
    monkeypatch.setattr(gate_mod, "SCORER_VERSIONS", bumped)

    with pytest.raises(GateNotPassed):
        require_token(tok, benchmark_sha256=SHA, scaffold_ids=SCAFFOLDS)


# --------------------------------------------------------------------------
# The verdict rules, exactly as pre-registered
# --------------------------------------------------------------------------


def test_all_three_conditions_met_is_a_pass(criterion):
    v, _c, failed, _r = _decide(_enr(), criterion)
    assert v is Verdict.PASS
    assert failed == []


def test_too_few_eligible_entries_is_inconclusive(criterion):
    v, _c, _f, reason = _decide(_enr(n_eligible=9), criterion)
    assert v is Verdict.INCONCLUSIVE
    assert "below the pre-registered minimum" in reason


def test_significant_but_below_the_minimum_effect_is_a_fail(criterion):
    """THE case that separates real pre-registration from theatre."""
    v, _c, failed, reason = _decide(
        _enr(p_value=0.01, t_observed=55.0, ci_low=51.0,
             minimum_detectable_effect=52.0),
        criterion,
    )
    assert v is Verdict.FAIL
    assert "ii" in failed
    assert "BELOW the pre-registered minimum useful effect" in reason
    assert "lowering the bar" in reason


def test_underpowered_and_not_significant_is_inconclusive(criterion):
    """Absence of evidence is not evidence of absence."""
    v, _c, _f, reason = _decide(
        _enr(p_value=0.4, t_observed=54.0, ci_low=48.0,
             minimum_detectable_effect=75.0),
        criterion,
    )
    assert v is Verdict.INCONCLUSIVE
    assert "could not have detected" in reason


def test_adequately_powered_and_not_significant_is_a_fail(criterion):
    v, _c, _f, reason = _decide(
        _enr(p_value=0.4, t_observed=52.0, ci_low=47.0,
             minimum_detectable_effect=55.0),
        criterion,
    )
    assert v is Verdict.FAIL
    assert "adequately" in reason


def test_a_ci_that_touches_fifty_is_not_a_pass(criterion):
    """Condition (iii) is strictly greater than 50, not at least 50."""
    v, _c, failed, _r = _decide(_enr(ci_low=50.0), criterion)
    assert v is not Verdict.PASS
    assert "iii" in failed


# --------------------------------------------------------------------------
# The real gate run
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def result():
    return run_gate("ispetase_wt")


def test_the_gate_runs_and_returns_a_real_verdict(result):
    assert result.overall in (Verdict.PASS, Verdict.FAIL, Verdict.INCONCLUSIVE)
    assert result.reason


def test_a_token_is_minted_only_on_pass(result):
    if result.overall is Verdict.PASS:
        assert result.token is not None
        assert not result.design_locked
    else:
        assert result.token is None
        assert result.design_locked


def test_the_freeze_proof_holds(result):
    fp = result.freeze_proof
    assert fp.protocol_is_ancestor is True
    assert fp.criterion_is_ancestor is True
    assert fp.scorers_present_at_freeze == []
    assert fp.holds is True
    assert fp.commit_hash_recorded is False, "D-015: no commit hash is recorded"


def test_eligibility_matches_the_pre_registered_minimum(result, criterion):
    assert result.enrichment.n_eligible >= criterion.min_eligible_n
    assert result.enrichment.n_eligible == 14


def test_every_exclusion_is_reported_with_a_reason(result):
    exc = result.enrichment.excluded
    assert exc
    assert sum(exc.values()) + result.enrichment.n_eligible == 29
    assert any("lcc_wt" in r for r in exc)
    assert any("epistatic" in r or "deleterious" in r for r in exc)


def test_negatives_exist_so_auroc_is_meaningful(result):
    assert result.enrichment.n_negatives >= 3
    assert result.enrichment.auroc is not None


def test_both_baselines_are_reported(result):
    """Reporting only the flattering one does not survive a follow-up question."""
    assert np.isfinite(result.enrichment.t_observed)
    assert np.isfinite(result.enrichment.t_global)


def test_the_power_note_is_generated_not_hand_written(result):
    note = result.enrichment.power_note
    assert str(result.enrichment.n_eligible) in note
    assert "minimum detectable effect" in note
    assert "Normal approximation" in note, "the approximation must be stated"


def test_caveats_are_non_empty_and_disclose_the_mixed_axes(result):
    joined = " ".join(result.caveats)
    assert "MIXES ASSAY AXES" in joined
    assert "FLOOR TEST" in joined


def test_a_failed_stability_claim_is_reported_at_the_top(result):
    """A negative result on a non-gating test is still a negative result."""
    st = result.stability
    assert st is not None
    if st.claim_supported is False:
        assert "CLAIM NOT SUPPORTED" in result.caveats[0], (
            "an unsupported stability claim must lead the caveats, not be "
            "buried at the bottom of a list nobody reads to the end of"
        )


def test_determinism_two_runs_agree(result):
    again = run_gate("ispetase_wt")
    assert again.overall is result.overall
    assert again.enrichment.t_observed == pytest.approx(
        result.enrichment.t_observed
    )
    assert again.enrichment.p_value == pytest.approx(result.enrichment.p_value)
