"""Internal orchestration only: intent context and documentary authority stay typed.

There is no default generator, provider dispatch, prompt or production admission.
The explicit byte ceiling bounds local synthetic generation inputs only; complete
provider serialization/token accounting remains deferred and must gate real use.
"""

import json
from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import UUID

from pydantic import SerializeAsAny

from citeweave.answering import REFUSAL, validate_citations
from citeweave.catalog import fingerprint
from citeweave.conversation_contract import (
    CoreConflict,
    DocumentaryResult,
    DocumentaryTrace,
    DurableDTO,
    HistoryRelation,
    RunView,
    Scope,
    SourceRef,
    StateEntry,
    StateSnapshot,
)
from citeweave.conversation_history import HistoryQuery, HistorySelection
from citeweave.conversation_interpretation import (
    InterpretationDraft,
    InterpretationInput,
    InterpretationResult,
    LexicalInterpretationResult,
    clarification_recovery_enabled,
    interpret,
)
from citeweave.query_evidence import EvidencePack, StructuralSnapshot
from citeweave.schemas import Answer, Citation
from citeweave.trace import bounded_stage


class IntentHistory(DurableDTO):
    authority: Literal["contextual_intent_not_evidence"] = "contextual_intent_not_evidence"
    source: SourceRef
    original_question: str
    relations: tuple[HistoryRelation, ...]


class CurrentEvidence(DurableDTO):
    snapshot: StructuralSnapshot
    pack: EvidencePack
    citations: tuple[Citation, ...]


class GenerationContext(DurableDTO):
    run_id: UUID
    original_question: str
    retrieval_query: str
    interpretation: SerializeAsAny[InterpretationResult]
    history: tuple[IntentHistory, ...]
    working_state: tuple[StateEntry, ...]
    evidence: CurrentEvidence


class DocumentaryRetriever(Protocol):
    def retrieve(
        self,
        workspace: UUID,
        scope: Scope,
        query: str,
        *,
        lexical_hint: str | None = None,
        navigation=None,
    ) -> CurrentEvidence: ...


class AnswerGenerator(Protocol):
    def generate(self, context: GenerationContext) -> Answer: ...


def intent_context(context: InterpretationInput, decision: InterpretationResult):
    # Preserve whole selected source groups required by interpreted dependencies.
    # Correction-only sources are checked on commit, but not injected as intent.
    used = {f.source for f in decision.facts if f.source is not None}
    groups = [g for g in context.history.selected if any(s.ref in used for s in g.sources)]
    sources = {s.ref: s for g in groups for s in g.sources}
    history = tuple(
        IntentHistory(source=s.ref, original_question=s.request.question, relations=s.relations)
        for s in sources.values()
    )
    retired = set(decision.delta.deactivate) | {i for v in decision.delta.put for i in v.replaces}
    state_ids = {f.state_item_id for f in decision.facts if f.state_item_id is not None}
    state = tuple(
        e for e in context.history.state_projection if e.item.id in state_ids and e.item.id not in retired
    )
    return history, state


