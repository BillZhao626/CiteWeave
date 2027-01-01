"""Read two independent studies together. Never merge topics or generate evidence."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import Depends, HTTPException, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session, aliased

from citeweave.document_profiles import content_hash
from citeweave.domain import ResearchPairRow as Pair
from citeweave.domain import ResearchRevisionRow as Revision
from citeweave.settings import settings

from .api import guarded
from .research_api import _head, _require_areas, _topic_lock, _view, state
from .research_contract import ResearchTopic, TopicHeading, TopicState
from .research_pair_contract import PairChoice, PairedReading, SavePair, Unpair
from .sources import ProjectionCache, require

PATH = "/v1/research-pairs/{topic_id}"
INVALID = "research_pair_invalid"
STALE = "research_pair_changed"


def enabled() -> bool:
    cfg = settings()
    return cfg.reading_research_enabled and cfg.reading_pdf_areas_enabled and cfg.reading_figure_notes_enabled


def _guard(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    _require_areas()
    require(enabled(), "research_pair_disabled")


def _latest(ws: UUID):
    child = aliased(Pair)
    return select(Pair).where(
        Pair.workspace_id == ws,
        ~select(child.id).where(child.parent_id == Pair.id).exists(),
    )


def headings(db: Session, ws: UUID, items: list[TopicHeading]) -> tuple[TopicHeading, ...]:
    if not enabled():
        return tuple(items)
    keys = [t.topic_id for t in items if not t.pdf_areas]
    # Only a pointer on the text side. Neither the target nor a note goes into the list.
    paired = (
        set(
            db.scalars(
                _latest(ws)
                .with_only_columns(Pair.topic_id)
                .where(Pair.topic_id.in_(keys), Pair.figure_revision_id.is_not(None))
            )
        )
        if keys
        else set()
    )
    return tuple(
        t
        if t.pdf_areas
        else t.model_copy(update={"figure_notes": "open" if t.topic_id in paired else "start"})
        for t in items
    )


def _digest(row: Pair) -> str:
    return content_hash(
        [
            str(row.id),
            str(row.topic_id),
            str(row.workspace_id),
            str(row.parent_id),
            str(row.text_revision_id),
            str(row.figure_revision_id),
            row.created_at.astimezone(UTC).isoformat(),
            row.payload,
        ]
    )


def _command(row: Pair) -> SavePair:
    require(row.digest == _digest(row), INVALID)
    cmd = SavePair.model_validate(row.payload)
    link = cmd.change
    require(
        cmd.operation_id == row.id
        and cmd.expected == row.parent_id
        and cmd.text_revision_id == row.text_revision_id
        and row.figure_revision_id == (link.figure_revision_id if isinstance(link, PairChoice) else None),
        INVALID,
    )
    return cmd


def _snapshot(db: Session, ws: UUID, topic_id: UUID, revision_id: UUID) -> TopicState:
    row = db.get(Revision, revision_id)
    if not row or row.topic_id != topic_id or row.workspace_id != ws:
        raise HTTPException(409, INVALID)
    return state(row)


def _newer(left: ResearchTopic, right: ResearchTopic, ids: tuple[UUID, ...]) -> bool:
    return any(e.updates for e in left.entries) or any(e.updates for e in right.entries if e.id in ids)


def _reading(
    db: Session, ws: UUID, row: Revision, pair: Pair | None, cache: ProjectionCache, *, saving: bool = False
) -> PairedReading:
    left = _view(db, ws, row, cache)
    require(not left.pdf_areas, "research_text_topic_required")
    result = PairedReading(
        text=left,
        revision_id=pair.id if pair else None,
        updated=pair.created_at if pair else None,
        status="empty",
    )
    if pair is None:
        return result
    link = _command(pair).change
    if isinstance(link, Unpair):
        return result

    # Previously removed or inaccessible evidence must never reappear from an older revision.
    unavailable = result.model_copy(update={"status": "unavailable"})
    previous = _snapshot(db, ws, row.topic_id, pair.text_revision_id)
    present = state(row)
    if not {p.id for p in previous.pins} <= {p.id for p in present.pins}:
        return unavailable
    try:
        other = _head(db, ws, link.figure_topic_id)
        require(not saving or other.id == link.figure_revision_id, STALE)
        right = _view(db, ws, other, cache)
    except HTTPException as exc:
        if not saving and (exc.status_code in {403, 404} or exc.detail == "reading_source_not_ready"):
            return unavailable
        raise
    require(right.pdf_areas, "research_figure_topic_required")
    before = _snapshot(db, ws, other.topic_id, link.figure_revision_id)
    old_areas = {p.id: p for p in before.pins}
    areas = {p.id: p for p in state(other).pins}
    require(set(link.selections) <= old_areas.keys(), "research_selection_changed")
    if any(areas.get(k) != old_areas[k] for k in link.selections):
        return unavailable
    # Changing the reading position, a separate personal note or an unselected
    # rectangle is not a change of evidence.
    newer = _newer(left, right, link.selections)
    require(not (saving and link.checked and newer), "research_newer_source")
    stale = newer or present.pins != previous.pins
    return result.model_copy(
        update={
            "status": "recheck" if stale else "recorded",
            "figures": right,
            "selections": link.selections,
            "note": link.note,
            "checked": link.checked and not stale,
        }
    )


def save(db: Session, ws: UUID, topic_id: UUID, body: SavePair, cache: ProjectionCache) -> PairedReading:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": f"cw-research-pair-operation:{body.operation_id}"},
    )
    change = body.change
    keys = {topic_id}
    if isinstance(change, PairChoice):
        keys.add(change.figure_topic_id)
    for key in sorted(keys):
        _topic_lock(db, key)
    row = _head(db, ws, topic_id)
    previous = db.scalars(_latest(ws).where(Pair.topic_id == topic_id)).one_or_none()
    seen = db.get(Pair, body.operation_id)
    if seen:
        require(
            seen.workspace_id == ws and seen.topic_id == topic_id and _command(seen) == body,
            "research_operation_conflict",
        )
        # Retrying an old key cannot undo a later withdrawal.
        return _reading(db, ws, row, previous, cache)
    require(body.text_revision_id == row.id and body.expected == (previous.id if previous else None), STALE)
    if previous:
        _command(previous)
    if isinstance(change, Unpair):
        require(previous is not None and previous.figure_revision_id is not None, STALE)
    new = Pair(
        id=body.operation_id,
        topic_id=topic_id,
        workspace_id=ws,
        parent_id=body.expected,
        text_revision_id=row.id,
        created_at=datetime.now(UTC),
        payload=body.model_dump(mode="json"),
        figure_revision_id=change.figure_revision_id if isinstance(change, PairChoice) else None,
    )
    new.digest = _digest(new)
    result = _reading(db, ws, row, new, cache, saving=True)
    require(result.status != "unavailable", STALE)
    db.add(new)
    db.flush()
    return result


def mount(app, principal, cache: ProjectionCache):
    @app.get(PATH, response_model=PairedReading)
    def paired_reading(topic_id: UUID, response: Response, workspace=Depends(principal)):
        _guard(response)
        with guarded() as db:
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            row = _head(db, workspace, topic_id)
            latest = db.scalars(_latest(workspace).where(Pair.topic_id == topic_id)).one_or_none()
            return _reading(db, workspace, row, latest, cache)

    @app.put(PATH, response_model=PairedReading)
    def revise_pair(topic_id: UUID, body: SavePair, response: Response, workspace=Depends(principal)):
        _guard(response)
        with guarded() as db:
            return save(db, workspace, topic_id, body, cache)
