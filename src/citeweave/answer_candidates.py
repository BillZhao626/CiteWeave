"""Native receipts can survive review failure; none grants publication authority."""

import hashlib
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid5

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from citeweave.answer_candidate_models import (
    CandidateValidationRow,
    NativeCandidateRow,
    RunValidationPolicyRow,
)
from citeweave.answering import citation_for, validate_citations
from citeweave.candidate_validation import SIGNED_GROUPS_CHECK, CandidateAssessment, assess_candidate
from citeweave.catalog import fingerprint
from citeweave.conversation_contract import Admission, CoreConflict, DurableDTO, Scope, require_owner
from citeweave.db import transaction
from citeweave.delimited_arithmetic import CHECK as TEX_CHECK
from citeweave.delimited_arithmetic import LEGACY as TEX_LEGACY
from citeweave.domain import ChunkRow, ProviderPhaseRow, VersionRow
from citeweave.provider_accounting import request_hash, serialize_request
from citeweave.refusal_protocol import REFUSAL_TEXT
from citeweave.schemas import Citation
from citeweave.settings import settings

Origin = Literal["conversation", "agent"]


def text_hash(value):
    return hashlib.sha256(value.encode("utf8")).hexdigest()


class NativeCandidatePayload(DurableDTO):
    revision: Literal["native-candidate-v1"] = "native-candidate-v1"
    original_question: str
    scope: Scope
    visible_citations: tuple[Citation, ...]
    request_sha256: str
    raw_output_sha256: str
    candidate_sha256: str
    representation: Literal["EXACT_NATIVE_TEXT", "RENDERED_NATIVE_OUTPUT"]
    citation_presentation: str | None = None


class NativeCandidateView(DurableDTO):
    revision: Literal["native-candidate-read-v1"] = "native-candidate-read-v1"
    id: UUID
    run_id: UUID
    origin: Origin
    created_at: datetime
    original_question: str
    text: str
    citations: tuple[Citation, ...]
    provider_phase_id: UUID
    request_sha256: str
    raw_output_sha256: str
    candidate_sha256: str
    representation: Literal["EXACT_NATIVE_TEXT", "RENDERED_NATIVE_OUTPUT"]
    citation_status: Literal["BOUND_LABELS_ONLY", "NO_LABELS", "INVALID_LABELS"]
    publication: Literal["DIAGNOSTIC_ONLY_NOT_FINAL"] = "DIAGNOSTIC_ONLY_NOT_FINAL"
    semantic_support: Literal["NOT_ASSESSED"] = "NOT_ASSESSED"
    validations: tuple[CandidateAssessment, ...] = ()


class NativeCandidateReadback(DurableDTO):
    run_id: UUID
    origin: Origin
    run_status: str
    candidate: NativeCandidateView | None


def _parent(db, workspace, origin, run_id, *, active=False, owner=None, fence=None):
    from citeweave.agent_contract import AgentRequest
    from citeweave.agent_models import AgentRunRow
    from citeweave.conversation_models import ConversationRow, ConversationRunRow, ConversationTurnRow
    from citeweave.conversations import _clock, _conversation, _scope

    if origin == "conversation":
        parent = db.scalar(
            select(ConversationRunRow)
            .join(ConversationRow, ConversationRow.id == ConversationRunRow.conversation_id)
            .where(ConversationRunRow.id == run_id, ConversationRow.workspace_id == workspace)
        )
        if parent is None:
            raise HTTPException(404, "native_candidate_run_not_found")
        conversation = _conversation(db, workspace, parent.conversation_id)
        db.refresh(parent)
        turn = db.get(ConversationTurnRow, parent.turn_id)
        request = Admission.model_validate(turn.request)
        if active:
            require_owner(
                parent.status,
                parent.owner,
                parent.fence,
                owner,
                fence,
                conversation.fence,
                parent.deadline,
                _clock(db),
            )
        scope, question = request.scope, request.question
    elif origin == "agent":
        parent = db.scalar(
            select(AgentRunRow)
            .where(AgentRunRow.id == run_id, AgentRunRow.workspace_id == workspace)
            .with_for_update()
        )
        if parent is None:
            raise HTTPException(404, "native_candidate_run_not_found")
        request = AgentRequest.model_validate(parent.request)
        if active and (parent.status != "RUNNING" or parent.owner != owner or parent.deadline <= _clock(db)):
            raise CoreConflict("native_candidate_run_inactive")
        scope, question = Scope.model_validate(request.scope.model_dump()), request.goal
    else:
        raise ValueError("native_candidate_origin")
    _scope(db, workspace, scope, current=active)
    return parent, scope, question


