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
    from citeweave.evaluation.foundation.hybrid import StructuredGrade
    from citeweave.evaluation.foundation.judge_partition import bind_batch_output

    blind = dict(output_schema=StructuredGrade.model_json_schema(), actual_context="unchanged")
    bound = bind_batch_output(batches[0], blind)
    schema = bound["output_schema"]["properties"]["labels"]
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == set(batches[0].units)
    assert bound["actual_context"] == blind["actual_context"]
    assert "output_template" not in blind
    for metric, ids in batches[0].units.items():
        assert [
            i["properties"]["item_id"]["const"] for i in schema["properties"][metric]["prefixItems"]
        ] == list(ids)
        assert all(x["verdict"].startswith("<") for x in bound["output_template"]["labels"][metric])


def test_new_authority_does_not_change_old_grant_expiry(tmp_path):
    from datetime import datetime, timedelta, timezone

    from pydantic import ValidationError
    from test_real_e2e_pilot_guards import budget

    from citeweave.evaluation.foundation.e2_budget import CampaignGrant, RecoveryCampaignGrant

    # The shared mock runtime now uses ReleaseQualityGrant. Compare the actual
    # legacy DTO fields, without accidentally testing rejection of new fields.
    raw = {
        k: v
        for k, v in budget(tmp_path).grant.model_dump(mode="json").items()
        if k in CampaignGrant.model_fields
    }
    issued = datetime(2026, 10, 18, tzinfo=timezone.utc)
    raw["expires_at"] = issued + timedelta(hours=24)
    with pytest.raises(ValidationError, match="owner_expiry"):
        CampaignGrant.model_validate(raw)
    raw.update(issued_at=issued, owner_request_sha256="c" * 64)
    assert RecoveryCampaignGrant.model_validate(raw).expires_at == issued + timedelta(hours=24)
    raw["expires_at"] = issued + timedelta(hours=24, seconds=1)
    with pytest.raises(ValidationError, match="window_exceeded"):
        RecoveryCampaignGrant.model_validate(raw)


def test_observed_expression_group_keeps_material_coefficient_and_version():
    from citeweave.agent_evidence_groups import observed_expression_groups

    rows = {
        "E" + str(i): dict(
            document_version_id="material-v1", block_id="page-1-line-" + str(i) + "-part-0", quote=q
        )
        for i, q in enumerate(
            [
                "",
                "Allowable load is computed as follows:",
                "allowable_load = nominal_load /",
                "    safetyFactor",
                "safetyFactor = 4",
            ],
            0,
        )
        if i
    }
    rows["E5"] = dict(
        document_version_id="material-v2", block_id="page-1-line-5-part-0", quote="safetyFactor = 2"
    )
    before = json.dumps(rows, sort_keys=True)
    groups = observed_expression_groups(rows, "Compute allowable_load from nominal_load")
    assert set(groups[0]) == {"E1", "E2", "E3", "E4"}
    assert json.dumps(rows, sort_keys=True) == before
    rows.pop("E4")
    assert "E4" not in {i for g in observed_expression_groups(rows, "Compute allowable_load") for i in g}


def test_expression_definitions_keep_example_context_and_recommendation_strength():
    from citeweave.agent_evidence_groups import observed_expression_groups

    texts = {
        1: "allowable_load = nominal_load /",
        2: "    safetyFactor",
        10: "Worked example:",
        11: "nominal_load = 2",
        12: "safetyFactor = 3",
        20: "The RECOMMENDED value for safetyFactor is 4, which",
        21: "permits the stated test conditions.",
    }
    rows = {
        "E" + str(n): dict(document_version_id="material-v1", block_id=f"page-1-line-{n}-part-0", quote=t)
        for n, t in texts.items()
    }
    members = {
        i for g in observed_expression_groups(rows, "Compute allowable_load from nominal_load") for i in g
    }
    assert {"E1", "E2", "E10", "E11", "E12", "E20", "E21"} <= members


