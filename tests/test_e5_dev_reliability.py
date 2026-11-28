"""Candidate regressions and adverse controls; synthetic data is not semantic proof."""

import json
from copy import deepcopy
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from test_conversation_evidence import context as context
from test_conversation_evidence import fixture as fixture
from test_history_relevance import candidate_context

from citeweave.answering import REFUSAL, validate_citations
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_interpretation import interpret
from citeweave.evaluation.foundation.development_format import json_format_probe
from citeweave.fallback_paragraph import (
    labelled_branch_completion,
    open_boundary_completion,
    paragraph_completion,
)
from citeweave.generation_context import observe_context_budget
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import settings


def wire(facts=(), **changes):
    return json.dumps(
        dict(topic_relation="shift", dependency="none", relevant_sources=[], facts=facts, **changes)
    )


def current(kind, value, occurrence=0):
    return dict(kind=kind, value=value, origin=dict(type="current", occurrence=occurrence))


@pytest.mark.parametrize("candidate", [False, True])
def test_literal_compound_task_and_rejected_paraphrase(context, monkeypatch, candidate):
    monkeypatch.setattr(
        settings(), "interpretation_contract", "relevance-v2" if candidate else "relevance-v1"
    )
    c, h = candidate_context(
        context.request.scope, question="Who authored it, which river, and what properties?"
    )
    raw = wire([current("task", c.request.question)])
    resolved, draft, _ = resolve_response(raw, context=c, candidates=h, run_id=uuid4())
    result = interpret(resolved, draft=draft)
    assert result.delta.signals.task == c.request.question
    assert result.selected_query == c.request.question
    for invalid in (current("task", "Identify the properties"), current("task", c.request.question, 1)):
        with pytest.raises(CoreConflict, match="quote_occurrence"):
            resolve_response(wire([invalid]), context=c, candidates=h, run_id=uuid4())


@pytest.mark.parametrize("occurrence", ["0", True, -1, 0.5])
def test_invalid_occurrence_types_rejected(context, occurrence):
    c, h = candidate_context(context.request.scope, question="task")
    with pytest.raises(CoreConflict, match="format_schema"):
        resolve_response(wire([current("task", "task", occurrence)]), context=c, candidates=h, run_id=uuid4())


def test_multiple_task_signals_still_rejected(context):
    c, h = candidate_context(context.request.scope, question="one and two")
    resolved, draft, _ = resolve_response(
        wire([current("task", "one"), current("task", "two")]), context=c, candidates=h, run_id=uuid4()
    )
    with pytest.raises(CoreConflict, match="signal_conflict"):
        interpret(resolved, draft=draft)


def test_continuation_task_conflict_has_a_legal_explicit_output_not_a_silent_repair(context):
    from datetime import datetime, timezone

    from test_conversation_history import source
    from test_history_relevance import historical_fact, resolved
    from test_history_relevance import wire as history_wire

    from citeweave.conversation_contract import Acceptance, ProducedResult, ResolvedSignals

    old = source(context.request.scope, signals=ResolvedSignals(topic="RFC2119", task="Define MUST"))
    # Construct the actual typed Acceptance, including its state, rather than
    # silently converting a compact AcceptedHistory into a WorkingState.
    previous = Acceptance(
        id=old.acceptance.id,
        conversation_id=old.acceptance.conversation_id,
        turn_id=old.acceptance.turn_id,
        run_id=old.acceptance.run_id,
        state=old.acceptance.state,
        result=ProducedResult(kind="clarification", text="control"),
        created_at=datetime.now(timezone.utc),
    )
    c, h = candidate_context(context.request.scope, (old,), previous=previous, question="Define SHOULD")
    facts = [historical_fact(old, "RFC2119", "topic"), current("entity", "SHOULD")]
    with pytest.raises(CoreConflict, match="topic_relation_conflict"):
        resolved(c, h, history_wire(old.ref, facts=[*facts, current("task", "Define SHOULD")]))
    _, _, decision, _ = resolved(c, h, history_wire(old.ref, facts=facts))
    assert decision.selected_query == "Define SHOULD\nRFC2119"
    assert decision.delta.signals.task is None and decision.sources == (old.ref,)
    with pytest.raises(CoreConflict, match="topic_shift_inheritance"):
        resolved(c, h, history_wire(old.ref, topic="shift", facts=facts))


def test_candidate_namespaces_empty_corrections_and_source_rejection(context, monkeypatch):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v2")
    c, h = candidate_context(context.request.scope, question="Correction: one")
    body = json.loads(candidate_messages(c, h)[1]["content"])
    assert body["identity_namespaces"]["active_correction_item_ids"] == []
    assert body["task_contract"]["maximum_distinct_task_signals"] == 1
    invalid = wire(corrections=[dict(item_id=str(uuid4()), mention=dict(quote="Correction", occurrence=0))])
    resolved, draft, _ = resolve_response(invalid, context=c, candidates=h, run_id=uuid4())
    with pytest.raises(CoreConflict, match="correction_unavailable"):
        interpret(resolved, draft=draft)
    fake = dict(acceptance_id=str(uuid4()), turn_id=str(uuid4()))
    raw = json.loads(wire())
    raw["relevant_sources"] = [fake]
    with pytest.raises(CoreConflict, match="source_unavailable"):
        resolve_response(json.dumps(raw), context=c, candidates=h, run_id=uuid4())


