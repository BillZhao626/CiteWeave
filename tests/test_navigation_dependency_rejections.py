"""Original controls for optional complete-reference refusal, not answer quality."""

from copy import deepcopy
from uuid import uuid4

import pytest
from test_navigation_crossrefs import CountGateway, append, series_bibliography
from test_navigation_crossrefs import example as example

import citeweave.navigation_crossrefs as refs
from citeweave.conversation_contract import Admission
from citeweave.conversation_evidence import assemble, validate_evidence
from citeweave.conversation_history import HistorySelection
from citeweave.conversation_interpretation import (
    IntentFact,
    InterpretationInput,
    NavigationInterpretationDraft,
    TextSpan,
    interpret,
)
from citeweave.evaluation.foundation.contracts import digest
from citeweave.generation_context import generation_user_content
from citeweave.settings import settings


def replace_origin(e, text):
    original = e.origin
    identity = e.atom(text)
    parent = next(n for ns in e.nodes.values() for n in ns if original in n.content_ids)
    parent.content_ids = [identity if i == original else i for i in parent.content_ids]
    e.origin = identity
    e.units = [
        dict(
            parent_id=str(parent.id),
            evidence_ids=[identity],
            text=text,
            unit_id="unit-" + digest(dict(parent=str(parent.id), evidence=[identity])),
        )
    ]


def replace_target(e, texts):
    e.target_child.content_ids = [e.atom(t, e.vb) for t in texts]
    e.children[str(e.target_child.id)][1]["span_ids"] = e.target_child.content_ids[:1]


def expand_budget(e, kind):
    if kind == "discovered_references":
        replace_origin(e, " ".join(f"See Section {i}." for i in range(20, 37)))
        return "dependency_reference_discovery_limit", 17, 16
    if kind == "resolved_references":
        replace_origin(e, "See Section 2 of [SECURITY], Section 3, Section 4, Section 5.")
        e.node("4", "Original local rule", [e.atom("A local complete rule.")])
        e.node("5", "Another original local rule", [e.atom("Another complete rule.")])
        return "dependency_resolved_reference_limit", 4, 3
    if kind == "atoms":
        replace_target(e, [f"Original complete rule {i}." for i in range(79)])
        return "dependency_atom_limit", 81, 80
    if kind == "quotes":
        replace_target(e, ["x" * 6501])
        return "dependency_quote_character_limit", None, 6500
    if kind == "serialized":
        # Escaped control characters are counted as their real serialized bytes.
        replace_target(e, ["\x01" * 4000])
        return "dependency_serialized_character_limit", None, 16000
    raise AssertionError(kind)


@pytest.mark.parametrize(
    "kind", ["discovered_references", "resolved_references", "atoms", "quotes", "serialized"]
)
def test_complete_reference_rejection_retains_every_base_identity_and_bound(example, monkeypatch, kind):
    code, observed, limit = expand_budget(example, kind)
    old, ret, material = append(example)
    receipt = ret.pack.decisions[-1]
    assert receipt["reason"] == refs.OMISSION_REVISION
    assert receipt["status"] == "NOT_ADMITTED"
    assert receipt["rejection"]["code"] == code
    assert receipt["rejection"]["limit"] == limit
    assert receipt["rejection"]["observed"] > limit
    if observed is not None:
        assert receipt["rejection"]["observed"] == observed
    assert ret.pack.model_copy(update=dict(decisions=ret.pack.decisions[:-1])) == old
    assert [c.span.quote for c in material.citations] == [
        example.atoms[s.evidence_id].text for s in old.spans
    ]
    assert refs.dependency_base(material) is None
    assert ret.source_dependency_acquisition["status"] == "NOT_ADMITTED"
    monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", True)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    validate_evidence(example.workspace, example.scope, material)
    refs.verify_dependencies(
        example.repo, material.pack, {example.protected: example.atoms[example.protected]}
    )


def test_series_budget_refusal_replays_original_profile_and_preserves_context(example, monkeypatch):
    series_bibliography(example, "STD")
    expand_budget(example, "resolved_references")
    original, _, material = append(example, series=True)
    receipt = material.pack.decisions[-1]
    assert receipt["envelope"]["profile"] == refs.SERIES_PROFILE
    assert receipt["rejection"]["observed"] == 4
    assert material.pack.prompt_json == original.prompt_json
    assert material.pack.spans == original.spans
    monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", True)
    monkeypatch.setattr(settings(), "structural_navigation_bibliography_series", True)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    validate_evidence(example.workspace, example.scope, material)
    refs.verify_dependencies(
        example.repo, material.pack, {example.protected: example.atoms[example.protected]}
    )
    receipt["envelope"] = refs.dependency_envelope()
    with pytest.raises(ValueError, match="dependency_omission_token_input_conflict"):
        refs.verify_dependencies(
            example.repo, material.pack, {example.protected: example.atoms[example.protected]}
        )