def test_working_set_v2_restores_exact_hashes_and_audit_membership():
    from copy import deepcopy

    from citeweave.agent_closure import compact_working_set, expand_working_set
    from citeweave.agent_tools import excerpt

    c = citation("Original material constraint.")
    projection = dict(
        evidence=[excerpt(c)],
        evidence_origins={"E1": ["actual-call"]},
        omitted_evidence=[],
        receipts=[
            dict(
                call_id="actual-call",
                result_sha256="a" * 64,
                non_evidence=dict(
                    context_window=dict(
                        anchor_evidence_id=str(c.evidence_id),
                        document_version_id=str(c.document_version_id),
                        child_ids=[str(uuid4()) for _ in range(49)],
                        new_evidence_ids=[str(c.evidence_id)],
                        repeated_evidence_ids=[],
                        completeness="NOT_ASSURED",
                    )
                ),
            )
        ],
    )
    before = deepcopy(projection)
    wire = compact_working_set(projection, recovery=True)
    assert "quote_sha256" not in wire["evidence"]["evidence"]["columns"]
    assert "child_ids" not in wire["receipts"][0]["non_evidence"]["context_window"]
    assert expand_working_set(wire, projection) == projection == before
    wire["receipts"][0]["non_evidence"]["context_window"]["audit_membership"]["result_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="audit_identity"):
        expand_working_set(wire, projection)


def test_mixed_uncited_refusal_remains_rejected_with_precise_error(monkeypatch):
    from types import SimpleNamespace

    import citeweave.conversation_runtime as module

    monkeypatch.setattr(module, "generation_messages", lambda *a, source_identity=False: [])
    calls = SimpleNamespace(call=lambda *a: ("证据不足，无法回答。\nExtra unsupported claim.", None))
    context = SimpleNamespace(evidence=SimpleNamespace(citations=(citation(),)))
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        module.ProductionGenerator(calls).generate(context)


@pytest.mark.parametrize(
    "failure,expected,decisions",
    [
        ("agent_context_atom_bound", "COMPLETED", 4),
        ("tool_scope_denied", "FAILED", 2),
        ("tool_execution_failed", "FAILED", 2),
    ],
)
def test_budget_observation_can_continue_finitely_but_denial_cannot(failure, expected, decisions):
    from test_e5b_a0 import call, response

    from citeweave.agent_contract import AgentRequest, ToolResult
    from citeweave.agent_runtime import run_loop
    from citeweave.agent_tools import excerpt

    c = citation("The original ceramic specimen fractured.")

    class Tools:
        recovery_working_set = True
        citations = {}
        final_phase = False

        def inventory_message(self):
            return dict(role="system", content="Synthetic observed inventory")

        def prepare(self, body, request, step, record, profile, finalize=False):
            self.final_phase = finalize or step == 3
            if self.final_phase:
                body["tool_choice"] = "none"
            return body

        def execute(self, proposal):
            if proposal["id"] == "search":
                self.citations[str(c.evidence_id)] = c
                return ToolResult(
                    call_id="search",
                    tool="search_evidence",
                    status="OK",
                    validation="synthetic_fixture",
                    data=dict(evidence=[excerpt(c)]),
                )
            return ToolResult(
                call_id="window",
                tool="read_evidence_span",
                status="DENIED" if failure == "tool_scope_denied" else "ERROR",
                validation="synthetic_fixture",
                error_code=failure,
            )

        def final_answer(self, raw):
            return validate_closure(raw, (c,))

    messages, events = [], []
    outputs = iter(
        [
            response(call(identity="search", name="search_evidence", arguments={"query": "ceramic"})),
            response(call(identity="window", name="read_evidence_span", arguments={})),
            response(content="READY_FOR_FINAL"),
            response(content=json.dumps(dict(answer="材料断裂 [E1]"))),
        ]
    )

    def decision(body, step):
        messages.append(body)
        return next(outputs)

    result = run_loop(
        AgentRequest(
            goal="Research the ceramic specimen",
            scope=Scope(kb_id=c.span.scope.kb_id, version_ids=(c.document_version_id,)),
        ),
        Tools(),
        decision,
        events.append,
        context_profile="a13-2048",
    )
    assert result.status == expected and len(messages) == decisions
    if expected == "COMPLETED":
        assert any(m["role"] == "tool" and failure in m["content"] for m in messages[2]["messages"])
        assert len([e for e in events if e["kind"] == "tool_result"]) == 2
