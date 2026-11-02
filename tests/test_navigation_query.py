"""Authored boundary controls; never natural-language accuracy scores."""

import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeModel, Fixture
from pydantic import ValidationError
from test_history_relevance import candidate_context, wire

from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_interpretation import NavigationInterpretationResult, interpret
from citeweave.evaluation.foundation.contracts import digest
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.navigation_contract import (
    NavigationCatalogue,
    NavigationNode,
    NavigationRoute,
    NavigationSelection,
)
from citeweave.navigation_retrieval import NavigationRetriever, interleave
from citeweave.retrieval_planning import actual_retrieval_query
from citeweave.settings import Settings, settings


def catalogue(fixture):
    return NavigationCatalogue(
        workspace_id=fixture.workspace,
        scope=fixture.scope,
        bindings=(fixture.binding,),
        nodes=(
            NavigationNode(
                alias="N1",
                source_index=0,
                node_id=fixture.parent_id,
                kind="section",
                number="1",
                title="Original source title",
                path=("1 Original source title",),
                content_ids_sha256=digest(fixture.ids),
            ),
        ),
        omitted={},
    )


@pytest.fixture(params=["relevance-v8", "relevance-v9"])
def setup(monkeypatch, request):
    monkeypatch.setattr(settings(), "interpretation_contract", request.param)
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    context, candidates = candidate_context(scope, question="Explain the source rule and its conditions.")
    return fixture, context, candidates, catalogue(fixture)


def resolved(setup, queries=None, **fields):
    fixture, context, candidates, outline = setup
    raw = wire(
        topic="shift",
        dependency="none",
        turn_task=dict(
            kind="task", value=context.request.question, origin=dict(type="current", occurrence=0)
        ),
        lexical_hint="source rule conditions",
        navigation_queries=queries if queries is not None else [dict(alias="N1", query="rule conditions")],
        **fields,
    )
    final, draft, parsed = resolve_response(
        raw, context=context, candidates=candidates, run_id=uuid4(), navigation=outline
    )
    return final, draft, interpret(final, draft=draft), parsed


def test_navigation_preserves_literal_intent_scope_and_state(setup):
    _, context, candidates, outline = setup
    final, draft, decision, parsed = resolved(setup)
    assert isinstance(decision, NavigationInterpretationResult)
    assert decision.selected_query == context.request.question
    assert (
        decision.scope == context.request.scope
        and decision.facts == decision.sources == decision.delta.put == ()
    )
    assert decision.navigation.catalogue == outline
    payload = json.loads(candidate_messages(context, candidates, navigation=outline)[1]["content"])
    assert payload["published_outline"] == outline.model_payload()
    assert str(outline.nodes[0].node_id) not in json.dumps(payload["published_outline"])
    assert payload["output_schema"]["$defs"]["NavigationRoute"]["properties"]["alias"]["enum"] == ["N1"]
    assert Settings.model_fields["structural_navigation_query"].default is False
    assert Settings.model_fields["interpretation_contract"].default == "relevance-v1"


@pytest.mark.parametrize(
    "queries",
    [
        [dict(alias="N2", query="rule")],
        [dict(alias="N1", query="rule")] * 2,
        [dict(alias="N1", query=str(i)) for i in range(4)],
        [dict(alias="N1", query=" ")],
        [dict(alias="N1", query="x" * 121)],
        [dict(alias="N1", query="非ASCII")],
    ],
)
def test_invented_routes_and_bounds_are_rejected_without_repairs(setup, queries):
    with pytest.raises((ValidationError, CoreConflict)):
        resolved(setup, queries)


def test_same_node_can_address_distinct_question_components(setup):
    _, _, decision, _ = resolved(
        setup, [dict(alias="N1", query="default values"), dict(alias="N1", query="incompatible values")]
    )
    assert len(decision.navigation.routes) == 2


def test_catalogue_scope_is_not_provider_editable(setup):
    fixture, context, candidates, outline = setup
    with pytest.raises(CoreConflict, match="catalogue_required"):
        candidate_messages(context, candidates)
    with pytest.raises(CoreConflict):
        resolved(setup, scope=context.request.scope.model_dump(mode="json"))
    final, draft, _, _ = resolved(setup)
    other = outline.model_copy(
        update={"scope": Scope(kb_id=uuid4(), version_ids=context.request.scope.version_ids)}
    )
    changed = draft.model_copy(
        update={"navigation": draft.navigation.model_copy(update={"catalogue": other})}
    )
    with pytest.raises(CoreConflict, match="navigation_interpretation_scope"):
        interpret(final, draft=changed)


