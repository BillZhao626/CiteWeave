"""Transactional local reading turns. No Prompt, external provider or paid fallback."""

from __future__ import annotations

from contextlib import contextmanager
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from fastapi import Depends, Header, HTTPException, Query, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, aliased

from citeweave.catalog import authorized_kb, kb_in_workspace
from citeweave.db import transaction
from citeweave.document_profiles import content_hash
from citeweave.domain import KnowledgeBaseRow, VersionRow
from citeweave.domain import ReadingTurnRow as Row
from citeweave.settings import settings

from . import condition_passages, decision_scope, guide, pdf_areas, rationale, revisions, study
from .amounts import matching_ranges
from .approval import assess_sources, attach_byline, proposal_status, status_claims
from .arithmetic import calculate
from .choice import Resolved, resolve_choice
from .compose import BriefPlan, compose, identify_record
from .conditions import recover_condition
from .contract import (
    ConditionLine,
    CoverPreview,
    Excerpt,
    HeaderPreview,
    ReadHistory,
    Reading,
    ReadingCoverage,
    ReadingFocus,
    ReadingLink,
    ReadingScope,
    ReadReceipt,
    ReadRequest,
    ReadResult,
    ReadWindow,
    RevisionFrame,
)
from .covers import covers_enabled, inspect_cover
from .examples import ExampleSet, ReadingExample, originals
from .find_text import (
    FindOpen,
    FindPage,
    FindRequest,
    FindSection,
    FindTogether,
    OpenSection,
    OpenTogether,
    find,
    open_hit,
)
from .focus import NEED_PAIR, returning, route
from .grids import check_grid, frames, grid_window, selected_rows, table_plan
from .guide_comparison import LOCAL_GAP, local
from .guide_context import independent_reading, uncertainty
from .guide_quantities import quantities
from .header_sources import confirm_headers, eligible, headers_enabled, inspect_header
from .highlights import highlights
from .history import PastPage, PastQuery, context_for_replay, reply_context, search_questions
from .history import checked as _checked
from .history import fingerprint as _fingerprint
from .history import previous as _previous
from .history import record as _record
from .meeting import MEETING_TARGETS, meeting_claims, meeting_plan
from .notes import annotated
from .passages import bind_question, measurement
from .proceedings import build_log, proceedings_plan
from .proposals import ProposalList, ProposalPage
from .record_digest import digest as record_digest
from .record_view import record_claims, scope_notice
from .report_index import attach_index
from .revisit import Review, linked_clauses, review, source_request
from .saved_group import GroupChange, SavedGroup, change, saved
from .schedule import derive, schedule_plan
from .sources import (
    Binding,
    Document,
    ProjectionCache,
    _ordinary_word,
    bindings,
    grouped_headers,
    opening_title,
    page_coordinates,
    project,
    references,
    require,
    resolve,
    resolved_blocks,
    whole_paragraphs,
    window,
)
from .study_contract import StudyBasis, StudyChoice, StudyFrame, StudyMatch, StudyRecords
from .submissions import (
    build_submissions,
    cited_proposals,
    common_focus,
    continues_attribute,
    detailed_proposals,
    proposal_claims,
    proposal_plan,
    short_topic,
)
from .topics import ProposalTopics, discover

PATH = "/v1/knowledge-bases/{kb_id}/readings"


@contextmanager
def guarded():
    try:
        with transaction() as db:
            yield db
    except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
        # Neither an excerpt from a restricted file nor a local path belongs
        # in the HTTP error. The transaction has already rolled back.
        raise HTTPException(409, "reading_identity_invalid") from exc


def _same_document(db: Session, kb: UUID, request: ReadRequest, prior: Reading | None) -> bool:
    """Permit comparing a previously shown digest only inside the same document."""
    if not prior or not guide.version_request(request, prior) or prior.kb_id != kb:
        return False
    previous = prior.documents[0].source
    selected = aliased(VersionRow)
    return bool(
        db.scalar(
            select(VersionRow.id)
            .join(selected, selected.document_id == VersionRow.document_id)
            .where(
                VersionRow.id == previous.version_id,
                VersionRow.kb_id == kb,
                VersionRow.status == "READY",
                VersionRow.source_sha256 == previous.source_sha256,
                VersionRow.sequence == previous.sequence,
                selected.id == request.version_ids[0],
                selected.status == "READY",
                selected.kb_id == kb,
            )
        )
    )


def _tables(
    db: Session, bound: tuple[Binding, ...], docs: tuple[Document, ...], question: str, enabled: bool
):
    # Only a requested comparison can reopen the authenticated native table.
    if not enabled or len(bound) != 1 or len(docs) != 1 or not quantities(question):
        return ()
    binding = bound[0]
    doc = docs[0]
    if (
        binding.source.version_id != doc.source.version_id
        or doc.source.format != "DOCX"
        or doc.source.kind != "UNCLASSIFIED"
        or not any(u.table for u in doc.units)
    ):
        return ()
    return grouped_headers(db, binding, doc)


def _topic_before_identity(
    db: Session, workspace: UUID, kb: UUID, request: ReadRequest, prior: Reading | None
) -> Reading | None:
    from .guide_scopes import check_only, resumable

    if not prior or not check_only(request, prior):
        return None
    before = context_for_replay(db, workspace, kb, prior.request)
    return before if resumable(request, prior, before) else None


def _complete_contribution(
    db: Session,
    workspace: UUID,
    kb: UUID,
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
):
    from .guide_contributions import supplement

    if not prior or not supplement(request, prior):
        return None
    active = context_for_replay(db, workspace, kb, prior.request)
    return guide.complete_contribution(docs, request, turn, prior, active) if active else None