def _visible(db, workspace, scope, citations):
    ids = {c.evidence_id for c in citations}
    if len(ids) != len(citations) or len({c.label for c in citations}) != len(citations):
        raise CoreConflict("native_candidate_ambiguous_citations")
    rows = {r.id: r for r in db.scalars(select(ChunkRow).where(ChunkRow.id.in_(ids)))}
    for citation in citations:
        atom = rows.get(citation.evidence_id)
        if (
            atom is None
            or citation.document_version_id not in scope.version_ids
            or citation.span.scope.workspace_id != workspace
            or citation.span.scope.kb_id != scope.kb_id
            or citation_for(atom, citation.label, session=db) != citation
        ):
            raise CoreConflict("native_candidate_source_identity")


def _payload(row):
    value = NativeCandidatePayload.model_validate(row.payload)
    if (
        fingerprint(value.model_dump(mode="json")) != row.payload_sha256
        or text_hash(row.request_wire) != value.request_sha256
        or text_hash(row.raw_output) != value.raw_output_sha256
        or text_hash(row.candidate_text) != value.candidate_sha256
    ):
        raise CoreConflict("native_candidate_receipt_identity")
    return value


def _representation(parent, origin, raw, text, citations, profile):
    if raw == text:
        return
    if origin == "conversation":
        from citeweave.citation_normalization import normalize_observed_citations

        if profile not in {
            "observed-groups-v1",
            "observed-groups-and-ranges-v2",
            "observed-expressions-v3",
            "observed-native-passages-v4",
        }:
            raise CoreConflict("native_candidate_representation_unbound")
        actual, _ = normalize_observed_citations(
            raw,
            citations,
            ranges=profile
            in {"observed-groups-and-ranges-v2", "observed-expressions-v3", "observed-native-passages-v4"},
            expressions=profile in {"observed-expressions-v3", "observed-native-passages-v4"},
            native_passages=profile == "observed-native-passages-v4",
        )
        if actual != text:
            raise CoreConflict("native_candidate_representation_unbound")
    else:
        decisions = [e for e in parent.trace if e.get("kind") == "model_decision"]
        validations = [e for e in parent.trace if e.get("kind") == "final_quote_validation"]
        if (
            not decisions
            or decisions[-1]["raw_message"].get("content") != raw
            or not validations
            or validations[-1].get("visible_answer") != text
        ):
            raise CoreConflict("native_candidate_representation_unbound")


def save_native_candidate(
    workspace,
    origin: Origin,
    run_id,
    *,
    owner,
    fence=None,
    phase_id,
    request_body,
    raw_output,
    text,
    citations,
    citation_presentation=None,
):
    """One local receipt after a completed native call, before any review.

    Callers cannot import old artifacts or publish an answer through this seam.
    The active parent and completed native phase must agree durably. Idempotent
    recovery returns the same receipt, without dispatch or status mutation.
    """
    wire = serialize_request(request_body).decode("utf8")
    citations = tuple(Citation.model_validate(c.model_dump(mode="json")) for c in citations)
    identity = uuid5(UUID(str(run_id)), "native-answer-candidate-v1:" + origin)
    with transaction() as db:
        parent, scope, question = _parent(db, workspace, origin, run_id)
        value = NativeCandidatePayload(
            original_question=question,
            scope=scope,
            visible_citations=citations,
            request_sha256=request_hash(request_body),
            raw_output_sha256=text_hash(raw_output),
            candidate_sha256=text_hash(text),
            representation="EXACT_NATIVE_TEXT" if raw_output == text else "RENDERED_NATIVE_OUTPUT",
            citation_presentation=citation_presentation,
        )
        payload = value.model_dump(mode="json")
        digest = fingerprint(payload)
        old = db.get(NativeCandidateRow, identity)
        if old is not None:
            _payload(old)
            if (
                old.provider_phase_id,
                old.payload_sha256,
                old.request_wire,
                old.raw_output,
                old.candidate_text,
            ) != (
                phase_id,
                digest,
                wire,
                raw_output,
                text,
            ):
                raise CoreConflict("native_candidate_identity_conflict")
            _visible(db, workspace, scope, value.visible_citations)
            return identity
        _parent(db, workspace, origin, run_id, active=True, owner=owner, fence=fence)
        phase = db.get(ProviderPhaseRow, phase_id)
        if (
            phase is None
            or phase.state != "COMPLETED"
            or phase.request_hash != value.request_sha256
            or phase.conversation_run_id != (run_id if origin == "conversation" else None)
            or phase.agent_run_id != (run_id if origin == "agent" else None)
            or phase.phase != ("generation" if origin == "conversation" else "agent-decision")
        ):
            raise CoreConflict("native_candidate_phase_identity")
        _visible(db, workspace, scope, citations)
        _representation(parent, origin, raw_output, text, citations, citation_presentation)
        db.execute(
            insert(NativeCandidateRow).values(
                id=identity,
                workspace_id=workspace,
                conversation_run_id=run_id if origin == "conversation" else None,
                agent_run_id=run_id if origin == "agent" else None,
                provider_phase_id=phase_id,
                request_wire=wire,
                raw_output=raw_output,
                candidate_text=text,
                payload=payload,
                payload_sha256=digest,
            )
        )
        return identity


