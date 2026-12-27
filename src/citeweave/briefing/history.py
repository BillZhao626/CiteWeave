"""Search past questions inside a single authorized reading library."""

from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, field_validator
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from citeweave.document_profiles import content_hash
from citeweave.domain import ReadingTurnRow as Row
from citeweave.domain import VersionRow

from .contract import Fixed, Reading, ReadRequest
from .sources import require

# Same literal normalization in the database and in the browser's highlighter.
# Do not interpret syntax from technical questions as wildcards or regex.
FOLD = "ABCDEFGHIJKLMNOPQRSTUVWXYZ \t\r\n\u00a0\u3000"
TO = "abcdefghijklmnopqrstuvwxyz"
PAGE = 12


def folded(value: str) -> str:
    return value.translate(str.maketrans(FOLD[:26], TO, FOLD[26:]))


class PastQuery(Fixed):
    text: str = Field(min_length=1, max_length=1200)
    before: UUID | None = None

    @field_validator("text")
    @classmethod
    def meaningful(cls, value: str) -> str:
        if not folded(value).strip() or "\x00" in value:
            raise ValueError("question_fragment_required")
        return value


class PastQuestion(Fixed):
    id: UUID
    thread_id: UUID
    created_at: datetime
    question: str
    previous: str | None
    sources: tuple[str, ...] | None
    repeated_display: bool


class PastPage(Fixed):
    kb_id: UUID
    before: UUID | None
    items: tuple[PastQuestion, ...]
    more: bool


def record(db: Session, workspace: UUID, kb: UUID, turn: UUID) -> Row:
    row = db.scalar(select(Row).where(Row.id == turn, Row.workspace_id == workspace, Row.kb_id == kb))
    if row is None:
        raise HTTPException(404, "reading_not_found")
    return row


def checked(row: Row) -> Reading:
    require(row.digest == content_hash(row.payload), "reading_history_invalid")
    val = Reading.model_validate(row.payload)
    require(
        val.id == row.id
        and val.kb_id == row.kb_id
        and val.thread_id == row.thread_id
        and val.request.expected_head == row.parent_id
        and val.created_at == row.created_at
        and (val.request.thread_id or val.id) == val.thread_id
        and row.fingerprint == fingerprint(row.kb_id, val.request),
        "reading_history_invalid",
    )
    return val


def fingerprint(kb: UUID, request: ReadRequest) -> str:
    return content_hash([str(kb), request.model_dump(mode="json")])


def previous(db: Session, workspace: UUID, kb: UUID, request: ReadRequest) -> Reading | None:
    if not request.thread_id or not request.expected_head:
        return None
    prior = record(db, workspace, kb, request.expected_head)
    require(
        prior.thread_id == request.thread_id
        and not db.scalar(select(Row.id).where(Row.parent_id == prior.id)),
        "reading_stale_head",
    )
    return checked(prior)


def reply_context(db: Session, workspace: UUID, kb: UUID, request: ReadRequest) -> Reading:
    """Resolve only an ancestor of this head. A reference grants no permission.

    One scoped walk, independent of creation timestamps. Stop at the selected
    answer, verify the intervening receipts, and never undo a later clear.
    UNION on the two IDs also terminates on a corrupt cyclic input.
    """
    if not request.reply_to or not request.expected_head or not request.thread_id:
        raise HTTPException(409, "reading_reply_unavailable")
    ids = select(Row.id, Row.parent_id).where(
        Row.workspace_id == workspace, Row.kb_id == kb, Row.thread_id == request.thread_id
    )
    path = ids.where(Row.id == request.expected_head).cte("ancestors", recursive=True)
    path = path.union(ids.join(path, Row.id == path.c.parent_id).where(path.c.id != request.reply_to))
    rows = select(Row).join(path, Row.id == path.c.id)
    anchor = None
    for row in db.scalars(rows.execution_options(yield_per=8)):
        value = checked(row)
        if row.id == request.reply_to:
            anchor = value
        elif value.focus.origin == "cleared" and set(value.effective_ids).intersection(request.version_ids):
            raise HTTPException(409, "reading_reply_cleared")
    if (
        not anchor
        or not anchor.references
        or anchor.focus.purpose == "clarify"
        or anchor.request.version_ids != request.version_ids
        or anchor.request.header_checks != request.header_checks
    ):
        raise HTTPException(409, "reading_reply_unavailable")
    return anchor