def test_token_refusal_is_bound_to_exact_strings_and_does_not_retokenize_at_durable_commit(
    example, monkeypatch
):
    calls = []

    def too_large(model, texts):
        calls.append(texts)
        return [{"bge": 6145}, {"bge": 100}]

    monkeypatch.setattr(refs, "dependency_token_counts", too_large)
    old, ret, material = append(example)
    refusal = ret.pack.decisions[-1]["rejection"]
    assert refusal["code"] == "dependency_final_token_proxy_limit"
    assert (refusal["observed"], refusal["limit"]) == (6145, 6144)
    assert refusal["context"]["encoded_sha256"] == refs.text_digest(calls[0][0])
    assert refusal["context"]["quote_text_sha256"] == refs.text_digest(calls[0][1])
    assert ret.pack.model_copy(update=dict(decisions=ret.pack.decisions[:-1])) == old
    refs.verify_dependencies(
        example.repo, material.pack, {example.protected: example.atoms[example.protected]}
    )
    assert len(calls) == 1
    material.pack.decisions[-1]["rejection"]["context"]["encoded_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="token_input_conflict"):
        refs.verify_dependencies(
            example.repo, material.pack, {example.protected: example.atoms[example.protected]}
        )


def test_omission_provenance_does_not_change_generation_input_or_its_byte_admission(example, monkeypatch):
    expand_budget(example, "atoms")
    old, _, material = append(example)
    monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", True)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    context = InterpretationInput(
        conversation_id=uuid4(),
        turn_id=uuid4(),
        request=Admission(
            question="Explain the original recovery rules.", scope=example.scope, expected_head=None
        ),
        history=HistorySelection(head=None),
    )
    decision = interpret(
        context,
        draft=NavigationInterpretationDraft(
            topic_relation="continue",
            dependency="none",
            turn_task=IntentFact(
                kind="task",
                value=context.request.question,
                span=TextSpan(start=0, end=len(context.request.question)),
            ),
            lexical_hint="recovery rules",
            navigation=example.selection,
        ),
    )
    run_id = uuid4()
    baseline = assemble(
        example.workspace,
        run_id,
        context,
        decision,
        material.model_copy(update=dict(pack=old)),
        max_input_bytes=131072,
    )
    wire = generation_user_content(baseline)
    declined = assemble(
        example.workspace,
        run_id,
        context,
        decision,
        material,
        max_input_bytes=len(wire.encode("utf-8")),
    )
    assert generation_user_content(declined) == wire
    assert refs.OMISSION_REVISION not in wire
    assert len(declined.model_dump_json()) > len(baseline.model_dump_json())


@pytest.mark.parametrize(
    "kind", ["atoms", "quotes", "resolved_references", "discovered_references", "token", "serialized"]
)
def test_exact_declared_boundary_remains_eligible_without_limit_change(example, monkeypatch, kind):
    if kind == "atoms":
        replace_target(example, [f"Original small rule {i}." for i in range(78)])
    elif kind == "quotes":
        other = sum(
            len(example.atoms[i].text) for i in example.target.content_ids + example.recovery.content_ids
        )
        replace_target(example, ["x" * (6500 - other)])
    elif kind == "resolved_references":
        replace_origin(example, "See Section 2 of [SECURITY], Section 3, Section 4.")
        example.node("4", "Complete local rule", [example.atom("Original rule.")])
    elif kind == "discovered_references":
        replace_origin(example, "See Section 3. " + " ".join(f"See Section {i}." for i in range(20, 35)))
    elif kind == "token":
        monkeypatch.setattr(
            refs, "dependency_token_counts", lambda model, texts: [{"bge": 6144}, {"bge": 100}]
        )
    else:
        counter = refs.dependency_token_counts
        monkeypatch.setattr(
            refs, "dependency_token_counts", lambda model, texts: counter(CountGateway(), texts)
        )
        replace_target(example, ["\x01"])
        _, _, probe = append(example)
        constant = len(probe.pack.prompt_json) - 6
        n, extra = divmod(16000 - constant, 6)
        replace_target(example, ["\x01" * n + "x" * extra])
    old, ret, material = append(example)
    assert not any(d["reason"] == refs.OMISSION_REVISION for d in ret.pack.decisions)
    assert ret.pack.decisions[-1]["reason"] == refs.REVISION
    assert ret.pack.spans[: len(old.spans)] == old.spans
    if kind == "atoms":
        assert len(ret.pack.spans) == 81
    elif kind == "quotes":
        assert sum(len(c.span.quote) for c in material.citations[1:]) == 6500
    elif kind == "token":
        assert ret.pack.serialized_tokens == 6144
    elif kind == "serialized":
        assert ret.pack.serialized_chars == 16000


