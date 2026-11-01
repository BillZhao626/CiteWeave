"""Original synthetic controls; no model/Provider/quality certification."""

import copy
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from pydantic import ValidationError
from test_conversation_evidence import context as context

from citeweave import grounded_answer_review as review
from citeweave.agent_service import AgentService
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence import assemble
from citeweave.conversation_interpretation import InterpretationDraft, interpret
from citeweave.conversation_provider import CallAuthorization, Observation, Usage
from citeweave.conversation_runtime import PhasePlan, ProductionGenerator, generation_messages
from citeweave.provider_accounting import serialize_request
from citeweave.settings import ROOT, settings


@pytest.fixture
def material():
    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    return fixture.material()


def kept():
    return json.dumps(dict(action="KEEP"))


def changed(question, draft, citation):
    return dict(
        action="REVISE",
        revised_answer=citation.span.quote + " [" + citation.label + "]",
        findings=[
            dict(
                category="INPUT_CONTRADICTION",
                request_excerpt=question,
                draft_excerpt=draft,
                evidence=[dict(label=citation.label, quote=citation.span.quote)],
            )
        ],
    )


def test_keep_exact_unicode_whitespace_and_no_fabricated_certification(material):
    draft = "  原创合成答案。 [E1]\n"
    result = review.bind_review(
        kept(), question="Original question", draft=draft, citations=material.citations
    )
    assert result.text.encode() == draft.encode()
    assert result.proof["semantic_support"].startswith("NOT_CERTIFIED")
    assert result.proof["findings"] == []


def test_keep_honest_partial_is_not_task_pass_or_forced_block(material):
    draft = "当前材料支持部分定义；完整公式未取得。 [E1]"
    result = review.bind_review(
        json.dumps(dict(action="KEEP", limitations=["完整公式仍缺失；不是完整任务PASS"])),
        question="请给出完整公式",
        draft=draft,
        citations=material.citations,
    )
    assert result.text == draft and result.action == "KEEP"
    assert result.limitations == ("完整公式仍缺失；不是完整任务PASS",)
    assert "limitations" not in result.proof


def test_valid_repair_binds_original_question_draft_and_actual_quote(material):
    draft = "Incorrect original synthetic statement [E1]"
    result = review.bind_review(
        json.dumps(changed("Current task", draft, material.citations[0])),
        question="Current task",
        draft=draft,
        citations=material.citations,
    )
    assert result.action == "REVISE"
    assert result.text == material.citations[0].span.quote + " [E1]"
    assert result.citations == material.citations


def test_v2_rejects_extra_unreported_edit_but_legacy_v1_remains_readable(material):
    draft = "Bad value. Protected server MAY wait. [E1]"
    value = changed("Current task", draft, material.citations[0])
    value["findings"][0]["draft_excerpt"] = "Bad value."
    value["revised_answer"] = "Correct value. Protected client MUST send. [E1]"
    raw = json.dumps(value)
    with pytest.raises(ValueError, match="unreported_edit"):
        review.bind_review(raw, question="Current task", draft=draft, citations=material.citations)
    historical = review.bind_review(
        raw,
        question="Current task",
        draft=draft,
        citations=material.citations,
        revision="grounded-answer-review-v1",
    )
    assert historical.proof["revision"] == "grounded-answer-review-v1"
    assert "edit_audit" not in historical.proof
    assert "NOT_CERTIFIED" in historical.proof["semantic_support"]


def test_current_review_contract_prefers_minimal_keep_without_repairing_invalid_json(material):
    prompt = (ROOT / "prompts" / (review.REVISION + ".txt")).read_text(encoding="utf8")
    assert '{"action":"KEEP"}' in prompt
    assert "Every changed byte" in prompt
    assert "no further calls" in prompt
    with pytest.raises(ValueError, match="protocol_invalid"):
        review.bind_review(
            '{"action":"KEEP","limitations":["note",[1,"bad"]}',
            question="Task",
            draft="Supported [E1]",
            citations=material.citations,
        )


@pytest.mark.parametrize(
    "mutation,error",
    [
        (lambda v: v["findings"][0].update(request_excerpt="unseen task"), "input_or_draft_unbound"),
        (lambda v: v["findings"][0].update(draft_excerpt="unseen answer"), "input_or_draft_unbound"),
        (lambda v: v["findings"][0]["evidence"][0].update(label="E999"), "evidence_unbound"),
        (lambda v: v["findings"][0]["evidence"][0].update(quote="unseen quote"), "evidence_unbound"),
        (lambda v: v.update(revised_answer="foreign source [E999]"), "citation_invalid"),
        (lambda v: v.update(findings=[]), "revision_without_findings"),
    ],
)
def test_invalid_findings_cannot_publish_repaired_text(material, mutation, error):
    value = changed("Current task", "bad [E1]", material.citations[0])
    mutation(value)
    with pytest.raises(ValueError, match=error):
        review.bind_review(
            json.dumps(value), question="Current task", draft="bad [E1]", citations=material.citations
        )


