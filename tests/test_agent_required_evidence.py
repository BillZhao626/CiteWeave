"""Source/need identity and whole-read retention; fixtures are not real E2E."""

import copy
import json
from uuid import uuid4

import pytest
from test_a12_research import citation

from citeweave.agent_closure import GuidedBoundedClosureTools
from citeweave.agent_contract import AgentRequest, ToolResult
from citeweave.agent_required_evidence import RequiredEvidenceClosureTools
from citeweave.agent_tools import excerpt
from citeweave.conversation_contract import Scope
from citeweave.provider_accounting import serialize_request


def tools():
    c = citation("Original complete condition.")
    scope = Scope(kb_id=c.span.scope.kb_id, version_ids=(c.document_version_id, uuid4()))
    obj = RequiredEvidenceClosureTools(c.span.scope.workspace_id, scope, None)
    obj.goal = "请比较协议甲关闭与协议乙接收的正式规则。"
    obj.inventory.add(str(c.document_version_id), "original.pdf", "a" * 64)
    obj.citations[str(c.evidence_id)] = c
    return obj, c


def call(name, **args):
    return dict(id=str(uuid4()), type="function", function=dict(name=name, arguments=json.dumps(args)))


def observe(monkeypatch, rows):
    actual = []

    def execute(obj, proposal):
        actual.append(proposal)
        result = ToolResult(
            call_id=proposal["id"],
            tool=proposal["function"]["name"],
            status="OK",
            validation="AUTHORED_FIXTURE_NOT_PRODUCT_EXECUTION",
            data=dict(evidence=copy.deepcopy(rows), context_window=dict(page_filtered=False)),
        )
        obj.receipts.append(dict(proposal=proposal, result=result.model_dump(mode="json")))
        return result

    monkeypatch.setattr(GuidedBoundedClosureTools, "execute", execute)
    return actual


def declare(obj, **changes):
    args = dict(
        query="Focus on closing semantics", source_ref="S1", need=dict(id="N1", user_excerpt="协议甲关闭")
    )
    args.update(changes)
    return obj.execute(call("search_evidence", **args))


def test_scoped_need_uses_exact_user_requirement_and_observed_alias_before_any_tool(monkeypatch):
    obj, _ = tools()
    actual = observe(monkeypatch, [])
    assert declare(obj).status == "OK"
    assert len(actual) == 1
    assert obj.coverage()["needs"][0]["acquisition_state"] == "SEARCH_ONLY_NEEDS_CORRECT_RULE_READ"
    assert obj.coverage()["scope_versions_without_bound_user_need"] == [
        str(v) for v in obj.scope.version_ids if str(v) not in obj.inventory.sources
    ]
    for proposal in [
        call("search_evidence", query="x", source_ref="S1"),
        call("search_evidence", query="x", source_ref="S1", need=dict(id="N2", user_excerpt="not in user")),
        call("search_evidence", query="x", source_ref="S9", need=dict(id="N2", user_excerpt="协议甲关闭")),
    ]:
        assert obj.execute(proposal).status == "INVALID_ARGUMENT"
    assert len(actual) == 1


def test_need_cannot_rebind_source_or_goal_and_wrong_source_read_never_executes(monkeypatch):
    obj, c = tools()
    actual = observe(monkeypatch, [excerpt(c)])
    declare(obj)
    other = next(v for v in obj.scope.version_ids if v != c.document_version_id)
    obj.inventory.add(str(other), "other.pdf", "b" * 64)
    assert declare(obj, source_ref="S2").error_code == "agent_need_identity_conflict"
    assert (
        declare(obj, need=dict(id="N1", user_excerpt="协议乙接收")).error_code
        == "agent_need_identity_conflict"
    )
    for version, anchor, need in [
        (other, c.evidence_id, "N1"),
        (c.document_version_id, uuid4(), "N1"),
        (c.document_version_id, c.evidence_id, "N2"),
    ]:
        r = obj.execute(
            call(
                "read_evidence_span", document_version_id=str(version), evidence_id=str(anchor), need_id=need
            )
        )
        assert r.error_code == "agent_need_read_source_or_anchor_unbound"
    assert len(actual) == 1


def test_related_same_source_headers_do_not_complete_a_rule_need(monkeypatch):
    obj, c = tools()
    headers = [
        excerpt(citation("Header flags and segment offsets.", label=f"E{i}", scope=c.span.scope))
        for i in range(1, 37)
    ]
    observe(monkeypatch, headers)
    declare(obj)
    obj.visible_labels = {r["label"] for r in headers}
    assert obj.coverage()["needs"][0]["acquisition_state"] == "SEARCH_ONLY_NEEDS_CORRECT_RULE_READ"
    assert obj.required_read_groups() == ()