def test_route_plan_must_match_actual_decision(setup):
    from types import SimpleNamespace

    _, _, decision, _ = resolved(setup)
    pack = SimpleNamespace(decisions=[])
    with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
        actual_retrieval_query(decision, pack)
    entry = dict(reason="published_node_queries_v1", selection=decision.navigation.model_dump(mode="json"))
    pack.decisions = [entry]
    assert actual_retrieval_query(decision, pack) == decision.selected_query
    pack.decisions.append(entry)
    with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
        actual_retrieval_query(decision, pack)


def test_native_original_query_receipt_is_bound_to_decision_and_exact_source_snapshot(setup):
    from types import SimpleNamespace

    from citeweave.retrieval_planning import NativeOriginalQueryRecall

    fixture, _, _, _ = setup
    _, _, decision, _ = resolved(setup)
    entry = NativeOriginalQueryRecall(
        navigation=decision.navigation, actual_query=decision.selected_query
    ).model_dump(mode="json")
    pack = SimpleNamespace(decisions=[entry])
    assert actual_retrieval_query(decision, pack, snapshot=fixture.snapshot) == decision.selected_query
    for change in (
        dict(actual_query="different query"),
        dict(source_scope_changed=True),
        dict(navigation_authority="SELECTED_ROUTES"),
        dict(extra="not allowed"),
        dict(navigation={}),
    ):
        with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
            actual_retrieval_query(
                decision, SimpleNamespace(decisions=[entry | change]), snapshot=fixture.snapshot
            )
    for conflict in (
        entry,
        dict(reason="published_node_queries_v1"),
        dict(reason="navigation_capacity_original_scope_v1"),
        dict(reason="lexical_query_plan_v1"),
    ):
        with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
            actual_retrieval_query(
                decision, SimpleNamespace(decisions=[entry, conflict]), snapshot=fixture.snapshot
            )
    with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
        actual_retrieval_query(decision, pack)
    for change in (dict(workspace_id=str(uuid4())), dict(kb_id=str(uuid4())), dict(bindings=[])):
        with pytest.raises(CoreConflict, match="navigation_query_plan_identity"):
            actual_retrieval_query(decision, pack, snapshot=fixture.snapshot.model_copy(update=change))


def test_cross_query_interleave_never_compares_raw_scores():
    assert interleave([["a", "b", "c"], ["c", "d", "a"], ["e"]]) == ["a", "c", "e", "b", "d"]


@pytest.mark.parametrize("stale_second", [False, True])
def test_capacity_failure_checks_every_locator_identity_before_becoming_recoverable(
    monkeypatch, stale_second
):
    from contextlib import contextmanager
    from types import SimpleNamespace

    import citeweave.navigation_retrieval as module

    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    outline = catalogue(fixture)
    second = outline.nodes[0].model_copy(update=dict(alias="N2", node_id=uuid4()))
    outline = outline.model_copy(update=dict(nodes=(*outline.nodes, second)))
    selection = NavigationSelection(
        catalogue=outline, routes=tuple(NavigationRoute(alias=n.alias, query="rule") for n in outline.nodes)
    )
    visited = []

    class Database:
        def get(self, _, identity):
            visited.append(identity)
            node = next(n for n in outline.nodes if n.node_id == identity)
            return SimpleNamespace(
                artifact_id=fixture.artifact,
                kind=node.kind,
                number=node.number,
                title="changed" if stale_second and node.alias == "N2" else node.title,
                confidence="VERIFIED_RULE",
                content_ids=fixture.ids,
            )

        def scalars(self, _):
            return [uuid4() for _ in range(513 if len(visited) == 1 else 1)]

    @contextmanager
    def transaction():
        yield Database()

    monkeypatch.setattr(module, "transaction", transaction)
    error = ValueError if stale_second else module.NavigationCapacityUnavailable
    with pytest.raises(error) as failure:
        module.node_members(fixture.snapshot, selection)
    assert visited == [n.node_id for n in outline.nodes]
    if stale_second:
        assert type(failure.value) is ValueError and str(failure.value) == "navigation_node_identity_mismatch"
    else:
        assert failure.value.aliases == ("N1",)