@pytest.mark.parametrize(
    "raw,code",
    [
        ('{"action":"KEEP","action":"REVISE"}', "protocol_invalid"),
        ('{"action":"KEEP","revised_answer":"replacement [E1]"}', "keep_changed"),
        ('{"action":"BLOCK","blocking_reason":"Necessary source not supplied"}', "incomplete"),
        ('{"action":"BLOCK","blocking_reason":"gap","revised_answer":"guess [E1]"}', "block_invalid"),
        ('{"action":"KEEP","unknown":true}', "protocol_invalid"),
        ("not JSON", "protocol_invalid"),
    ],
)
def test_review_protocol_is_strict_and_block_preserves_missing_data(material, raw, code):
    with pytest.raises(ValueError, match=code):
        review.bind_review(raw, question="Current task", draft="bad [E1]", citations=material.citations)


@pytest.mark.parametrize("kind", (PhasePlan, CallAuthorization))
def test_review_role_is_explicit_and_exactly_one_send(kind):
    if kind is PhasePlan:
        value = dict(purpose="generation_review", input_tokens=300, output_tokens=300)
    else:
        value = dict(
            id=uuid4(),
            run_id=uuid4(),
            purpose="generation_review",
            provider="deepseek",
            model="deepseek-flash",
            price_revision="deepseek-flash-CNY-2026-09-13",
            prompt_revision="synthetic",
            request_hash="a" * 64,
            input_tokens=300,
            output_tokens=300,
            max_yuan=Decimal("0.003"),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
        )
    assert kind(**value).max_attempts == 1
    with pytest.raises(ValidationError, match="single_send"):
        kind(**value, max_attempts=2)


def test_old_agent_budget_cannot_obtain_review_permission():
    grant = review.AgentReviewAuthorization(
        id=uuid4(),
        workspace_id=uuid4(),
        request_sha256="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
        max_input_tokens=32000,
        max_output_tokens=1024,
        max_yuan=Decimal("0.1"),
    )
    with pytest.raises(ValueError, match="additional_authority_required"):
        AgentService(
            retriever=None, budget=SimpleNamespace(), source_identity="synthetic", review_authorization=grant
        )
    with pytest.raises(ValidationError, match="single_send"):
        review.AgentReviewAuthorization.model_validate(dict(grant.model_dump(), max_calls=True))


def test_usage_sum_retains_missing_fields():
    assert review.summed_usage(
        Usage(prompt_tokens=3, completion_tokens=5), Usage(prompt_tokens=7, completion_tokens=11)
    ) == dict(prompt_tokens=10, completion_tokens=16)
    assert review.summed_usage(Usage(prompt_tokens=3), Usage(completion_tokens=11)) is None
    assert review.summed_usage(None, Usage(prompt_tokens=7)) is None


def assembled(value):
    fixture = Fixture(uuid4(), value.request.scope)
    decision = interpret(value, draft=InterpretationDraft(topic_relation="continue", dependency="none"))
    return assemble(fixture.workspace, uuid4(), value, decision, fixture.material(), max_input_bytes=131072)


class Calls:
    def __init__(self, text, review_output=None):
        self.text, self.review_output, self.called = text, review_output, []
        self.policy = SimpleNamespace(
            phases=()
            if review_output is None
            else (PhasePlan(purpose="generation_review", input_tokens=1000, output_tokens=1000),)
        )

    def call(self, purpose, messages, *, audit_request=None):
        if audit_request:
            audit_request(
                dict(model="deepseek-flash", max_tokens=1000, messages=messages), {"input_tokens": 300}
            )
        self.called.append((purpose, copy.deepcopy(messages)))
        text = self.text if purpose == "generation" else self.review_output
        return text, Observation(usage=Usage(prompt_tokens=73, completion_tokens=20))


def test_default_generator_keeps_original_request_and_one_call(context):
    value = assembled(context)
    calls = Calls("original synthetic answer [E1]")
    answer = ProductionGenerator(calls).generate(value)
    prompt = (ROOT / "prompts" / (settings().telecom_answer_prompt + ".txt")).read_text(encoding="utf8")
    assert calls.called == [("generation", generation_messages(value, prompt))]
    assert answer.text == calls.text and answer.usage["prompt_tokens"] == 73