def read_native_candidate(workspace, origin: Origin, run_id):
    with transaction() as db:
        parent, scope, question = _parent(db, workspace, origin, run_id)
        field = (
            NativeCandidateRow.conversation_run_id
            if origin == "conversation"
            else NativeCandidateRow.agent_run_id
        )
        row = db.scalar(
            select(NativeCandidateRow).where(field == run_id, NativeCandidateRow.workspace_id == workspace)
        )
        candidate = None
        if row is not None:
            payload = _payload(row)
            if payload.scope != scope or payload.original_question != question:
                raise CoreConflict("native_candidate_parent_identity")
            _visible(db, workspace, scope, payload.visible_citations)
            _representation(
                parent,
                origin,
                row.raw_output,
                row.candidate_text,
                payload.visible_citations,
                payload.citation_presentation,
            )
            validations = read_candidate_validations(db, row, payload)
            historical = _recorded_refusal(row.candidate_text, validations[0]) if validations else None
            if not validations and row.candidate_text.strip() == REFUSAL_TEXT[:-1]:
                # Early citation failures never reach the optional second check.
                historical = (
                    "terminal-optional-v2"
                    if origin == "conversation" and parent.status == "ACCEPTED"
                    else "exact-v1"
                )
            try:
                selected = tuple(
                    validate_citations(
                        row.candidate_text, payload.visible_citations, refusal_protocol=historical
                    )
                )
                citation_status = "BOUND_LABELS_ONLY" if selected else "NO_LABELS"
            except ValueError:
                selected, citation_status = (), "INVALID_LABELS"
            candidate = NativeCandidateView(
                id=row.id,
                run_id=run_id,
                origin=origin,
                created_at=row.created_at,
                original_question=question,
                text=row.candidate_text,
                citations=selected,
                citation_status=citation_status,
                provider_phase_id=row.provider_phase_id,
                request_sha256=payload.request_sha256,
                raw_output_sha256=payload.raw_output_sha256,
                candidate_sha256=payload.candidate_sha256,
                representation=payload.representation,
                validations=validations,
            )
        return NativeCandidateReadback(
            run_id=run_id, origin=origin, run_status=parent.status, candidate=candidate
        )


def _identity_sources(db, payload, assessment):
    from citeweave.source_identity import CORRECTION

    if not any(c.get("kind") == CORRECTION for c in assessment.corrections):
        return None
    # The correction is reconstructed from the authorized immutable versions,
    # never from a caller-supplied metadata copy in the correction receipt.
    return {str(v): db.get(VersionRow, v).source_metadata for v in payload.scope.version_ids}


def _recorded_refusal(text, assessment):
    """The two profiles differ on exactly one string. Only immutable reads use this distinction."""
    if text.strip() != REFUSAL_TEXT[:-1]:
        return None
    rows = [check.status for check in assessment.checks if check.name == "citation_identity"]
    if rows == ["PASS"]:
        return "terminal-optional-v2"
    if rows == ["FAIL"]:
        return "exact-v1"
    raise CoreConflict("candidate_validation_refusal_identity")