def validate_evidence(workspace: UUID, scope: Scope, material: CurrentEvidence):
    snapshot, pack, citations = material.snapshot, material.pack, material.citations
    from citeweave.evidence_selection import whole_rules_capacity_decision
    from citeweave.settings import settings

    final_token_limit = 2048
    capacity = [d for d in pack.decisions if d.get("reason") == "navigation_pack_capacity_v1"]
    if capacity:
        declaration = whole_rules_capacity_decision()
        unique = [d for d in pack.decisions if d.get("reason") == "explicit_unique_anchor_limit_v1"]
        expected_unique = {k: v for k, v in declaration.items() if k not in {"profile", "parent_expansion"}}
        expected_unique["reason"] = "explicit_unique_anchor_limit_v1"
        anchors = [d for d in pack.decisions if d.get("reason") == "navigation_unique_anchor_selection_v1"]
        if (
            settings().structural_navigation_capacity != "whole-rules-v1"
            or capacity != [declaration]
            or unique != [expected_unique]
            or len(anchors) != 1
            or anchors[0].get("actual_anchor_limit") != 8
            or anchors[0].get("derived_unit_limit") != 12
            or anchors[0].get("actual_anchor_ids") != pack.seed_child_ids
            or len(set(pack.seed_child_ids)) != len(pack.seed_child_ids)
            or len(pack.seed_child_ids) > 8
            or pack.added_chars != 0
            or pack.seed_spans != len(pack.spans)
            or not 0 <= pack.seed_spans <= 64
            or not 0 <= pack.seed_chars <= 3750
            or not 0 <= pack.seed_tokens <= 1024
        ):
            raise CoreConflict("documentary_capacity_profile_invalid")
        final_token_limit = 2304
    bindings = {b.version_id: b for b in snapshot.bindings}
    if (
        snapshot.workspace_id != str(workspace)
        or snapshot.kb_id != str(scope.kb_id)
        or set(bindings) != {str(v) for v in scope.version_ids}
        or len(bindings) != len(snapshot.bindings)
        or not set(snapshot.requested_documents) <= {b.document_id for b in bindings.values()}
    ):
        raise CoreConflict("documentary_scope_conflict")
    if (
        len(pack.spans) != len(citations)
        or len({s.evidence_id for s in pack.spans}) != len(pack.spans)
        or len(pack.spans) > 96
        or pack.serialized_chars != len(pack.prompt_json)
        or len(pack.prompt_json) > 6400
        or not 0 <= pack.serialized_tokens <= final_token_limit
        or pack.evidence_mode != snapshot.evidence_mode
    ):
        raise CoreConflict("documentary_pack_invalid")
    versions = list(dict.fromkeys(s.version_id for s in pack.spans))
    labels = {v: f"S{i}" for i, v in enumerate(versions, 1)}
    for i, (span, citation) in enumerate(zip(pack.spans, citations, strict=True), 1):
        binding = bindings.get(span.version_id)
        source = citation.span
        if (
            not binding
            or span.document_id != binding.document_id
            or span.label != f"E{i}"
            or citation.label != span.label
            or str(citation.evidence_id) != span.evidence_id
            or citation.evidence_id != source.id
            or str(citation.document_version_id) != span.version_id
            or source.scope.revision_id != citation.document_version_id
            or source.scope.workspace_id != workspace
            or source.scope.kb_id != scope.kb_id
            or source.source_sha256 != binding.source_sha256
            or citation.filename != binding.filename
            or citation.content_url != f"/v1/document-versions/{span.version_id}/content"
        ):
            raise CoreConflict("documentary_citation_identity_conflict")
    # Verify the exact evidence text/labels seen by generation; a typed pack alone
    # does not establish correspondence between prompt_json and immutable spans.
    expected = dict(
        sources=[dict(source=labels[v], title=bindings[v].filename, version=v) for v in versions],
        source_gaps=pack.source_coverage.missing,
        evidence=[
            dict(label=c.label, source=labels[str(c.document_version_id)], text=c.span.quote)
            for c in citations
        ],
    )
    if json.loads(pack.prompt_json) != expected:
        raise CoreConflict("documentary_pack_content_conflict")
    selected = list(dict.fromkeys(s.document_id for s in pack.spans))
    coverage = pack.source_coverage
    if (
        coverage.selected != selected
        or not set(coverage.requested + coverage.eligible) <= {b.document_id for b in bindings.values()}
        or coverage.missing != [d for d in coverage.requested if d not in selected]
        or coverage.coverage_unmet
        != (bool(coverage.missing) or pack.evidence_mode == "compare" and len(selected) < 2)
    ):
        raise CoreConflict("documentary_coverage_conflict")


def assemble(workspace, run_id, context, decision, evidence, *, max_input_bytes):
    from citeweave.retrieval_planning import actual_retrieval_query

    if decision.mode == "CLARIFY" or not decision.selected_query:
        raise CoreConflict("documentary_query_required")
    validate_evidence(workspace, context.request.scope, evidence)
    history, state = intent_context(context, decision)
    assembled = GenerationContext(
        run_id=run_id,
        original_question=context.request.question,
        retrieval_query=actual_retrieval_query(decision, evidence.pack),
        interpretation=decision,
        history=history,
        working_state=state,
        evidence=evidence,
    )
    from citeweave.generation_context import generation_user_content, record_context_budget

    # Citation geometry and audit lineage are validated above and retained durably;
    # they are not provider input. The runtime separately checks the FULL request,
    # including system instructions, framing and pinned tokenizer, before dispatch.
    user_bytes = len(generation_user_content(assembled).encode("utf-8"))
    record_context_budget(
        stage="assembly",
        internal_dto_bytes=len(assembled.model_dump_json().encode("utf-8")),
        generation_user_bytes=user_bytes,
        evidence_bytes=len(evidence.pack.prompt_json.encode("utf-8")),
        limit_bytes=max_input_bytes,
        accepted=0 < max_input_bytes >= user_bytes,
    )
    if max_input_bytes <= 0 or user_bytes > max_input_bytes:
        raise CoreConflict("conversation_context_overflow")
    return assembled