def _hydrate(db: Session, workspace: UUID, row: Row, cache: ProjectionCache | None = None) -> ReadResult:
    val = _checked(row)
    context = (
        context_for_replay(db, workspace, row.kb_id, val.request)
        if val.request.reply_to
        or val.condition_check
        or val.focus.target in {"originals", "rationale", "section-guide-v1"}
        or val.schedule
        or val.focus.target in MEETING_TARGETS
        else None
    )
    current = bindings(db, workspace, row.kb_id, val.request.version_ids)
    if any(b.source.review_pages for b in current) or any(d.source.review_pages for d in val.documents):
        pdf_areas.verified(val, current)
        return ReadResult(reading=val, excerpts=())
    prepared: dict[UUID, Document] = {}
    checked = confirm_headers(
        db,
        current,
        val.request.header_checks,
        cache,
        prepared=prepared,
    )

    def load(b: Binding, *, with_markers: bool = False) -> Document:
        if doc := prepared.get(b.source.version_id):
            return doc
        if with_markers:
            return project(db, b, cache, with_markers=True)
        return project(db, b, cache)

    bound = tuple(b for b in checked if b.source.version_id in val.effective_ids)
    for brief, b in zip(val.documents, bound, strict=True):
        _unchanged(brief.source, b)
        if brief.grid:
            check_grid(project(db, b), brief.grid, val.references)
    if val.request.revision_columns:
        revisions.verify(val, load(bound[0]))
    if val.request.study:
        study.verify(db, bound, tuple(load(b) for b in bound), val)
    if any(d.agenda_sections for d in val.documents):
        material = tuple(load(b) for b in bound)
        agenda_plan = compose(material, val.focus, "", question=val.request.question)
        attach_index(agenda_plan, material, val.focus, with_examples=bool(val.documents[0].agenda_examples))
        require(
            agenda_plan.wanted == {(r.version_id, r.ordinal): r.label for r in val.references}
            and agenda_plan.documents[0].chapters == val.documents[0].chapters
            and agenda_plan.documents[0].agenda_sections == val.documents[0].agenda_sections
            and agenda_plan.documents[0].agenda_examples
            == tuple(p.model_copy(update={"note": None}) for p in val.documents[0].agenda_examples),
            "reading_agenda_changed",
        )
    if val.request.reply_to and context:
        _verify_context(context, checked)
    if val.condition_check:
        from .conditions import linked

        require(linked(context, val), "reading_condition_changed")
    if val.focus.target == "section-guide-v1":
        originals = tuple(load(b).with_paragraphs() for b in bound)
        restored_guide = (
            guide.follow_comparison(originals, val.request, val.id, context)
            if val.guide_revision == "comparison-context-v1"
            else guide.author_comparison(originals, val.request, val.id, context)
            if val.guide_revision == "author-comparison-v1"
            else guide.within_document(originals, val.request, val.id, context)
            if val.guide_revision == "within-document-v1"
            else guide.option_check(originals, val.request, val.id)
            if val.guide_revision == "option-check-v1"
            else guide.cover_list(originals, val.request, val.id)
            if val.guide_revision == "cover-list-v1"
            else _complete_contribution(db, workspace, row.kb_id, originals, val.request, val.id, context)
            if val.guide_revision == "contributions-reply-v1"
            else guide.contributions(
                originals, val.request, val.id, context, direct=val.guide_revision == "contributions-v2"
            )
            if val.guide_revision in ("contributions-v1", "contributions-v2")
            else guide.scoped(
                originals,
                val.request,
                val.id,
                context,
                legacy_choices=val.guide_revision == "scopes-v4",
                sources=val.guide_revision in ("sources-v6", "topic-return-v1"),
                legacy_continuation=val.guide_revision == "sources-v6",
                resume=_topic_before_identity(db, workspace, row.kb_id, val.request, context)
                if val.guide_revision in ("sources-v6", "topic-return-v1")
                else None,
            )
            if val.guide_revision in ("scopes-v4", "scopes-v5", "sources-v6", "topic-return-v1")
            else guide.build(
                originals,
                val.request,
                val.id,
                context,
                same_document=_same_document(db, row.kb_id, val.request, context),
                resolve_relations=val.guide_revision in ("relations-v2", "questions-v3"),
                questions=val.guide_revision == "questions-v3",
                tables=_tables(
                    db, bound, originals, val.request.question, val.guide_revision == "questions-v3"
                ),
            )
        )
        if not restored_guide:
            raise ValueError("reading_guide_lost")
        view, selection = restored_guide
        require(
            view == val.focus
            and selection.documents == val.documents
            and selection.wanted == {(r.version_id, r.ordinal): r.label for r in val.references}
            and selection.trace_answer == val.trace_answer
            and (selection.title, selection.guidance, selection.suggestions)
            == (val.title, val.guidance, val.suggestions),
            "reading_guide_changed",
        )
    if val.focus.target == "originals":
        proof = review(val.request, val.id, context, evidence_roles=True)
        if not isinstance(proof, Review):
            raise ValueError("reading_source_review_changed")
        proof.verify(tuple(load(b, with_markers=True) for b in bound), val)
    if val.focus.target == "rationale":
        why = rationale.select_proposals(val.request, val.id, context)
        if not isinstance(why, rationale.Selected) or why.scope.choice != val.choice:
            raise ValueError("reading_rationale_changed")
        _verify_context(why.parent, checked)
        # An absent review belongs to the earlier reader. Reopening a record
        # must never change its meaning when the write policy changes.
        expected = rationale.rationale_plan(
            why, tuple(load(b, with_markers=True) for b in bound), scoped=val.rationale_review is not None
        )
        if not expected:
            raise ValueError("reading_rationale_changed")
        topic, answer = expected
        require(
            topic == val.focus
            and answer.documents == val.documents
            and answer.wanted == {(r.version_id, r.ordinal): r.label for r in val.references}
            and (answer.title, answer.guidance, answer.suggestions)
            == (val.title, val.guidance, val.suggestions),
            "reading_rationale_changed",
        )
    if val.focus.target == "adoption":
        sources = tuple(load(b) for b in bound)
        renewed = assess_sources(sources, val.id)
        if not renewed:
            raise ValueError("reading_status_lost")
        checked_focus, check_plan = renewed
        require(
            checked_focus == val.focus
            and check_plan.documents == val.documents
            and check_plan.wanted == {(r.version_id, r.ordinal): r.label for r in val.references}
            and (check_plan.title, check_plan.guidance, check_plan.suggestions)
            == (val.title, val.guidance, val.suggestions),
            "reading_status_changed",
        )
    if val.focus.target == "submissions":
        proposals = tuple(load(b, with_markers=True) for b in bound)
        if val.focus.origin == "matched":
            require(common_focus(proposals, val.id) == val.focus, "reading_comparison_changed")
        expected_plan = build_submissions(
            proposals,
            val.focus,
            headings=any(p.proposal_heading for d in val.documents for p in d.points),
            openings=any(
                p.proposal_heading and p.proposal_heading.is_opening for d in val.documents for p in d.points
            ),
            retain_empty=not any(d.points for d in val.documents),
            declarations=any(d.declaration for d in val.documents),
        )
        expected_docs = tuple(
            d.model_copy(update={"points": tuple(p.model_copy(update={"note": None}) for p in d.points)})
            for d in val.documents
        )
        require(
            expected_plan
            and expected_plan.documents == expected_docs
            and expected_plan.wanted == {(r.version_id, r.ordinal): r.label for r in val.references}
            and (expected_plan.title, expected_plan.guidance, expected_plan.suggestions)
            == (val.title, val.guidance, val.suggestions),
            "reading_submission_changed",
        )
    if val.focus.target == "proceedings":
        docs = tuple(load(b) for b in bound)
        restored = build_log(docs, val.focus, val.request.question)
        require(restored is not None, "reading_report_lost")
        if restored is None:
            raise ValueError("reading_report_lost")
        structural = tuple(
            d.model_copy(update={"points": tuple(p.model_copy(update={"note": None}) for p in d.points)})
            for d in val.documents
        )
        require(
            restored.wanted == {(r.version_id, r.ordinal): r.label for r in val.references}
            and restored.documents == structural
            and (restored.title, restored.guidance, restored.suggestions)
            == (val.title, val.guidance, val.suggestions),
            "reading_report_changed",
        )
    if val.schedule or val.focus.target in MEETING_TARGETS:
        # Recheck the exact parent, selector and complete proof group. A
        # partial list with a valid digest would not rule out an exception.
        prior = context
        scope = resolve_choice(
            tuple(b.source for b in checked),
            val.request,
            val.id,
            prior,
            openings=lambda: tuple(opening_title(db, b) for b in checked),
            ordered=bool(val.choice and val.choice.ordered),
        )
        require(not scope.issue and scope.choice == val.choice, "reading_history_invalid")
    if val.schedule or val.meeting_revision:
        docs = tuple(load(b) for b in bound)
        context = None if scope.choice and scope.choice.repeated else prior
        pair = (
            schedule_plan(docs, scope.request, val.id, context)
            if val.schedule
            else meeting_plan(
                docs,
                scope.request,
                val.id,
                context,
                allow_agenda=val.meeting_revision in {"agenda-v1", "agenda-v2", "agenda-v3"},
                allow_records=val.meeting_revision in {"agenda-v2", "agenda-v3"},
                grouped=val.meeting_revision == "agenda-v3",
            )
        )
        if pair is None:
            raise ValueError("reading_schedule_lost" if val.schedule else "reading_meeting_lost")
        focus, plan = pair
        if scope.choice and scope.choice.record_number:
            identify_record(plan, docs[0])
        require(
            focus == val.focus
            and (
                plan.schedule_query == val.schedule.query
                if val.schedule
                else (
                    plan.documents == val.documents
                    and (plan.title, plan.guidance, plan.suggestions)
                    == (val.title, val.guidance, val.suggestions)
                )
            )
            and plan.wanted == {(r.version_id, r.ordinal): r.label for r in val.references},
            "reading_history_invalid",
        )
    lines = _condition_lines(db, workspace, bound, val, cache, context)
    return ReadResult(reading=val, excerpts=resolve(db, bound, val.references), condition_lines=lines)