def context_for_replay(db: Session, workspace: UUID, kb: UUID, request: ReadRequest) -> Reading | None:
    """Reopen the historical proof even after new writes have been disabled."""
    if request.reply_to:
        return reply_context(db, workspace, kb, request)
    if request.expected_head:
        return checked(record(db, workspace, kb, request.expected_head))
    return None


def same_display(a: Reading, b: Reading) -> bool:
    # Do not fold different corrections, selected versions, answers or evidence.
    # Only turn-local linkage and creation time can differ. The two turn IDs
    # still have independent links, and opening each verifies its own source.
    if a.request.question != b.request.question or a.request.version_ids != b.request.version_ids:
        return False
    metadata = {
        "id": True,
        "thread_id": True,
        "created_at": True,
        "request": {"thread_id", "expected_head"},
        "choice": {"turn_id"},
        "focus": {"turn_id"},
    }
    return a.model_dump(exclude=metadata) == b.model_dump(exclude=metadata)


def search_questions(db: Session, workspace: UUID, kb: UUID, query: PastQuery) -> PastPage:
    """Return navigation metadata only. Opening a turn still requires full hydration."""
    scope = select(Row).where(Row.workspace_id == workspace, Row.kb_id == kb)
    prompt = func.translate(Row.payload["request"]["question"].as_string(), FOLD, TO)
    matches = scope.where(func.strpos(prompt, folded(query.text)) > 0)
    if query.before is not None:
        cursor = checked(record(db, workspace, kb, query.before))
        matches = matches.where(tuple_(Row.created_at, Row.id) < (cursor.created_at, cursor.id))
    ordered = matches.order_by(Row.created_at.desc(), Row.id.desc())
    rows = db.scalars(ordered.limit(PAGE + 1)).all()
    readings = [checked(row) for row in rows[:PAGE]]
    seen = {v.id: v for v in readings}
    missing = {v.request.expected_head for v in readings if v.request.expected_head} - seen.keys()
    if missing:
        seen.update((row.id, checked(row)) for row in db.scalars(scope.where(Row.id.in_(missing))))

    # Avoid exposing document metadata from an unavailable version. Search is not
    # an evidence path; it never returns excerpts, cached claims or version IDs.
    requested = {vid for v in readings for vid in v.request.version_ids}
    ready = (
        set(
            db.scalars(
                select(VersionRow.id).where(
                    VersionRow.kb_id == kb, VersionRow.id.in_(requested), VersionRow.status == "READY"
                )
            )
        )
        if requested
        else set()
    )
    result: list[PastQuestion] = []
    for index, val in enumerate(readings):
        previous = None
        if parent := val.request.expected_head:
            prior = seen.get(parent)
            if prior is None or prior.thread_id != val.thread_id or prior.id == val.id:
                raise HTTPException(409, "reading_history_invalid")
            previous = prior.request.question
        labels = tuple(
            f"{d.source.version_label or d.source.filename} · v{d.source.sequence}" for d in val.documents
        )
        result.append(
            PastQuestion(
                id=val.id,
                thread_id=val.thread_id,
                created_at=val.created_at,
                question=val.request.question,
                previous=previous,
                repeated_display=(
                    index > 0
                    and result[-1].sources is not None
                    and result[-1].previous == previous
                    and same_display(readings[index - 1], val)
                ),
                sources=labels if ready.issuperset(val.request.version_ids) else None,
            )
        )
    return PastPage(kb_id=kb, before=query.before, items=tuple(result), more=len(rows) > PAGE)