def test_discovery_can_declare_a_need_before_observed_source_alias_exists(monkeypatch):
    obj, c = tools()
    obj.inventory.sources.clear()
    actual = observe(monkeypatch, [excerpt(c)])
    result = declare(obj, source_ref=None)
    assert result.status == "OK" and len(actual) == 1
    assert result.data["evidence_need"]["role"] == "DISCOVERY_SOURCE_UNBOUND_NOT_SUPPORT"
    assert obj.evidence_needs["N1"]["document_version_id"] is None
    assert obj.evidence_needs["N1"]["source_ref"] is None
    assert obj.coverage()["needs"][0]["acquisition_state"] == "DISCOVERY_SOURCE_UNBOUND"
    assert obj.coverage()["scope_versions_without_bound_user_need"] == [str(v) for v in obj.scope.version_ids]
    assert obj.required_read_groups() == ()


@pytest.mark.parametrize("operation", ["scoped-search", "read"])
def test_discovered_need_binds_once_to_an_actual_observed_source(monkeypatch, operation):
    obj, c = tools()
    actual = observe(monkeypatch, [excerpt(c)])
    assert declare(obj, source_ref=None).status == "OK"
    if operation == "scoped-search":
        result = declare(obj)
    else:
        result = obj.execute(
            call(
                "read_evidence_span",
                document_version_id=str(c.document_version_id),
                evidence_id=str(c.evidence_id),
                need_id="N1",
                adjacent_children=1,
            )
        )
    assert result.status == "OK" and len(actual) == 2
    assert obj.evidence_needs["N1"]["document_version_id"] == str(c.document_version_id)
    assert obj.evidence_needs["N1"]["source_ref"] == "S1"
    other = next(v for v in obj.scope.version_ids if v != c.document_version_id)
    obj.inventory.add(str(other), "other.pdf", "b" * 64)
    assert declare(obj, source_ref="S2").error_code == "agent_need_identity_conflict"
    assert len(actual) == 2


def test_discovery_never_allows_changed_user_need_or_unobserved_read(monkeypatch):
    obj, c = tools()
    actual = observe(monkeypatch, [])
    declare(obj, source_ref=None)
    assert (
        declare(obj, source_ref=None, need=dict(id="N1", user_excerpt="协议乙接收")).status
        == "INVALID_ARGUMENT"
    )
    result = obj.execute(
        call(
            "read_evidence_span",
            document_version_id=str(c.document_version_id),
            evidence_id=str(uuid4()),
            need_id="N1",
        )
    )
    assert result.error_code == "agent_need_read_source_or_anchor_unbound"
    assert len(actual) == 1 and obj.evidence_needs["N1"]["document_version_id"] is None


def test_actual_connect_startup_call_shape_no_longer_consumes_invalid_tool_slots(monkeypatch):
    obj, _ = tools()
    obj.goal = "请检索HTTP/3 CONNECT及TCP正式规范，说明隧道建成后能否继续发HEADERS、TCP FIN与RST分别如何映射，以及TCP分段是否必须与HTTP DATA一一对应。只做只读研究。"
    obj.inventory.sources.clear()
    actual = observe(monkeypatch, [])
    proposals = [
        (
            "N1",
            "隧道建成后能否继续发HEADERS",
            "HTTP/3 CONNECT-UDP TCP tunneling HEADERS after tunnel established",
        ),
        ("N2", "TCP FIN与RST分别如何映射", "CONNECT TCP FIN RST mapping to stream close"),
    ]
    for identity, excerpt_, query in proposals:
        result = obj.execute(
            call("search_evidence", query=query, need=dict(id=identity, user_excerpt=excerpt_))
        )
        assert result.status == "OK"
    assert len(actual) == 2
    assert all(n["acquisition_state"] == "DISCOVERY_SOURCE_UNBOUND" for n in obj.coverage()["needs"])
    assert not obj.inventory.sources


def test_required_source_candidate_reuses_only_existing_strict_superset_fit():
    from citeweave.agent_closure import SupersetBoundedClosureTools

    assert RequiredEvidenceClosureTools.observed_superset_fit is True
    assert (
        RequiredEvidenceClosureTools.fit_observed_superset
        is SupersetBoundedClosureTools.fit_observed_superset
    )
    assert not getattr(GuidedBoundedClosureTools, "observed_superset_fit", False)


