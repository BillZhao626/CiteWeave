"""A research topic is a user selection, never new documentary evidence."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Query, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session, aliased

from citeweave.catalog import authorized_kb
from citeweave.document_profiles import content_hash, native_source
from citeweave.domain import DocumentRow, ResearchFocusRow, VersionRow
from citeweave.domain import ResearchProgressRow as Progress
from citeweave.domain import ResearchRevisionRow as Revision

from . import pdf_areas
from .api import PATH, _hydrate, guarded, start_page_record
from .contract import ReadWindow, Reference, SourceHeading
from .history import checked, record
from .page_navigation import advance, checked_navigation
from .research_brief import summarize
from .research_browse import BodyIndex, BodySkim, browse_body, skim_body
from .research_contract import (
    MAX_PINS,
    AddArea,
    AddEvidence,
    AddExcerpt,
    AddSourceTable,
    ChosenRow,
    ClearNote,
    Collected,
    Cursor,
    DropFinding,
    ExcerptResults,
    Judgment,
    MarkProgress,
    NewVersion,
    PageHits,
    PageLeads,
    PageNavigation,
    PageQuery,
    PdfArea,
    PersonalNote,
    Pin,
    PreviewExcerpt,
    RemoveEvidence,
    ResearchMaterial,
    ResearchTopic,
    Seek,
    SetFinding,
    SetMarker,
    SetPageComparison,
    SetRole,
    SourceExcerpt,
    SourceTables,
    SpanChoice,
    StartPagePair,
    StartPageSpread,
    TableChoice,
    TopicHeading,
    TopicState,
    UpdateTopic,
)
from .research_dates import stamp
from .research_evidence import collect, selection_hash
from .research_findings import locate, quoted, revise
from .research_sections import capture, capture_starts, restore, seek
from .research_tables import find_tables, restore_table
from .sources import (
    Document,
    ProjectionCache,
    bindings,
    page_coordinates,
    project,
    references,
    require,
    resolved_blocks,
    whole_paragraphs,
    window,
)

ROOT = "/v1/research-topics"
STALE = "research_revision_changed"
INVALID = "research_history_invalid"


def digest(row: Revision) -> str:
    return content_hash(
        [
            str(row.id),
            str(row.parent_id),
            str(row.workspace_id),
            str(row.topic_id),
            row.fingerprint,
            row.created_at.astimezone(UTC).isoformat(),
            row.payload,
            *([row.page_navigation] if row.page_navigation is not None else []),
        ]
    )


def state(row: Revision) -> TopicState:
    require(row.digest == digest(row) and (row.parent_id is None) == (row.id == row.topic_id), INVALID)
    return TopicState.model_validate(row.payload)


def _heads(ws: UUID):
    after = aliased(Revision)
    return select(Revision).where(
        Revision.workspace_id == ws, ~select(after.id).where(after.parent_id == Revision.id).exists()
    )


def _head(db: Session, ws: UUID, topic: UUID) -> Revision:
    row = db.scalars(_heads(ws).where(Revision.topic_id == topic)).one_or_none()
    if row is None:
        raise HTTPException(404, "research_topic_not_found")
    return row


def _heading(row: Revision, snap: TopicState) -> TopicHeading:
    from .research_pairs import enabled

    return TopicHeading(
        figure_notes="start" if not snap.pins[0].area and enabled() else None,
        topic_id=row.topic_id,
        revision_id=row.id,
        title=snap.title,
        pins=len(snap.pins),
        pdf_areas=snap.pins[0].area is not None,
        updated=row.created_at,
    )


def _evolution() -> bool:
    from citeweave.settings import settings

    return settings().reading_topic_evolution_enabled


def _can_check() -> bool:
    from citeweave.settings import settings

    return _evolution() and settings().reading_source_checks_enabled


def _discussion() -> bool:
    from citeweave.settings import settings

    return _can_check() and settings().reading_table_discussion_enabled


def _require_discussion() -> None:
    if not _discussion():
        raise HTTPException(409, "research_table_discussion_disabled")


def _source_checks() -> None:
    if not _can_check():
        raise HTTPException(409, "research_source_checks_disabled")


def _research_doc(db, ws, kb, reading, version, cache, *, tables=False, browse=False, discussion=False):
    if tables:
        require(reading.request.version_ids == reading.effective_ids == (version,), "research_scope_changed")
    require(version in reading.effective_ids, "research_scope_changed")
    bound = bindings(db, ws, kb, reading.request.version_ids)
    b = next((s for s in bound if s.source.version_id == version), None)
    if b is None:
        raise HTTPException(409, "research_scope_changed")
    # Reuse the same verified XML for a reader switching from the passage
    # tab to its tables. This must not affect multiple-version searches.
    join = (
        browse and _can_check() and len(bound) == 1 and b.source.format == "DOCX" and native_source(b.profile)
    )
    return project(
        db,
        b,
        cache,
        with_notation=True,
        with_tables=tables or join,
        with_discussion=discussion or ((tables or join) and _discussion()),
    ).with_paragraphs()


def _pinned_document(db, b, cache, pin: Pin):
    return project(
        db,
        b,
        cache,
        with_notation=bool(pin.span or pin.table or any(s.startswith("condition-Q") for s in pin.slots)),
        with_tables=bool(pin.table),
        with_discussion=bool(pin.table and (pin.table.layout == "discussion-v1" or _discussion())),
    ).with_paragraphs()


def _verify_pin(pin: Pin, material: ResearchMaterial) -> None:
    if pin.area or pin.span or pin.table:
        require((material.groups[0].key,) == pin.slots, INVALID)
    require(pin.evidence_hash == material.evidence_digest, INVALID)


def _load(
    db: Session,
    ws: UUID,
    kb: UUID,
    turn: UUID,
    cache: ProjectionCache,
    pin: Pin | None = None,
    span: SpanChoice | None = None,
    table: TableChoice | None = None,
    area: PdfArea | None = None,
) -> tuple[str, ResearchMaterial]:
    authorized_kb(db, kb, ws)
    row = record(db, ws, kb, turn)
    if pin:
        require(row.digest == pin.reading_hash, INVALID)
    extent = pin.span if pin else span
    choice = pin.table if pin else table
    region = pin.area if pin else area
    if region:
        reading = checked(row)
        material = pdf_areas.restore(reading, bindings(db, ws, kb, reading.request.version_ids), region)
    elif extent or choice:
        reading = checked(row)
        if choice:
            doc = _research_doc(
                db,
                ws,
                kb,
                reading,
                choice.version_id,
                cache,
                tables=True,
                discussion=choice.layout == "discussion-v1",
            )
            material = restore_table(db, reading, doc, choice)
        else:
            assert extent is not None
            doc = _research_doc(db, ws, kb, reading, extent.version_id, cache)
            material = restore(db, reading, doc, extent)
    else:
        result = _hydrate(db, ws, row, cache)
        current = bindings(db, ws, kb, result.reading.effective_ids)
        material = collect(db, result, current, cache, pin.slots if pin else None)
    if pin:
        _verify_pin(pin, material)
    return row.digest, material


def _updates(db: Session, ws: UUID, kb: UUID, ids: set[UUID], selected: set[UUID]) -> tuple[NewVersion, ...]:
    # Only the READY active version of the very same logical document can
    # trigger a hint. Never return its contents or silently replace an old one.
    authorized_kb(db, kb, ws)
    new = aliased(VersionRow)
    query = (
        select(VersionRow.id, VersionRow.sequence, new.sequence, new.id)
        .join(DocumentRow, DocumentRow.id == VersionRow.document_id)
        .join(new, new.id == DocumentRow.active_version_id)
        .where(
            VersionRow.id.in_(ids),
            VersionRow.kb_id == kb,
            VersionRow.status == "READY",
            DocumentRow.kb_id == kb,
            new.document_id == VersionRow.document_id,
            new.kb_id == kb,
            new.status == "READY",
            new.sequence > VersionRow.sequence,
        )
        .order_by(VersionRow.id)
    )
    return tuple(
        NewVersion(
            version_id=v,
            sequence=old,
            latest_sequence=latest,
            selected_version_id=current if current in selected else None,
        )
        for v, old, latest, current in db.execute(query)
    )


def _scope(db: Session, ws: UUID, pin: Pin):
    authorized_kb(db, pin.kb_id, ws)
    row = record(db, ws, pin.kb_id, pin.reading_id)
    require(row.digest == pin.reading_hash, INVALID)
    item = checked(row)
    return item, bindings(db, ws, pin.kb_id, item.request.version_ids)


def _per_reading(pins: tuple[Pin, ...]) -> tuple[list[Pin], ...]:
    # Different turns about the same file are separate authorities. Including
    # the expected digest ensures a bad later pin cannot borrow a valid check.
    groups: dict[tuple[UUID, UUID, str], list[Pin]] = {}
    for pin in pins:
        groups.setdefault((pin.kb_id, pin.reading_id, pin.reading_hash), []).append(pin)
    return tuple(groups.values())


def _page_materials(
    db: Session, ws: UUID, pins: tuple[Pin, ...], selected: set[UUID]
) -> dict[UUID, tuple[ResearchMaterial, tuple[NewVersion, ...]]]:
    result = {}
    for group in _per_reading(pins):
        first = group[0]
        reading, bound = _scope(db, ws, first)
        areas = tuple(p.area for p in group if p.area)
        require(len(areas) == len(group), INVALID)
        batch = pdf_areas.restore_many(reading, bound, areas)
        versions = reading.request.version_ids
        if _evolution():
            # Keep the post-read publication check. PDF positions never
            # require the dated text projection used for Word and Markdown.
            require(bindings(db, ws, first.kb_id, versions) == bound, INVALID)
        updates = _updates(db, ws, first.kb_id, set(versions), selected)
        for pin, material in zip(group, batch, strict=True):
            _verify_pin(pin, material)
            result[pin.id] = material, updates
    return result


def _marker_ok(marker: Cursor, entries: list[Collected]) -> bool:
    return any(
        e.id == marker.pin_id
        and (
            any(x.ref.label == marker.label for x in e.material.originals)
            or any(g.area and marker.label in g.labels for g in e.material.groups)
        )
        for e in entries
    )


def _row_keys(m: ResearchMaterial) -> set[str]:
    return {r[0] for g in m.groups if g.role == "sheet" for r in g.cells[1:] if r and r[0] is not None}


def _comparisons(pins: tuple[Pin, ...]) -> str:
    return content_hash([[str(p.id), sorted((r.label, r.kind) for r in p.roles)] for p in pins])


def _focus_digest(pin: Pin, label: str) -> str:
    return content_hash([str(pin.id), pin.evidence_hash, label])


def _focus_label(pin: Pin, material: ResearchMaterial, saved: ResearchFocusRow | None) -> str | None:
    if saved is None:
        return None
    # This is a reader's choice within a verified group. Neither the bookmark
    # nor the document is changed. A continuation is not a paragraph start.
    label = saved.label
    require(
        pin.span
        and saved.revision_id == pin.id
        and saved.digest == _focus_digest(pin, label)
        and len(material.groups) == 1
        and material.groups[0].role == "passage"
        and label in material.groups[0].labels,
        "research_focus_invalid",
    )
    previous = None
    for item in material.originals:
        ref = item.ref
        if ref.label == label:
            require(
                ref.location != previous and ref.version_id == pin.span.version_id and ref.cell is None,
                "research_focus_invalid",
            )
            return label
        previous = ref.location
    raise HTTPException(409, "research_focus_invalid")


def _page_navigation(db: Session, row: Revision, snap: TopicState) -> PageNavigation | None:
    if row.page_navigation is not None:
        return checked_navigation(PageNavigation.model_validate(row.page_navigation), snap.pins)
    if not snap.pins[0].area:
        return None
    if snap.note is None:
        return advance(None, snap.pins)

    # Pre-migration notes already recorded the ordered pin IDs. Compute the
    # physical grouping at note time, including shared regions. An old slot
    # is never itself returned or used to revive a removed selection.
    pins = {p.id: p for p in snap.pins}
    basis = snap.note.basis
    require(0 < len(basis) <= MAX_PINS and len(basis) == len(set(basis)), INVALID)
    missing = set(basis) - pins.keys()
    if missing:
        query = select(Revision).where(
            Revision.workspace_id == row.workspace_id,
            Revision.topic_id == row.topic_id,
            Revision.id.in_(missing),
        )
        for old in db.scalars(query):
            added = state(old).pins[-1]
            require(added.id == old.id and added.area is not None, INVALID)
            pins[old.id] = added
        require(missing <= pins.keys(), INVALID)
    before = advance(None, tuple(pins[k] for k in basis))
    return advance(before, snap.pins)


def _view(
    db: Session, ws: UUID, row: Revision, cache: ProjectionCache, pending: ResearchFocusRow | None = None
) -> ResearchTopic:
    snap = state(row)
    ids = [p.id for p in snap.pins if p.span]
    focuses = {}
    if ids and _capture_enabled():
        query = select(ResearchFocusRow).where(ResearchFocusRow.revision_id.in_(ids))
        focuses = {f.revision_id: f for f in db.scalars(query)}
    if pending is not None:
        require(pending.revision_id == row.id and row.id in ids, INVALID)
        focuses[row.id] = pending
    entries = []
    size = 0
    selected = {p.area.version_id for p in snap.pins if p.area}
    pages = _page_materials(db, ws, snap.pins, selected) if selected else {}
    for pin in snap.pins:
        if pin.area:
            m, updates = pages[pin.id]
        else:
            _, m = _load(db, ws, pin.kb_id, pin.reading_id, cache, pin)
        times = []
        if not pin.area and (_evolution() or pin.span or pin.table):
            versions = tuple(dict.fromkeys(g.source.version_id for g in m.groups))
            for i, b in enumerate(bindings(db, ws, pin.kb_id, versions)):
                if b.source.format not in {"DOCX", "TXT", "MD"}:
                    continue
                doc = _pinned_document(db, b, cache, pin)
                dated = stamp(db, doc, i)
                if dated:
                    times.append(dated)
                    size += len(dated.model_dump_json().encode())
        size += len(m.model_dump_json().encode())
        if size > 4 * 1024 * 1024:
            raise HTTPException(413, "research_topic_too_large")
        if not pin.area:
            updates = _updates(db, ws, pin.kb_id, {g.source.version_id for g in m.groups}, selected)
        roles = {r.label for r in pin.roles}
        require(len(roles) == len(pin.roles) and roles <= _row_keys(m), INVALID)
        entries.append(
            Collected(
                id=pin.id,
                material=m,
                roles=pin.roles,
                updates=updates,
                openings=tuple(times),
                focus_label=_focus_label(pin, m, focuses.get(pin.id)),
            )
        )
    require(_marker_ok(snap.marker, entries), INVALID)
    return ResearchTopic(
        **_heading(row, snap).model_dump(),
        entries=tuple(entries),
        page_navigation=_page_navigation(db, row, snap),
        brief=summarize(snap, tuple(entries), row.id, _last_mark(db, ws, row.topic_id))
        if _briefs()
        else None,
        marker=snap.marker,
        findings=snap.findings,
        note=snap.note,
        changed=bool(
            snap.note
            and (
                snap.note.basis != tuple(p.id for p in snap.pins)
                or snap.note.comparison_hash != _comparisons(snap.pins)
            )
        ),
    )


def _start_pair(db: Session, ws: UUID, op: UUID, change: StartPagePair | StartPageSpread) -> TopicState:
    from citeweave.settings import settings

    _require_areas()
    require(settings().reading_pdf_pairs_enabled, "pdf_pair_disabled")
    if isinstance(change, StartPageSpread):
        require(settings().reading_pdf_spreads_enabled, "pdf_spread_disabled")
    kb = change.kb_id
    authorized_kb(db, kb, ws, lock=True)
    # One independently verified reading per original, not per rectangle.
    # The input models enforce the two different scope contracts.
    ids = tuple(dict.fromkeys(a.version_id for a in change.areas))
    bound = bindings(db, ws, kb, ids)
    pins: list[Pin] = []
    for doc in bound:
        areas = tuple(a for a in change.areas if a.version_id == doc.source.version_id)
        if isinstance(change, StartPageSpread) and change.reading_id is not None:
            origin = record(db, ws, kb, change.reading_id)
            reading = checked(origin)
            require(
                reading.request.question == change.question and reading.request.version_ids == ids,
                "research_scope_changed",
            )
        else:
            reading = start_page_record(db, ws, kb, change.question, doc)
            origin = record(db, ws, kb, reading.id)
        materials = pdf_areas.restore_many(reading, (doc,), areas)
        for area, m in zip(areas, materials, strict=True):
            pins.append(
                Pin(
                    id=op if not pins else uuid4(),
                    kb_id=kb,
                    reading_id=reading.id,
                    reading_hash=origin.digest,
                    slots=(m.groups[0].key,),
                    evidence_hash=m.evidence_digest,
                    area=area,
                )
            )
    require(tuple(p.area for p in pins) == change.areas, "research_scope_changed")
    require(bound == bindings(db, ws, kb, ids), "reading_version_changed")
    # The locator and any text found in the browser are never saved as answers.
    note = None
    if change.note is not None:
        note = PersonalNote(
            text=change.note,
            checked=False,
            basis=tuple(p.id for p in pins),
            comparison_hash=_comparisons(tuple(pins)),
        )
    return TopicState(
        title=change.title,
        pins=tuple(pins),
        note=note,
        marker=Cursor(pin_id=pins[0].id, label=pins[0].slots[0]),
    )


def _add(
    db: Session,
    ws: UUID,
    op: UUID,
    change: AddEvidence | AddExcerpt | AddSourceTable | AddArea,
    prior: TopicState | None,
    cache: ProjectionCache,
) -> TopicState:
    require((prior is None) == bool(change.title), "research_title_required")
    pins = prior.pins if prior else ()
    if len(pins) >= MAX_PINS:
        raise HTTPException(413, "research_topic_too_large")
    area = change.area if isinstance(change, AddArea) else None
    if pins:
        require(bool(pins[0].area) == bool(area), "research_mixed_topic")
    for p in pins:
        # One original may support different questions. Deduplicate the
        # position within a specific reading, not across distinct follow-ups.
        if p.reading_id == change.reading_id and set(p.slots).intersection(change.slots):
            raise HTTPException(409, "research_already_selected")
    span = change.span if isinstance(change, AddExcerpt) else None
    table = change.table if isinstance(change, AddSourceTable) else None
    code, choices = (
        _load(db, ws, change.kb_id, change.reading_id, cache, span=span, table=table, area=area)
        if span or table or area
        else _load(db, ws, change.kb_id, change.reading_id, cache)
    )
    require(change.evidence_digest == choices.evidence_digest, "research_options_changed")
    valid = {x.key: x for x in choices.groups}
    require(all(s in valid for s in change.slots), "research_selection_changed")
    labels = tuple(dict.fromkeys(k for s in change.slots for k in valid[s].labels + valid[s].identity))
    keys = {x.ref.label: x for x in choices.originals}
    selected = tuple(valid[s] for s in change.slots)
    hash_ = selection_hash(choices.reading_id, selected, () if area else tuple(keys[k] for k in labels))
    pin = Pin(
        id=op,
        kb_id=change.kb_id,
        reading_id=change.reading_id,
        slots=change.slots,
        reading_hash=code,
        evidence_hash=hash_,
        span=span,
        table=table,
        area=area,
    )
    return TopicState(
        title=prior.title if prior else change.title,
        pins=(*pins, pin),
        findings=prior.findings if prior else (),
        note=prior.note if prior else None,
        marker=prior.marker if prior else Cursor(pin_id=op, label=labels[0]),
    )


def _edit(
    prior: TopicState,
    change: Judgment | ClearNote | SetMarker | RemoveEvidence | SetRole | SetFinding | DropFinding,
    view: ResearchTopic,
) -> TopicState:
    if isinstance(change, (SetFinding, DropFinding)):
        require(not prior.pins[0].area, "research_mixed_topic")
        return revise(prior, change, view)
    if isinstance(change, Judgment):
        note = PersonalNote(
            text=change.text,
            checked=change.checked,
            basis=tuple(p.id for p in prior.pins),
            comparison_hash=_comparisons(prior.pins),
        )
        return prior.model_copy(update={"note": note})
    if isinstance(change, SetRole):
        m = next((e.material for e in view.entries if e.id == change.pin_id), None)
        require(m is not None and change.label in _row_keys(m), "research_row_not_found")
        revised = []
        for p in prior.pins:
            if p.id == change.pin_id:
                roles = tuple(r for r in p.roles if r.label != change.label)
                if change.role:
                    roles = (*roles, ChosenRow(label=change.label, kind=change.role))
                p = p.model_copy(update={"roles": roles})
            revised.append(p)
        return prior.model_copy(update={"pins": tuple(revised)})
    if isinstance(change, ClearNote):
        require(prior.note is not None, INVALID)
        return prior.model_copy(update={"note": None})
    if isinstance(change, SetMarker):
        marker = Cursor(pin_id=change.pin_id, label=change.label)
        require(_marker_ok(marker, list(view.entries)), "research_reference_not_found")
        return prior.model_copy(update={"marker": marker})
    require(
        not any(a.pin_id == change.pin_id for f in prior.findings for a in (f.origin, *f.relates)),
        "research_anchor_in_use",
    )
    pins = tuple(p for p in prior.pins if p.id != change.pin_id)
    require(bool(pins) and len(pins) < len(prior.pins), "research_keep_one_pin")
    pos = prior.marker
    if pos.pin_id == change.pin_id:
        last = next(e for e in view.entries if e.id == pins[-1].id)
        pos = Cursor(pin_id=last.id, label=last.material.groups[0].labels[0])
    return prior.model_copy(update={"pins": pins, "marker": pos})


def apply(db: Session, ws: UUID, topic: UUID, body: UpdateTopic, cache: ProjectionCache) -> ResearchTopic:
    fingerprint = content_hash([str(topic), body.model_dump(mode="json")])
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": f"cw-research-operation:{body.operation_id}"},
    )
    _topic_lock(db, topic)
    seen = db.get(Revision, body.operation_id)
    if seen:
        require(
            seen.workspace_id == ws and seen.topic_id == topic and seen.fingerprint == fingerprint,
            "research_operation_conflict",
        )
        # A retry may have been overtaken by a later removal or note edit.
        # Do not return an old snapshot, even for an exact repeat.
        state(seen)
        return _view(db, ws, _head(db, ws, topic), cache)
    if isinstance(body.change, (AddExcerpt, SetFinding, DropFinding)) and not _evolution():
        raise HTTPException(409, "research_evolution_disabled")
    if isinstance(body.change, (AddArea, SetPageComparison)):
        _require_areas()
    if isinstance(body.change, AddSourceTable):
        _source_checks()
        if body.change.table.layout == "discussion-v1":
            _require_discussion()
    previously = None
    if body.expected:
        previously = _head(db, ws, topic)
        require(previously.id == body.expected, STALE)
    elif topic != body.operation_id or not isinstance(
        body.change, (AddEvidence, AddExcerpt, AddSourceTable, AddArea, StartPagePair, StartPageSpread)
    ):
        raise HTTPException(409, "research_origin_required")
    old = state(previously) if previously else None
    if isinstance(body.change, StartPagePair | StartPageSpread):
        require(old is None and topic == body.operation_id, "research_origin_required")
        snap = _start_pair(db, ws, topic, body.change)
    elif isinstance(body.change, (AddEvidence, AddExcerpt, AddSourceTable, AddArea)):
        snap = _add(db, ws, body.operation_id, body.change, old, cache)
    elif isinstance(body.change, SetPageComparison):
        if old is None or not old.pins[0].area:
            raise HTTPException(409, "research_page_topic_required")
        snap = old
    else:
        if old is None or previously is None:
            raise HTTPException(409, "research_origin_required")
        snap = _edit(old, body.change, _view(db, ws, previously, cache))
    navigation = None
    if snap.pins[0].area:
        prior = _page_navigation(db, previously, old) if previously and old else None
        action = body.change if isinstance(body.change, SetPageComparison) else None
        if isinstance(body.change, StartPagePair | StartPageSpread):
            action = SetPageComparison(kind="page_comparison", pin_ids=tuple(p.id for p in snap.pins))
        navigation = advance(prior, snap.pins, action).model_dump(mode="json")
    row = Revision(
        id=body.operation_id,
        topic_id=topic,
        parent_id=body.expected,
        workspace_id=ws,
        fingerprint=fingerprint,
        payload=snap.model_dump(mode="json"),
        page_navigation=navigation,
        created_at=datetime.now(UTC),
    )
    row.digest = digest(row)
    pointer = None
    if isinstance(body.change, AddExcerpt) and body.change.focus_label:
        require(_capture_enabled(), "research_source_capture_disabled")
        label = body.change.focus_label
        pointer = ResearchFocusRow(
            revision_id=row.id, label=label, digest=_focus_digest(snap.pins[-1], label)
        )
    view = _view(db, ws, row, cache, pointer)
    db.add(row)
    db.flush()
    if pointer is not None:
        db.add(pointer)
        db.flush()
    return view


def _briefs() -> bool:
    from citeweave.settings import settings

    return _evolution() and settings().reading_research_briefs_enabled


def _last_mark(db: Session, ws: UUID, topic: UUID) -> tuple[UUID, datetime, TopicState] | None:
    # Never order by a file date or by the process clock. Under the topic lock
    # the insert order is the order in which these positions were marked.
    previous = db.execute(
        select(Progress, Revision)
        .join(Revision, Revision.id == Progress.revision_id)
        .where(Revision.workspace_id == ws, Revision.topic_id == topic)
        .order_by(Progress.position.desc())
        .limit(1)
    ).first()
    if not previous:
        return None
    point, row = previous
    return row.id, point.marked_at, state(row)


def _topic_lock(db: Session, topic: UUID) -> None:
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"), {"k": f"cw-research:{topic}"})


def mark_progress(
    db: Session, ws: UUID, topic: UUID, body: MarkProgress, cache: ProjectionCache
) -> ResearchTopic:
    if not _briefs():
        raise HTTPException(409, "research_briefs_disabled")
    _topic_lock(db, topic)
    row = _head(db, ws, topic)
    require(row.id == body.revision_id, STALE)
    # Rehydrate and authorize every current pin before recording anything.
    # The client cannot submit a date, mark an old revision or check findings.
    view = _view(db, ws, row, cache)
    require(view.brief is not None, INVALID)
    if view.brief.marked_here:
        return view
    now = datetime.now(UTC)
    db.add(Progress(revision_id=row.id, marked_at=now))
    db.flush()
    snap = state(row)
    brief = summarize(snap, view.entries, row.id, (row.id, now, snap))
    return view.model_copy(update={"brief": brief})


def _enabled():
    from citeweave.settings import settings

    if not settings().reading_research_enabled:
        raise HTTPException(409, "research_disabled")


def _require_areas() -> None:
    from citeweave.settings import settings

    _enabled()
    require(settings().reading_pdf_areas_enabled, "pdf_area_disabled")


def _capture_enabled() -> bool:
    from citeweave.settings import settings

    return _can_check() and settings().reading_source_capture_enabled


def _section_access() -> bool:
    from citeweave.settings import settings

    return _capture_enabled() and settings().reading_section_browse_enabled


def _section_reference(db: Session, doc: Document, ref: Reference) -> Reference | None:
    """Follow the saved paragraph's own heading pointer. Never search nearby text."""
    if not ref.section or doc.source.format != "DOCX":
        return None
    unit = doc.units[ref.ordinal]
    if unit.level or unit.table:
        return None
    at = unit.section
    require(at is not None and 0 <= at < unit.pos and ref.version_id == doc.source.version_id, INVALID)
    assert at is not None
    title = doc.units[at]
    require(
        title.level > 0
        and title.pos == at
        and title.section == at
        and title.eligible
        and not title.table
        and doc.heading(unit) == ref.section,
        INVALID,
    )
    (heading,) = references(db, (doc,), {(ref.version_id, at): f"H{at}"})
    return heading


