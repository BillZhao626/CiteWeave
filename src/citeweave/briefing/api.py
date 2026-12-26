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

from .amounts import matching_ranges
from .approval import assess_sources, attach_byline, proposal_status, status_claims
from .arithmetic import calculate
from .choice import resolve_choice
from .compose import BriefPlan, compose, identify_record
from .contract import (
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
)
from .examples import ExampleSet, ReadingExample, originals
from .find_text import FindOpen, FindPage, FindRequest, find, open_hit
from .focus import returning, route
from .grids import check_grid, frames, grid_window, selected_rows, table_plan
from .header_sources import confirm_headers, eligible, headers_enabled, inspect_header
from .highlights import highlights
from .meeting import MEETING_TARGETS, meeting_claims, meeting_plan
from .notes import annotated
from .passages import bind_question, measurement
from .proceedings import build_log, proceedings_plan
from .record_digest import digest as record_digest
from .record_view import record_claims
from .report_index import attach_index
from .revisit import Review, linked_clauses, review
from .saved_group import GroupChange, SavedGroup, change, saved
from .schedule import derive, schedule_plan
from .sources import (
    Binding,
    Document,
    ProjectionCache,
    bindings,
    opening_title,
    page_coordinates,
    project,
    references,
    require,
    resolve,
    resolved_blocks,
    window,
)
from .submissions import build_submissions, common_focus, continues_attribute, proposal_claims, proposal_plan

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


def _record(db: Session, workspace: UUID, kb: UUID, turn: UUID) -> Row:
    row = db.scalar(select(Row).where(Row.id == turn, Row.workspace_id == workspace, Row.kb_id == kb))
    if row is None:
        raise HTTPException(404, "reading_not_found")
    return row


def _checked(row: Row) -> Reading:
    require(row.digest == content_hash(row.payload), "reading_history_invalid")
    val = Reading.model_validate(row.payload)
    require(
        val.id == row.id
        and val.kb_id == row.kb_id
        and val.thread_id == row.thread_id
        and val.request.expected_head == row.parent_id
        and val.created_at == row.created_at
        and (val.request.thread_id or val.id) == val.thread_id
        and row.fingerprint == _fingerprint(row.kb_id, val.request),
        "reading_history_invalid",
    )
    return val


def _fingerprint(kb: UUID, request: ReadRequest) -> str:
    return content_hash([str(kb), request.model_dump(mode="json")])


