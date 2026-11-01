"""Optional paid runtime revision; exact bindings are not semantic certification."""

import hashlib
import json
import os
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator

from citeweave.answering import validate_citations
from citeweave.conversation_contract import DurableDTO
from citeweave.provider_accounting import serialize_request
from citeweave.settings import ROOT

REVISION = "grounded-answer-review-v2"
REVISIONS = {"grounded-answer-review-v1", REVISION}


class EvidenceQuote(DurableDTO):
    label: str = Field(pattern=r"^E[1-9][0-9]*$", max_length=32)
    quote: str = Field(min_length=2, max_length=6000)


class Finding(DurableDTO):
    category: Literal[
        "INPUT_CONTRADICTION", "SOURCE_CONTRADICTION", "REQUIRED_CONTENT_MISSING", "UNSUPPORTED_CLAIM"
    ]
    request_excerpt: str = Field(min_length=1, max_length=2000)
    draft_excerpt: str = Field(min_length=1, max_length=8192)
    evidence: tuple[EvidenceQuote, ...] = Field(min_length=1, max_length=8)


class ReviewOutput(DurableDTO):
    action: Literal["KEEP", "REVISE", "BLOCK"]
    revised_answer: str | None = Field(default=None, min_length=1, max_length=20000)
    findings: tuple[Finding, ...] = Field(default=(), max_length=8)
    blocking_reason: str | None = Field(default=None, min_length=1, max_length=500)
    limitations: tuple[str, ...] = Field(default=(), max_length=8)


class AgentReviewAuthorization(DurableDTO):
    """Additional server authority; does not alter the native loop's grant."""

    id: UUID
    workspace_id: UUID
    request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expires_at: AwareDatetime
    max_calls: Literal[1] = 1
    max_input_tokens: int = Field(gt=0, le=32000, strict=True)
    max_output_tokens: int = Field(gt=0, le=4096, strict=True)
    max_yuan: Decimal = Field(gt=0, max_digits=12, decimal_places=8, allow_inf_nan=False)

    @field_validator("max_calls", mode="before")
    @classmethod
    def exactly_one(cls, value):
        if type(value) is not int or value != 1:
            raise ValueError("agent_review_single_send_required")
        return value


@dataclass(frozen=True)
class ReviewedAnswer:
    text: str
    citations: tuple
    action: str
    proof: dict
    limitations: tuple[str, ...]


def digest(value):
    return hashlib.sha256(value.encode("utf8")).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("generation_review_duplicate_field")
        result[key] = value
    return result


def parse_review(raw):
    try:
        if not isinstance(raw, str) or len(raw.encode("utf8")) > 65536:
            raise ValueError("generation_review_response_limit")
        value = json.loads(raw, object_pairs_hook=_unique)
        return ReviewOutput.model_validate(value)
    except (ValueError, TypeError):
        raise ValueError("generation_review_protocol_invalid") from None


def bind_review(raw, *, question, draft, citations, revision=REVISION):
    """Bind reviewer proposals only to current input, draft and visible quotes."""
    if revision not in REVISIONS:
        raise ValueError("generation_review_revision_invalid")
    value = parse_review(raw)
    by_label = {c.label: c for c in citations}
    if len(by_label) != len(citations):
        raise ValueError("generation_review_ambiguous_labels")
    if value.action == "BLOCK":
        if value.revised_answer is not None or not value.blocking_reason:
            raise ValueError("generation_review_block_invalid")
        raise ValueError("generation_review_incomplete")
    if value.blocking_reason is not None:
        raise ValueError("generation_review_unresolved_block")
    if value.action == "KEEP":
        if value.findings or value.revised_answer is not None:
            raise ValueError("generation_review_keep_changed")
        text = draft  # Exact original bytes, not a model echo or rewritten copy.
    else:
        if not value.findings or not value.revised_answer or value.revised_answer == draft:
            raise ValueError("generation_review_revision_without_findings")
        for finding in value.findings:
            if finding.request_excerpt not in question or finding.draft_excerpt not in draft:
                raise ValueError("generation_review_input_or_draft_unbound")
            for item in finding.evidence:
                if item.label not in by_label or item.quote not in by_label[item.label].span.quote:
                    raise ValueError("generation_review_evidence_unbound")
        text = value.revised_answer
    try:
        selected = tuple(validate_citations(text, tuple(citations)))
    except ValueError:
        raise ValueError("generation_review_citation_invalid") from None
    if not selected:
        raise ValueError("generation_review_documentary_citations_required")
    if value.action == "REVISE":
        proven = {item.label for finding in value.findings for item in finding.evidence}
        try:
            old_labels = {c.label for c in validate_citations(draft, tuple(citations))}
        except ValueError:
            raise ValueError("generation_review_draft_citation_invalid") from None
        if {c.label for c in selected} - old_labels - proven:
            raise ValueError("generation_review_new_reference_without_binding")
    edit_proof = {}
    if revision == REVISION and value.action == "REVISE":
        from citeweave.grounded_review_edits import audit_review_edits

        edit_proof["edit_audit"] = audit_review_edits(draft, text, value.findings)
    return ReviewedAnswer(
        text=text,
        citations=selected,
        action=value.action,
        limitations=value.limitations,
        proof=dict(
            revision=revision,
            original_question_sha256=digest(question),
            draft_sha256=digest(draft),
            review_response_sha256=digest(raw),
            final_answer_sha256=digest(text),
            findings=[f.model_dump(mode="json") for f in value.findings],
            binding="EXACT_CURRENT_INPUT_DRAFT_VISIBLE_SOURCE_SUBSTRINGS",
            semantic_support="NOT_CERTIFIED_BY_BINDING_CHECK_NOT_HUMAN_OR_EVALUATION_JUDGE",
            **edit_proof,
        ),
    )


