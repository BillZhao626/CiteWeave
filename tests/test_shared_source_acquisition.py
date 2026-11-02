"""Only actually offered authorized locators may select the shared RAG route."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_conversation_evidence import Fixture
from test_navigation_query import catalogue
from test_office_structure import draft

from citeweave.agent_contract import AgentRequest
from citeweave.agent_source_acquisition import SourceAcquisitionTools, location_selection
from citeweave.agent_tools import excerpt
from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.evaluation.foundation.required_observation import RequiredObservation
from citeweave.navigation_units import physical_units
from citeweave.source_windows import location_members


def test_agent_location_search_invokes_same_navigation_adapter_without_changing_scope(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    outline = catalogue(fixture)
    calls = []
    tools = SourceAcquisitionTools(
        fixture.workspace, scope, SimpleNamespace(retrieve=lambda *a, **kw: calls.append((a, kw)))
    )
    monkeypatch.setattr("citeweave.agent_source_acquisition.load_navigation_catalogue", lambda *a: outline)
    proposal = dict(id="list", function=dict(name="list_source_locations", arguments="{}"))
    result = tools.execute(proposal)
    assert result.status == "OK" and result.data["locations"][0]["location_ref"] == "N1"
    assert tools.inventory.version("S1") == scope.version_ids[0]
    args = tools.registry["search_evidence"][0](
        query="original question", location_ref="N1", location_query="rule conditions"
    )
    tools.search(args)
    assert calls[0][0] == (fixture.workspace, scope, "original question")
    selection = calls[0][1]["navigation"]
    assert selection.catalogue == outline
    assert selection.routes[0].alias == "N1"
    with pytest.raises(CoreConflict):
        tools.search(args.model_copy(update=dict(location_ref="N2")))
    with pytest.raises(ValueError):
        tools.registry["search_evidence"][0](query="q", location_ref="N1")


def test_navigation_cannot_rebind_offered_source_to_a_new_scope():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    with pytest.raises(CoreConflict, match="scope_denied"):
        location_selection(catalogue(fixture), Scope(kb_id=scope.kb_id, version_ids=(uuid4(),)), "N1", "rule")


def test_model_tool_schema_offers_only_observed_source_and_location_selectors():
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    tools = SourceAcquisitionTools(uuid4(), scope, None)
    static = tools.schemas()
    body = {"tools": tools.schemas()}
    tools.constrain_selectors(body)
    functions = {t["function"]["name"]: t["function"] for t in body["tools"]}
    assert "read_source_location" not in functions
    assert functions["list_source_locations"]["parameters"]["properties"]["source_ref"]["type"] == "null"
    search = functions["search_evidence"]["parameters"]
    assert len(search["anyOf"]) == 1
    assert search["anyOf"][0]["properties"]["source_ref"]["type"] == "null"
    assert tools.schemas() == static and not tools.inventory.sources and not tools.offered_locations
    tools.inventory.add(str(scope.version_ids[0]), "original.docx", "a" * 64)
    tools.offered_locations.add("N7")
    body = {"tools": tools.schemas()}
    tools.constrain_selectors(body)
    functions = {t["function"]["name"]: t["function"] for t in body["tools"]}
    assert functions["list_source_locations"]["parameters"]["properties"]["source_ref"]["anyOf"][0][
        "enum"
    ] == ["S1"]
    assert functions["read_source_location"]["parameters"]["properties"]["location_ref"]["enum"] == ["N7"]
    discovery, scoped = functions["search_evidence"]["parameters"]["anyOf"]
    assert discovery["properties"]["source_ref"]["type"] == "null"
    assert scoped["properties"]["source_ref"]["enum"] == ["S1"]
    assert all(
        branch["properties"]["location_ref"]["anyOf"][0]["enum"] == ["N7"] for branch in (discovery, scoped)
    )


def test_scoped_search_schema_declares_runtime_need_requirement_without_inventing_a_need():
    from citeweave.agent_required_evidence import NeedSearchArguments

    tools = SourceAcquisitionTools(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)), None)
    schema = next(t["function"] for t in tools.schemas() if t["function"]["name"] == "search_evidence")
    parameters = schema["parameters"]
    # Both alternatives must be standalone complete objects. The pinned local
    # decoder drops union siblings; the actual v4 Agent omitted query entirely.
    assert set(parameters) == {"$defs", "anyOf"}
    discovery, scoped = parameters["anyOf"]
    for branch in (discovery, scoped):
        assert branch["type"] == "object" and branch["additionalProperties"] is False
        assert "query" in branch["required"]
        assert {"query", "source_ref", "need", "location_ref", "location_query"} <= branch[
            "properties"
        ].keys()
    assert discovery["properties"]["source_ref"]["type"] == "null"
    assert set(scoped["required"]) >= {"query", "source_ref", "need"}
    assert scoped["properties"]["source_ref"]["type"] == "string"
    assert scoped["properties"]["need"] == {"$ref": "#/$defs/EvidenceNeed"}
    assert parameters["$defs"]["EvidenceNeed"]["additionalProperties"] is False
    assert "non-null source_ref REQUIRES" in schema["description"]
    assert tools.bind_need(NeedSearchArguments(query="discover")) is None
    with pytest.raises(ValueError, match="agent_scoped_search_need_required"):
        tools.bind_need(NeedSearchArguments(query="rule", source_ref="S1"))
    assert not tools.evidence_needs  # No need or user excerpt is manufactured by the adapter.


def test_listing_invalid_arguments_and_replay_preserve_finite_call_identity(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    calls = []
    monkeypatch.setattr(
        "citeweave.agent_source_acquisition.load_navigation_catalogue",
        lambda *a: calls.append(a) or catalogue(fixture),
    )
    tools = SourceAcquisitionTools(fixture.workspace, scope, None)

    def call(identity, args):
        return dict(id=identity, function=dict(name="list_source_locations", arguments=json.dumps(args)))

    assert tools.execute(call("bad", dict(offset=True))).status == "INVALID_ARGUMENT"
    assert not calls
    assert tools.execute(call("first", {})).status == "OK"
    assert tools.execute(call("second", {})).status == "REPLAY"
    assert len(calls) == 1


def test_short_admitted_request_is_offered_verbatim_without_creating_a_need():
    tools = SourceAcquisitionTools(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)), None)
    goal = "解释Polar编码与rate matching的条件；不能猜测缺失公式。"
    body = {"tools": tools.schemas()}
    tools.constrain_selectors(body, goal=goal)
    for tool in body["tools"]:
        need = tool["function"]["parameters"].get("$defs", {}).get("EvidenceNeed")
        if need is not None:
            assert need["properties"]["user_excerpt"]["enum"] == [goal]
    assert not tools.evidence_needs and not tools.inventory.sources
    assert all(
        "enum"
        not in t["function"]["parameters"]
        .get("$defs", {})
        .get("EvidenceNeed", {})
        .get("properties", {})
        .get("user_excerpt", {})
        for t in tools.schemas()
    )
    # Long requests keep the existing bounded substring contract. Never clip or
    # invent a need to make a request fit the shorter field.
    long_body = {"tools": tools.schemas()}
    tools.constrain_selectors(long_body, goal=goal * 20)
    need = long_body["tools"][0]["function"]["parameters"]["$defs"]["EvidenceNeed"]
    assert "enum" not in need["properties"]["user_excerpt"]
    tools.goal = goal
    translated = tools.registry["search_evidence"][0](
        query="Polar coding", need=dict(id="N1", user_excerpt="Polar coding")
    )
    with pytest.raises(ValueError, match="agent_need_user_or_source_unbound"):
        tools.bind_need(translated)
    assert not tools.evidence_needs


def test_first_unobserved_source_selector_is_argument_error_and_never_guessed(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    calls = []
    monkeypatch.setattr(
        "citeweave.agent_source_acquisition.load_navigation_catalogue",
        lambda *a: calls.append(a) or catalogue(fixture),
    )
    tools = SourceAcquisitionTools(fixture.workspace, scope, None)

    def call(identity, args):
        return dict(id=identity, function=dict(name="list_source_locations", arguments=json.dumps(args)))

    # Actual RFC failure shape: the first model guessed S1 before any tool offer.
    invalid = tools.execute(call("first", dict(source_ref="S1", query="rule")))
    assert invalid.status == "INVALID_ARGUMENT"
    assert invalid.error_code == "agent_source_alias_unobserved"
    assert not tools.inventory.sources and not tools.offered_locations
    assert len(calls) == 1  # Current authorization was checked before classification.
    assert tools.execute(call("discover", {})).status == "OK"
    assert tools.inventory.version("S1") == scope.version_ids[0]
    assert tools.execute(call("observed", dict(source_ref="S1"))).status == "OK"

    def revoke(*args):
        raise CoreConflict("source_location_scope_denied")

    monkeypatch.setattr("citeweave.agent_source_acquisition.load_navigation_catalogue", revoke)
    denied = tools.execute(call("revoked", dict(source_ref="S1", query="another")))
    assert denied.status == "DENIED" and denied.error_code == "tool_scope_denied"


def test_native_navigation_groups_use_whole_canonical_blocks_and_never_pdf_geometry(tmp_path):
    _, value = draft(tmp_path, "<w:p><w:r><w:t>Original expression: x = max(a, b)</w:t></w:r></w:p>")
    atoms = {a["id"]: SimpleNamespace(**a) for a in value["chunks"]}
    parent = next(n for n in value["nodes"] if n["content_ids"])
    row = SimpleNamespace(version_id=uuid4())
    groups = physical_units(SimpleNamespace(**parent), row, atoms)
    assert [i for group in groups for i in group] == parent["content_ids"]
    assert len(groups) == 1


def test_explicit_complete_location_read_binds_need_retains_metadata_and_replays(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    tools = SourceAcquisitionTools(fixture.workspace, scope, None)
    tools.goal = "Explain the original receiver rule and conditions."
    monkeypatch.setattr(
        "citeweave.agent_source_acquisition.load_navigation_catalogue", lambda *a: catalogue(fixture)
    )
    monkeypatch.setattr(
        tools,
        "read_location",
        lambda args: dict(
            evidence=[tools.remember(fixture.citation)],
            context_window=dict(window_limited=False, physical_membership="COMPLETE_PUBLISHED_SUBTREE"),
        ),
    )

    def call(identity, name, args):
        return dict(id=identity, function=dict(name=name, arguments=json.dumps(args)))

    read = call(
        "read",
        "read_source_location",
        dict(location_ref="N1", need=dict(id="N1", user_excerpt="receiver rule")),
    )
    assert tools.execute(read).status == "INVALID_ARGUMENT"  # Not offered, never guess an alias.
    listing = call("list", "list_source_locations", {})
    listed = tools.execute(listing)
    result = tools.execute(read)
    assert result.status == "OK" and result.data["evidence"][0] == excerpt(fixture.citation)
    assert tools.required_read_groups() == (("E1",),)
    projection = tools.working_set(tools.goal, 10000, prefer_spans=True, preserve_metadata=True)
    assert projection["receipts"][1]["non_evidence"]["locations"] == listed.data["locations"]
    assert (
        tools.coverage(["E1"])["needs"][0]["acquisition_state"] == "READ_RETAINED_NOT_SEMANTICALLY_VERIFIED"
    )
    assert tools.coverage([])["needs"][0]["acquisition_state"] == "READ_NOT_FULLY_RETAINED"
    replay = RequiredObservation(
        fixture.workspace,
        AgentRequest(goal=tools.goal, scope=scope),
        SourceAcquisitionTools(fixture.workspace, scope, None).inventory,
        tools_factory=SourceAcquisitionTools,
    )
    replay.observe(listing, listed)
    replay.observe(read, result)
    assert replay.coverage(["E1"]) == tools.coverage(["E1"])


def test_location_budget_failure_is_local_but_scope_denial_is_fatal(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    tools = SourceAcquisitionTools(fixture.workspace, scope, None)
    tools.goal = "Explain receiver rule"
    monkeypatch.setattr(
        "citeweave.agent_source_acquisition.load_navigation_catalogue", lambda *a: catalogue(fixture)
    )
    tools.execute(dict(id="list", function=dict(name="list_source_locations", arguments="{}")))

    def fail(args):
        raise CoreConflict(code)

    monkeypatch.setattr(tools, "read_location", fail)
    for code, status in [("agent_context_atom_bound", "ERROR"), ("source_location_scope_denied", "DENIED")]:
        result = tools.execute(
            dict(
                id=code,
                function=dict(
                    name="read_source_location",
                    arguments=json.dumps(
                        dict(location_ref="N1", need=dict(id="N1", user_excerpt="receiver rule"))
                    ),
                ),
            )
        )
        assert result.status == status and not tools.citations


def test_location_subtree_keeps_formula_conditions_and_descendants_and_rejects_tampering():
    from citeweave.evaluation.foundation.contracts import digest

    root, child, other = uuid4(), uuid4(), uuid4()

    def node(identity, parent, content, title="Rule"):
        return SimpleNamespace(
            id=identity,
            parent_node_id=parent,
            artifact_id=1,
            kind="section",
            number="1",
            title=title,
            content_ids=content,
            heading_ids=[],
            confidence="VERIFIED_RULE",
        )

    nodes = [
        node(root, None, ["intro", "formula"]),
        node(child, root, ["multiplier", "AND conditions"]),
        node(other, None, ["unrelated"]),
    ]
    locator = SimpleNamespace(
        node_id=root,
        kind="section",
        number="1",
        title="Rule",
        content_ids_sha256=digest(nodes[0].content_ids),
    )
    assert location_members(nodes, locator)[0] == ["intro", "formula", "multiplier", "AND conditions"]
    assert location_members(nodes, locator, read_scope="node") == (["intro", "formula"], [str(root)])
    # Oversized descendants cannot make the explicitly requested own body inaccessible.
    nodes[1].content_ids = [str(i) for i in range(65)]
    with pytest.raises(CoreConflict, match="atom_bound"):
        location_members(nodes, locator)
    assert location_members(nodes, locator, read_scope="node")[0] == ["intro", "formula"]
    with pytest.raises(CoreConflict, match="read_scope_invalid"):
        location_members(nodes, locator, read_scope="guess")
    nodes[0].content_ids = ["intro"]
    with pytest.raises(CoreConflict, match="identity_conflict"):
        location_members(nodes, locator)
    with pytest.raises(CoreConflict, match="identity_conflict"):
        location_members(nodes, locator, read_scope="node")
