"""Real isolated PG; explicit synthetic authority, no Provider/model calls."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import execution
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_postgres import sample as sample
from test_conversation_provider_postgres import authorization

from citeweave import conversation_provider as ledger
from citeweave import conversations as core
from citeweave.conversation_contract import CoreConflict
from citeweave.db import transaction
from citeweave.domain import ProviderPhaseRow


def active(sample, *, max_calls):
    run = core.admit(*sample[:2], uuid4().hex, sample[2], execution())
    ledger.authorize_run(
        sample[0],
        run,
        ledger.RunAuthorization(
            id=uuid4(),
            run_id=run.id,
            expires_at=run.deadline,
            max_calls=max_calls,
            max_input_tokens=1000,
            max_output_tokens=1000,
            max_yuan=Decimal("0.01"),
        ),
    )
    return run


def completed(sample, run, purpose):
    phase = ledger.prepare(sample[0], run, authorization(run, purpose))
    attempt = ledger.begin_attempt(sample[0], run, phase.id)
    ledger.dispatch(sample[0], run, phase.id, attempt=attempt)
    ledger.complete(
        sample[0],
        run,
        phase.id,
        ledger.Observation(result_hash="b" * 64, usage=ledger.Usage(prompt_tokens=20, completion_tokens=10)),
        attempt=attempt,
    )
    return phase


def test_old_two_call_envelope_cannot_spend_saved_or_unlisted_review(sample):
    run = active(sample, max_calls=2)
    completed(sample, run, "interpretation")
    completed(sample, run, "generation")
    with pytest.raises(CoreConflict, match="run_authorization_exceeded"):
        ledger.prepare(sample[0], run, authorization(run, "generation_review"))
    with transaction() as db:
        assert (
            len(
                list(
                    db.scalars(select(ProviderPhaseRow).where(ProviderPhaseRow.conversation_run_id == run.id))
                )
            )
            == 2
        )


def test_review_predecessor_and_separate_phase_identity_are_durable(sample):
    run = active(sample, max_calls=3)
    with pytest.raises(CoreConflict, match="predecessor_incomplete"):
        ledger.prepare(sample[0], run, authorization(run, "generation_review"))
    completed(sample, run, "interpretation")
    completed(sample, run, "generation")
    grant = authorization(run, "generation_review")
    phase = ledger.prepare(sample[0], run, grant)
    assert phase.phase == "generation_review" and phase.transport_limit == 1
    assert ledger.prepare(sample[0], run, grant).id == phase.id
    with pytest.raises(CoreConflict):
        ledger.prepare(sample[0], run, authorization(run, "generation_review"))
    with pytest.raises(IntegrityError):
        with transaction() as db:
            db.get(ProviderPhaseRow, phase.id).transport_limit = 2


def test_unknown_review_is_never_redispatched_or_replaced(sample):
    run = active(sample, max_calls=3)
    completed(sample, run, "interpretation")
    completed(sample, run, "generation")
    phase = ledger.prepare(sample[0], run, authorization(run, "generation_review"))
    attempt = ledger.begin_attempt(sample[0], run, phase.id)
    ledger.dispatch(sample[0], run, phase.id, attempt=attempt)
    assert (
        ledger.fail_attempt(sample[0], run, phase.id, attempt, "response_lost", dispatched=True, latency_ms=1)
        == "UNKNOWN"
    )
    with pytest.raises(CoreConflict):
        ledger.begin_attempt(sample[0], run, phase.id)
    with pytest.raises(CoreConflict):
        ledger.prepare(sample[0], run, authorization(run, "generation_review"))
    with transaction() as db:
        assert db.get(ProviderPhaseRow, phase.id).state == "UNKNOWN"


def test_expired_review_and_foreign_scope_refuse_before_phase(sample):
    run = active(sample, max_calls=3)
    completed(sample, run, "generation")
    grant = authorization(run, "generation_review").model_copy(
        update={"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)}
    )
    with pytest.raises(CoreConflict, match="deadline_conflict"):
        ledger.prepare(sample[0], run, grant)
    with pytest.raises((CoreConflict, HTTPException)):
        ledger.prepare(uuid4(), run, authorization(run, "generation_review"))


def test_new_migration_keeps_original_dev_guard_and_adds_explicit_review_slot_guard():
    with transaction() as db:
        definition = db.scalar(text("SELECT pg_get_functiondef('cw6_dev_phase_immutable()'::regprocedure)"))
        assert "NEW.phase NOT IN ('interpretation','generation','generation_review')" in definition
        for marker in [
            "dev_phase_immutable",
            "dev_phase_terminal_immutable",
            "dev_phase_transition",
            "dev_phase_retained",
        ]:
            assert marker in definition
        review = db.scalar(text("SELECT pg_get_functiondef('cw7_review_phase_guard()'::regprocedure)"))
        assert "review_dev_slot_or_aggregate" in review and "agent_native_loop_limit" in review


@pytest.mark.parametrize("review_action,max_calls", (("KEEP", 3), ("BLOCK", 3), ("KEEP", 2)))
def test_normal_actual_runtime_review_before_acceptance(evidence_case, monkeypatch, review_action, max_calls):
    import json

    import httpx
    from test_conversation_runtime_postgres import runtime

    from citeweave.conversation_runtime import PhasePlan

    sample, fixture = evidence_case
    count = 0

    def reply(request):
        nonlocal count
        count += 1
        if count == 1:
            content = json.dumps(
                dict(
                    topic_relation="continue",
                    dependency="none",
                    relevant_sources=[],
                    facts=[
                        dict(
                            kind="topic",
                            value=sample[2].question,
                            origin=dict(type="current", occurrence=0),
                        )
                    ],
                )
            )
        elif count == 2:
            content = fixture.atom.text + " [E1]"
        else:
            content = json.dumps(
                dict(
                    action=review_action,
                    **(
                        dict(blocking_reason="Unsafe assertion cannot be grounded")
                        if review_action == "BLOCK"
                        else {}
                    ),
                )
            )
        chunks = [
            dict(choices=[dict(delta={"content": content}, finish_reason="stop")]),
            dict(choices=[], usage={"prompt_tokens": 73, "completion_tokens": 20}),
        ]
        return httpx.Response(
            200, text="".join("data: " + json.dumps(c) + "\n\n" for c in chunks) + "data: [DONE]\n\n"
        )

    value, run, requests = runtime(evidence_case, monkeypatch, draft=False, response=reply)
    value.policy = value.policy.model_copy(
        update=dict(
            max_calls=max_calls,
            max_output_tokens=6000,
            max_yuan=Decimal("0.1"),
            phases=value.policy.phases
            + (PhasePlan(purpose="generation_review", input_tokens=300, output_tokens=4096),),
        )
    )
    if review_action == "KEEP" and max_calls == 3:
        accepted = value.execute(sample[0], run)
        assert accepted.result.text == fixture.atom.text + " [E1]"
        assert len(requests) == 3
    else:
        with pytest.raises(
            CoreConflict,
            match="generation_review_incomplete"
            if review_action == "BLOCK"
            else "run_authorization_exceeded",
        ):
            value.execute(sample[0], run)
        truth = core.read_run_id(*sample[:2], run.id)
        assert truth.accepted is None and truth.run.status == "UNKNOWN"
        assert len(requests) == (2 if max_calls == 2 else 3)
    with transaction() as db:
        phases = list(
            db.scalars(select(ProviderPhaseRow).where(ProviderPhaseRow.conversation_run_id == run.id))
        )
        assert all(p.state == "COMPLETED" for p in phases)
        assert len(phases) == len(requests)
    # Include the review, rather than hiding it behind the old two-row limit.
    readback = core.read_run_id(*sample[:2], run.id)
    assert len(readback.operational["provider_phases"]) == len(requests)
    if len(requests) == 3:
        assert readback.operational["provider_phases"][-1]["phase"] == "generation_review"