def test_normal_review_keep_is_audited_and_old_request_byte_identical(context, tmp_path, monkeypatch):
    value = assembled(context)
    prompt = (ROOT / "prompts" / (settings().telecom_answer_prompt + ".txt")).read_text(encoding="utf8")
    old = serialize_request(generation_messages(value, prompt))
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / (review.REVISION + ".txt")).write_bytes(
        (ROOT / "prompts" / (review.REVISION + ".txt")).read_bytes()
    )
    monkeypatch.setattr(review, "ROOT", tmp_path)
    calls = Calls("original synthetic answer [E1]", kept())
    answer = ProductionGenerator(calls).generate(value)
    assert serialize_request(calls.called[0][1]) == old
    assert [c[0] for c in calls.called] == ["generation", "generation_review"]
    assert answer.text == calls.text
    assert answer.usage == dict(prompt_tokens=146, completion_tokens=40)
    folder = tmp_path / ".runtime/answer-review" / str(value.run_id)
    assert {p.name for p in folder.iterdir()} == {
        "draft.json",
        "request.json",
        "response.json",
        "validation.json",
    }
    assert json.loads((folder / "response.json").read_bytes())["raw_response"] == kept()
    with pytest.raises(ValueError, match="audit_unavailable"):
        ProductionGenerator(calls).generate(value)


def test_agent_fifth_decision_is_not_review_authority():
    service = object.__new__(AgentService)
    service.local_backend = None
    service.identity_guard = lambda: None
    service.review_authorization = None
    body = dict(max_tokens=1)
    with pytest.raises(ValueError, match="decision_ordinal"):
        service.decision(None, None, None, body, 4, lambda e: None)
    with pytest.raises(ValueError, match="additional_authority_required"):
        service.decision(None, None, None, body, None, lambda e: None, review=True)


@pytest.mark.parametrize("action", ("KEEP", "REVISE"))
def test_agent_publication_hook_uses_separate_review_and_same_visible_sources(material, action):
    from citeweave.agent_contract import AgentRequest
    from citeweave.agent_runtime import LoopOutcome

    original, question = "old synthetic answer [E1]", "current synthetic task"
    service = object.__new__(AgentService)
    service.review_authorization = review.AgentReviewAuthorization(
        id=uuid4(),
        workspace_id=uuid4(),
        request_sha256="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
        max_input_tokens=32000,
        max_output_tokens=4096,
        max_yuan=Decimal("0.1"),
    )
    service.configuration = dict(
        answer_review_revision=review.review_revision(), max_decisions=4, max_tools=6, max_output_tokens=2048
    )
    captured = []

    def decision(workspace, identity, owner, body, step, record, *, review):
        captured.append((body, step, review))
        value = (
            dict(action="KEEP") if action == "KEEP" else changed(question, original, material.citations[0])
        )
        return dict(
            choices=[dict(finish_reason="stop", message=dict(role="assistant", content=json.dumps(value)))]
        )

    service.decision = decision
    tools = SimpleNamespace(
        citations={str(c.evidence_id): c for c in material.citations}, visible_labels={"E1"}
    )
    request = AgentRequest(
        goal=question, scope=dict(kb_id=uuid4(), version_ids=[material.citations[0].document_version_id])
    )
    actual = dict(
        messages=[
            dict(role="system", content="original prompt"),
            dict(role="user", content="unchanged current context"),
        ]
    )
    before = serialize_request(actual)
    events = []
    outcome = service.review_outcome(
        None,
        uuid4(),
        None,
        request,
        tools,
        LoopOutcome("COMPLETED", original, material.citations),
        actual,
        None,
        events.append,
    )
    assert serialize_request(actual) == before
    assert captured[0][1:] == (None, True)
    assert captured[0][0]["max_tokens"] == 4096 and "tools" not in captured[0][0]
    assert service.configuration["max_decisions"] == 4 and service.configuration["max_tools"] == 6
    assert service.configuration["max_output_tokens"] == 2048
    assert outcome.answer == (original if action == "KEEP" else material.citations[0].span.quote + " [E1]")
    assert events[-1]["kind"] == "answer_review_validation"


def test_agent_review_wire_bound_rejects_before_database_or_transport():
    service = object.__new__(AgentService)
    service.local_backend = None
    service.identity_guard = lambda: None
    service.review_authorization = review.AgentReviewAuthorization(
        id=uuid4(),
        workspace_id=uuid4(),
        request_sha256="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
        max_input_tokens=32000,
        max_output_tokens=4096,
        max_yuan=Decimal("0.1"),
    )
    with pytest.raises(ValueError, match="agent_request_budget"):
        service.decision(
            None,
            None,
            None,
            dict(max_tokens=4096, messages=[dict(role="user", content="x" * 32000)]),
            None,
            lambda e: None,
            review=True,
        )


def test_normal_review_wire_bound_rejects_before_accounting():
    from citeweave.conversation_contract import CoreConflict
    from citeweave.conversation_runtime import RuntimeCalls

    accounting = SimpleNamespace(measure=lambda body: pytest.fail("overflow must reject before accounting"))
    policy = SimpleNamespace(
        backend="deepseek",
        phases=(PhasePlan(purpose="generation_review", input_tokens=300, output_tokens=4096),),
        context_max_bytes=10,
    )
    calls = RuntimeCalls(None, None, policy, accounting)
    with pytest.raises(CoreConflict, match="context_overflow"):
        calls.request(
            "generation_review",
            [dict(role="system", content="review"), dict(role="user", content="current context")],
        )