def _hydrate(db: Session, workspace: UUID, row: Row, cache: ProjectionCache | None = None) -> ReadResult:
    val = _checked(row)
    prepared: dict[UUID, Document] = {}
    checked = confirm_headers(
        db,
        bindings(db, workspace, row.kb_id, val.request.version_ids),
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
    if any(d.agenda_sections for d in val.documents):
        material = tuple(load(b) for b in bound)
        guide = compose(material, val.focus, "", question=val.request.question)
        attach_index(guide, material, val.focus, with_examples=bool(val.documents[0].agenda_examples))
        require(
            guide.wanted == {(r.version_id, r.ordinal): r.label for r in val.references}
            and guide.documents[0].chapters == val.documents[0].chapters
            and guide.documents[0].agenda_sections == val.documents[0].agenda_sections
            and guide.documents[0].agenda_examples
            == tuple(p.model_copy(update={"note": None}) for p in val.documents[0].agenda_examples),
            "reading_agenda_changed",
        )
    if val.focus.target == "originals":
        parent = _checked(_record(db, workspace, row.kb_id, row.parent_id)) if row.parent_id else None
        proof = review(val.request, val.id, parent)
        if not isinstance(proof, Review):
            raise ValueError("reading_source_review_changed")
        proof.verify(tuple(load(b, with_markers=True) for b in bound), val)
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
        expected_plan = build_submissions(proposals, val.focus)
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
        prior = _checked(_record(db, workspace, row.kb_id, row.parent_id)) if row.parent_id else None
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
    return ReadResult(reading=val, excerpts=resolve(db, bound, val.references))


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


def _previous(db, workspace, kb, request):
    if not request.thread_id:
        return None
    prior = _record(db, workspace, kb, request.expected_head)
    require(
        prior.thread_id == request.thread_id
        and not db.scalar(select(Row.id).where(Row.parent_id == prior.id)),
        "reading_stale_head",
    )
    return _checked(prior)


def _return_to(db: Session, workspace: UUID, kb: UUID, request: ReadRequest):
    if not request.thread_id or not returning(request.question):
        return None
    # One ordered chain per thread. A return is bound to the exact visible
    # versions. A later explicit clear fences previous topics in that scope.
    scope = set(request.version_ids)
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
        prior = _previous(db, workspace, kb, request)
        require(not request.header_checks or headers_enabled(), "reading_headers_disabled")
        raw = bindings(db, workspace, kb, request.version_ids)
        prepared: dict[UUID, Document] = {}
        initial = confirm_headers(db, raw, request.header_checks, cache, prepared=prepared)
        followups = settings().reading_linked_followups_enabled
        proof = review(request, turn, prior) if followups else None
        if isinstance(proof, Review):
            for doc in proof.plan.documents:
                _unchanged(
                    doc.source, next(b for b in initial if b.source.version_id == doc.source.version_id)
                )
            scope = proof.scope
        elif proof is not None:
            scope = proof
        else:
            scope = resolve_choice(
                tuple(b.source for b in initial),
                request,
                turn,
                prior,
                openings=lambda: tuple(opening_title(db, b) for b in initial),
                ordered=settings().reading_recorded_agenda_enabled,
                continue_attribute=settings().reading_proposals_enabled
                and continues_attribute(request, prior, settings().reading_term_aliases),
                publisher_aliases=settings().reading_publisher_aliases
                if settings().reading_proceedings_enabled
                else None,
            )
        query = scope.request
        earlier = None if scope.issue else _return_to(db, workspace, kb, query)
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
    eligible_clauses = frozenset()
    if isinstance(proof, Review):
        focus, plan = proof.focus, proof.plan
    elif scope.issue:
        focus = ReadingFocus(topic="", terms=(), origin="none", turn_id=None, purpose="clarify")
        title = "核对上轮引用" if proof is not None else "请指定要读的文件"
        plan = BriefPlan(title, scope.issue, (), (), {})
    else:
        context = None if scope.choice and scope.choice.repeated else prior
        focus, issue = route(query, turn, context, earlier, linked=followups)
        lookup = table_plan(docs, query, turn, context, earlier, focus)
        if lookup is None and settings().reading_schedules_enabled:
            lookup = schedule_plan(docs, query, turn, context)
        if lookup is None and settings().reading_proceedings_enabled:
            lookup = proposal_status(docs, request.question, turn, settings().reading_publisher_aliases)
        if lookup is None and settings().reading_proposals_enabled:
            lookup = proposal_plan(
                docs, query, turn, context, focus, settings().reading_term_aliases, contrast=scope.contrast
            )
        if lookup is None and settings().reading_meetings_enabled:
            lookup = meeting_plan(
                docs, query, turn, context, allow_records=settings().reading_recorded_agenda_enabled
            )
        if lookup is None and settings().reading_proceedings_enabled:
            lookup = proceedings_plan(
                docs, query, turn, earlier if returning(query.question) else context, focus, issue
            )
        if lookup is not None:
            focus, plan = lookup
        else:
            focus, issue = bind_question(
                docs, query, turn, focus, issue, active=earlier if returning(query.question) else context
            )
            if followups and not issue:
                eligible_clauses = linked_clauses(context, query, focus)
            plan = compose(docs, focus, issue, question=query.question, eligible_clauses=eligible_clauses)
            if settings().reading_proceedings_enabled:
                attach_index(plan, docs, focus, with_examples=True)
                attach_byline(plan, docs, focus)
        if scope.choice and scope.choice.record_number:
            identify_record(plan, docs[0])
    with guarded() as db:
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
            _previous(db, workspace, kb, request) == prior
            and (bool(scope.issue) or _return_to(db, workspace, kb, query) == earlier),
            "reading_stale_head",
        )
        final = bindings(db, workspace, kb, request.version_ids)
        require(raw == final, "reading_version_changed")
        require(initial == confirm_headers(db, final, request.header_checks, cache), "reading_header_changed")
        refs = references(db, docs, plan.wanted)
        excluded = references(db, docs, plan.excluded) if plan.excluded else ()
        for doc, brief in zip(docs, plan.documents, strict=True):
            if brief.grid:
                check_grid(doc, brief.grid, refs)
        excerpts = resolve(db, tuple(b for b in final if b.source.version_id in query.version_ids), refs)
        moment = db.scalar(select(func.clock_timestamp()))
        value = Reading(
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
            claims=(),
            meeting_revision=(
                "agenda-v3"
                if focus.minutes_view
                else "agenda-v1"
                if focus.target == "agenda"
                else "assigned-work-v1"
                if focus.target in MEETING_TARGETS
                else None
            ),
            documents=plan.documents,
            references=refs,
            suggestions=plan.suggestions,
        )
        if isinstance(proof, Review):
            value = value.model_copy(update={"claims": proof.claims})
            proof.verify(docs, value)
        elif value.focus.target == "proceedings":
            value = value.model_copy(update={"claims": record_claims(value, excerpts)})
            value = annotated(db, workspace, ReadResult(reading=value, excerpts=excerpts))
            value = value.model_copy(update={"claims": record_claims(value, excerpts)})
            value = value.model_copy(update={"record_digest": record_digest(value, excerpts)})
        elif value.focus.target == "submissions":
            value = value.model_copy(update={"claims": proposal_claims(value)})
            value = annotated(db, workspace, ReadResult(reading=value, excerpts=excerpts))
            value = value.model_copy(update={"claims": proposal_claims(value)})
        elif value.focus.target == "adoption":
            value = value.model_copy(update={"claims": status_claims(value)})
        elif value.focus.target in MEETING_TARGETS:
            value = value.model_copy(update={"claims": meeting_claims(value, excerpts)})
        else:
            value = annotated(db, workspace, ReadResult(reading=value, excerpts=excerpts))
            value = highlights(value, excerpts, eligible_clauses=eligible_clauses)
            if plan.schedule_query:
                value = value.model_copy(update={"schedule": derive(value, excerpts, plan.schedule_query)})
            elif computed := calculate(value, excerpts):
                value = value.model_copy(update={"calculation": computed})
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
        result = ReadResult(reading=stored, excerpts=excerpts)
    return result


