"""Search past questions inside a single authorized reading library."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import cast, func, literal, select, tuple_
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH
from sqlalchemy.orm import Session

from citeweave.document_profiles import content_hash
from citeweave.domain import ReadingTurnRow as Row
from citeweave.domain import VersionRow

from .contract import Fixed, Reading, ReadRequest, SourceBrief
from .sources import require

# Same literal normalization in the database and in the browser's highlighter.
# Do not interpret syntax from technical questions as wildcards or regex.
FOLD = "ABCDEFGHIJKLMNOPQRSTUVWXYZ \t\r\n\u00a0\u3000"
TO = "abcdefghijklmnopqrstuvwxyz"
PAGE = 12


def folded(value: str) -> str:
    return value.translate(str.maketrans(FOLD[:26], TO, FOLD[26:]))


# Scope *inside* one document. In a comparison, one side may have only a
# byline while the other has a whole chapter. Filter before taking a page.
# This is a constant path. Neither a fragment nor a UUID becomes an expression.
_CONTENT = """$.documents[*] ? (
    @.source.version_id == $id && (
        exists(@.points[*] ? (@.category != "identity")) ||
        exists(@.chapters[0]) || exists(@.agenda_examples[0]) ||
        @.grid.type() == "object"
    )
)"""
ContentKind = Literal["passage", "outline", "table", "scope"]


class PastQuery(Fixed):
    text: str = Field(max_length=1200)
    before: UUID | None = None
    evidence_version: UUID | None = None

    @model_validator(mode="after")
    def meaningful(self) -> Self:
        file_only = self.text == "" and self.evidence_version is not None
        if "\x00" in self.text or (not file_only and not folded(self.text).strip()):
            raise ValueError("question_fragment_required")
        return self


class PastQuestion(Fixed):
    id: UUID
    thread_id: UUID
    created_at: datetime
    question: str
    previous: str | None
    sources: tuple[str, ...] | None
    repeated_display: bool
    evidence_kind: ContentKind | None = Field(default=None, exclude_if=lambda v: v is None)
    reply_to_question: str | None = Field(default=None, exclude_if=lambda v: v is None)


class PastPage(Fixed):
    kb_id: UUID
    before: UUID | None
    items: tuple[PastQuestion, ...]
    more: bool
    evidence_version: UUID | None = Field(default=None, exclude_if=lambda v: v is None)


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
    metadata: dict[str, bool | set[str]] = {
        "id": True,
        "thread_id": True,
        "created_at": True,
        "request": {"thread_id", "expected_head"},
        "choice": {"turn_id"},
        "focus": {"turn_id"},
    }
    return a.model_dump(exclude=metadata) == b.model_dump(exclude=metadata)


def _kind(document: SourceBrief, notice: str | None) -> ContentKind | None:
    if document.grid:
        return "table"
    if any(point.category != "identity" for point in document.points):
        return "scope" if notice else "passage"
    if document.chapters or document.agenda_examples:
        return "outline"
    return None


def _content(value: Reading, version: UUID) -> ContentKind:
    # Recheck the selected side of the verified receipt, including on page turns.
    for document in value.documents:
        if document.source.version_id == version:
            if kind := _kind(document, value.scope_notice):
                return kind
    raise HTTPException(409, "reading_history_invalid")


def _anchor_question(seen: dict[UUID, Reading], value: Reading) -> str | None:
    # Navigation only. Opening still walks and verifies the full chain.
    if not value.request.reply_to:
        return None
    target = seen.get(value.request.reply_to)
    if (
        not target
        or target.id == value.id
        or target.thread_id != value.thread_id
        or target.request.version_ids != value.request.version_ids
        or target.request.header_checks != value.request.header_checks
        or not target.references
        or target.focus.purpose == "clarify"
    ):
        raise HTTPException(409, "reading_history_invalid")
    return target.request.question


def search_questions(db: Session, workspace: UUID, kb: UUID, query: PastQuery) -> PastPage:
    """Return navigation metadata only. Opening a turn still requires full hydration."""
    scope = select(Row).where(Row.workspace_id == workspace, Row.kb_id == kb)
    matches = scope
    version = query.evidence_version
    if version:
        if (
            db.scalar(
                select(VersionRow.id).where(
                    VersionRow.kb_id == kb, VersionRow.id == version, VersionRow.status == "READY"
                )
            )
            is None
        ):
            raise HTTPException(404, "reading_source_unavailable")
        matches = matches.where(
            func.jsonb_path_exists(
                Row.payload, cast(_CONTENT, JSONPATH), literal({"id": str(version)}, type_=JSONB)
            )
        )
    fragment = folded(query.text)
    if fragment:
        prompt = func.translate(Row.payload["request"]["question"].as_string(), FOLD, TO)
        matches = matches.where(func.strpos(prompt, fragment) > 0)
    if query.before is not None:
        cursor = checked(record(db, workspace, kb, query.before))
        if version:
            _content(cursor, version)
            require(fragment in folded(cursor.request.question), "reading_history_invalid")
        matches = matches.where(tuple_(Row.created_at, Row.id) < (cursor.created_at, cursor.id))
    ordered = matches.order_by(Row.created_at.desc(), Row.id.desc())
    rows = db.scalars(ordered.limit(PAGE + 1)).all()
    readings = [checked(row) for row in rows[:PAGE]]
    seen = {v.id: v for v in readings}
    missing = {v.request.expected_head for v in readings if v.request.expected_head} - seen.keys()
    if version:
        missing.update(
            v.request.reply_to for v in readings if v.request.reply_to and v.request.reply_to not in seen
        )
    if missing:
        seen.update((row.id, checked(row)) for row in db.scalars(scope.where(Row.id.in_(missing))))

    # Avoid exposing document metadata from an unavailable version. Search is not
    # an evidence path. Only the caller-supplied filter ID can be echoed.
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
        available = ready.issuperset(val.request.version_ids)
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
                sources=labels if available else None,
                evidence_kind=_content(val, version) if version else None,
                reply_to_question=_anchor_question(seen, val) if version and available else None,
            )
        )
    return PastPage(
        kb_id=kb, before=query.before, items=tuple(result), more=len(rows) > PAGE, evidence_version=version
    )
