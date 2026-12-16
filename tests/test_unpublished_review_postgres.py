"""The user can see that failed edits have no effect before authorizing a new turn."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import test_conversation_api_postgres as http
import test_conversation_postgres as pg
from test_conversation_api import client

from citeweave import conversations as core
from citeweave.conversation_contract import CoreConflict, ResolvedSignals, StateValue
from citeweave.settings import settings

pytestmark = pg.pytestmark
isolated_pg = pg.isolated_pg
evidence_case = http.evidence_case


def prepare_case(case, monkeypatch, status="FAILED", *, with_value=True):
    monkeypatch.setattr(settings(), "conversation_unpublished_review", True)
    sample, fixture = case
    item = StateValue(id=uuid4(), kind="constraint", key="service_signal", value="pause")
    head = pg.history_accept(
        sample,
        put=(item,) if with_value else (),
        signals=ResolvedSignals(constraints=("pause",) if with_value else ()),
    )
    correction = sample[2].model_copy(
        update=dict(question="Replace pause with resume for the service.", expected_head=head.id)
    )
    change = core.admit(*sample[:2], "change", correction, pg.execution())
    if status == "INTERRUPTED":
        with http.transaction() as db:
            # Reconciliation uses the database clock. Do not require the host
            # and the database VM to be synchronized to within one second.
            db.get(http.Run, change.id).deadline = core._clock(db) - timedelta(seconds=1)
        assert core.reconcile_expired(*sample[:2]).active is None
        assert core.read_run(*sample[:2], "change").run.status == "INTERRUPTED"
    else:
        core.finish(*pg.finish_args(sample, change), status)
    runtime = http.Runtime(fixture, "pending")
    api = client(sample[0], runtime)
    return sample, api, head, correction, change, runtime


@pytest.mark.parametrize("status", ["FAILED", "CANCELLED", "INTERRUPTED", "STALE", "UNKNOWN"])
def test_review_precedes_dispatch_and_keeps_original_replay(evidence_case, monkeypatch, status):
    sample, api, head, edit, change, runtime = prepare_case(evidence_case, monkeypatch, status)
    path = http.paths(sample)
    marker = str(change.id)
    for _ in range(2):
        data = api.get(path).json()
        assert data["review_unpublished_run_id"] == marker and data["head_id"] == str(head.id)
        assert "resume" not in str(data)
    assert client().get(path).status_code == 404
    # The old key may be recovered, but no new attempt is made.
    original = http.submit(api, sample, "change", question=edit.question, expected_head=str(head.id))
    assert original.json()["id"] == marker and original.json()["status"] == status
    body = dict(
        question="Which signal is active?",
        scope=sample[2].scope.model_dump(mode="json"),
        expected_head=str(head.id),
    )
    headers = {"Idempotency-Key": "next"}
    assert (
        client()
        .post(path + "/turns", headers={**headers, "Reviewed-Unpublished-Run": marker}, json=body)
        .status_code
        == 404
    )
    for h in (headers, {**headers, "Reviewed-Unpublished-Run": str(uuid4())}):
        resp = api.post(path + "/turns", json=body, headers=h)
        assert resp.status_code == 409 and resp.json()["error"]["code"] == "unpublished_review_required"
    assert not runtime.calls
    before = core.read_conversation(*sample[:2])
    assert not before.active and before.head == head
    assert [e.item.value for e in before.head.state.entries if e.active] == ["pause"]
    authorized = {**headers, "Reviewed-Unpublished-Run": marker}
    next_run = api.post(path + "/turns", json=body, headers=authorized)
    assert next_run.status_code == 202 and runtime.calls == 1
    assert api.post(path + "/turns", json=body, headers=authorized).json() == next_run.json()
    assert (
        api.post(path + "/turns", json=body, headers=headers).json()["error"]["code"]
        == "idempotency_conflict"
    )
    current = core.read_run(*sample[:2], "next").run
    assert current.id == UUID(next_run.json()["id"])
    current_input, _ = core.execution_input(sample[0], current)
    assert current_input.question == body["question"] and marker not in str(current_input)
    core.finish(*pg.finish_args(sample, current), "FAILED")
    assert api.get(path).json()["review_unpublished_run_id"] == str(current.id)
    # Consent issued for an earlier failure is not transferable even with the same head.
    assert (
        api.post(path + "/turns", json=body, headers={**authorized, "Idempotency-Key": "changed"}).status_code
        == 409
    )
    assert runtime.calls == 1
    if status == "FAILED":
        with pytest.raises(CoreConflict, match="unpublished_review_required"):
            core.retry(*sample[:2], change.turn_id, change.id, "past", pg.execution())
        newer = core.retry(*sample[:2], current.turn_id, current.id, "permitted", pg.execution())
        assert newer.retry_of == current.id


@pytest.mark.parametrize("status,charged", [("UNKNOWN", False), ("FAILED", True), ("FAILED", False)])
def test_review_does_not_implicitly_authorize_repeating_a_paid_request(
    evidence_case, monkeypatch, status, charged
):
    from citeweave import conversation_provider

    sample, api, head, edit, failed, runtime = prepare_case(evidence_case, monkeypatch, status)
    path = http.paths(sample) + "/turns"
    body = edit.model_dump(mode="json", exclude={"profile"})
    headers = {"Idempotency-Key": "duplicate", "Reviewed-Unpublished-Run": str(failed.id)}
    monkeypatch.setattr(
        conversation_provider, "blocks_retry", lambda db, identity: charged and identity == failed.id
    )
    stale = api.post(path, headers={**headers, "Reviewed-Unpublished-Run": str(uuid4())}, json=body)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "unpublished_review_required"
    duplicate = api.post(path, headers=headers, json=body)
    if not charged and status == "FAILED":
        assert duplicate.status_code == 202 and runtime.calls == 1
        return
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "unpublished_retry_not_allowed"
    assert runtime.calls == 0
    assert core.read_conversation(*sample[:2]).head == head
    body["question"] = "Set the service signal to resume. What is the new signal?"
    changed = api.post(path, headers=headers, json=body)
    assert changed.status_code == 202 and runtime.calls == 1
    assert api.post(path, headers=headers, json=body).json() == changed.json()
    assert runtime.calls == 1


def test_no_prompt_for_lost_delivery_after_commit(evidence_case, monkeypatch):
    sample, api, head, _, change, runtime = prepare_case(evidence_case, monkeypatch)
    path = http.paths(sample)
    body = sample[2].model_dump(mode="json", exclude={"profile"})
    body["expected_head"] = str(head.id)
    headers = {"Idempotency-Key": "follow", "Reviewed-Unpublished-Run": str(change.id)}
    runtime.kind = "lost_receipt"
    assert api.post(path + "/turns", json=body, headers=headers).status_code == 503
    view = api.get(path).json()
    assert "review_unpublished_run_id" not in view and view["head_id"] != str(head.id)
    assert api.post(path + "/turns", json=body, headers=headers).json()["status"] == "ACCEPTED"
    assert runtime.calls == 1
    assert (
        api.post(
            path + "/turns",
            json={**body, "expected_head": view["head_id"]},
            headers={**headers, "Idempotency-Key": "stray"},
        ).status_code
        == 409
    )


@pytest.mark.parametrize("enabled,with_value", [(False, True), (True, False)])
def test_no_review_for_legacy_or_empty(evidence_case, monkeypatch, enabled, with_value):
    sample, api, head, *_ = prepare_case(evidence_case, monkeypatch, with_value=with_value)
    monkeypatch.setattr(settings(), "conversation_unpublished_review", enabled)
    assert "review_unpublished_run_id" not in api.get(http.paths(sample)).json()
    assert http.submit(api, sample, "next", expected_head=str(head.id)).status_code == 202