def mount(app, principal):
    cache = ProjectionCache()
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

    @app.post(PATH + "/headings", response_model=list[HeaderPreview])
    def inspect_headings(kb_id: UUID, body: ReadingScope, response: Response, workspace=Depends(principal)):
        """Return only the opening evidence of files explicitly chosen for grouping."""
        response.headers["Cache-Control"] = "no-store"
        require(headers_enabled(), "reading_headers_disabled")
        if not preview.acquire(blocking=False):
            raise HTTPException(409, "reading_preview_busy")
        try:
            with guarded() as db:
                db.execute(text("SET TRANSACTION READ ONLY"))
                initial = bindings(db, workspace, kb_id, body.version_ids)
                cards = [
                    card
                    for b in initial
                    if eligible(b)
                    and (card := inspect_header(project(db, b, cache, with_markers=True))) is not None
                ]
                require(
                    initial == bindings(db, workspace, kb_id, body.version_ids), "reading_version_changed"
                )
                return cards
        finally:
            preview.release()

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

    def search_scope(db: Session, workspace: UUID, kb: UUID, turn: UUID, version: UUID | None):
        authorized_kb(db, kb, workspace)
        reading = _checked(_record(db, workspace, kb, turn))
        ids = reading.effective_ids
        if not ids or version and version not in ids:
            raise HTTPException(404, "reading_match_not_found")
        versions = (version,) if version else ids
        bound = bindings(db, workspace, kb, versions)
        for binding in confirm_headers(db, bound, reading.request.header_checks, cache):
            source = next(
                d.source for d in reading.documents if d.source.version_id == binding.source.version_id
            )
            _unchanged(source, binding)
        return reading, bound

    @app.post(PATH + "/{turn_id}/find", response_model=FindPage)
    def find_in_sources(
        kb_id: UUID, turn_id: UUID, body: FindRequest, response: Response, workspace=Depends(principal)
    ):
        """Look up a literal in the readable parts of the turn, without appending a turn."""
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db:
            reading, bound = search_scope(db, workspace, kb_id, turn_id, body.version_id)
            docs = tuple(project(db, item, cache) for item in bound)
            page = find(db, reading, bound, docs, body)
            require(
                bound == bindings(db, workspace, kb_id, tuple(x.source.version_id for x in bound)),
                "reading_version_changed",
            )
            return page

    @app.post(PATH + "/{turn_id}/find/open", response_model=ReadWindow)
    def open_text_hit(
        kb_id: UUID, turn_id: UUID, body: FindOpen, response: Response, workspace=Depends(principal)
    ):
        """Recheck the term and original coordinates separately from answer citations."""
        response.headers["Cache-Control"] = "no-store"
        with guarded() as db:
            reading, (binding,) = search_scope(db, workspace, kb_id, turn_id, body.location.version_id)
            result = open_hit(db, reading, binding, project(db, binding, cache), body)
            require(
                (binding,) == bindings(db, workspace, kb_id, (body.location.version_id,)),
                "reading_version_changed",
            )
            return result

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
            if not ref:
                raise HTTPException(404, "reading_reference_not_found")
            (b,) = confirm_headers(
                db, bindings(db, workspace, kb_id, (ref.version_id,)), value.request.header_checks, cache
            )
            _unchanged(next(d.source for d in value.documents if d.source.version_id == ref.version_id), b)
            (block,) = resolved_blocks(db, (b,), (ref,))
            if ref in value.excluded:
                require(
                    measurement("money", block.text)
                    and not matching_ranges(block.text, value.focus.amount_terms, label),
                    "reading_excluded_invalid",
                )
            doc = project(db, b, cache)
            if ref.cell:
                grid = next(d.grid for d in value.documents if d.source.version_id == ref.version_id)
                if not grid:
                    raise ValueError("reading_orphan_cell")
                return grid_window(doc, grid, value.references, ref, center)
            return window(doc, ref, center, boxes=page_coordinates(doc, ref, block))