def _unchanged(source, b: Binding):
    require(
        all(
            getattr(b.source, k) == getattr(source, k)
            for k in (
                "version_id",
                "filename",
                "sequence",
                "source_sha256",
                "canonical_sha256",
                "kind",
                "publisher",
                "version_label",
                "catalogue_status",
                "format",
            )
        ),
        "reading_version_changed",
    )


def _existing(db, workspace, kb, key, fp, cache=None):
    row = db.scalar(select(Row).where(Row.workspace_id == workspace, Row.key == key))
    if row is None:
        return None
    require(row.kb_id == kb and row.fingerprint == fp, "reading_key_conflict")
    return _hydrate(db, workspace, row, cache)


def _reply_for_write(db: Session, workspace: UUID, kb: UUID, request: ReadRequest) -> Reading:
    anchor = reply_context(db, workspace, kb, request)
    if request.header_checks:
        group = saved(db, workspace, kb, anchor.thread_id)
        require(not group.revision or group.checks == request.header_checks, "reading_reply_group_changed")
    return anchor


def _verify_context(context: Reading, initial: tuple[Binding, ...]) -> None:
    by_id = {b.source.version_id: b for b in initial}
    for doc in context.documents:
        _unchanged(doc.source, by_id[doc.source.version_id])


def _return_to(db: Session, workspace: UUID, kb: UUID, request: ReadRequest, prior: Reading | None):
    if not request.thread_id or not returning(request.question):
        return None
    # One ordered chain per thread. A return is bound to the exact visible
    # versions. A later explicit clear fences previous topics in that scope.
    scope = set(request.version_ids)
    if request.reply_to:
        return prior if prior and set(prior.effective_ids) == scope else None
    q = (
        select(Row)
        .where(Row.workspace_id == workspace, Row.kb_id == kb, Row.thread_id == request.thread_id)
        .order_by(Row.created_at.desc(), Row.id.desc())
    )
    for row in db.scalars(q.execution_options(yield_per=10)):
        historical = _checked(row)
        versions = set(historical.effective_ids)
        if historical.focus.origin == "cleared" and versions & scope:
            return None
        if versions == scope and historical.focus.purpose != "clarify":
            return historical if historical.focus.terms or selected_rows(historical) else None
    return None


def _reviewed_task(
    db, workspace: UUID, kb: UUID, request: ReadRequest, prior: Reading | None
) -> Reading | None:
    """A whole-answer source check can preserve one signed comparison.

    Follow exactly the reviewed task, even when the review was explicitly
    addressed to an earlier answer. This never changes the transaction head.
    """
    cfg = settings()
    if (
        not cfg.reading_linked_followups_enabled
        or not cfg.reading_proposals_enabled
        or not cfg.reading_proposal_scope_enabled
        or not prior
        or prior.focus.target != "originals"
        or not prior.request.context_id
        or prior.focus.turn_id != prior.request.context_id
        or request.context_id != prior.id
        or request.thread_id != prior.thread_id
        or prior.request.version_ids != request.version_ids
        or prior.request.header_checks != request.header_checks
        or source_request(prior.request.question) != ""
        or not cited_proposals(prior)
    ):
        return None
    parent = context_for_replay(db, workspace, kb, prior.request)
    if not parent:
        return None
    if (
        parent.thread_id != prior.thread_id
        or parent.effective_ids != prior.effective_ids
        or parent.focus.purpose != "compare"
        or parent.focus.target not in {None, "submissions"}
        # A checked note can replace a literal quotation in the visible comparison.
        # The source read above must still contain the complete quoted positions.
        or (parent.focus.target == "submissions" and proposal_claims(parent) != parent.claims)
        or not (
            continues_attribute(request, parent, cfg.reading_term_aliases)
            or short_topic(request, parent, cfg.reading_term_aliases)
        )
    ):
        return None
    proof = review(prior.request, prior.id, parent, evidence_roles=True)
    if not isinstance(proof, Review):
        return None
    proof.verify_receipt(prior)
    return parent


def _choose_sources(
    db,
    initial: tuple[Binding, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    edition: bool = False,
) -> Resolved:
    """Use one interpretation of the checked file set for discovery and submission."""
    return resolve_choice(
        tuple(b.source for b in initial),
        request,
        turn,
        prior,
        openings=lambda: tuple(opening_title(db, b) for b in initial),
        ordered=settings().reading_recorded_agenda_enabled,
        deictic=settings().reading_section_guides_enabled and settings().reading_linked_followups_enabled,
        edition=edition,
        explicit_proposals=settings().reading_proposals_enabled and settings().reading_proposal_scope_enabled,
        continue_attribute=settings().reading_proposals_enabled
        and (
            continues_attribute(request, prior, settings().reading_term_aliases)
            or (
                settings().reading_proposal_scope_enabled
                and bool(short_topic(request, prior, settings().reading_term_aliases))
            )
        ),
        publisher_aliases=settings().reading_publisher_aliases
        if settings().reading_proceedings_enabled
        else None,
    )


def _lock_head(
    db: Session,
    workspace: UUID,
    kb: UUID,
    request: ReadRequest,
    key: str,
    fp: str,
    head: Reading | None,
    prior: Reading | None,
    cache: ProjectionCache | None,
) -> ReadResult | None:
    # Serialize the same idempotency key across KBs and writers; a second
    # unique constraint fences two different keys for the same parent.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"), {"k": f"cw-brief:{workspace}:{key}"}
    )
    authorized_kb(db, kb, workspace, lock=True)
    existing = _existing(db, workspace, kb, key, fp, cache)
    if existing:
        return existing
    require(
        _previous(db, workspace, kb, request) == head
        and (not request.reply_to or _reply_for_write(db, workspace, kb, request) == prior),
        "reading_stale_head",
    )
    return None


def _publish(
    db: Session,
    workspace: UUID,
    key: str,
    fp: str,
    value: Reading,
    excerpts: tuple[Excerpt, ...],
    lines: tuple[ConditionLine, ...],
) -> ReadResult:
    turn, kb, request = value.id, value.kb_id, value.request
    payload = value.model_dump(mode="json")
    # Keep the previous stored shape for legacy plans. A v2 turn still
    # needs a v2-capable reader, even with new v2 writes disabled.
    if value.focus.minutes_view is None:
        payload["focus"].pop("minutes_view", None)
    if value.choice and not value.choice.ordered:
        payload["choice"].pop("ordered", None)
    db.add(
        Row(
            id=turn,
            thread_id=value.thread_id,
            parent_id=request.expected_head,
            workspace_id=workspace,
            kb_id=kb,
            key=key,
            fingerprint=fp,
            created_at=value.created_at,
            payload=payload,
            digest=content_hash(payload),
        )
    )
    db.flush()
    stored = _checked(_record(db, workspace, kb, turn))
    require(stored == value, "reading_history_invalid")
    return ReadResult(reading=stored, excerpts=excerpts, condition_lines=lines)


def start_page_record(db: Session, workspace: UUID, kb: UUID, question: str, source: Binding) -> Reading:
    """Create one leg inside a locked, idempotent research operation. Never attach to an old thread."""
    request = ReadRequest(version_ids=(source.source.version_id,), question=question)
    value = pdf_areas.begin(request, (source,), kb, uuid4(), db.scalar(select(func.clock_timestamp())))
    # Retry is fenced by the parent operation. Do not reuse another
    # reading merely because it asked the same question about the file.
    return _publish(db, workspace, str(uuid4()), _fingerprint(kb, request), value, (), ()).reading


