"""Optional group bookmarks. Never a source of evidence or a conversation head."""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from citeweave.catalog import authorized_kb
from citeweave.document_profiles import content_hash
from citeweave.domain import ReadingGroupRow, ReadingTurnRow

from .contract import Fixed, HeaderCheck
from .header_sources import confirm_headers, eligible
from .sources import ProjectionCache, bindings, require


class Membership(Fixed):
    # Empty means forget. Retaining the revision fences a delayed initial save.
    checks: tuple[HeaderCheck, ...] = Field(max_length=4)

    @field_validator("checks")
    @classmethod
    def distinct(cls, checks):
        if len({c.version_id for c in checks}) != len(checks):
            raise ValueError("reading_duplicate_member")
        return checks


class GroupChange(Membership):
    expected_head: UUID
    expected_revision: UUID | None


class SavedGroup(Fixed):
    thread_id: UUID
    revision: UUID | None
    # None with an existing revision means a member is no longer available.
    # Never expose a partial list or replace a file with its latest version.
    checks: tuple[HeaderCheck, ...] | None = Field(max_length=4)


def _digest(thread_id: UUID, revision: UUID, payload: dict) -> str:
    return content_hash([str(thread_id), str(revision), payload])


def _load(db: Session, thread: UUID) -> tuple[ReadingGroupRow | None, tuple[HeaderCheck, ...]]:
    row = db.get(ReadingGroupRow, thread, populate_existing=True)
    if row is None:
        return None, ()
    require(row.digest == _digest(thread, row.revision, row.payload), "reading_group_invalid")
    return row, Membership.model_validate(row.payload).checks


def saved(db: Session, workspace: UUID, kb: UUID, thread: UUID) -> SavedGroup:
    """Only called after the route authorized the thread root. Never open a file on GET."""
    row, checks = _load(db, thread)
    if checks:
        try:
            members = bindings(db, workspace, kb, tuple(c.version_id for c in checks))
            require(all(eligible(b) for b in members), "reading_header_changed")
        except HTTPException as exc:
            if exc.status_code not in (404, 409, 413):
                raise
            return SavedGroup(thread_id=thread, revision=row.revision, checks=None)
    return SavedGroup(thread_id=thread, revision=row.revision if row else None, checks=checks)


def change(
    db: Session, workspace: UUID, kb: UUID, thread: UUID, body: GroupChange, cache: ProjectionCache
) -> SavedGroup:
    """Serialize small membership updates with commits, without updating an answer."""
    ids = tuple(c.version_id for c in body.checks)
    # The caller has already checked this workspace, root and expected head.
    before = bindings(db, workspace, kb, ids) if ids else ()
    if before:
        confirm_headers(db, before, body.checks, cache)
    authorized_kb(db, kb, workspace, lock=True)
    require(
        not db.scalar(select(ReadingTurnRow.id).where(ReadingTurnRow.parent_id == body.expected_head)),
        "reading_stale_head",
    )
    row, old = _load(db, thread)
    revision = row.revision if row else None
    if old != body.checks:
        require(revision == body.expected_revision, "reading_group_changed")
        if before:
            require(before == bindings(db, workspace, kb, ids), "reading_version_changed")
            confirm_headers(db, before, body.checks, cache)
        if row is None:
            row = ReadingGroupRow(thread_id=thread)
            db.add(row)
        revision = uuid4()
        row.revision = revision
        row.payload = Membership(checks=body.checks).model_dump(mode="json")
        row.digest = _digest(thread, revision, row.payload)
        db.flush()
    # A lost acknowledgement can be retried without allocating another revision.
    return SavedGroup(thread_id=thread, revision=revision, checks=body.checks)
