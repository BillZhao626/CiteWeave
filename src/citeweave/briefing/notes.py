"""Single-source local reading aids. Reuse requires an identical evidence group.

Only an explicit local operator imports verified, complete provider receipts. This
module has no HTTP ingestion surface, network code or implicit generation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from citeweave.document_profiles import content_hash
from citeweave.domain import ReadingNoteRow as NoteRow
from citeweave.settings import settings

from .clauses import SPLIT_VERSION, translate_request, translated
from .contract import NotePipeline, Reading, ReadNote, ReadPoint, ReadResult
from .gloss import VERSION, request, targets
from .review import Review, assess, inspect_notes
from .revise import REVISION, edit_request
from .scoped import STAGE, inspected, scoped_request, strict
from .sources import require


@dataclass(frozen=True)
class Receipt:
    wire: bytes
    response: bytes
    model_sha256: str

    @property
    def model(self) -> str:
        return json.loads(self.wire)["model"]

    def completion(self, expected: dict) -> str:
        body = json.loads(self.wire)
        if (
            json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode() != self.wire
            or body != expected
        ):
            raise ValueError("reading_note_wire")
        data = json.loads(self.response)
        choices = data.get("choices", ())
        if data.get("model") != self.model or len(choices) != 1 or choices[0].get("finish_reason") != "stop":
            raise ValueError("reading_note_response")
        completion = choices[0]["message"]
        if (
            completion.get("role") != "assistant"
            or not isinstance(completion.get("content"), str)
            or completion.get("tool_calls")
        ):
            raise ValueError("reading_note_content")
        return completion["content"]


# Frozen clause-1 reference shape. Neither a UI label nor a newly added
# transport field is evidence. A new kind of evidence needs its own key.
_CLAUSE_1 = frozenset(
    {"version_id", "ordinal", "block_id", "location", "section", "evidence_ids", "text_sha256"}
)


def source_key(workspace: UUID, b: Reading, p: ReadPoint) -> str:
    by_id = {r.label: r for r in b.references}
    refs = [by_id[k] for k in p.labels]
    if any(r.cell is not None for r in refs):
        raise ValueError("reading_clause_not_prose")
    source = next(d.source for d in b.documents if d.source.version_id == refs[0].version_id)
    return content_hash(
        [
            "clause-1",
            str(workspace),
            str(b.kb_id),
            str(source.version_id),
            source.source_sha256,
            source.canonical_sha256,
            source.kind,
            p.category,
            p.qualifications,
            len(p.continuation),
            [r.model_dump(mode="json", include=set(_CLAUSE_1)) for r in refs],
        ]
    )


def evaluate(
    control: ReadResult,
    first: Receipt,
    repair: Receipt | None = None,
    *,
    scoped: bool = False,
    labels: tuple[str, ...] | None = None,
) -> tuple[tuple[Review, Receipt, NotePipeline], ...]:
    entries = targets(control)
    if labels is not None:
        entries = tuple(p for p in entries if p.target in labels)
        if tuple(p.target for p in entries) != labels or any(p.note for p in entries):
            raise ValueError("reading_import_scope")
    initial = inspect_notes(control, first.completion(request(control, first.model, entries)), entries)
    if scoped:
        initial = strict(control, initial)
    failed = tuple(r for r in initial if r.issues)
    if repair is None:
        return tuple((r, first, VERSION) for r in initial)
    if not failed or repair.model != first.model or repair.model_sha256 != first.model_sha256:
        raise ValueError("reading_note_repair")
    if scoped:
        corrected = iter(
            inspected(control, failed, repair.completion(scoped_request(control, first.model, failed)))
        )
        return tuple((next(corrected), repair, STAGE) if r.issues else (r, first, VERSION) for r in initial)
    wire = edit_request(control, first.model, failed)
    fixed = iter(inspect_notes(control, repair.completion(wire), tuple(x.point for x in failed)))
    return tuple((next(fixed), repair, REVISION) if r.issues else (r, first, VERSION) for r in initial)


def install(
    workspace: UUID,
    kb: UUID,
    turn: UUID,
    first: Receipt,
    repair: Receipt | None = None,
    *,
    parallel_target: str | None = None,
    scoped: bool = False,
    labels: tuple[str, ...] | None = None,
) -> dict[str, int]:
    """Run locally against a fresh, authorized, persisted reading, never against
    a client-provided paragraph. Never replace a prior published interpretation.
    """
    from citeweave.catalog import authorized_kb

    from .api import _hydrate, _record, guarded

    counts = {"stored": 0, "skipped": 0, "unchanged": 0}
    with guarded() as db:
        authorized_kb(db, kb, workspace, lock=True)
        base = _hydrate(db, workspace, _record(db, workspace, kb, turn))
        by_label = {r.label: r.version_id for r in base.reading.references}
        verified: tuple[tuple[Review, Receipt, NotePipeline], ...]
        if parallel_target is not None:
            matches = [p for d in base.reading.documents for p in d.points if p.target == parallel_target]
            require(
                labels is None and not scoped and repair is None and len(matches) == 1, "reading_note_target"
            )
            (target,) = matches
            projected = first.completion(translate_request(base, first.model, target))
            verified = ((translated(base, target, projected), first, SPLIT_VERSION),)
        else:
            verified = evaluate(base, first, repair, scoped=scoped, labels=labels)
        for review, receipt, stage in verified:
            if review.issues:
                counts["skipped"] += 1
                continue
            p = review.point
            binding = source_key(workspace, base.reading, p)
            note = ReadNote(
                text=review.text,
                model=receipt.model,
                model_sha256=receipt.model_sha256,
                request_sha256=sha256(receipt.wire).hexdigest(),
                response_sha256=sha256(receipt.response).hexdigest(),
                source_key=binding,
                pipeline=stage,
            )
            prev = db.scalar(select(NoteRow).where(NoteRow.binding == binding))
            payload = note.model_dump(mode="json")
            digest = content_hash(payload)
            if prev:
                require(prev.payload == payload and prev.digest == digest, "reading_note_conflict")
                counts["unchanged"] += 1
                continue
            db.add(
                NoteRow(
                    id=uuid4(),
                    workspace_id=workspace,
                    kb_id=kb,
                    version_id=by_label[p.target],
                    turn_id=turn,
                    binding=binding,
                    payload=payload,
                    digest=digest,
                    created_at=db.scalar(select(func.clock_timestamp())),
                )
            )
            counts["stored"] += 1
        db.flush()
    return counts


def annotated(db: Session, workspace: UUID, result: ReadResult) -> Reading:
    b = result.reading
    if not settings().reading_notes_enabled or not b.references:
        return b
    keys = {p: source_key(workspace, b, p) for d in b.documents for p in d.points}
    if not keys:
        return b
    notes = {
        row.binding: row
        for row in db.scalars(
            select(NoteRow).where(
                NoteRow.workspace_id == workspace,
                NoteRow.kb_id == b.kb_id,
                NoteRow.binding.in_(keys.values()),
            )
        )
    }
    if not notes:
        return b
    text = {e.label: e.text for e in result.excerpts}
    updated = []
    for d in b.documents:
        points = []
        for p in d.points:
            record = notes.get(keys[p])
            if record:
                require(
                    record.version_id == d.source.version_id
                    and content_hash(record.payload) == record.digest,
                    "reading_note_invalid",
                )
                note = ReadNote.model_validate(record.payload)
                require(
                    note.source_key == keys[p] and not assess(p, text, note.text).issues,
                    "reading_note_invalid",
                )
                p = p.model_copy(update={"note": note})
            points.append(p)
        updated.append(d.model_copy(update={"points": tuple(points)}))
    return b.model_copy(update={"documents": tuple(updated)})