def _condition_lines(
    db: Session,
    workspace: UUID,
    bound: tuple[Binding, ...],
    value: Reading,
    cache: ProjectionCache | None,
    context: Reading | None = None,
) -> tuple[ConditionLine, ...]:
    if not (value.condition_passages and value.condition_passages.review):
        return condition_passages.reopen(db, bound, value, cache)
    parent = context or context_for_replay(db, workspace, value.kb_id, value.request)
    if not parent or not (focus := decision_scope.intent(value.request, parent, value.id)):
        raise ValueError("condition_review_parent")
    _verify_context(parent, bound)
    lines = condition_passages.reopen(db, bound, parent, cache)
    require(
        decision_scope.build(parent, value.request, value.id, value.created_at, focus, lines) == value,
        "condition_review_changed",
    )
    return lines


def create(
    workspace: UUID, kb: UUID, request: ReadRequest, key: str, cache: ProjectionCache | None = None
) -> ReadResult:
    fp = _fingerprint(kb, request)
    # No conversation lock or in-flight business run during document reading.
    # The sole visible transition is the final checked insert.
    turn = uuid4()
    with guarded() as db:
        authorized_kb(db, kb, workspace)
        existing = _existing(db, workspace, kb, key, fp, cache)
        if existing:
            return existing
        try:
            head = _previous(db, workspace, kb, request)
        except HTTPException as error:
            # READ COMMITTED may see a successor inserted just after the
            # key lookup. Reauthorize and replay only an exact receipt.
            if error.status_code != 409 or error.detail != "reading_stale_head":
                raise
            authorized_kb(db, kb, workspace)
            existing = _existing(db, workspace, kb, key, fp, cache)
            if existing is None:
                raise
            return existing
        prior = head
        if request.reply_to:
            require(
                settings().reading_explicit_replies_enabled and settings().reading_linked_followups_enabled,
                "reading_reply_disabled",
            )
            prior = _reply_for_write(db, workspace, kb, request)
        require(not request.header_checks or headers_enabled(), "reading_headers_disabled")
        require(
            not request.revision_columns or settings().reading_revision_links_enabled,
            "reading_revision_disabled",
        )
        require(not request.study or settings().reading_study_comparisons_enabled, "study_disabled")
        require(
            not (request.study and request.study.basis) or settings().reading_study_basis_enabled,
            "study_basis_disabled",
        )
        require(
            not (request.study and request.study.aligned) or settings().reading_matched_differences_enabled,
            "study_matches_disabled",
        )
        raw = bindings(db, workspace, kb, request.version_ids)
        if any(b.source.review_pages for b in raw):
            require(
                settings().reading_research_enabled and settings().reading_pdf_areas_enabled,
                "pdf_area_disabled",
            )
            if existing := _lock_head(db, workspace, kb, request, key, fp, head, prior, cache):
                return existing
            final = bindings(db, workspace, kb, request.version_ids)
            require(raw == final, "reading_version_changed")
            value = pdf_areas.begin(request, final, kb, turn, db.scalar(select(func.clock_timestamp())))
            return _publish(db, workspace, key, fp, value, (), ())
        prepared: dict[UUID, Document] = {}
        initial = confirm_headers(db, raw, request.header_checks, cache, prepared=prepared)
        if request.reply_to and prior:
            _verify_context(prior, initial)
        explicit_table = bool(request.study or request.revision_columns)
        followups = settings().reading_linked_followups_enabled and not explicit_table
        roles = followups and settings().reading_evidence_roles_enabled
        proof = review(request, turn, prior, evidence_roles=roles) if followups else None
        why = (
            rationale.select_proposals(request, turn, prior)
            if followups
            and proof is None
            and settings().reading_proposals_enabled
            and settings().reading_proposal_reasons_enabled
            else None
        )
        task = None
        related = False
        if explicit_table:
            scope = Resolved(request)
        elif isinstance(why, rationale.Selected):
            _verify_context(why.parent, initial)
            scope = why.scope
        elif why is not None:
            scope = why
        elif isinstance(proof, Review):
            for doc in proof.plan.documents:
                _unchanged(
                    doc.source, next(b for b in initial if b.source.version_id == doc.source.version_id)
                )
            scope = proof.scope
        elif proof is not None:
            scope = proof
        else:
            task = _reviewed_task(db, workspace, kb, request, prior)
            if task:
                _verify_context(task, initial)
            related = bool(
                settings().reading_section_guides_enabled
                and followups
                and not task
                and _same_document(db, kb, request, prior)
            )
            scope = _choose_sources(db, initial, request, turn, task or prior, edition=related)
        # "Use this report" can be resolved by a new checked report, never by
        # guessing which edition a user named. Preserve the old clarification
        # unless the complete document-to-register check succeeds.
        confirmed = None
        if (
            scope.issue
            and scope.choice
            and scope.choice.state == "unclear"
            and not (proof or why or task)
            and followups
            and settings().reading_section_guides_enabled
            and settings().reading_question_guides_enabled
            and settings().reading_scoped_guides_enabled
            and settings().reading_source_roles_enabled
            and settings().reading_contribution_trace_enabled
        ):
            from .guide_contributions import selected_report

            if selected_report(request, prior):
                originals = tuple(
                    (
                        prepared.get(b.source.version_id) or project(db, b, cache, with_markers=False)
                    ).with_paragraphs()
                    for b in initial
                )
                confirmation = guide.contributions(originals, request, turn, prior, direct=True)
                if (
                    confirmation
                    and confirmation[0].purpose == "status"
                    and confirmation[0].origin == "continued"
                ):
                    confirmed = confirmation
                    prepared.update({d.source.version_id: d for d in originals})
                    scope = Resolved(request)
        query = scope.request
        earlier = None if scope.issue or explicit_table else _return_to(db, workspace, kb, query, prior)
        # Only an unqualified follow-up on the same ordered editions can
        # reuse an earlier, already bounded view. No new candidate search.
        if (
            followups
            and settings().reading_decision_scope_enabled
            and settings().reading_condition_passages_enabled
            and prior is not None
            and query == request
            and not (
                scope.issue or scope.choice or proof or why or task or earlier or returning(request.question)
            )
            and (pending_focus := decision_scope.intent(request, prior, turn))
        ):
            _verify_context(prior, initial)
            if existing := _lock_head(db, workspace, kb, request, key, fp, head, prior, cache):
                return existing
            final = bindings(db, workspace, kb, request.version_ids)
            require(raw == final and initial == final, "reading_version_changed")
            lines = condition_passages.reopen(db, final, prior, cache)
            value = decision_scope.build(
                prior, request, turn, db.scalar(select(func.clock_timestamp())), pending_focus, lines
            )
            return _publish(db, workspace, key, fp, value, (), lines)
        # Make a single verified projection. The existing planner must receive
        # exactly its ordinary view, including its original opaque boundaries.
        # Prepared layouts change how a source is read, never which questions
        # can show conditions. project() checks each version and view separately.
        literal_docs = ()
        if (
            settings().reading_condition_passages_enabled
            and not (prepared or proof or why or task or scope.issue or scope.choice or explicit_table)
            and query == request
        ):
            literal_docs = condition_passages.source_documents(db, initial, request, cache)
            prepared.update({d.source.version_id: _ordinary_word(d) for d in literal_docs})
        docs = tuple(
            prepared.get(b.source.version_id)
            or project(
                db,
                b,
                cache,
                with_markers=isinstance(proof, Review)
                or settings().reading_proposals_enabled
                and b.source.kind == "VENDOR_CONTRIBUTION",
            )
            for b in initial
            if not scope.issue and b.source.version_id in query.version_ids
        )
        guides = (
            settings().reading_section_guides_enabled
            and followups
            and query == request
            and not (scope.issue or scope.choice or task or proof or why)
        )
        questions = guides and settings().reading_question_guides_enabled
        scoped = questions and settings().reading_scoped_guides_enabled
        source_roles = scoped and settings().reading_source_roles_enabled
        before_check = _topic_before_identity(db, workspace, kb, request, prior) if source_roles else None
        with_tables = _tables(db, initial, docs, query.question, questions)
        layouts = study.load(db, initial, docs, request.study) if request.study else {}
    eligible_clauses = frozenset()
    reasons = None
    scoped_reasons = settings().reading_reason_clauses_enabled
    if isinstance(why, rationale.Selected):
        reasons = rationale.rationale_plan(why, docs, scoped=scoped_reasons)
        if reasons is None:
            scope = rationale.unavailable(
                request, turn, "没有核对到唯一署名与对应的建议原段。请打开原文核对。"
            )
            docs = ()
    guide_revision = "questions-v3" if questions else "relations-v2"
    revision_proof = None
    study_proof = None
    if request.study:
        focus, plan, study_proof = study.compare(docs, layouts, request, turn, publishing=True)
    elif request.revision_columns:
        focus, plan, revision_proof = revisions.trace(docs[0], request, turn)
    elif confirmed is not None:
        focus, plan = confirmed
        guide_revision = "contributions-v2"
    elif reasons is not None:
        focus, plan = reasons
    elif isinstance(proof, Review):
        focus, plan = proof.focus, proof.plan
    elif scope.issue:
        focus = ReadingFocus(topic="", terms=(), origin="none", turn_id=None, purpose="clarify")
        title = "核对上轮引用" if proof is not None else "请指定要读的文件"
        if request.reply_to and proof is not None:
            title = "核对所选回答的引用"
        if why is not None:
            title = "请核对要追问的建议"
        plan = BriefPlan(title, scope.issue, (), (), {})
    else:
        context = None if scope.choice and scope.choice.repeated else prior
        focus, issue = route(query, turn, context, earlier, linked=followups)
        paired = (
            questions
            and settings().reading_same_file_enabled
            and settings().reading_comparison_context_enabled
        )
        pause = uncertainty(query, context, turn, focus) if paired and not issue else ""
        if pause:
            focus = ReadingFocus(topic="", terms=(), origin="none", turn_id=None, purpose="clarify")
            lookup = focus, compose(docs, focus, pause)
        else:
            if paired and not issue:
                focus = independent_reading(docs, query, turn, context, focus) or focus
            if guides:
                focus = guide.whole_record(docs, query.question, focus)
            lookup = table_plan(docs, query, turn, context, earlier, focus)
        if lookup is None and settings().reading_schedules_enabled:
            lookup = schedule_plan(docs, query, turn, context)
        if lookup is None and settings().reading_proceedings_enabled:
            lookup = proposal_status(docs, request.question, turn, settings().reading_publisher_aliases)
        if lookup is None and settings().reading_proposals_enabled:
            lookup = proposal_plan(
                docs,
                query,
                turn,
                task if task and task.effective_ids == query.version_ids else context,
                focus,
                settings().reading_term_aliases,
                contrast=scope.contrast,
                headings=settings().reading_proposal_headings_enabled,
                explicit_proposals=settings().reading_proposal_scope_enabled,
                declarations=followups and settings().reading_proposal_reasons_enabled,
                original_request=request,
            )
        if lookup is None and settings().reading_meetings_enabled:
            lookup = meeting_plan(
                docs, query, turn, context, allow_records=settings().reading_recorded_agenda_enabled
            )
        if lookup is None and settings().reading_proceedings_enabled:
            lookup = proceedings_plan(
                docs, query, turn, earlier if returning(query.question) else context, focus, issue
            )
        if lookup is None and guides:
            opened = tuple(d.with_paragraphs() for d in docs)
            if source_roles and settings().reading_contribution_trace_enabled:
                lookup = _complete_contribution(db, workspace, kb, opened, query, turn, context)
                if lookup is not None:
                    guide_revision = "contributions-reply-v1"
                else:
                    lookup = guide.contributions(opened, query, turn, context, direct=True)
                    if lookup is not None:
                        guide_revision = "contributions-v2"
            if lookup is None and source_roles and covers_enabled():
                lookup = guide.cover_list(opened, query, turn)
                if lookup is not None:
                    guide_revision = "cover-list-v1"
            if lookup is None and source_roles:
                lookup = guide.scoped(opened, query, turn, context, sources=True, resume=before_check)
                if lookup is not None:
                    guide_revision = "topic-return-v1" if lookup[0].origin == "returned" else "sources-v6"
            if lookup is None:
                lookup = guide.build(
                    opened,
                    query,
                    turn,
                    context,
                    same_document=related,
                    questions=questions,
                    tables=with_tables,
                )
            if lookup is None and scoped:
                lookup = guide.scoped(opened, query, turn, context)
                if lookup is not None:
                    guide_revision = "scopes-v5"
            if lookup is None and source_roles and covers_enabled():
                lookup = guide.option_check(opened, query, turn)
                if lookup is not None:
                    guide_revision = "option-check-v1"
            if lookup is None and paired:
                lookup = guide.follow_comparison(opened, query, turn, context)
                if lookup is not None:
                    guide_revision = "comparison-context-v1"
            if lookup is not None:
                docs = opened
        if lookup is not None:
            focus, plan = lookup
        else:
            routed = focus
            focus, issue = bind_question(
                docs,
                query,
                turn,
                focus,
                issue,
                active=earlier if returning(query.question) else context,
                prefer_address=roles,
            )
            if followups and not issue:
                eligible_clauses = linked_clauses(context, query, focus)
            comparison = None
            if (
                issue == NEED_PAIR
                and questions
                and settings().reading_same_file_enabled
                and local(opened, query, context)
            ):
                comparison = guide.within_document(opened, query, turn, context)
                if comparison:
                    guide_revision = "within-document-v1"
                elif settings().reading_authored_comparisons_enabled:
                    comparison = guide.author_comparison(opened, query, turn, context)
                    if comparison:
                        guide_revision = "author-comparison-v1"
                if not comparison:
                    issue = LOCAL_GAP
            if comparison:
                docs = opened
                focus, plan = comparison
            else:
                plan = compose(
                    docs,
                    focus,
                    issue,
                    question=query.question,
                    eligible_clauses=eligible_clauses,
                    source_labels=paired,
                )
            if followups and not issue and settings().reading_condition_checks_enabled and query == request:
                restored = recover_condition(
                    docs,
                    query,
                    context,
                    routed,
                    focus,
                    plan,
                    settings().reading_term_aliases,
                    verify_exact=roles,
                )
                if restored is not None:
                    focus, plan = routed, restored
            if not comparison and settings().reading_proceedings_enabled:
                attach_index(plan, docs, focus, with_examples=True)
                attach_byline(plan, docs, focus)
        if scope.choice and scope.choice.record_number:
            identify_record(plan, docs[0])
    with guarded() as db:
        if existing := _lock_head(db, workspace, kb, request, key, fp, head, prior, cache):
            return existing
        require(
            (task is None or _checked(_record(db, workspace, kb, task.id)) == task)
            and (
                before_check is None or _checked(_record(db, workspace, kb, before_check.id)) == before_check
            )
            and (bool(scope.issue) or _return_to(db, workspace, kb, query, prior) == earlier),
            "reading_stale_head",
        )
        final = bindings(db, workspace, kb, request.version_ids)
        require(raw == final, "reading_version_changed")
        require(initial == confirm_headers(db, final, request.header_checks, cache), "reading_header_changed")
        if focus.target == "section-guide-v1" and guide.version_request(request, prior):
            require(related and _same_document(db, kb, request, prior), "reading_edition_changed")
        refs = references(db, docs, plan.wanted)
        excluded = references(db, docs, plan.excluded) if plan.excluded else ()
        for doc, brief in zip(docs, plan.documents, strict=True):
            if brief.grid:
                check_grid(doc, brief.grid, refs)
        excerpts = resolve(db, tuple(b for b in final if b.source.version_id in query.version_ids), refs)
        moment = db.scalar(select(func.clock_timestamp()))
        value = Reading(
            revision=(
                "signed-brief-2"
                if settings().reading_proposal_scope_enabled and detailed_proposals(focus, plan.documents)
                else "document-brief-1"
            ),
            id=turn,
            thread_id=request.thread_id or turn,
            kb_id=kb,
            created_at=moment,
            request=request,
            choice=scope.choice,
            excluded=excluded,
            focus=focus,
            title=plan.title,
            guidance=plan.guidance,
            # The relation and the statements it supports are one invariant.
            # Bind them before validation, including when no annotation runs.
            claims=(
                guide.claims(plan.documents)
                if focus.target == "section-guide-v1"
                else rationale.claims(plan.documents)
                if focus.target == "rationale"
                else ()
            ),
            rationale_review=(
                rationale.review_clauses(plan.documents, excerpts)
                if focus.target == "rationale" and scoped_reasons
                else None
            ),
            meeting_revision=(
                "agenda-v3"
                if focus.minutes_view
                else "agenda-v1"
                if focus.target == "agenda"
                else "assigned-work-v1"
                if focus.target in MEETING_TARGETS
                else None
            ),
            guide_revision=guide_revision if focus.target == "section-guide-v1" else None,
            trace_answer=plan.trace_answer,
            revision_proof=revision_proof,
            study_proof=study_proof,
            documents=plan.documents,
            references=refs,
            suggestions=plan.suggestions,
        )
        if request.study:
            study.verify(db, final, docs, value)
        elif request.revision_columns:
            revisions.verify(value, docs[0])
        elif isinstance(proof, Review):
            value = value.model_copy(update={"claims": proof.claims})
            proof.verify(docs, value)
        elif value.focus.target == "proceedings":
            value = value.model_copy(update={"claims": record_claims(value, excerpts)})
            value = annotated(db, workspace, ReadResult(reading=value, excerpts=excerpts))
            value = value.model_copy(update={"claims": record_claims(value, excerpts)})
            value = value.model_copy(update={"record_digest": record_digest(value, excerpts)})
            if guides and (drafts := guide.draft_titles(value, excerpts)):
                value = value.model_copy(update={"draft_titles": drafts})
            if roles and (notice := scope_notice(value)):
                value = value.model_copy(update={"scope_notice": notice})
        elif value.focus.target == "submissions":
            value = value.model_copy(update={"claims": proposal_claims(value)})
            value = annotated(db, workspace, ReadResult(reading=value, excerpts=excerpts))
            value = value.model_copy(update={"claims": proposal_claims(value)})
        elif value.focus.target == "adoption":
            value = value.model_copy(update={"claims": status_claims(value)})
        elif value.focus.target in MEETING_TARGETS:
            value = value.model_copy(update={"claims": meeting_claims(value, excerpts)})
        elif value.focus.target not in {"rationale", "section-guide-v1"}:
            value = annotated(db, workspace, ReadResult(reading=value, excerpts=excerpts))
            cfg = settings()
            value = highlights(
                value,
                excerpts,
                eligible_clauses=eligible_clauses,
                prior=prior,
                condition_aliases=cfg.reading_term_aliases
                if cfg.reading_condition_checks_enabled and followups
                else None,
            )
            if plan.schedule_query:
                value = value.model_copy(update={"schedule": derive(value, excerpts, plan.schedule_query)})
            elif computed := calculate(value, excerpts):
                value = value.model_copy(update={"calculation": computed})
        lines = ()
        if literal_docs:
            selection, lines = condition_passages.verified(db, final, value, literal_docs, cache)
            if selection:
                value = value.model_copy(update={"condition_passages": selection})
        if (
            settings().reading_quantity_review_enabled
            and not value.condition_passages
            and not (proof or why or task or scope.issue or scope.choice or explicit_table)
            and query == request
        ):
            locations, lines = condition_passages.locations(db, final, value, docs)
            if locations:
                value = value.model_copy(update={"condition_passages": locations})
        return _publish(db, workspace, key, fp, value, excerpts, lines)