@pytest.mark.parametrize("text", [REFUSAL, REFUSAL[:-1], " \n" + REFUSAL[:-1] + "\n"])
def test_candidate_refusal_preserves_exact_output_and_audits(text, monkeypatch):
    monkeypatch.setattr(settings(), "refusal_protocol", "terminal-optional-v2")
    rows = []
    with observe_context_budget(rows):
        assert validate_citations(text, []) == []
    assert rows[-1]["original_text_preserved"] and rows[-1]["recognized"]
    assert text != REFUSAL or rows[-1]["terminal_full_stop_present"]


@pytest.mark.parametrize(
    "text",
    [
        "证据不足，无法回答!",
        REFUSAL + "所以答案是42",
        "Evidence insufficient",
        REFUSAL + "[E1]",
        REFUSAL[:-1] + "？",
    ],
)
def test_non_protocol_refusal_and_factual_extensions_need_citations(text, monkeypatch):
    monkeypatch.setattr(settings(), "refusal_protocol", "terminal-optional-v2")
    with pytest.raises(ValueError):
        validate_citations(text, [])


def test_default_protocol_remains_exact(monkeypatch):
    monkeypatch.setattr(settings(), "refusal_protocol", "exact-v1")
    with pytest.raises(ValueError, match="missing_citation"):
        validate_citations(REFUSAL[:-1], [])


def paragraph_fixture():
    version, artifact, parent = uuid4(), uuid4(), uuid4()
    texts = [
        "1. RULE This requirement applies in",
        "   particular circumstances, but its full",
        "   implications must be weighed before choosing.",
        "2. OTHER Unrelated prohibited behavior",
    ]
    ids = [str(uuid4()) for _ in texts]
    node = NS(id=parent, confidence="FALLBACK_PAGE", content_ids=ids)
    atoms, children = {}, {}
    for n, (identity, text) in enumerate(zip(ids, texts, strict=True)):
        atoms[identity] = NS(
            version_id=version,
            text=text,
            evidence=dict(boxes=[dict(page_index=0, top=n * 0.012, bottom=n * 0.012 + 0.01, left=0.1)]),
        )
        children[n] = dict(
            parent=node,
            row=NS(parent_node_id=parent, version_id=version, artifact_id=artifact, ordinal=n),
            span_ids=[identity],
        )
    return atoms, children


@pytest.mark.parametrize("anchor", [0, 1, 2])
def test_whole_paragraph_from_heading_or_middle_excludes_next_rule(anchor):
    atoms, children = paragraph_fixture()
    assert paragraph_completion(children[anchor], children, atoms) == [
        children[n]["span_ids"][0] for n in range(3)
    ]


@pytest.mark.parametrize(
    "mutation",
    ["page", "version", "artifact", "parent", "gap", "membership", "missing", "degraded_confidence"],
)
def test_paragraph_rejects_cross_source_and_physical_boundary(mutation):
    atoms, children = paragraph_fixture()
    children = deepcopy(children)
    middle = children[1]
    if mutation == "page":
        atoms[middle["span_ids"][0]].evidence["boxes"][0]["page_index"] = 1
    elif mutation in {"version", "artifact", "parent"}:
        setattr(middle["row"], mutation + "_id" if mutation != "parent" else "parent_node_id", uuid4())
    elif mutation == "gap":
        atoms[middle["span_ids"][0]].evidence["boxes"][0]["top"] += 0.1
    elif mutation == "membership":
        children[0]["parent"].content_ids = list(reversed(children[0]["parent"].content_ids))
    elif mutation == "missing":
        del children[1]
    else:
        children[0]["parent"].confidence = "LOW"
    result = paragraph_completion(children[0], children, atoms)
    assert not set(middle["span_ids"]) & set(result)


@pytest.mark.parametrize("anchor", [0, 1])
def test_open_boundary_proves_a_closed_original_sentence(anchor):
    atoms, children = paragraph_fixture()
    ids = children[0]["parent"].content_ids
    atoms[ids[0]].text = "The receiver must keep the"
    assert open_boundary_completion(children[anchor], children, atoms) == ids[:3]