def test_out_of_membership_hit_fails_before_pack_or_rerank(setup, monkeypatch):
    from types import SimpleNamespace

    import citeweave.navigation_retrieval as module

    fixture, _, _, outline = setup
    selection = NavigationSelection(
        catalogue=outline, routes=(NavigationRoute(alias="N1", query="rule conditions"),)
    )
    monkeypatch.setattr(module, "StructuralRepository", lambda snapshot: fixture.repository)
    monkeypatch.setattr(
        module,
        "node_members",
        lambda snapshot, selection: {"N1": (fixture.binding, (str(fixture.child_id),))},
    )
    calls = []

    def branch(*args, member_ids=None):
        calls.append(member_ids)
        return [SimpleNamespace(id=str(uuid4()), score=1.0, payload={})]

    model = FakeModel()
    monkeypatch.setattr(
        model, "structural_rerank", lambda *args: pytest.fail("scope failure must precede BGE")
    )
    retriever = NavigationRetriever(fixture.snapshot, selection=selection, model=model, branch_query=branch)
    with pytest.raises(ValueError, match="navigation_branch_scope"):
        retriever.retrieve("original", [str(fixture.version)])
    assert calls == [(str(fixture.child_id),)] and retriever.pack is None


def test_branch_filter_keeps_all_original_scope_predicates(monkeypatch):
    import threading
    from types import SimpleNamespace

    import citeweave.structural_retrieval as module

    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    captured = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def query_points(self, *args, **kwargs):
            captured.append(kwargs)
            return SimpleNamespace(points=[])

        def close(self):
            pass

    monkeypatch.setattr(module, "QdrantClient", Client)
    module.qdrant_branch(
        fixture.binding,
        fixture.snapshot,
        "dense",
        [1.0],
        threading.Event(),
        member_ids=(str(fixture.child_id),),
    )
    filters = captured[0]["query_filter"].must
    assert {x.key for x in filters if hasattr(x, "key")} == {
        "version_id",
        "kb_id",
        "workspace_id",
        "artifact_id",
        "unit_kind",
    }
    assert filters[-1].has_id == [str(fixture.child_id)]
    assert captured[0]["limit"] == 40


def test_actual_scoped_fixture_pack_has_distinct_truthful_route_trace(monkeypatch):
    from test_evaluation_e1a_components import observed

    import citeweave.navigation_retrieval as module
    from citeweave.evaluation.foundation.navigation_observation import observe_navigation

    fixture, legacy, resolver, config, _ = observed()
    outline = catalogue(fixture)
    selection = NavigationSelection(
        catalogue=outline,
        routes=(NavigationRoute(alias="N1", query="damaged message"),),
    )
    monkeypatch.setattr(module, "StructuralRepository", lambda snapshot: fixture.repository)
    monkeypatch.setattr(
        module,
        "node_members",
        lambda snapshot, selection: {"N1": (fixture.binding, (str(fixture.child_id),))},
    )

    def branch(*args, member_ids=None):
        assert member_ids == (str(fixture.child_id),)
        return fixture.branch(*args)

    retriever = NavigationRetriever(
        fixture.snapshot, selection=selection, model=FakeModel(), branch_query=branch
    )
    chunks, candidates = retriever.retrieve("damaged message", [str(fixture.version)])
    assert retriever.pack.prompt_json == legacy.pack.prompt_json
    assert chunks[0].text == fixture.atom.text
    assert candidates[0].evidence_ids == tuple(fixture.ids)
    trace = observe_navigation(
        retriever,
        resolver,
        configuration=config,
        trace_ref="authored-fixture",
        successful_retrieval=True,
    )
    stages = {s.stage: s for s in trace.stages}
    assert trace.revision == "evaluation-navigation-components-v1"
    assert stages["Q1:bge"].complete and stages["route_interleave"].complete
    assert not stages["generation_context"].complete
    assert "dense" not in stages and "rrf" not in stages
    retriever.route_observations[0]["rrf_pool"] = []
    with pytest.raises(ValueError, match="navigation_observation_pool"):
        observe_navigation(retriever, resolver, configuration=config, trace_ref="tampered")