def mount(app, principal):
    from .research_api import mount as mount_research

    cache = ProjectionCache()
    mount_research(app, principal, cache)
    preview = BoundedSemaphore(1)

    @app.get("/v1/reading-resume", response_model=ReadingLink | None)
    def reading_resume(response: Response, workspace=Depends(principal)):
        """Find the newest saved head without loading any request, answer, or source text."""
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            child = aliased(Row)
            link = (
                db.execute(
                    select(Row.id, Row.kb_id, KnowledgeBaseRow.name.label("library"), Row.created_at)
                    .join(KnowledgeBaseRow, kb_in_workspace(Row.kb_id, workspace))
                    .where(
                        Row.workspace_id == workspace,
                        ~select(child.id).where(child.parent_id == Row.id).exists(),
                    )
                    .order_by(Row.created_at.desc(), Row.id.desc())
                    .limit(1)
                )
                .mappings()
                .first()
            )
            return ReadingLink.model_validate(link) if link else None

    @app.get("/v1/reading-examples", response_model=list[ReadingExample])
    def reading_examples(collection: ExampleSet = "library", workspace=Depends(principal)):
        """Preview an original fictional collection. No workspace writes."""
        return originals(collection)

    def check_thread(db: Session, workspace: UUID, kb_id: UUID, thread_id: UUID):
        require(headers_enabled(), "reading_headers_disabled")
        authorized_kb(db, kb_id, workspace)
        root = _checked(_record(db, workspace, kb_id, thread_id))
        require(root.thread_id == thread_id and root.request.expected_head is None, "reading_history_invalid")

    @app.get(PATH + "/{thread_id}/group", response_model=SavedGroup)
    def saved_group(kb_id: UUID, thread_id: UUID, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            check_thread(db, workspace, kb_id, thread_id)
            return saved(db, workspace, kb_id, thread_id)

    @app.put(PATH + "/{thread_id}/group", response_model=SavedGroup)
    def change_group(
        kb_id: UUID, thread_id: UUID, body: GroupChange, response: Response, workspace=Depends(principal)
    ):
        response.headers["Cache-Control"] = "no-store"
        if not preview.acquire(blocking=False):
            raise HTTPException(409, "reading_preview_busy")
        try:
            with guarded() as db:
                check_thread(db, workspace, kb_id, thread_id)
                head = _checked(_record(db, workspace, kb_id, body.expected_head))
                require(head.thread_id == thread_id, "reading_stale_head")
                return change(db, workspace, kb_id, thread_id, body, cache)
        finally:
            preview.release()

    @contextmanager
    def preview_openings(kb_id: UUID, body: ReadingScope, workspace: UUID):
        if not preview.acquire(blocking=False):
            raise HTTPException(409, "reading_preview_busy")
        try:
            with guarded() as db:
                db.execute(text("SET TRANSACTION READ ONLY"))
                initial = bindings(db, workspace, kb_id, body.version_ids)
                yield db, initial
                require(
                    initial == bindings(db, workspace, kb_id, body.version_ids), "reading_version_changed"
                )
        finally:
            preview.release()

    @app.post(PATH + "/study-tables", response_model=list[StudyFrame])
    def study_tables(kb_id: UUID, body: ReadingScope, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        require(settings().reading_study_comparisons_enabled, "study_disabled")
        require(len(body.version_ids) <= 2, "study_source_scope")
        with preview_openings(kb_id, body, workspace) as (db, initial):
            require(all(b.source.format == "DOCX" for b in initial), "study_source_scope")
            return study.available(
                db,
                initial,
                tuple(project(db, b, cache) for b in initial),
                basis=settings().reading_study_basis_enabled,
                aligned=settings().reading_matched_differences_enabled,
            )

    @app.post(PATH + "/study-matches", response_model=list[StudyMatch])
    def study_matches(kb_id: UUID, body: StudyRecords, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        require(
            settings().reading_study_comparisons_enabled
            and settings().reading_study_basis_enabled
            and settings().reading_matched_differences_enabled,
            "study_matches_disabled",
        )
        require(body.can_align(), "study_alignment_unconfirmed")
        choice = StudyChoice(
            subject=body.subject,
            baseline=body.baseline,
            basis=StudyBasis(method="basis-v2", conditions=()),
        )
        ids = tuple(dict.fromkeys((body.subject.version_id, body.baseline.version_id)))
        with preview_openings(kb_id, ReadingScope(version_ids=ids), workspace) as (db, initial):
            require(all(b.source.format == "DOCX" for b in initial), "study_source_scope")
            docs = tuple(project(db, b, cache) for b in initial)
            return study.matches(docs, study.load(db, initial, docs, choice), choice)

    @app.post(PATH + "/revision-fields", response_model=list[RevisionFrame])
    def revision_fields(kb_id: UUID, body: ReadingScope, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        require(settings().reading_revision_links_enabled, "reading_revision_disabled")
        require(len(body.version_ids) == 1, "reading_revision_scope")
        with preview_openings(kb_id, body, workspace) as (db, initial):
            require(initial[0].source.format == "XLSX", "reading_revision_scope")
            return revisions.available(project(db, initial[0], cache))

    @app.post(PATH + "/headings", response_model=list[HeaderPreview])
    def inspect_headings(kb_id: UUID, body: ReadingScope, response: Response, workspace=Depends(principal)):
        """Return only the opening evidence of files explicitly chosen for grouping."""
        response.headers["Cache-Control"] = "no-store"
        require(headers_enabled(), "reading_headers_disabled")
        with preview_openings(kb_id, body, workspace) as (db, initial):
            return [
                card
                for b in initial
                if eligible(b)
                and (card := inspect_header(project(db, b, cache, with_markers=True))) is not None
            ]

    @app.post(PATH + "/covers", response_model=list[CoverPreview])
    def inspect_covers(kb_id: UUID, body: ReadingScope, response: Response, workspace=Depends(principal)):
        """Read the requested title fields, without writing a turn or confirming a group."""
        response.headers["Cache-Control"] = "no-store"
        require(covers_enabled(), "reading_headers_disabled")
        with preview_openings(kb_id, body, workspace) as (db, initial):
            return [
                card
                for b in initial
                if eligible(b) and (card := inspect_cover(project(db, b, cache))) is not None
            ]

    @app.post(PATH + "/coverage", response_model=list[ReadingCoverage])
    def inspect_scope(kb_id: UUID, body: ReadingScope, workspace=Depends(principal)):
        # A single speculative reader per service. Never queue it in front
        # of an actual reading, issue a claim, or advance the thread here.
        if not preview.acquire(blocking=False):
            raise HTTPException(409, "reading_preview_busy")
        try:
            with guarded() as db:
                initial = bindings(db, workspace, kb_id, body.version_ids)
                rows = []
                for b in initial:
                    d = project(db, b, cache)
                    rows.append(
                        ReadingCoverage(
                            version_id=d.source.version_id,
                            paragraphs=sum(
                                u.eligible and not u.level and not u.table and bool(u.text.strip())
                                for u in d.units
                            ),
                            headings=d.source.sections,
                            table_blocks=sum(u.eligible and u.table for u in d.units),
                            gaps=d.source.gaps,
                            readable_tables=len(frames(d)),
                        )
                    )
                require(
                    initial == bindings(db, workspace, kb_id, body.version_ids), "reading_version_changed"
                )
                return rows
        finally:
            preview.release()

    @app.post(PATH, response_model=ReadResult)
    def create_reading(
        kb_id: UUID,
        body: ReadRequest,
        idempotency_key: str = Header(min_length=1, max_length=128),
        workspace=Depends(principal),
    ):
        return create(workspace, kb_id, body, idempotency_key, cache)

    @app.post(PATH + "/receipt", response_model=ReadReceipt)
    def check_reading_receipt(
        kb_id: UUID,
        body: ReadRequest,
        response: Response,
        idempotency_key: str = Header(min_length=1, max_length=128),
        workspace=Depends(principal),
    ):
        """Look up this exact submission after a lost response, without appending.

        A missing row means no matching commit was visible at the time of the
        check. The original request may still be running.
        """
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            authorized_kb(db, kb_id, workspace)
            result = _existing(db, workspace, kb_id, idempotency_key, _fingerprint(kb_id, body), cache)
            return ReadReceipt(result=result)

    @app.post(PATH + "/search", response_model=PastPage)
    def search_history(kb_id: UUID, body: PastQuery, response: Response, workspace=Depends(principal)):
        """Find earlier user questions. Keep private search terms out of URLs."""
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            authorized_kb(db, kb_id, workspace)
            return search_questions(db, workspace, kb_id, body)

    @app.get(PATH, response_model=list[ReadHistory])
    def reading_history(
        kb_id: UUID,
        thread_id: UUID | None = None,
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        workspace=Depends(principal),
    ):
        with guarded() as db:
            authorized_kb(db, kb_id, workspace)
            q = select(Row).where(Row.workspace_id == workspace, Row.kb_id == kb_id)
            if thread_id:
                q = q.where(Row.thread_id == thread_id)
            else:
                successor = aliased(Row)
                q = q.where(~select(successor.id).where(successor.parent_id == Row.id).exists())
            data = []
            for row in db.scalars(
                q.order_by(Row.created_at.desc(), Row.id.desc()).limit(limit).offset(offset)
            ):
                val = _checked(row)
                data.append(
                    ReadHistory(
                        id=row.id,
                        thread_id=row.thread_id,
                        parent_id=row.parent_id,
                        question=val.request.question,
                        title=val.title,
                        created_at=row.created_at,
                        source_count=len(val.documents),
                        version_ids=val.request.version_ids if thread_id else None,
                    )
                )
            if not thread_id or not data:
                return data
            # A shortcut is all-or-nothing and scoped to this thread. A
            # replaced or missing version must never silently change the set.
            requested = {vid for item in data for vid in (item.version_ids or ())}
            ready = set(
                db.scalars(
                    select(VersionRow.id).where(
                        VersionRow.kb_id == kb_id, VersionRow.status == "READY", VersionRow.id.in_(requested)
                    )
                )
            )
            return [
                item
                if item.version_ids and ready.issuperset(item.version_ids)
                else item.model_copy(update={"version_ids": None})
                for item in data
            ]

    @app.get(PATH + "/{turn_id}", response_model=ReadResult)
    def open_reading(kb_id: UUID, turn_id: UUID, workspace=Depends(principal)):
        with guarded() as db:
            authorized_kb(db, kb_id, workspace)
            return _hydrate(db, workspace, _record(db, workspace, kb_id, turn_id), cache)

    @app.get(PATH + "/{turn_id}/topics", response_model=ProposalTopics)
    def proposal_topics(kb_id: UUID, turn_id: UUID, response: Response, workspace=Depends(principal)):
        """Find search terms across the exact signed proposals of the current head."""
        response.headers["Cache-Control"] = "no-store"
        require(headers_enabled(), "reading_headers_disabled")
        if not preview.acquire(blocking=False):
            raise HTTPException(409, "reading_preview_busy")
        try:
            with guarded() as db:
                db.execute(text("SET TRANSACTION READ ONLY"))
                authorized_kb(db, kb_id, workspace)
                previous = _checked(_record(db, workspace, kb_id, turn_id))
                ids = previous.effective_ids
                require(
                    len(ids) >= 2
                    and ids == previous.request.version_ids
                    and previous.focus.purpose != "clarify"
                    and all(doc.source.kind == "VENDOR_CONTRIBUTION" for doc in previous.documents),
                    "reading_topic_scope",
                )
                successor = select(Row.id).where(Row.parent_id == turn_id)
                require(not db.scalar(successor), "reading_stale_head")
                raw = bindings(db, workspace, kb_id, ids)
                prepared: dict[UUID, Document] = {}
                bound = confirm_headers(db, raw, previous.request.header_checks, cache, prepared=prepared)
                for doc, item in zip(previous.documents, bound, strict=True):
                    _unchanged(doc.source, item)
                docs = tuple(
                    prepared.get(item.source.version_id) or project(db, item, cache, with_markers=True)
                    for item in bound
                )
                result = discover(
                    docs,
                    previous,
                    lambda request, turn: _choose_sources(db, bound, request, turn, previous),
                    settings().reading_term_aliases,
                    linked=settings().reading_linked_followups_enabled,
                )
                require(raw == bindings(db, workspace, kb_id, ids), "reading_version_changed")
                require(not db.scalar(successor), "reading_stale_head")
                return result
        finally:
            preview.release()

    @contextmanager
    def proposal_list(db: Session, workspace: UUID, kb: UUID, turn: UUID, version: UUID):
        db.execute(text("SET TRANSACTION READ ONLY"))
        authorized_kb(db, kb, workspace)
        reading = _checked(_record(db, workspace, kb, turn))
        if version not in reading.effective_ids or reading.focus.target != "submissions":
            raise HTTPException(404, "reading_match_not_found")
        raw = bindings(db, workspace, kb, (version,))
        prepared: dict[UUID, Document] = {}
        (bound,) = confirm_headers(db, raw, reading.request.header_checks, cache, prepared=prepared)
        source = next(d.source for d in reading.documents if d.source.version_id == version)
        _unchanged(source, bound)
        doc = prepared.get(version) or project(db, bound, cache, with_markers=True)
        yield ProposalList.check(db, reading, bound, doc)
        require(raw == bindings(db, workspace, kb, (version,)), "reading_version_changed")

    @app.get(PATH + "/{turn_id}/proposals/{version_id}", response_model=ProposalPage)
    def list_proposals(
        kb_id: UUID,
        turn_id: UUID,
        version_id: UUID,
        response: Response,
        offset: int = Query(default=0, ge=0),
        workspace=Depends(principal),
    ):
        """Match one signed source against the immutable facets of this turn."""
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db, proposal_list(db, workspace, kb_id, turn_id, version_id) as view:
            return view.page(db, offset)

    @app.get(PATH + "/{turn_id}/proposals/{version_id}/{ordinal}", response_model=ReadWindow)
    def open_proposal(
        kb_id: UUID,
        turn_id: UUID,
        version_id: UUID,
        ordinal: int,
        response: Response,
        center: int | None = Query(default=None, ge=0),
        workspace=Depends(principal),
    ):
        """Resolve just a checked lead or condition, never an answer citation."""
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db, proposal_list(db, workspace, kb_id, turn_id, version_id) as view:
            return view.open(db, ordinal, center)

    @contextmanager
    def search_scope(
        db: Session, workspace: UUID, kb: UUID, turn: UUID, version: UUID | None, *, section: bool
    ):
        authorized_kb(db, kb, workspace)
        reading = _checked(_record(db, workspace, kb, turn))
        ids = reading.effective_ids
        if not ids or version and version not in ids:
            raise HTTPException(404, "reading_match_not_found")
        versions = (version,) if version else ids
        bound = bindings(db, workspace, kb, versions)
        prepared: dict[UUID, Document] = {}
        confirmed = confirm_headers(
            db, bound, reading.request.header_checks, cache, prepared=prepared if section else None
        )
        for binding in confirmed:
            source = next(
                d.source for d in reading.documents if d.source.version_id == binding.source.version_id
            )
            _unchanged(source, binding)
        # Section lookup needs the confirmed byline and automatic numbering.
        # Compare raw durable bindings again before returning either response.
        docs = tuple(
            prepared.get(item.source.version_id) or project(db, item, cache, with_markers=section)
            for item in (confirmed if section else bound)
        )
        yield reading, bound, docs
        require(bound == bindings(db, workspace, kb, versions), "reading_version_changed")

    @app.post(PATH + "/{turn_id}/find", response_model=FindPage)
    def find_in_sources(
        kb_id: UUID,
        turn_id: UUID,
        body: FindRequest | FindTogether | FindSection,
        response: Response,
        workspace=Depends(principal),
    ):
        """Find literal mentions, same-paragraph matches or verified section openings without a write."""
        response.headers["Cache-Control"] = "no-store"
        with (
            guarded() as db,
            search_scope(
                db, workspace, kb_id, turn_id, body.version_id, section=isinstance(body, FindSection)
            ) as (reading, bound, docs),
        ):
            return find(db, reading, bound, docs, body)

    @app.post(PATH + "/{turn_id}/find/open", response_model=ReadWindow)
    def open_text_hit(
        kb_id: UUID,
        turn_id: UUID,
        body: FindOpen | OpenTogether | OpenSection,
        response: Response,
        workspace=Depends(principal),
    ):
        """Recheck all requested spans separately from answer citations."""
        response.headers["Cache-Control"] = "no-store"
        with (
            guarded() as db,
            search_scope(
                db, workspace, kb_id, turn_id, body.location.version_id, section=isinstance(body, OpenSection)
            ) as (reading, (binding,), (doc,)),
        ):
            return open_hit(db, reading, binding, doc, body)

    @app.get(PATH + "/{turn_id}/references/{label}", response_model=ReadWindow)
    def read_reference(
        kb_id: UUID,
        turn_id: UUID,
        label: str,
        center: int | None = Query(default=None, ge=0),
        workspace=Depends(principal),
    ):
        with guarded() as db:
            authorized_kb(db, kb_id, workspace)
            value = _checked(_record(db, workspace, kb_id, turn_id))
            ref = next((r for r in (*value.references, *value.excluded) if r.label == label), None)
            if not ref and value.condition_passages:
                proof = value.condition_passages
                marked = next((r for r in proof.links() if r.label == label), None)
                if marked:
                    bound = bindings(db, workspace, kb_id, value.request.version_ids)
                    for entry, side in zip(value.documents, bound, strict=True):
                        _unchanged(entry.source, side)
                    _condition_lines(db, workspace, bound, value, cache)
                    side = next(b for b in bound if b.source.version_id == marked.version_id)
                    if proof.matched_paragraphs is not None:
                        body = project(db, side, cache).with_paragraphs()
                        return whole_paragraphs(body, window(body, marked, center))
                    rich = project(db, side, cache, with_notation=True)
                    return window(rich, marked, center)
            if not ref:
                raise HTTPException(404, "reading_reference_not_found")
            if value.study_proof:
                # Do not keep one half of a comparison open after the other
                # input lost access. Bind both immutable versions at click time.
                pair = bindings(db, workspace, kb_id, value.request.version_ids)
                for brief, side in zip(value.documents, pair, strict=True):
                    _unchanged(brief.source, side)
                b = next(item for item in pair if item.source.version_id == ref.version_id)
            else:
                (b,) = confirm_headers(
                    db, bindings(db, workspace, kb_id, (ref.version_id,)), value.request.header_checks, cache
                )
                _unchanged(
                    next(d.source for d in value.documents if d.source.version_id == ref.version_id), b
                )
            (block,) = resolved_blocks(db, (b,), (ref,))
            if ref in value.excluded:
                require(
                    measurement("money", block.text)
                    and not matching_ranges(block.text, value.focus.amount_terms, label),
                    "reading_excluded_invalid",
                )
            doc = project(db, b, cache)
            if value.focus.target == "section-guide-v1":
                doc = doc.with_paragraphs()
            if ref.cell and not value.study_proof:
                grid = next(d.grid for d in value.documents if d.source.version_id == ref.version_id)
                if not grid:
                    raise ValueError("reading_orphan_cell")
                return grid_window(doc, grid, value.references, ref, center)
            return window(doc, ref, center, boxes=page_coordinates(doc, ref, block))