@pytest.mark.parametrize("mutation", ["page", "gap", "terminal", "no_end", "no_head", "missing"])
def test_open_boundary_refuses_unproven_sentence(mutation):
    atoms, children = paragraph_fixture()
    ids = children[0]["parent"].content_ids
    atoms[ids[0]].text = "The receiver must keep the"
    seed, right = atoms[ids[1]], atoms[ids[2]]
    if mutation == "page":
        right.evidence["boxes"][0]["page_index"] = 1
    elif mutation == "gap":
        right.evidence["boxes"][0]["top"] += 0.1
    elif mutation == "terminal":
        seed.text += "."
    elif mutation == "no_end":
        right.text = right.text.removesuffix(".")
    elif mutation == "no_head":
        atoms[ids[0]].text = "unproven leading sentence"
    else:
        del children[0]
    assert open_boundary_completion(children[1], children, atoms) == []


@pytest.mark.parametrize("case", ["closed", "different_label", "shown", "gap", "missing_neighbor"])
def test_labelled_branch_completion_uses_only_the_immediate_original_reference(case):
    atoms, children = paragraph_fixture()
    label, first, second, branch = children[0]["parent"].content_ids
    texts = ("    retry:", "        read  r0", "        cmp   r0, r1", "        jne   r0, r1, retry")
    for row, text in zip(atoms.values(), texts, strict=True):
        row.text = text
    shown = {label, first, second}
    if case == "different_label":
        atoms[branch].text = "        jne   r0, r1, done"
    elif case == "shown":
        shown.add(branch)
    elif case == "gap":
        atoms[branch].evidence["boxes"][0]["top"] += 0.05
    elif case == "missing_neighbor":
        del children[3]
    assert labelled_branch_completion(children[0], children, atoms, shown) == (
        branch if case == "closed" else None
    )


@pytest.mark.parametrize("raw", ['```json\n{"a":1}\n```', '{"a":1}'])
def test_json_probe_preserves_original_and_only_changes_fence(raw):
    result = json_format_probe(raw)
    assert result["original"] == raw
    assert json.loads(result["normalized"]) == {"a": 1}
    assert result["historical_result_mutated"] is False
    assert result["semantic_schema_verified"] is False


@pytest.mark.parametrize(
    "raw",
    [
        'preface\n```json\n{"a":1}\n```',
        '```\n{"a":1}\n```',
        '{"a":1,"a":2}',
        "[]",
        "```json\n{}\n```\n```json\n{}\n```",
    ],
)
def test_probe_rejects_prose_wrong_fence_duplicate_and_multiple_objects(raw):
    with pytest.raises(ValueError):
        json_format_probe(raw)


def test_v2_active_state_namespace_is_exact_and_acceptance_id_still_rejected(context, monkeypatch):
    from test_conversation_history import state_step
    from test_history_relevance import compact_source, resolved
    from test_history_relevance import wire as history_wire

    from citeweave.conversation_contract import StateValue

    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v2")
    item = StateValue(id=uuid4(), kind="entity", key="device", value="Device A")
    previous = state_step(context.request.scope, put=(item,))
    old = compact_source(previous)
    c, h = candidate_context(context.request.scope, (old,), previous=previous, question="Use Device B")
    payload = json.loads(candidate_messages(c, h)[1]["content"])
    assert payload["identity_namespaces"]["active_correction_item_ids"] == [str(item.id)]
    value = dict(
        dependency="none",
        facts=[current("entity", "Device B")],
        corrections=[dict(item_id=str(item.id), mention=dict(quote="Device B", occurrence=0))],
        put=[
            StateValue(
                id=uuid4(), kind="entity", key="device", value="Device B", replaces=(item.id,)
            ).model_dump(mode="json")
        ],
    )
    _, _, decision, _ = resolved(c, h, history_wire(old.ref, **value))
    assert item.id in decision.delta.deactivate or decision.delta.put[0].replaces == (item.id,)
    value["corrections"][0]["item_id"] = str(previous.id)
    # No origin gets invented when the caller supplies the wrong UUID namespace.
    with pytest.raises(CoreConflict):
        resolved(c, h, history_wire(old.ref, **value))


@pytest.mark.parametrize("previous_turn", [False, True])
def test_terminal_optional_refusal_produces_control_kind_with_original_answer(
    context, fixture, monkeypatch, previous_turn
):
    from conversation_evidence_fixtures import FakeGenerator
    from test_conversation_evidence import original
    from test_conversation_interpretation import completion

    from citeweave.conversation_evidence import assemble, make_result

    monkeypatch.setattr(settings(), "refusal_protocol", "terminal-optional-v2")
    if previous_turn:
        context, draft, _ = completion(context)
    else:
        draft = original()
    assembled = assemble(
        fixture.workspace,
        uuid4(),
        context,
        interpret(context, draft=draft),
        fixture.material(),
        max_input_bytes=65536,
    )
    answer = FakeGenerator().generate(assembled)
    answer.text, answer.citations = REFUSAL[:-1], []
    result = make_result(assembled, answer)
    assert result.kind == "evidence_insufficient"
    assert result.text == result.answer.text == REFUSAL[:-1]
    assert result.answer.run_id == assembled.run_id and result.evidence_pack == assembled.evidence.pack
