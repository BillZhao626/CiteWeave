"""Real PG acceptance and re-reading with authored provider fixtures."""

import pytest
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_native_candidates_postgres import normal

from citeweave import conversations as core
from citeweave.answer_candidates import read_native_candidate, save_candidate_validation
from citeweave.conversation_contract import CoreConflict
from citeweave.settings import settings


@pytest.mark.parametrize("enabled,factor,passed", [(True, 4, True), (True, 3, False), (False, 4, False)])
def test_checked_display_is_durable(evidence_case, monkeypatch, enabled, factor, passed):
    sample, _ = evidence_case
    native = rf"Total \({factor} \times (0.1 + 0.2) = 1.2\text{{ seconds}},\) excluding overhead. [E1]"
    runtime, run, requests = normal(evidence_case, monkeypatch, '{"action":"KEEP"}', native=native)
    runtime.policy = runtime.policy.model_copy(update=dict(answer_validation="bounded-source-validation-v1"))
    monkeypatch.setattr(settings(), "generation_tex_arithmetic", enabled)
    if passed:
        assert runtime.execute(sample[0], run).result.text == native
    else:
        with pytest.raises(CoreConflict, match="candidate_validation_blocked"):
            runtime.execute(sample[0], run)

    def read():
        return read_native_candidate(sample[0], "conversation", run.id).candidate

    candidate = read()
    assessment = candidate.validations[0]
    assert assessment.eligible is passed and candidate.text == native
    assert len(requests) == (2 if passed else 1)
    with pytest.raises(CoreConflict, match="candidate_validation_not_reproducible"):
        save_candidate_validation(
            sample[0],
            "conversation",
            run.id,
            owner=run.owner,
            fence=run.fence,
            assessment=assessment.model_copy(update=dict(eligible=not passed)),
        )
    monkeypatch.setattr(settings(), "generation_tex_arithmetic", not enabled)
    assert read() == candidate
    assert (core.read_run_id(*sample[:2], run.id).accepted is not None) is passed


@pytest.mark.parametrize("enabled,result,passed", [(True, 7, True), (False, 7, False), (True, -7, False)])
def test_signed_group_receipt_survives_a_policy_change(evidence_case, monkeypatch, enabled, result, passed):
    sample, _ = evidence_case
    native = f"Calculation [E1]\n```\n-(2+(-9)) = {result}\n```"
    runtime, run, requests = normal(evidence_case, monkeypatch, '{"action":"KEEP"}', native=native)
    runtime.policy = runtime.policy.model_copy(update=dict(answer_validation="bounded-source-validation-v1"))
    monkeypatch.setattr(settings(), "generation_signed_groups", enabled)
    if passed:
        assert runtime.execute(sample[0], run).result.text == native
    else:
        with pytest.raises(CoreConflict, match="candidate_validation_blocked"):
            runtime.execute(sample[0], run)
    candidate = read_native_candidate(sample[0], "conversation", run.id).candidate
    (check,) = candidate.validations
    assert check.eligible is passed and check.text == native and not check.corrections
    assert len(requests) == (2 if passed else 1)
    monkeypatch.setattr(settings(), "generation_signed_groups", not enabled)
    assert read_native_candidate(sample[0], "conversation", run.id).candidate == candidate
    assert (core.read_run_id(*sample[:2], run.id).accepted is not None) is passed