def test_read_binding_still_needs_boundary_retention_and_semantic_evaluation(monkeypatch):
    obj, c = tools()
    observe(monkeypatch, [excerpt(c)])
    declare(obj)
    obj.execute(
        call(
            "read_evidence_span",
            document_version_id=str(c.document_version_id),
            evidence_id=str(c.evidence_id),
            need_id="N1",
            adjacent_children=1,
        )
    )
    assert obj.required_read_groups() == (("E1",),)
    assert obj.coverage([])["needs"][0]["acquisition_state"] == "READ_NOT_FULLY_RETAINED"
    status = obj.coverage(["E1"])["needs"][0]
    assert status["acquisition_state"] == "READ_RETAINED_NOT_SEMANTICALLY_VERIFIED"
    assert status["semantic_support"] == "NOT_ASSESSED"
    obj.receipts[-1]["result"]["data"]["context_window"]["page_filtered"] = True
    assert obj.coverage(["E1"])["needs"][0]["acquisition_state"] == "READ_BOUNDARY_INCOMPLETE"


def test_required_complete_read_group_precedes_unassigned_large_read_without_quote_edits():
    obj, c = tools()
    needed = [
        excerpt(citation("Complete operation condition " + str(i) + ".", label=f"E{i}", scope=c.span.scope))
        for i in range(1, 4)
    ]
    unrelated = [
        excerpt(citation("Unassigned background " * 6, label=f"E{i}", scope=c.span.scope))
        for i in range(4, 8)
    ]
    obj.evidence_needs = {
        "N1": dict(
            id="N1",
            user_excerpt="协议甲关闭",
            source_ref="S1",
            document_version_id=str(c.document_version_id),
        )
    }
    obj.receipts = [
        dict(
            proposal={},
            result=dict(
                call_id="early", tool="read_evidence_span", status="OK", data=dict(evidence=unrelated)
            ),
        ),
        dict(
            proposal={},
            result=dict(
                call_id="needed",
                tool="read_evidence_span",
                status="OK",
                data=dict(evidence=needed, evidence_need=obj.evidence_needs["N1"]),
            ),
        ),
    ]
    selected = obj.working_set(obj.goal, 1700, prefer_spans=True, preserve_metadata=True)
    assert all(row in selected["evidence"] for row in needed)
    assert all(row in needed + unrelated for row in selected["evidence"])
    assert (
        obj.coverage([r["label"] for r in selected["evidence"]])["needs"][0]["acquisition_state"]
        == "READ_RETAINED_NOT_SEMANTICALLY_VERIFIED"
    )
    old = object.__new__(GuidedBoundedClosureTools)
    old.receipts = obj.receipts
    baseline = old.working_set(obj.goal, 1700, prefer_spans=True, preserve_metadata=True)
    assert baseline != selected


def test_final_input_drops_inactive_schemas_keeps_original_budget_and_reports_pending_need():
    obj, c = tools()
    request = AgentRequest(goal=obj.goal, scope=obj.scope)
    obj.evidence_needs["N1"] = dict(
        id="N1", user_excerpt="协议甲关闭", source_ref="S1", document_version_id=str(c.document_version_id)
    )
    from citeweave.agent_context import budget_message

    body = dict(
        model="fixture",
        max_tokens=2048,
        messages=[
            dict(role="system", content="fixture"),
            dict(role="user", content=request.model_dump_json()),
            budget_message(3, 0, profile="a13-2048"),
            obj.inventory_message(),
        ],
        tools=obj.schemas(),
        tool_choice="none",
    )
    before = copy.deepcopy(body)
    events = []
    result = obj.prepare(body, request, 3, events.append, "a13-2048")
    assert "tools" not in result and result["tool_choice"] == "none"
    assert len(serialize_request(result)) + 2048 <= 27904
    data = json.loads(result["messages"][2]["content"].split("\n", 1)[1])
    assert data["tools_used"] == 0 and data["tools_remaining"] == 6
    assert (
        data["required_evidence_contract"]["needs"][0]["acquisition_state"]
        == "SEARCH_ONLY_NEEDS_CORRECT_RULE_READ"
    )
    # Base profile's schema bytes and no-need contract have not been mutated.
    assert before["tools"] == obj.schemas()
    assert "need" not in GuidedBoundedClosureTools.schemas()[0]["function"]["parameters"]["properties"]
