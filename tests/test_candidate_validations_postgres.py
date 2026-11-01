"""Owned PG + authored HTTP prove policy/check/publication boundaries, not quality."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_native_candidates_postgres import normal

from citeweave import conversations as core
from citeweave.answer_candidate_models import CandidateValidationRow
from citeweave.answer_candidates import read_native_candidate, save_candidate_validation
from citeweave.candidate_validation import assess_candidate
from citeweave.conversation_contract import CoreConflict
from citeweave.db import transaction
from citeweave.settings import ROOT


@pytest.mark.parametrize("review", ["KEEP", "REVISE", "BLOCK", "UNREPORTED", "TRUNCATED"])
def test_agent_advisory_has_no_edit_authority_and_trace_replays(tmp_path, monkeypatch, review):
    from uuid import uuid4

    from test_grounded_agent_review_postgres import setup_case

    from citeweave.evaluation.foundation.agent_live import verify_trace

    native = "The receiver discards the damaged message. [E1]"
    service, workspace, request, _, requests, _ = setup_case(
        tmp_path, monkeypatch, review, answer_validation="bounded-source-validation-v1", native=native
    )
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    final = service.read(workspace, view.id)
    assert final.status == "COMPLETED" and final.final_answer == native
    assert len(requests) == 5
    assert verify_trace(final.model_dump(mode="json")) == final
    before = read_native_candidate(workspace, "agent", final.id).candidate
    assert before.validations[0].eligible and before.validations[0].semantic_support == "NOT_CERTIFIED"
    service.execute(workspace, final.id)
    assert len(requests) == 5


def test_agent_false_math_blocks_before_optional_review_and_unknown_review_never_repeats(
    tmp_path, monkeypatch
):
    from uuid import uuid4

    import httpx
    from test_grounded_agent_review_postgres import setup_case

    from citeweave.evaluation.foundation.agent_live import verify_trace

    for review, native, expected, calls in [
        ("KEEP", "300 > 500. [E1]", "FAILED", 4),
        (httpx.ReadTimeout("synthetic"), "The receiver discards the damaged message. [E1]", "UNKNOWN", 5),
    ]:
        case_dir = tmp_path / uuid4().hex
        case_dir.mkdir()
        service, workspace, request, _, requests, _ = setup_case(
            case_dir, monkeypatch, review, answer_validation="bounded-source-validation-v1", native=native
        )
        view, _ = service.submit(workspace, request, uuid4().hex)
        service.execute(workspace, view.id)
        final = service.read(workspace, view.id)
        assert final.status == expected and final.final_answer is None and len(requests) == calls
        if expected == "FAILED":
            assert verify_trace(final.model_dump(mode="json")) == final
        candidate = read_native_candidate(workspace, "agent", final.id).candidate
        assert candidate is not None and bool(candidate.validations[0].eligible) == (expected == "UNKNOWN")
        service.execute(workspace, final.id)
        assert len(requests) == calls


@pytest.mark.parametrize(
    "review",
    [
        '{"action":"KEEP",bad}',
        '{"action":"BLOCK","blocking_reason":"Unverified model opinion"}',
        '{"action":"REVISE","revised_answer":"Unbound replacement"}',
    ],
)
def test_predeclared_objective_eligibility_is_independent_of_advisory_format_or_edit(
    evidence_case, monkeypatch, review
):
    sample, fixture = evidence_case
    runtime, run, requests = normal(evidence_case, monkeypatch, review)
    runtime.policy = runtime.policy.model_copy(update=dict(answer_validation="bounded-source-validation-v1"))
    accepted = runtime.execute(sample[0], run)
    assert accepted.result.text == fixture.atom.text + " [E1]"
    assert len(requests) == 2
    candidate = read_native_candidate(sample[0], "conversation", run.id).candidate
    assert candidate.text == accepted.result.text
    assert len(candidate.validations) == 1 and candidate.validations[0].eligible
    assert candidate.validations[0].semantic_support == "NOT_CERTIFIED"
    before = core.read_run_id(*sample[:2], run.id)
    assessment = candidate.validations[0]
    assert save_candidate_validation(
        sample[0], "conversation", run.id, owner=run.owner, fence=run.fence, assessment=assessment
    )
    assert core.read_run_id(*sample[:2], run.id) == before and len(requests) == 2


def test_false_numeric_candidate_is_preserved_and_cannot_be_published_or_reviewed(evidence_case, monkeypatch):
    sample, _ = evidence_case
    runtime, run, requests = normal(evidence_case, monkeypatch, '{"action":"KEEP"}', native="300 > 500. [E1]")
    runtime.policy = runtime.policy.model_copy(update=dict(answer_validation="bounded-source-validation-v1"))
    with pytest.raises(CoreConflict, match="candidate_validation_blocked"):
        runtime.execute(sample[0], run)
    candidate = read_native_candidate(sample[0], "conversation", run.id).candidate
    assert candidate.text == "300 > 500. [E1]" and not candidate.validations[0].eligible
    assert core.read_run_id(*sample[:2], run.id).accepted is None
    assert len(requests) == 1  # No optional model review can override a proven false comparison.
    for operation in (update(CandidateValidationRow).values(text="changed"), delete(CandidateValidationRow)):
        with pytest.raises(IntegrityError, match="candidate_validation_immutable"):
            with transaction() as db:
                db.execute(operation)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    with pytest.raises(RuntimeError, match="fix_forward"):
        command.downgrade(cfg, "0019")


def test_controlled_arithmetic_candidate_keeps_native_text_and_correction_proof(evidence_case, monkeypatch):
    sample, _ = evidence_case
    native = "The explicit illustrative arithmetic is 4 * 5 = 30. [E1]"
    runtime, run, _ = normal(evidence_case, monkeypatch, '{"action":"KEEP"}', native=native)
    runtime.policy = runtime.policy.model_copy(update=dict(answer_validation="bounded-source-validation-v1"))
    accepted = runtime.execute(sample[0], run)
    assert accepted.result.text == native.replace("= 30", "= 20")
    value = read_native_candidate(sample[0], "conversation", run.id).candidate
    assert value.text == native and value.validations[0].text == accepted.result.text
    assert value.validations[0].corrections[0]["kind"] == "LITERAL_ARITHMETIC_RESULT_ONLY"


def test_publisher_rejects_missing_durable_check_even_if_generator_claims_eligible(
    evidence_case, monkeypatch
):
    from citeweave.conversation_runtime import RuntimeCalls

    sample, fixture = evidence_case
    runtime, run, _ = normal(evidence_case, monkeypatch, '{"action":"KEEP"}')
    runtime.policy = runtime.policy.model_copy(update=dict(answer_validation="bounded-source-validation-v1"))
    monkeypatch.setattr(
        RuntimeCalls,
        "validate_native_candidate",
        lambda *a: assess_candidate(
            sample[2].question, fixture.atom.text + " [E1]", fixture.material().citations
        ),
    )
    with pytest.raises(IntegrityError, match="publication_candidate_validation_required"):
        runtime.execute(sample[0], run)
    assert core.read_run_id(*sample[:2], run.id).accepted is None
