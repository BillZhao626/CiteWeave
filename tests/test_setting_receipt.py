"""Committed counts must never come from a pending instruction or an earlier run."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from citeweave.conversation_contract import (
    Acceptance,
    Admission,
    ConversationView,
    HistoryRelation,
    ProducedResult,
    Readback,
    ResolvedConversationDelta,
    RunStatus,
    RunView,
    Scope,
    SourceRef,
    StateValue,
    TurnView,
)
from citeweave.conversation_history import reduce_state
from citeweave.conversation_public import trace_view


def readback(prior=None, operation="save", topic="continue"):
    now = datetime.now(UTC)
    conv = prior.conversation.id if prior else uuid4()
    previous = prior.accepted if prior else None
    head = previous.id if previous else None
    scope = prior.turn.request.scope if prior else Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    source = SourceRef(acceptance_id=uuid4(), turn_id=uuid4())
    initial = previous.state.entries[0] if previous else None
    edit = operation in ("delete", "edit", "whole")
    old = (initial.item.id,) if edit else ()
    delta = ResolvedConversationDelta(
        previous_snapshot_id=head,
        source_turn_id=source.turn_id,
        topic_relation=topic,
        put=(
            StateValue(
                id=uuid4(),
                kind="constraint",
                key="job.retry",
                value="0" if operation == "edit" else "5",
                replaces=old,
            ),
        )
        if operation in ("save", "edit")
        else (),
        deactivate=old if operation in ("delete", "whole") else (),
        relations=(
            HistoryRelation(
                kind="correction",
                target=initial.introduced_by,
                state_item_ids=() if operation == "whole" else old,
            ),
        )
        if edit
        else (),
    )
    acceptance = Acceptance(
        id=source.acceptance_id,
        conversation_id=conv,
        turn_id=source.turn_id,
        run_id=uuid4(),
        created_at=now,
        result=ProducedResult(kind="evidence_insufficient", text="No reference."),
        state=reduce_state(previous, source, scope, delta),
    )
    return Readback(
        conversation=ConversationView(id=conv, head=acceptance, active=None),
        turn=TurnView(
            id=source.turn_id,
            conversation_id=conv,
            request=Admission(question="Test", scope=scope, expected_head=head),
            created_at=now,
        ),
        run=RunView(
            id=acceptance.run_id,
            conversation_id=conv,
            turn_id=source.turn_id,
            retry_of=None,
            key="k",
            fingerprint="f",
            expected_head=head,
            owner=uuid4(),
            fence=1,
            deadline=now,
            status=RunStatus.ACCEPTED,
            created_at=now,
            completed_at=now,
        ),
        accepted=acceptance,
        unfinished=False,
        deadline_elapsed=False,
    )


def test_only_explicit_committed_changes_without_values_or_keys():
    first = readback()
    second = readback(first, "edit")
    deleted = readback(first, "delete")
    assert trace_view(first).setting_changes.model_dump() == dict(saved=1, updated=0, withdrawn=0)
    assert trace_view(second).setting_changes.model_dump() == dict(saved=0, updated=1, withdrawn=0)
    assert trace_view(deleted).setting_changes.model_dump() == dict(saved=0, updated=0, withdrawn=1)
    assert trace_view(readback(deleted, "read")).setting_changes is None
    for obs in (
        readback(first, "delete", "shift"),
        readback(first, "whole"),
        readback(first, "delete", None),
    ):
        assert "setting_changes" not in trace_view(obs).model_dump(mode="json")


@pytest.mark.parametrize(
    "patch",
    [
        {"status": RunStatus.UNKNOWN},
        {"id": uuid4()},
        {"expected_head": uuid4()},
        {"turn_id": uuid4()},
        {"conversation_id": uuid4()},
    ],
)
def test_wrong_run_or_head_never_marks_a_save(patch):
    r = readback()
    assert trace_view(r.model_copy(update={"run": r.run.model_copy(update=patch)})).setting_changes is None