def review_messages(question, draft, actual_messages):
    """The unchanged generation request remains audit input, never new evidence."""
    prompt = (ROOT / "prompts" / (REVISION + ".txt")).read_text(encoding="utf8")
    context = [message for message in actual_messages if message.get("role") != "system"]
    return [
        dict(role="system", content=prompt),
        dict(
            role="user",
            content=json.dumps(
                dict(
                    revision=REVISION,
                    original_question=question,
                    actual_generation_context=context,
                    draft=draft,
                    draft_sha256=digest(draft),
                    generation_messages_sha256=hashlib.sha256(serialize_request(actual_messages)).hexdigest(),
                ),
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        ),
    ]


def review_revision():
    return (
        REVISION
        + ":"
        + hashlib.sha256((ROOT / "prompts" / (REVISION + ".txt")).read_bytes()).hexdigest()[:16]
    )


def write_review_audit(run_id, stage, value):
    """Durable local raw receipts, excluded from publication; no credentials."""
    if stage not in {"draft", "request", "response", "validation"}:
        raise ValueError("generation_review_audit_stage_invalid")
    folder = ROOT / ".runtime" / "answer-review" / str(UUID(str(run_id)))
    path = folder / (stage + ".json")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        raw = serialize_request(value)
        with path.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        raise ValueError("generation_review_audit_unavailable") from None
    return dict(path=str(path.relative_to(ROOT)), sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))


def summed_usage(first, second):
    # Missing usage remains missing; do not manufacture an aggregate from one call.
    if first is None or second is None:
        return None
    a, b = first.model_dump(exclude_none=True), second.model_dump(exclude_none=True)
    result = {key: a[key] + b[key] for key in a.keys() & b.keys()}
    return result or None