def _source_window(
    db: Session,
    workspace: UUID,
    topic_id: UUID,
    revision_id: UUID,
    pin_id: UUID,
    label: str,
    center: int | None,
    cache: ProjectionCache,
) -> tuple[Pin, ReadWindow]:
    row = _head(db, workspace, topic_id)
    require(row.id == revision_id, STALE)
    snap = state(row)
    pin = next((p for p in snap.pins if p.id == pin_id), None)
    if pin is None:
        raise HTTPException(404, "research_reference_not_found")
    for other in snap.pins:
        if other.id != pin.id:
            _scope(db, workspace, other)
    material = _load(db, workspace, pin.kb_id, pin.reading_id, cache, pin)[1]
    item = next((o for o in material.originals if o.ref.label == label), None)
    if not item and label.startswith("M") and (_evolution() or pin.span or pin.table):
        versions = tuple(dict.fromkeys(g.source.version_id for g in material.groups))
        for i, b in enumerate(bindings(db, workspace, pin.kb_id, versions)):
            if not label.startswith(f"M{i}-"):
                continue
            dated = stamp(db, _pinned_document(db, b, cache, pin), i)
            if dated:
                item = next((o for o in dated.lines if o.ref.label == label), None)
    if not item:
        raise HTTPException(404, "research_reference_not_found")
    ref = item.ref
    bound = bindings(db, workspace, pin.kb_id, (ref.version_id,))
    document = _pinned_document(db, bound[0], cache, pin)
    heading = (
        _section_reference(db, document, ref)
        if pin.span and not label.startswith("M") and _section_access()
        else None
    )
    blocks = resolved_blocks(db, bound, (ref, heading) if heading else (ref,))
    view = window(document, ref, center, boxes=page_coordinates(document, ref, blocks[0]))
    if heading:
        origin = SourceHeading(ref=heading, text=blocks[1].text)
        view = view.model_copy(update={"source_heading": origin})
    if document.runs:
        view = whole_paragraphs(document, view)
    if _capture_enabled():
        view = view.model_copy(update={"capture_starts": capture_starts(document, view)})
    return pin, view


