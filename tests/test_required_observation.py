"""Original requirement-receipt controls; no Provider or semantic certification."""

import copy
from uuid import uuid4

import pytest
from test_agent_required_evidence import call, observe, tools

from citeweave.agent_contract import AgentRequest, ToolResult
from citeweave.agent_tools import excerpt
from citeweave.evaluation.foundation.required_observation import RequiredObservation


def pair(monkeypatch):
    original, citation = tools()
    observe(monkeypatch, [excerpt(citation)])
    replay = RequiredObservation(
        citation.span.scope.workspace_id,
        AgentRequest(goal=original.goal, scope=original.scope),
        copy.deepcopy(original.inventory),
    )
    replay.state.citations[str(citation.evidence_id)] = citation
    return original, replay, citation


def search():
    return call(
        "search_evidence",
        query="Original comparison rule",
        source_ref="S1",
        need=dict(id="N1", user_excerpt="协议甲关闭"),
    )


def test_replay_exact_declared_source_and_read_without_semantic_promotion(monkeypatch):
    original, replay, citation = pair(monkeypatch)
    proposals = [
        search(),
        call(
            "read_evidence_span",
            evidence_id=str(citation.evidence_id),
            document_version_id=str(citation.document_version_id),
            need_id="N1",
            adjacent_children=1,
        ),
    ]
    for proposal in proposals:
        result = original.execute(proposal)
        replay.observe(proposal, result)
        assert replay.coverage([citation.label]) == original.coverage([citation.label])
    assert replay.coverage([citation.label])["needs"][0]["semantic_support"] == "NOT_ASSESSED"
    assert replay.coverage([])["needs"][0]["acquisition_state"] == "READ_NOT_FULLY_RETAINED"


def test_discovery_stays_unbound_until_actual_observed_read(monkeypatch):
    original, replay, citation = pair(monkeypatch)
    discovery = call("search_evidence", query="Discover rules", need=dict(id="N1", user_excerpt="协议甲关闭"))
    replay.observe(discovery, original.execute(discovery))
    assert replay.coverage([citation.label])["needs"][0]["document_version_id"] is None
    read = call(
        "read_evidence_span",
        evidence_id=str(citation.evidence_id),
        document_version_id=str(citation.document_version_id),
        need_id="N1",
        adjacent_children=1,
    )
    replay.observe(read, original.execute(read))
    assert replay.coverage([citation.label]) == original.coverage([citation.label])


@pytest.mark.parametrize(
    "mutation",
    [
        lambda b: b.update(document_version_id=str(uuid4())),
        lambda b: b.update(user_excerpt="unseen premise"),
        lambda b: b.update(semantic_support="SUPPORTED"),
        lambda b: b.update(role="ACTUAL_READ_NOT_SEMANTIC_PROOF"),
        lambda b: b.clear(),
    ],
)
def test_receipt_cannot_change_native_argument_identity_or_claim_support(monkeypatch, mutation):
    original, replay, _ = pair(monkeypatch)
    proposal = search()
    value = original.execute(proposal).model_dump(mode="json")
    mutation(value["data"]["evidence_need"])
    with pytest.raises(ValueError, match="binding_identity"):
        replay.observe(proposal, ToolResult.model_validate(value))


def test_read_cannot_bind_rows_from_a_different_immutable_source(monkeypatch):
    original, replay, citation = pair(monkeypatch)
    first = search()
    replay.observe(first, original.execute(first))
    read = call(
        "read_evidence_span",
        evidence_id=str(citation.evidence_id),
        document_version_id=str(citation.document_version_id),
        need_id="N1",
        adjacent_children=1,
    )
    value = original.execute(read).model_dump(mode="json")
    value["data"]["evidence"][0]["document_version_id"] = str(uuid4())
    with pytest.raises(ValueError, match="read_source_identity"):
        replay.observe(read, ToolResult.model_validate(value))


def test_invalid_arguments_remain_failure_and_create_no_requirement(monkeypatch):
    original, replay, _ = pair(monkeypatch)
    invalid = call("search_evidence", query="Rules", source_ref="S1")
    result = original.execute(invalid)
    assert result.status == "INVALID_ARGUMENT"
    replay.observe(invalid, result)
    assert replay.coverage([])["needs"] == []
    forged = result.model_copy(update=dict(status="OK"))
    with pytest.raises(ValueError, match="arguments_or_identity"):
        replay.observe(invalid, forged)
