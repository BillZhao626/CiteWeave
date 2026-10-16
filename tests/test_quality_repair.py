import json
from contextlib import contextmanager
from uuid import uuid4

import pytest
from test_a12_research import citation
from test_e5_dev_reliability import current
from test_history_relevance import candidate_context

from citeweave.agent_closure import RecoveryClosureTools, validate_closure
from citeweave.agent_tools import ReadOnlyTools
from citeweave.citation_normalization import normalize_observed_citations
from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_interpretation import interpret
from citeweave.history_relevance import candidate_messages, resolve_response
from citeweave.settings import settings


@pytest.mark.parametrize(
    "question", ["Compare HTTP/3 and TCP. Explain limits?", "Compare ceramic and steel. Explain limits?"]
)
def test_compound_current_instruction_preserves_all_subquestions(monkeypatch, question):
    monkeypatch.setattr(settings(), "interpretation_contract", "relevance-v5")
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    c, h = candidate_context(scope, (), question=question)
    wire = dict(
        topic_relation="shift",
        dependency="none",
        relevant_sources=[],
        turn_task=current("task", question),
        facts=[],
    )
    ctx, draft, _ = resolve_response(json.dumps(wire), context=c, candidates=h, run_id=uuid4())
    result = interpret(ctx, draft=draft)
    assert result.selected_query == question and result.turn_task.value == question
    assert "history_fact_catalogue" in json.loads(candidate_messages(c, h)[1]["content"])
    wire["facts"] = [current("task", "Compare"), current("task", "Explain")]
    ctx, draft, _ = resolve_response(json.dumps(wire), context=c, candidates=h, run_id=uuid4())
    with pytest.raises(CoreConflict, match="signal_conflict"):
        interpret(ctx, draft=draft)


@pytest.mark.parametrize(
    "answer", ["协议确认范围（E1、E2）。", "The ceramic sample cracked (E1,E2).", "Result [E1, E2]."]
)
def test_only_observed_equivalent_groups_normalized(answer):
    cs = (citation(label="E1"), citation(label="E2"))
    normalized, changes = normalize_observed_citations(answer, cs)
    assert "[E1][E2]" in normalized and len(changes) == 1
    raw = json.dumps(dict(answer=answer, citations=["E1", "E2"]))
    accepted, proof = validate_closure(raw, cs, normalize=True)
    assert accepted == normalized and proof["original_answer"] == answer
    assert proof["citation_transformations"][0]["identities"][0]["evidence_id"] == str(cs[0].evidence_id)


@pytest.mark.parametrize(
    "answer", ["Unknown (E2)", "Unknown [E1,E99]", "Unknown [E01]", "Unknown E1", "Unknown (E1 and E2)"]
)
def test_citation_unknown_malformed_and_ambiguous_still_rejected(answer):
    with pytest.raises(ValueError):
        validate_closure(json.dumps(dict(answer=answer)), (citation(),), normalize=True)


def test_normalization_cannot_resurrect_omitted_evidence_or_merge_versions():
    tools = object.__new__(RecoveryClosureTools)
    c1, c2 = citation(), citation(label="E2")
    tools.citations = {str(c1.evidence_id): c1, str(c2.evidence_id): c2}
    tools.visible_labels, tools.goal = {"E1"}, "Summarize"
    with pytest.raises(ValueError, match="CITATION_ID_INVALID"):
        tools.final_answer(json.dumps(dict(answer="Observed (E2)")))
    with pytest.raises(ValueError, match="AMBIGUOUS"):
        normalize_observed_citations("Observed (E1)", (c1, citation(label="E1")))


@pytest.mark.parametrize(
    "code,status",
    [
        ("agent_context_serialization_bound", "ERROR"),
        ("agent_context_token_bound", "ERROR"),
        ("agent_version_denied", "DENIED"),
    ],
)
def test_internal_budget_is_not_scope_denial(monkeypatch, code, status):
    import citeweave.agent_tools as module

    @contextmanager
    def tx():
        yield None

    monkeypatch.setattr(module, "transaction", tx)
    monkeypatch.setattr(module, "_scope", lambda *a, **kw: None)
    tools = ReadOnlyTools(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)), None)

    def fail(args):
        c = citation()
        tools.remember(c)
        raise CoreConflict(code)

    tools.search = fail
    result = tools.execute(
        dict(id="actual", function=dict(name="search_evidence", arguments='{"query":"material fatigue"}'))
    )
    assert result.status == status
    assert result.error_code == (code if status == "ERROR" else "tool_scope_denied")
    assert tools.citations == {}  # Failed/unreturned reads confer no whitelist authority.


def test_judge_partition_keeps_full_output_and_all_metric_unit_pairs():
    from test_evaluation_core_v1 import review_plan

    from citeweave.evaluation.foundation.contracts import digest
    from citeweave.evaluation.foundation.hybrid import ReviewPlan
    from citeweave.evaluation.foundation.judge_partition import partition_plan

    raw = review_plan().model_dump(mode="json")
    claims = {"c" + str(i): "Original measured material " + str(i) for i in range(45)}
    raw["judge_input"]["planned_claims"] = claims
    raw["judge_input"]["segmentation"]["sha256"] = digest(
        dict(claims=claims, aspects=raw["judge_input"]["planned_aspects"])
    )
    for metric in ("claim_correctness", "context_support", "cited_span_support"):
        raw["units"][metric] = tuple(claims)
    plan = ReviewPlan.model_validate(raw)
    before = plan.model_dump_json()
    batches = partition_plan(plan)
    assert len(batches) > 1
    all_pairs = [(m, i) for b in batches for m, ids in b.units.items() for i in ids]
    assert set(all_pairs) == {(m, i) for m, ids in plan.units.items() for i in ids}
    assert len(all_pairs) == len(set(all_pairs))
    assert all(sum(map(len, b.units.values())) <= 16 for b in batches)
    assert all(b.judge_input.candidate_output == plan.judge_input.candidate_output for b in batches)
    assert all(b.judge_input.authorized_excerpts == plan.judge_input.authorized_excerpts for b in batches)
    assert plan.model_dump_json() == before


def test_new_authority_does_not_change_old_grant_expiry(tmp_path):
    from datetime import datetime, timedelta, timezone

    from pydantic import ValidationError
    from test_real_e2e_pilot_guards import budget

    from citeweave.evaluation.foundation.e2_budget import CampaignGrant, RecoveryCampaignGrant

    raw = budget(tmp_path).grant.model_dump(mode="json")
    issued = datetime(2026, 10, 18, tzinfo=timezone.utc)
    raw["expires_at"] = issued + timedelta(hours=24)
    with pytest.raises(ValidationError, match="owner_expiry"):
        CampaignGrant.model_validate(raw)
    raw.update(issued_at=issued, owner_request_sha256="c" * 64)
    assert RecoveryCampaignGrant.model_validate(raw).expires_at == issued + timedelta(hours=24)
    raw["expires_at"] = issued + timedelta(hours=24, seconds=1)
    with pytest.raises(ValidationError, match="window_exceeded"):
        RecoveryCampaignGrant.model_validate(raw)