def test_derived_unit_path_retains_exact_pack_and_separate_raw_child_stage(monkeypatch):
    from test_evaluation_e1a_components import observed

    import citeweave.navigation_retrieval as module
    from citeweave.evaluation.foundation.navigation_observation import observe_navigation

    fixture, legacy, resolver, config, _ = observed()
    outline = catalogue(fixture)
    selection = NavigationSelection(
        catalogue=outline, routes=(NavigationRoute(alias="N1", query="damaged message"),)
    )
    monkeypatch.setattr(module, "StructuralRepository", lambda snapshot: fixture.repository)
    monkeypatch.setattr(
        module,
        "node_members",
        lambda snapshot, selection: {"N1": (fixture.binding, (str(fixture.child_id),))},
    )

    def branch(*args, member_ids=None):
        assert member_ids == (str(fixture.child_id),)
        return fixture.branch(*args)

    retriever = NavigationRetriever(
        fixture.snapshot, selection=selection, model=FakeModel(), branch_query=branch, unit_profile=True
    )
    _, candidates = retriever.retrieve("damaged message", [str(fixture.version)])
    assert retriever.pack.prompt_json == legacy.pack.prompt_json
    assert retriever.pack.seed_child_ids == [str(fixture.child_id)]
    assert len(candidates) == 2 and candidates[0].candidate_id == str(fixture.child_id)
    assert candidates[1].candidate_id.startswith("unit-")
    assert candidates[1].anchor_child_id == str(fixture.child_id)
    assert retriever.route_observations[0]["actual_rerank_query"] == "damaged message\ndamaged message"
    trace = observe_navigation(
        retriever, resolver, configuration=config, trace_ref="real-fixture-units", successful_retrieval=True
    )
    assert trace.revision == "evaluation-navigation-components-v2"
    stages = {s.stage: s for s in trace.stages}
    assert stages["Q1:pool"].candidates[0].candidate_id == str(fixture.child_id)
    assert stages["Q1:units"].candidates[0].candidate_id == candidates[1].candidate_id
    assert stages["pack"].evidence_ids == tuple(fixture.ids)
    retriever.route_observations[0]["unit_pool"][0]["text"] = "substituted Gold text"
    with pytest.raises(ValueError, match="navigation_observation_unit_identity"):
        observe_navigation(retriever, resolver, configuration=config, trace_ref="tampered-unit")


def test_unique_anchor_mode_binds_actual_children_and_trace_without_default_activation(monkeypatch):
    from test_evaluation_e1a_components import observed

    import citeweave.navigation_retrieval as module
    from citeweave.evaluation.foundation.navigation_observation import observe_navigation

    fixture, _, resolver, config, _ = observed()
    selection = NavigationSelection(
        catalogue=catalogue(fixture), routes=(NavigationRoute(alias="N1", query="source conditions"),)
    )
    monkeypatch.setattr(module, "StructuralRepository", lambda snapshot: fixture.repository)
    monkeypatch.setattr(
        module,
        "node_members",
        lambda snapshot, selection: {"N1": (fixture.binding, (str(fixture.child_id),))},
    )

    def branch(*args, member_ids=None):
        assert member_ids == (str(fixture.child_id),)
        return fixture.branch(*args)

    retriever = NavigationRetriever(
        fixture.snapshot,
        selection=selection,
        model=FakeModel(),
        branch_query=branch,
        unit_profile=True,
        unique_anchor_units=True,
    )
    retriever.retrieve("source conditions", [str(fixture.version)])
    assert retriever.pack.seed_child_ids == [str(fixture.child_id)]
    assert all(s.seed_child_id == str(fixture.child_id) for s in retriever.pack.spans)
    declared = next(d for d in retriever.pack.decisions if d["reason"] == "explicit_unique_anchor_limit_v1")
    assert declared["anchor_limit"] == 6 and declared["derived_unit_limit"] == 12
    assert next(
        d for d in retriever.pack.decisions if d["reason"] == "navigation_unique_anchor_selection_v1"
    )["actual_anchor_ids"] == [str(fixture.child_id)]
    observe_navigation(
        retriever,
        resolver,
        configuration=config,
        trace_ref="synthetic-unique-anchors",
        successful_retrieval=True,
    )
    assert Settings.model_fields["structural_navigation_unique_anchor_units"].default is False
    with pytest.raises(ValueError, match="explicit_unit_profile"):
        NavigationRetriever(
            fixture.snapshot, selection=selection, model=FakeModel(), unique_anchor_units=True
        )