def read_candidate_validations(db, native, payload):
    result = []
    for row in db.scalars(
        select(CandidateValidationRow)
        .where(CandidateValidationRow.candidate_id == native.id)
        .order_by(CandidateValidationRow.created_at)
    ):
        assessment = CandidateAssessment.model_validate(row.payload)
        if (
            fingerprint(row.payload) != row.payload_sha256
            or assessment.text != row.text
            or assessment.original_sha256 != payload.candidate_sha256
            or assessment.candidate_sha256 != text_hash(row.text)
        ):
            raise CoreConflict("candidate_validation_receipt_identity")
        expected = assess_candidate(
            payload.original_question,
            native.candidate_text,
            payload.visible_citations,
            allow_arithmetic_correction=bool(assessment.corrections),
            registered_sources=_identity_sources(db, payload, assessment),
            refusal_protocol=_recorded_refusal(native.candidate_text, assessment),
            signed_groups=any(c.name == SIGNED_GROUPS_CHECK for c in assessment.checks),
            tex_arithmetic=next(
                (c.name for c in assessment.checks if c.name in {TEX_CHECK, TEX_LEGACY}), False
            ),
        )
        if assessment != expected:
            raise CoreConflict("candidate_validation_receipt_replay")
        result.append(assessment)
    return tuple(result)


def save_candidate_validation(workspace, origin, run_id, *, owner, assessment, fence=None):
    """Persist only a reproducible assessment of this Run's actual native receipt."""
    with transaction() as db:
        _parent(db, workspace, origin, run_id)
        field = (
            NativeCandidateRow.conversation_run_id
            if origin == "conversation"
            else NativeCandidateRow.agent_run_id
        )
        native = db.scalar(
            select(NativeCandidateRow).where(field == run_id, NativeCandidateRow.workspace_id == workspace)
        )
        if native is None:
            raise CoreConflict("candidate_validation_native_missing")
        payload = _payload(native)
        _visible(db, workspace, payload.scope, payload.visible_citations)
        expected = assess_candidate(
            payload.original_question,
            native.candidate_text,
            payload.visible_citations,
            allow_arithmetic_correction=bool(assessment.corrections),
            registered_sources=_identity_sources(db, payload, assessment),
            tex_arithmetic=origin == "conversation" and settings().generation_tex_arithmetic,
            signed_groups=origin == "conversation" and settings().generation_signed_groups,
        )
        if assessment != expected:
            raise CoreConflict("candidate_validation_not_reproducible")
        identity = uuid5(native.id, assessment.revision)
        value = assessment.model_dump(mode="json")
        digest = fingerprint(value)
        old = db.get(CandidateValidationRow, identity)
        if old is not None:
            if old.payload_sha256 != digest or old.payload != value:
                raise CoreConflict("candidate_validation_identity_conflict")
            return identity
        _parent(db, workspace, origin, run_id, active=True, owner=owner, fence=fence)
        db.add(
            CandidateValidationRow(
                id=identity,
                candidate_id=native.id,
                revision=assessment.revision,
                owner=owner,
                fence=fence,
                native_sha256=payload.candidate_sha256,
                text=assessment.text,
                payload=value,
                payload_sha256=digest,
            )
        )
        return identity


def bind_validation_policy(workspace, run, revision):
    """Declare checks before generation; no budget, retry or publication grant."""
    if revision == "legacy":
        return
    with transaction() as db:
        _parent(db, workspace, "conversation", run.id, active=True, owner=run.owner, fence=run.fence)
        old = db.get(RunValidationPolicyRow, run.id)
        if old is not None:
            if (old.revision, old.owner, old.fence) != (revision, run.owner, run.fence):
                raise CoreConflict("run_validation_policy_conflict")
            return
        db.add(
            RunValidationPolicyRow(
                conversation_run_id=run.id, revision=revision, owner=run.owner, fence=run.fence
            )
        )


def mount(app, principal):
    @app.get("/v1/native-candidates/{origin}/{run_id}", response_model=NativeCandidateReadback)
    def candidate(origin: Origin, run_id: UUID, workspace=Depends(principal)):
        return read_native_candidate(workspace, origin, run_id)