def mount(app, principal, cache: ProjectionCache):
    from . import research_pairs

    research_pairs.mount(app, principal, cache)

    @app.get(PATH + "/{turn_id}/research", response_model=ResearchMaterial)
    def research_choices(kb_id: UUID, turn_id: UUID, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        with guarded() as db:
            return _load(db, workspace, kb_id, turn_id, cache)[1]

    @app.get(PATH + "/{turn_id}/research/pdf-leads", response_model=PageLeads)
    def page_leads(kb_id: UUID, turn_id: UUID, response: Response, workspace=Depends(principal)):
        from citeweave.settings import settings

        response.headers["Cache-Control"] = "no-store"
        _require_areas()
        require(settings().reading_pdf_leads_enabled, "pdf_leads_disabled")
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            authorized_kb(db, kb_id, workspace)
            reading = checked(record(db, workspace, kb_id, turn_id))
            return pdf_areas.leads(reading, bindings(db, workspace, kb_id, reading.request.version_ids))

    @app.post(PATH + "/{turn_id}/research/pdf-pages", response_model=PageHits)
    def pdf_pages(
        kb_id: UUID, turn_id: UUID, body: PageQuery, response: Response, workspace=Depends(principal)
    ):
        response.headers["Cache-Control"] = "no-store"
        if body.include_positions:
            from citeweave.settings import settings

            _require_areas()
            require(settings().reading_pdf_check_enabled, "pdf_check_disabled")
        else:
            _enabled()
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            authorized_kb(db, kb_id, workspace)
            reading = checked(record(db, workspace, kb_id, turn_id))
            return pdf_areas.locate(
                reading, bindings(db, workspace, kb_id, reading.request.version_ids), body
            )

    @app.post(PATH + "/{turn_id}/research/pdf-areas", response_model=ResearchMaterial)
    def pdf_area(kb_id: UUID, turn_id: UUID, body: PdfArea, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        _require_areas()
        with guarded() as db:
            return _load(db, workspace, kb_id, turn_id, cache, area=body)[1]

    @app.get(PATH + "/{turn_id}/research/tables", response_model=SourceTables)
    def research_tables(kb_id: UUID, turn_id: UUID, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        _source_checks()
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            authorized_kb(db, kb_id, workspace)
            turn = checked(record(db, workspace, kb_id, turn_id))
            require(len(turn.request.version_ids) == 1, "research_scope_changed")
            doc = _research_doc(db, workspace, kb_id, turn, turn.request.version_ids[0], cache, tables=True)
            from citeweave.settings import settings

            return find_tables(db, turn, doc, rows=settings().reading_row_review_enabled)

    @app.get(PATH + "/{turn_id}/research/tables/{number}", response_model=ResearchMaterial)
    def reading_table(
        kb_id: UUID, turn_id: UUID, number: int, response: Response, workspace=Depends(principal)
    ):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        _require_discussion()
        require(1 <= number <= 100000, "research_selection_changed")
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            authorized_kb(db, kb_id, workspace)
            turn = checked(record(db, workspace, kb_id, turn_id))
            require(len(turn.request.version_ids) == 1, "research_scope_changed")
            version = turn.request.version_ids[0]
            doc = _research_doc(db, workspace, kb_id, turn, version, cache, tables=True)
            choice = TableChoice(version_id=version, number=number, layout="discussion-v1")
            return restore_table(db, turn, doc, choice)

    def section_document(db, workspace, kb_id, turn_id, version_id):
        authorized_kb(db, kb_id, workspace)
        turn = checked(record(db, workspace, kb_id, turn_id))
        require(turn.request.version_ids == turn.effective_ids == (version_id,), "research_scope_changed")
        return turn, _research_doc(db, workspace, kb_id, turn, version_id, cache, browse=True)

    @app.get(PATH + "/{turn_id}/research/skim", response_model=BodySkim)
    def reading_skim(
        kb_id: UUID,
        turn_id: UUID,
        version_id: UUID,
        response: Response,
        workspace=Depends(principal),
    ):
        from citeweave.settings import settings

        response.headers["Cache-Control"] = "no-store"
        _enabled()
        require(_section_access() and settings().reading_skim_enabled, "research_skim_disabled")
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            turn, doc = section_document(db, workspace, kb_id, turn_id, version_id)
            return skim_body(db, turn, doc)

    @app.get(PATH + "/{turn_id}/research/sections", response_model=BodyIndex)
    def research_sections(
        kb_id: UUID,
        turn_id: UUID,
        version_id: UUID,
        response: Response,
        offset: int = Query(0, ge=0),
        opened: int | None = Query(None, ge=0),
        workspace=Depends(principal),
    ):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        require(_section_access(), "research_section_browse_disabled")
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            turn, doc = section_document(db, workspace, kb_id, turn_id, version_id)
            return browse_body(db, turn, doc, offset, opened)

    @app.post(PATH + "/{turn_id}/research/excerpts", response_model=ExcerptResults)
    def research_excerpts(
        kb_id: UUID, turn_id: UUID, body: Seek, response: Response, workspace=Depends(principal)
    ):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        if not _evolution():
            raise HTTPException(409, "research_evolution_disabled")
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            authorized_kb(db, kb_id, workspace)
            turn = checked(record(db, workspace, kb_id, turn_id))
            context = ""
            earlier = None
            if body.follow:
                row = _head(db, workspace, body.follow.topic_id)
                require(row.id == body.follow.revision_id, STALE)
                view = _view(db, workspace, row, cache)
                context = quoted(view, body.follow.source)
                if body.follow.focus:
                    entry, _ = locate(view, body.follow.source)
                    earlier = entry.material.question
            doc = _research_doc(db, workspace, kb_id, turn, body.version_id, cache, browse=True)
            return seek(db, turn, doc, body, context, earlier=earlier)

    @app.get(ROOT, response_model=tuple[TopicHeading, ...])
    def research_topics(response: Response, workspace=Depends(principal), offset: int = Query(0, ge=0)):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            result = []
            for row in db.scalars(
                _heads(workspace)
                .order_by(Revision.created_at.desc(), Revision.id.desc())
                .offset(offset)
                .limit(30)
            ):
                snap = state(row)
                try:
                    for group in _per_reading(snap.pins):
                        _scope(db, workspace, group[0])
                except HTTPException as e:
                    # No title or user text is exposed for an inaccessible source.
                    if e.status_code in {403, 404} or e.detail == "reading_source_not_ready":
                        continue
                    raise
                result.append(_heading(row, snap))
            return research_pairs.headings(db, workspace, result)

    @app.get(ROOT + "/{topic_id}", response_model=ResearchTopic)
    def read_research_topic(topic_id: UUID, response: Response, workspace=Depends(principal)):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        with guarded() as db:
            # A concurrent correction and a new progress point cannot be mixed
            # with the previous topic snapshot in a single response.
            db.execute(
                text(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                    if _briefs()
                    else "SET TRANSACTION READ ONLY"
                )
            )
            return _view(db, workspace, _head(db, workspace, topic_id), cache)

    @app.put(ROOT + "/{topic_id}/progress", response_model=ResearchTopic)
    def remember_research_progress(
        topic_id: UUID, body: MarkProgress, response: Response, workspace=Depends(principal)
    ):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        with guarded() as db:
            return mark_progress(db, workspace, topic_id, body, cache)

    @app.put(ROOT + "/{topic_id}", response_model=ResearchTopic)
    def revise_research_topic(
        topic_id: UUID, body: UpdateTopic, response: Response, workspace=Depends(principal)
    ):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        with guarded() as db:
            return apply(db, workspace, topic_id, body, cache)

    @app.get(ROOT + "/{topic_id}/sources/{pin_id}/{label}", response_model=ReadWindow)
    def research_reference(
        topic_id: UUID,
        pin_id: UUID,
        label: str,
        revision_id: UUID,
        response: Response,
        center: int | None = Query(None, ge=0),
        workspace=Depends(principal),
    ):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            return _source_window(db, workspace, topic_id, revision_id, pin_id, label, center, cache)[1]

    @app.post(ROOT + "/{topic_id}/sources/{pin_id}/{label}/excerpt", response_model=SourceExcerpt)
    def preview_source_excerpt(
        topic_id: UUID,
        pin_id: UUID,
        label: str,
        body: PreviewExcerpt,
        response: Response,
        workspace=Depends(principal),
    ):
        response.headers["Cache-Control"] = "no-store"
        _enabled()
        require(_capture_enabled(), "research_source_capture_disabled")
        with guarded() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            pin, page = _source_window(
                db, workspace, topic_id, body.revision_id, pin_id, label, body.center, cache
            )
            require(
                body.version_id == page.reference.version_id and body.ordinal in page.capture_starts,
                "research_selection_changed",
            )
            # Source and reading come from the saved pin, not the currently open desk.
            turn = checked(record(db, workspace, pin.kb_id, pin.reading_id))
            doc = _research_doc(db, workspace, pin.kb_id, turn, body.version_id, cache)
            proposal = capture(db, turn, doc, page, body)
            require(_head(db, workspace, topic_id).id == body.revision_id, STALE)
            return proposal
