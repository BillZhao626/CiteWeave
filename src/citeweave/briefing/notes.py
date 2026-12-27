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
from .contract import NotePipeline, Reading, ReadMethod, ReadNote, ReadPoint, ReadResult, Reference
from .gloss import VERSION, request, targets
from .record_notes import STAGE as LOG_STAGE
from .record_notes import correction, guard_record, record_request, review_record
from .record_parts import check_parts, checked_segments, part_request
from .review import Review, assess, inspect_notes
from .revise import REVISION, edit_request
from .scoped import STAGE, inspected, scoped_request, strict
from .sources import Binding, require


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
    return _source_key(workspace, b, p, {r.label: r for r in b.references})


def _source_key(workspace: UUID, b: Reading, p: ReadPoint, by_id: dict[str, Reference]) -> str:
    refs = [by_id[k] for k in p.labels]
    if any(r.cell is not None for r in refs):
        raise ValueError("reading_clause_not_prose")
    source = next(d.source for d in b.documents if d.source.version_id == refs[0].version_id)
    return content_hash(
        [
            "clause-1",
            *([p.marker.model_dump(mode="json")] if p.marker else []),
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


def _record_key(original: str, p: ReadPoint) -> str:
    return content_hash(["decision-log-1", original, p.record_role])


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
    record_labels: tuple[str, ...] | None = None,
    by_part: bool = False,
    admit: tuple[str, ...] | None = None,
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
        if base.reading.focus.target == "proceedings":
            require(
                bool(record_labels)
                and admit is not None
                and parallel_target is None
                and not scoped
                and labels is None,
                "reading_note_target",
            )
            if record_labels is None or admit is None:
                raise ValueError("reading_log_selection")
            items = tuple(p for p in targets(base) if p.target in record_labels)
            require(
                tuple(p.target for p in items) == record_labels and set(admit) <= set(record_labels),
                "reading_note_target",
            )
            if by_part:
                require(repair is None, "reading_field_repair")
                reviewed = check_parts(base, items, first.completion(part_request(base, first.model, items)))
            else:
                reviewed = review_record(
                    base, items, first.completion(record_request(base, first.model, items))
                )
            fixed: dict[str, Review] = {}
            if repair:
                require(
                    first.model == repair.model and first.model_sha256 == repair.model_sha256,
                    "reading_note_repair",
                )
                failed_rows = tuple(r for r in reviewed if r.issues)
                replacement = repair.completion(correction(base, first.model, failed_rows))
                fixed = {
                    r.point.target: r
                    for r in review_record(base, tuple(r.point for r in failed_rows), replacement)
                }
            verified = tuple(
                (
                    fixed.get(r.point.target, r),
                    repair if repair and r.point.target in fixed else first,
                    LOG_STAGE,
                )
                for r in reviewed
                if r.point.target in admit
            )
            counts["skipped"] += len(reviewed) - len(verified)
        elif base.reading.focus.target == "submissions":
            require(
                bool(labels)
                and admit is not None
                and scoped
                and not record_labels
                and not by_part
                and not parallel_target
                and set(admit) <= set(labels or ())
                and len(admit) == len(set(admit)),
                "reading_proposal_selection",
            )
            reviewed_items = evaluate(base, first, repair, scoped=True, labels=labels)
            verified = tuple(item for item in reviewed_items if item[0].point.target in (admit or ()))
            counts["skipped"] += len(reviewed_items) - len(verified)
        elif record_labels is not None or admit is not None or by_part:
            raise ValueError("reading_log_scope")
        elif parallel_target is not None:
            matches = [p for d in base.reading.documents for p in d.points if p.target == parallel_target]
            require(
                labels is None and not scoped and repair is None and len(matches) == 1, "reading_note_target"
            )
            (target,) = matches
            projected = first.completion(translate_request(base, first.model, target))
            verified = ((translated(base, target, projected), first, SPLIT_VERSION),)
        else:
            verified = evaluate(base, first, repair, scoped=scoped, labels=labels)
        hashes = {r.label: r.text_sha256 for r in base.reading.references}
        for review, receipt, stage in verified:
            if review.issues:
                counts["skipped"] += 1
                continue
            p = review.point
            binding = source_key(workspace, base.reading, p)
            if stage == LOG_STAGE:
                binding = _record_key(binding, p)
            note = ReadNote(
                text=review.text,
                model=receipt.model,
                model_sha256=receipt.model_sha256,
                request_sha256=sha256(receipt.wire).hexdigest(),
                response_sha256=sha256(receipt.response).hexdigest(),
                source_key=binding,
                pipeline=stage,
                methods=tuple(
                    ReadMethod(text=line, text_sha256=hashes[p.continuation[i]])
                    for i, line in enumerate(review.methods)
                ),
            )
            prev = db.scalar(select(NoteRow).where(NoteRow.binding == binding))
            # Retain the original JSON and digest on reimport of earlier receipts.
            payload = note.model_dump(mode="json", exclude=set() if note.methods else {"methods"})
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


def _read_notes(db: Session, workspace: UUID, kb: UUID, keys: tuple[str, ...]) -> dict[str, NoteRow]:
    if not keys:
        return {}
    return {
        row.binding: row
        for row in db.scalars(
            select(NoteRow).where(
                NoteRow.workspace_id == workspace,
                NoteRow.kb_id == kb,
                NoteRow.binding.in_(keys),
            )
        )
    }


def _verify_note(
    record: NoteRow, version: UUID, p: ReadPoint, text: dict[str, str], clause: str, log: str | None = None
) -> ReadNote:
    require(
        record.version_id == version and content_hash(record.payload) == record.digest, "reading_note_invalid"
    )
    note = ReadNote.model_validate(record.payload)
    require(
        note.source_key == record.binding == (log if note.pipeline == LOG_STAGE else clause)
        and (bool(note.methods) or not assess(p, text, note.text).issues),
        "reading_note_invalid",
    )
    return note


def proposal_aids(
    db: Session,
    binding: Binding,
    b: Reading,
    refs: tuple[Reference, ...],
    points: tuple[ReadPoint, ...],
    text: dict[str, str],
) -> dict[str, str]:
    """Resolve plain proposal translations on a read-only page, including uncited groups."""
    if not settings().reading_notes_enabled or not points:
        return {}
    workspace = binding.scope.workspace_id
    require(
        binding.scope.kb_id == b.kb_id
        and refs
        and all(r.version_id == binding.scope.revision_id for r in refs),
        "reading_clause_scope",
    )
    require(b.focus.target == "submissions" and all(p.category == "proposal" for p in points))
    by_id = {r.label: r for r in refs}
    keys = {p: _source_key(workspace, b, p, by_id) for p in points}
    stored = _read_notes(db, workspace, b.kb_id, tuple(keys.values()))
    out = {}
    for p, key in keys.items():
        if record := stored.get(key):
            version = by_id[p.quotation[0]].version_id
            note = _verify_note(record, version, p, text, key)
            require(
                not note.methods and note.pipeline not in (SPLIT_VERSION, LOG_STAGE), "reading_note_invalid"
            )
            out[p.quotation[0]] = note.text
    return out


def annotated(db: Session, workspace: UUID, result: ReadResult) -> Reading:
    b = result.reading
    if not settings().reading_notes_enabled or not b.references:
        return b
    keys = {
        p: source_key(workspace, b, p)
        for d in b.documents
        for p in (*d.points, *d.agenda_examples)
        if not p.proposal_heading
    }
    if not keys:
        return b
    local = {p: _record_key(key, p) for p, key in keys.items() if p.record_role}
    notes = _read_notes(db, workspace, b.kb_id, (*keys.values(), *local.values()))
    if not notes:
        return b
    text = {e.label: e.text for e in result.excerpts}
    updated = []
    for d in b.documents:
        points = []
        for p in (*d.points, *d.agenda_examples):
            if p.proposal_heading:
                points.append(p)
                continue
            log_scope = b.focus.target == "proceedings" or p in d.agenda_examples
            record = notes.get(local.get(p, "")) or notes.get(keys[p])
            if record:
                note = _verify_note(record, d.source.version_id, p, text, keys[p], local.get(p))
                if note.methods:
                    require(
                        log_scope
                        and not checked_segments(
                            result, p, note.text, tuple(m.text for m in note.methods)
                        ).issues,
                        "reading_note_invalid",
                    )
                elif note.pipeline == LOG_STAGE:
                    require(
                        log_scope and not guard_record(p, text, note.text),
                        "reading_note_invalid",
                    )
                p = p.model_copy(update={"note": note})
            points.append(p)
        updated.append(
            d.model_copy(
                update={
                    "points": tuple(points[: len(d.points)]),
                    "agenda_examples": tuple(points[len(d.points) :]),
                }
            )
        )
    return b.model_copy(update={"documents": tuple(updated)})