def verify_agent_review_trace(raw, native_verifier):
    """Verify the native draft and additional paid review as separate facts."""
    import copy

    from citeweave.agent_contract import AgentView
    from citeweave.agent_tools import excerpt
    from citeweave.schemas import Citation

    view = AgentView.model_validate(raw)
    drafts = [e for e in view.trace if e["kind"] == "answer_review_draft"]
    requests = [e for e in view.trace if e["kind"] == "answer_review_request"]
    responses = [e for e in view.trace if e["kind"] == "answer_review_response"]
    phases = [p for p in view.provider if p.get("phase") == "agent-review"]
    if len(drafts) != 1 or len(requests) != len(phases) or len(requests) > 1:
        raise ValueError("review_trace_membership")
    draft = drafts[0]
    if draft["native_status"] != "COMPLETED":
        raise ValueError("review_native_draft_status")
    native = copy.deepcopy(raw)
    native["trace"] = [e for e in native["trace"] if not e["kind"].startswith("answer_review_")]
    native["provider"] = [p for p in native["provider"] if p.get("phase") != "agent-review"]
    native.update(
        status=draft["native_status"], final_answer=draft["draft"], citations=draft["draft_citations"]
    )
    native_verifier(native)
    last = next(e for e in reversed(native["trace"]) if e["kind"] == "model_request")
    if draft["native_generation_request_sha256"] != last["request_sha256"]:
        raise ValueError("review_native_context_identity")
    observed = {
        r["label"]: r
        for event in native["trace"]
        if event["kind"] == "tool_result"
        for r in event["result"].get("data", {}).get("evidence", [])
    }
    working = [e for e in native["trace"] if e["kind"] == "evidence_working_set"]
    visible = set(working[-1]["visible_labels"]) if working else set(observed)
    citations = tuple(Citation.model_validate(c) for c in draft["input_citations"])
    if len({c.label for c in citations}) != len(citations) or {c.label for c in citations} != visible:
        raise ValueError("review_visible_membership")
    for citation in citations:
        if observed.get(citation.label) != excerpt(citation):
            raise ValueError("review_visible_quote_identity")
    if not requests:
        if view.status in {"COMPLETED", "REFUSED"}:
            raise ValueError("review_missing_request")
        return view
    request, phase = requests[0], phases[0]
    authority = AgentReviewAuthorization.model_validate(draft["review_authorization"])
    from citeweave.catalog import fingerprint

    if authority.request_sha256 != fingerprint(view.request.model_dump(mode="json")) or any(
        c.span.scope.workspace_id != authority.workspace_id
        or c.span.scope.kb_id != view.request.scope.kb_id
        or c.document_version_id not in view.request.scope.version_ids
        for c in citations
    ):
        raise ValueError("review_authority_request_or_scope")
    body = request["body"]
    if (
        request["step"] is not None
        or "tools" in body
        or "tool_choice" in body
        or request["provider_phase_id"] != phase["id"]
        or digest(request["wire_body"]) != phase["request_hash"]
        or phase["request_hash"] != request["request_sha256"]
        or json.loads(request["wire_body"]) != body
        or phase["authorization_id"] != str(authority.id)
        or phase["transport_limit"] != 1
        or len(request["wire_body"].encode("utf8")) + 2048 != phase["input_tokens"]
        or phase["input_tokens"] > authority.max_input_tokens
        or body["max_tokens"] != phase["output_tokens"]
        or phase["output_tokens"] != authority.max_output_tokens
        or body["stream"] is not False
        or body["response_format"] != {"type": "json_object"}
    ):
        raise ValueError("review_request_identity_or_budget")
    # JSONB may reorder object keys. The exact request wire is the authority for
    # serialization hashes, while parsed values remain the context identity.
    native_messages = json.loads(last["wire_body"])["messages"]
    stored_revision, _, stored_prompt_sha = draft["revision"].partition(":")
    if stored_revision not in REVISIONS:
        raise ValueError("review_prompt_identity")
    expected = dict(
        revision=stored_revision,
        original_question=view.request.goal,
        actual_generation_context=[m for m in native_messages if m.get("role") != "system"],
        draft=draft["draft"],
        draft_sha256=digest(draft["draft"]),
        generation_messages_sha256=hashlib.sha256(serialize_request(native_messages)).hexdigest(),
    )
    if json.loads(body["messages"][1]["content"]) != expected:
        raise ValueError("review_context_identity")
    if len(stored_prompt_sha) != 16 or not digest(body["messages"][0]["content"]).startswith(
        stored_prompt_sha
    ):
        raise ValueError("review_prompt_identity")
    if not responses:
        if phase["state"] == "COMPLETED" or view.status in {"COMPLETED", "REFUSED"}:
            raise ValueError("review_missing_response")
        return view
    if len(responses) != 1:
        raise ValueError("review_duplicate_response")
    response = responses[0]
    if (
        response["provider_phase_id"] != phase["id"]
        or phase["state"] != "COMPLETED"
        or digest(response["wire_response"]) != phase["result_hash"]
        or json.loads(response["wire_response"]) != response["response"]
        or response["response"].get("usage") != phase["usage"]
    ):
        raise ValueError("review_response_identity")
    raw_wire = response.get("raw_provider_wire_response")
    if raw_wire is not None and (
        json.loads(raw_wire) != response["response"]
        or digest(raw_wire) != response["raw_provider_wire_sha256"]
    ):
        raise ValueError("review_raw_wire_identity")
    validations = [e for e in view.trace if e["kind"] == "answer_review_validation"]
    if view.status == "COMPLETED":
        if len(validations) == 1 and validations[0].get("advisory_only"):
            from citeweave.candidate_validation import REVISION as CHECK_REVISION
            from citeweave.candidate_validation import advisory_response

            finite = [e for e in view.trace if e["kind"] in {"candidate_validation", "finite_check_replay"}]
            if (
                draft.get("validation_policy") != CHECK_REVISION
                or len(finite) != 1
                or not finite[0]["assessment"]["eligible"]
                or finite[0]["assessment"]["text"] != view.final_answer
                or view.final_answer != draft["draft"]
            ):
                raise ValueError("review_advisory_candidate_identity")
            summary = advisory_response(response["response"])
            if any(validations[0].get(k) != v for k, v in summary.items()):
                raise ValueError("review_advisory_receipt_identity")
            return view
        if len(validations) != 1 or not validations[0].get("accepted"):
            raise ValueError("review_validation_missing")
        choice = response["response"]["choices"][0]
        if choice["finish_reason"] != "stop" or choice["message"].get("tool_calls"):
            raise ValueError("review_final_protocol")
        checked = bind_review(
            choice["message"]["content"],
            question=view.request.goal,
            draft=draft["draft"],
            citations=citations,
            revision=stored_revision,
        )
        if (
            checked.proof != validations[0]["proof"]
            or checked.text != view.final_answer
            or checked.citations != view.citations
        ):
            raise ValueError("review_final_identity")
    elif view.final_answer is not None:
        raise ValueError("review_unverified_draft_published")
    return view
