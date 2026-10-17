"""Budget and identity controls for explicit incomplete forward windows."""

from types import SimpleNamespace

import pytest

from citeweave.agent_closure import (
    BoundedClosureTools,
    CompleteBoundedClosureTools,
    GuidedBoundedClosureTools,
    SemanticClosureTools,
)
from citeweave.agent_context import bounded_forward_prefix
from citeweave.agent_service import AgentService, fingerprint
from citeweave.conversation_contract import CoreConflict
from citeweave.settings import ROOT


def rows(count=6, *, atoms=20, tokens=100, text="original exact line"):
    children = [
        SimpleNamespace(id=str(i), token_counts={"e5_input": tokens}, retrieval_text=text)
        for i in range(count)
    ]
    return children, {str(i): dict(span_ids=[str(i * atoms + n) for n in range(atoms)]) for i in range(count)}


def test_oversized_read_preserves_whole_prefix_without_dropping_a_later_child_into_it():
    candidates, children = rows()
    result, reason = bounded_forward_prefix(candidates, children)
    assert result == candidates[:3]
    assert reason == "agent_context_atom_bound"
    assert candidates[-1].id not in {c.id for c in result}
    assert len({eid for c in result for eid in children[c.id]["span_ids"]}) == 60
    assert len(candidates) == 6


@pytest.mark.parametrize(
    "tokens,text,reason",
    [(1500, "line", "agent_context_token_bound"), (100, "中" * 1001, "agent_context_bytes_or_anchor_bound")],
)
def test_token_and_actual_utf8_bounds_are_both_preserved(tokens, text, reason):
    candidates, children = rows(2, atoms=1, tokens=tokens, text=text)
    result, observed = bounded_forward_prefix(candidates, children)
    assert result == candidates[:1] and observed == reason


def test_unreadable_first_child_fails_closed_instead_of_clipping_its_atoms():
    candidates, children = rows(1, atoms=65)
    with pytest.raises(CoreConflict, match="atom_bound"):
        bounded_forward_prefix(candidates, children)


def test_new_tool_schema_is_opt_in_and_configuration_binds_actual_wire_schema():
    before = SemanticClosureTools.schemas()
    new = BoundedClosureTools.schemas()
    assert before == SemanticClosureTools.schemas() and before != new
    assert len(new) == len(before)
    assert "bounded-forward-prefix-v1" in next(
        s["function"]["description"] for s in new if s["function"]["name"] == "read_evidence_span"
    )
    budget = SimpleNamespace(grant=SimpleNamespace(model_dump=lambda **kw: {"id": "authored-test"}))
    runtime = AgentService(
        retriever=None,
        budget=budget,
        source_identity="authored-test",
        tools_factory=BoundedClosureTools,
        context_profile="a13-2048",
    )
    assert runtime.configuration["tool_schema_sha256"] == fingerprint(new)
    assert runtime.configuration["tools"] == BoundedClosureTools.tool_revision
    assert runtime.configuration["max_input_tokens"] == 32000
    assert runtime.configuration["max_decisions"] == 4 and runtime.configuration["max_tools"] == 6


def test_acquisition_checklist_changes_only_explicit_prompt_not_tools_or_limits():
    old = (ROOT / "prompts/agent-semantic-closure-v1.txt").read_text("utf8")
    new = (ROOT / "prompts/agent-bounded-closure-v1.txt").read_text("utf8")
    assert new.startswith(old) and "every component actually requested" in new
    assert "cw-primary" not in new and "FIN" not in new[len(old) :]
    assert CompleteBoundedClosureTools.schemas() == BoundedClosureTools.schemas()
    assert CompleteBoundedClosureTools.final_answer is BoundedClosureTools.final_answer
    assert CompleteBoundedClosureTools.prompt_name != BoundedClosureTools.prompt_name


def test_guidance_policy_binds_configuration_without_widening_native_limits():
    budget = SimpleNamespace(grant=SimpleNamespace(model_dump=lambda **kw: {"id": "authored-control"}))
    runtime = AgentService(
        retriever=None,
        budget=budget,
        source_identity="authored-control",
        tools_factory=GuidedBoundedClosureTools,
        context_profile="a13-2048",
    )
    assert runtime.configuration["acquisition_policy"] == GuidedBoundedClosureTools.acquisition_revision
    assert runtime.configuration["max_decisions"] == 4 and runtime.configuration["max_tools"] == 6
    assert (
        runtime.configuration["max_input_tokens"] == 32000
        and runtime.configuration["max_output_tokens"] == 2048
    )
    assert GuidedBoundedClosureTools.schemas() == CompleteBoundedClosureTools.schemas()
    assert GuidedBoundedClosureTools.final_answer is CompleteBoundedClosureTools.final_answer
    text = (ROOT / "prompts/agent-bounded-guidance-v1.txt").read_text("utf8")
    extra = text[len((ROOT / "prompts/agent-bounded-closure-v1.txt").read_text("utf8")) :]
    assert all(value not in extra for value in ["cw-primary", "CONNECT", "FIN", "RST"])