def make_result(context: GenerationContext, answer: Answer) -> DocumentaryResult:
    from citeweave.refusal_protocol import recognized_refusal
    from citeweave.settings import settings

    answer = Answer.model_validate(answer.model_dump(mode="json"))
    if answer.run_id != context.run_id or not 0 < len(answer.text) <= 8192:
        raise CoreConflict("documentary_answer_identity_conflict")
    citations = validate_citations(answer.text, context.evidence.citations)
    if answer.citations != citations:
        raise CoreConflict("documentary_answer_citation_conflict")
    decision = context.interpretation
    return DocumentaryResult(
        kind="evidence_insufficient"
        if (
            recognized_refusal(answer.text)
            if settings().refusal_protocol != "exact-v1"
            else answer.text == REFUSAL
        )
        else "documentary_answer",
        text=answer.text,
        answer=answer,
        snapshot=context.evidence.snapshot,
        evidence_pack=context.evidence.pack,
        trace=DocumentaryTrace(
            original_question=context.original_question,
            proposed_rewrite=decision.proposed_rewrite,
            selected_query=context.retrieval_query,
            interpretation_mode=decision.mode,
            interpretation_identity=fingerprint(decision.model_dump(mode="json")),
            history_sources=tuple(h.source for h in context.history),
            state_item_ids=tuple(e.item.id for e in context.working_state),
            scope=decision.scope,
            evidence_identity=fingerprint(context.evidence.pack.model_dump(mode="json")),
        ),
    )


def produce(
    workspace: UUID,
    run_id: UUID,
    context: InterpretationInput,
    *,
    draft: InterpretationDraft | None = None,
    retriever: DocumentaryRetriever,
    generator: AnswerGenerator,
    max_input_bytes: int,
    clarification_profile="strict-v1",
):
    """Pure orchestration seam. Supplied DTO fixtures do not prove PG authority."""
    from citeweave.operational_trace import operational_stage

    recover_clarification = clarification_recovery_enabled(clarification_profile)
    with operational_stage("interpretation"):
        decision = interpret(context, draft=draft)
    if decision.mode == "CLARIFY":
        # No documentary generation request exists in this branch. Preserve the
        # complete internal decision for audit; bound the actual control result
        # rather than advisory navigation metadata under the explicit candidate.
        measured = (
            decision.control_result
            if recover_clarification or clarification_profile == "control-payload-v1"
            else decision
        )
        if measured is None:
            raise CoreConflict("clarification_result_missing")
        if max_input_bytes <= 0 or len(measured.model_dump_json().encode("utf-8")) > max_input_bytes:
            raise CoreConflict("conversation_context_overflow")
        return decision.control_result, decision
    with operational_stage("retrieval"):
        query = decision.selected_query
        if query is None:
            raise CoreConflict("documentary_query_required")
        from citeweave.conversation_interpretation import NavigationInterpretationResult

        if isinstance(decision, NavigationInterpretationResult):
            evidence = retriever.retrieve(
                workspace,
                context.request.scope,
                query,
                lexical_hint=decision.lexical_hint,
                navigation=decision.navigation,
            )
        elif isinstance(decision, LexicalInterpretationResult):
            evidence = retriever.retrieve(
                workspace, context.request.scope, query, lexical_hint=decision.lexical_hint
            )
        else:
            evidence = retriever.retrieve(workspace, context.request.scope, query)
    with operational_stage("validation"):
        # Detach mutable adapter objects before exposing a copy to generation.
        evidence = CurrentEvidence.model_validate(evidence.model_dump(mode="json"))
        assembled = assemble(workspace, run_id, context, decision, evidence, max_input_bytes=max_input_bytes)
    if evidence.citations:
        with operational_stage("generation"):
            answer = generator.generate(assembled.model_copy(deep=True))
    else:
        answer = Answer(
            run_id=run_id, text=REFUSAL, citations=[], prompt_version="not_invoked", estimated_yuan=0
        )
    with operational_stage("validation"):
        return make_result(assembled, answer), decision


def execute(
    workspace, run: RunView, query: HistoryQuery, *, draft, retriever, generator, max_input_bytes, permit=None
):
    """Admitted Run -> existing history/interpretation -> Evidence -> atomic accept.

    Failure propagates without publication or implicit retries. Existing explicit
    finish/reconciliation owns terminal failure handling and slot fencing.
    """
    from citeweave import conversations as core
    from citeweave.conversation_history_pg import read_history

    request, previous = core.execution_input(workspace, run)
    if query.scope != request.scope or query.expected_head != request.expected_head:
        raise CoreConflict("documentary_history_query_conflict")
    history: HistorySelection = read_history(workspace, run.conversation_id, query, permit=permit)
    context = InterpretationInput(
        conversation_id=run.conversation_id,
        turn_id=run.turn_id,
        request=request,
        previous=previous,
        history=history,
    )
    with bounded_stage((run.deadline - datetime.now(timezone.utc)).total_seconds()):
        result, decision = produce(
            workspace,
            run.id,
            context,
            draft=draft,
            retriever=retriever,
            generator=generator,
            max_input_bytes=max_input_bytes,
        )
    return core.accept(
        workspace,
        run.conversation_id,
        run.turn_id,
        run.id,
        run.owner,
        run.fence,
        result,
        StateSnapshot(source_turn_id=run.turn_id, previous_snapshot_id=run.expected_head),
        delta=decision.delta,
        interpretation=(context, draft),
    )