@pytest.mark.parametrize("failure", ["quote_identity", "scope", "unverified_subtree", "cycle"])
def test_identity_scope_and_source_proof_errors_remain_hard_failures(example, failure):
    if failure == "quote_identity":
        example.units[0]["text"] += " invented text"
    elif failure == "scope":
        example.snapshot.workspace_id = "wrong-workspace"
    elif failure == "unverified_subtree":
        example.target_child.confidence = "UNVERIFIED"
    else:
        example.selected.parent_node_id = example.target.id
        example.target.parent_node_id = example.selected.id
    with pytest.raises(ValueError) as caught:
        append(example)
    assert not isinstance(caught.value, refs.DependencyBudgetRejected)


def test_unauthorized_reference_remains_unresolved_without_suppressed_scope_evidence(example):
    replace_origin(example, "See Section 2 of [NOT-AUTHORIZED].")
    old, ret, material = append(example)
    assert ret.pack == old
    assert (
        ret.source_dependency_acquisition["unresolved"][0]["reason"]
        == "NO_UNIQUE_AUTHORIZED_LITERAL_SOURCE_IDENTITY"
    )
    assert not any(d["reason"] == refs.OMISSION_REVISION for d in ret.pack.decisions)
    assert len(material.citations) == len(old.spans)


@pytest.mark.parametrize(
    "fault",
    ["base_prompt", "reason", "observed", "origin_membership", "atom_membership", "omission_duplicate"],
)
def test_omission_provenance_cannot_be_forged_or_change_base(example, fault):
    expand_budget(example, "atoms")
    _, _, material = append(example)
    receipt = material.pack.decisions[-1]
    if fault == "base_prompt":
        material.pack.prompt_json += " "
        with pytest.raises(ValueError, match="omission_base_changed"):
            refs.dependency_base(material)
        return
    if fault == "reason":
        receipt["rejection"]["code"] = "dependency_quote_character_limit"
    elif fault == "observed":
        receipt["rejection"]["observed"] += 1
    elif fault == "origin_membership":
        receipt["origin_units"][0]["evidence_ids"] = [example.protected]
    elif fault == "atom_membership":
        receipt["original_atom_ids"].remove(example.protected)
    else:
        material.pack.decisions.append(deepcopy(receipt))
    with pytest.raises((ValueError, KeyError)):
        refs.verify_dependencies(
            example.repo, material.pack, {example.protected: example.atoms[example.protected]}
        )


def test_combined_atom_bound_declines_entire_expansion_without_partial_membership(example, monkeypatch):
    # Authored boundary control of the post-acquisition combined limit (64+65>128).
    original_acquire = refs.acquire_dependencies
    fake_old = [str(i) for i in range(64)]
    fake_new = {str(i): object() for i in range(64, 129)}
    from types import SimpleNamespace

    base = SimpleNamespace(spans=[SimpleNamespace(evidence_id=i) for i in fake_old])
    retriever = SimpleNamespace(
        pack=base, repository=example.repo, selection=example.selection, capacity_profile="whole-rules-v1"
    )
    monkeypatch.setattr(refs, "acquire_dependencies", lambda *args, **kwargs: ([{}], fake_new, {}))
    with pytest.raises(refs.DependencyBudgetRejected) as caught:
        refs._append_source_dependencies(retriever, [], [], {})
    assert caught.value.receipt() == dict(
        code="dependency_combined_atom_limit", observed=129, limit=128, context={}
    )
    assert retriever.pack is base
    monkeypatch.setattr(refs, "acquire_dependencies", original_acquire)


def test_ordinary_valueerror_is_not_a_resource_refusal(example, monkeypatch):
    monkeypatch.setattr(
        refs,
        "acquire_dependencies",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("unexpected_source_corruption")),
    )
    with pytest.raises(ValueError, match="unexpected_source_corruption"):
        append(example)
