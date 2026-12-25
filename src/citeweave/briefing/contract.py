"""Immutable document briefs. No model or mutable conversation state is implied."""

from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from citeweave.evidence import Box

Purpose = Literal["overview", "compare", "status", "find", "clarify"]
Category = Literal[
    "identity", "decision", "proposal", "observation", "open", "unapproved", "finding", "summary", "mention"
]
FilterCategory = Literal["decision", "proposal", "open", "unapproved"]
NotePipeline = Literal["reading-clauses-v2", "reading-editor-v3", "reading-parallel-v1", "reading-scope-v4"]
ContextSource = Literal["explicit", "continued", "cleared", "none", "returned", "matched"]
Passage = Literal["passage", "clock", "duration", "people", "money", "ratio", "study", "table"]


class Fixed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ReadingScope(Fixed):
    version_ids: tuple[UUID, ...] = Field(min_length=1, max_length=4)

    @field_validator("version_ids")
    @classmethod
    def unique(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("duplicate_source_version")
        return value


class ReadingCoverage(Fixed):
    version_id: UUID
    paragraphs: int = Field(ge=0)
    headings: int = Field(ge=0)
    table_blocks: int = Field(ge=0)
    readable_tables: int = Field(default=0, ge=0)
    gaps: int = Field(ge=0)


class ReadRequest(ReadingScope):
    question: str = Field(min_length=1, max_length=1200)
    thread_id: UUID | None = None
    expected_head: UUID | None = None

    @field_validator("question")
    @classmethod
    def meaningful(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("question_required")
        return value

    @model_validator(mode="after")
    def snapshot(self):
        if bool(self.thread_id) != bool(self.expected_head):
            raise ValueError("reading_head_required")
        return self


class ReadingFocus(Fixed):
    topic: str
    terms: tuple[str, ...]
    origin: ContextSource
    turn_id: UUID | None
    purpose: Purpose
    refinements: tuple[str, ...] = ()
    aspects: tuple[str, ...] = ()
    amount_terms: tuple[str, ...] = ()
    target: Passage | None = None
    category: FilterCategory | None = None


class ReadSource(Fixed):
    version_id: UUID
    filename: str
    sequence: int
    source_sha256: str
    canonical_sha256: str
    kind: str
    publisher: str | None
    version_label: str | None
    catalogue_status: str | None
    format: str
    blocks: int
    considered: int
    sections: int
    gaps: int
    matched: int
    label: str
    identity: str | None = None


class CellAddress(Fixed):
    frame: str = Field(pattern="^[a-f0-9]{64}$")
    row: int = Field(gt=0, le=1048576)
    column: int = Field(gt=0, le=16384)


class Reference(Fixed):
    label: str
    version_id: UUID
    ordinal: int
    block_id: str
    location: str
    section: str
    evidence_ids: tuple[UUID, ...] = Field(min_length=1)
    text_sha256: str
    cell: CellAddress | None = None


class Excerpt(Fixed):
    label: str
    text: str


class ReadNote(Fixed):
    """A reusable, machine-checked reading aid, not a human-signed finding."""

    text: str = Field(min_length=6, max_length=240)
    model: str = Field(pattern="^[a-zA-Z0-9:._/-]{1,90}$")
    model_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    request_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    response_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    source_key: str = Field(pattern="^[a-f0-9]{64}$")
    pipeline: NotePipeline
    checks: Literal["reading-note-check-1"] = "reading-note-check-1"


class ReadPoint(Fixed):
    category: Category
    summary: str
    labels: tuple[str, ...] = Field(min_length=1)
    qualifications: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    continuation: tuple[str, ...] = ()
    matches: tuple[str, ...] = ()
    note: ReadNote | None = None
    chapter: str | None = None

    @model_validator(mode="after")
    def coherent(self):
        if (
            len(set(self.labels)) != len(self.labels)
            or self.continuation
            and (
                len(self.labels) <= len(self.continuation)
                or self.labels[-len(self.continuation) :] != self.continuation
            )
        ):
            raise ValueError("reading_group_invalid")
        return self

    @property
    def target(self) -> str:
        return self.continuation[0] if self.continuation else self.labels[-1]


class ReadChapter(Fixed):
    label: str
    parent: str | None
    body_blocks: int = Field(gt=0)
    can_focus: bool


class ReadGrid(Fixed):
    """A crop of one visible source table. Blank or unverified cells carry no label."""

    headers: tuple[str, ...] = Field(min_length=1, max_length=10)
    rows: tuple[tuple[str | None, ...], ...] = Field(min_length=1, max_length=20)
    available_rows: int = Field(ge=1)
    available_columns: int = Field(ge=2)
    selected: bool

    def labels(self) -> tuple[str, ...]:
        return self.headers + tuple(k for row in self.rows for k in row if k is not None)

    def verify(self, refs: dict[str, Reference]) -> None:
        def address(label: str | None) -> CellAddress:
            if label is None or label not in refs:
                raise ValueError("reading_grid_unbound")
            cell = refs[label].cell
            if cell is None:
                raise ValueError("reading_grid_not_a_cell")
            return cell

        headers = [address(k) for k in self.headers]
        first = headers[0]
        if (
            self.available_rows < len(self.rows)
            or self.available_columns < len(headers)
            or len(set(self.labels())) != len(self.labels())
            or any(h.frame != first.frame or h.row != first.row for h in headers)
            or any(a.column >= b.column for a, b in zip(headers, headers[1:]))
        ):
            raise ValueError("reading_grid_header_invalid")
        previous = first.row
        for row in self.rows:
            if len(row) != len(headers):
                raise ValueError("reading_grid_width_invalid")
            key = address(row[0])
            if key.row <= previous:
                raise ValueError("reading_grid_key_invalid")
            for item, head in zip(row, headers, strict=True):
                if item is None:
                    continue
                cell = address(item)
                if cell.frame != first.frame or cell.row != key.row or cell.column != head.column:
                    raise ValueError("reading_grid_cell_mismatch")
            previous = key.row


class SourceBrief(Fixed):
    source: ReadSource
    chapters: tuple[ReadChapter, ...] = ()
    points: tuple[ReadPoint, ...]
    found: tuple[tuple[Category, int], ...] = ()
    grid: ReadGrid | None = None


class QuoteMark(Fixed):
    """Half-open Unicode indices within an unchanged original paragraph."""

    label: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class ReadClaim(Fixed):
    text: str
    labels: tuple[str, ...] = Field(min_length=1)
    # A literal quotation is rehydrated, never copied to the journal.
    quotes: tuple[str, ...] = ()
    marks: tuple[QuoteMark, ...] = ()
    axis: str | None = None

    @model_validator(mode="after")
    def cited(self):
        if self.quotes and not set(self.quotes) <= set(self.labels):
            raise ValueError("reading_unbound_quote")
        return self


class Measure(Fixed):
    """One cited source value. Minutes are for displaying aligned time ranges."""

    label: str
    value: int = Field(ge=0, le=999999)
    start_minute: int | None = Field(default=None, ge=0, lt=1440)
    end_minute: int | None = Field(default=None, gt=0, le=1440)

    @model_validator(mode="after")
    def interval(self):
        if self.start_minute is None and self.end_minute is None:
            return self
        if (
            self.start_minute is None
            or self.end_minute is None
            or self.end_minute - self.start_minute != self.value
            or not self.value
        ):
            raise ValueError("reading_interval_invalid")
        return self


class Calculation(Fixed):
    revision: Literal["reading-arithmetic-1"] = "reading-arithmetic-1"
    kind: Literal["schedule", "capacity", "party"]
    result: str = Field(min_length=1, max_length=180)
    detail: str = Field(min_length=1, max_length=200)
    measures: tuple[Measure, ...] = Field(min_length=1, max_length=2)


class ComparedSection(Fixed):
    """One heading per selected version. Paragraphs remain in the source brief."""

    headings: tuple[str, str]
    same_wording: bool
    calculation: Calculation | None = None


class SourceChoice(Fixed):
    state: Literal["named", "continued", "all", "unclear"]
    record_number: int | None = Field(default=None, ge=1, le=9999)
    task: str | None = Field(default=None, min_length=1, max_length=1200)
    repeated: bool = False
    version_id: UUID | None = None
    turn_id: UUID

    @model_validator(mode="after")
    def valid(self):
        if (
            self.task is not None and (self.state != "named" or not self.task.strip() or "\x00" in self.task)
        ) or (self.repeated and not self.task):
            raise ValueError("reading_repeat_invalid")
        if (self.state in {"named", "continued"}) != (self.version_id is not None) or (
            self.record_number is not None and self.version_id is None
        ):
            raise ValueError("reading_choice_invalid")
        return self

    def scope(self, ids: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if self.version_id is not None:
            if self.version_id not in ids:
                raise ValueError("reading_choice_out_of_bounds")
            return (self.version_id,)
        return () if self.state == "unclear" else ids


class RecordOrder(Fixed):
    """A comparison of two cited opening titles, not a version replacement."""

    earlier: str
    later: str
    basis: Literal["ordinal", "date"]


ScheduleAction = Literal["start", "end", "entry", "tickets", "check", "queue", "stay"]


ScheduleBasis = Literal["public", "staff", "service"]


class ScheduleQuery(Fixed):
    weekday: str = Field(pattern="^周[一二三四五六日]$")
    action: ScheduleAction
    basis: ScheduleBasis | None = None
    arrival: int | None = Field(default=None, ge=0, lt=1440)
    inherited_from: UUID | None = None


class ScheduleLine(Fixed):
    source: str
    rule: str | None
    start: int | None = Field(ge=0, lt=1440)
    end: int | None = Field(ge=0, lt=1440)
    event: int | None = Field(ge=0, lt=1440)
    event_name: str
    result: str
    explanation: str


class ScheduleAnswer(Fixed):
    revision: Literal["reading-schedule-1", "reading-schedule-2"] = "reading-schedule-2"
    query: ScheduleQuery
    lines: tuple[ScheduleLine, ...] = Field(min_length=1, max_length=2)
    comparison: str | None = None


class Reading(Fixed):
    revision: Literal["document-brief-1"] = "document-brief-1"
    id: UUID
    thread_id: UUID
    kb_id: UUID
    created_at: datetime
    request: ReadRequest
    focus: ReadingFocus
    title: str
    guidance: str
    claims: tuple[ReadClaim, ...]
    documents: tuple[SourceBrief, ...]
    references: tuple[Reference, ...]
    suggestions: tuple[str, ...]
    choice: SourceChoice | None = None
    excluded: tuple[Reference, ...] = ()
    compared: tuple[ComparedSection, ...] = ()
    record_order: RecordOrder | None = None
    calculation: Calculation | None = None
    schedule: ScheduleAnswer | None = None

    @property
    def effective_ids(self) -> tuple[UUID, ...]:
        ids = self.request.version_ids
        return self.choice.scope(ids) if self.choice else ids

    @model_validator(mode="after")
    def chain(self):
        if self.choice:
            c = self.choice
            if (
                (c.turn_id != self.id) != (c.state == "continued")
                or ((c.state == "continued" or c.repeated) and self.request.expected_head is None)
                or (
                    c.state == "unclear"
                    and (
                        self.focus.purpose != "clarify" or self.focus.terms or self.claims or self.references
                    )
                )
            ):
                raise ValueError("reading_choice_inconsistent")
        by_label = {r.label: r for r in self.references}
        if (
            len(by_label) != len(self.references)
            or tuple(d.source.version_id for d in self.documents) != self.effective_ids
        ):
            raise ValueError("reading_scope_invalid")
        # Diagnostic locations are never claims, citations, operands or
        # text in a normal answer payload. At most one rejected monetary
        # passage per empty source can be inspected on demand.
        if self.excluded:
            empty = {d.source.version_id for d in self.documents if not d.points and not d.grid}
            if (
                not self.focus.amount_terms
                or len({r.version_id for r in self.excluded}) != len(self.excluded)
                or any(
                    r.version_id not in empty
                    or r.cell is not None
                    or r.label != f"X{i}"
                    or r.label in by_label
                    or any(v.version_id == r.version_id and v.block_id == r.block_id for v in self.references)
                    for i, r in enumerate(self.excluded, 1)
                )
            ):
                raise ValueError("reading_excluded_scope")
        by_record = self.choice and self.choice.record_number
        if by_record:
            (source,) = (d.source for d in self.documents)
            proof = by_label.get(source.identity or "")
            if (
                not proof
                or proof.ordinal != 0
                or proof.cell
                or source.kind != "UNCLASSIFIED"
                or source.format not in ("DOCX", "PDF")
            ):
                raise ValueError("reading_record_proof_missing")
        has_grid = any(d.grid is not None for d in self.documents)
        if has_grid and (
            self.focus.target != "table"
            or self.claims
            or any(d.points or d.chapters or (d.source.identity and not by_record) for d in self.documents)
        ):
            raise ValueError("reading_grid_mixing")
        used: set[str] = set()
        for doc in self.documents:
            heading_ids = {s.label for s in doc.chapters}
            if (
                len(heading_ids) != len(doc.chapters)
                or any(
                    s.parent and (s.parent not in heading_ids or s.parent == s.label) for s in doc.chapters
                )
                or any(p.chapter and p.chapter not in heading_ids for p in doc.points)
            ):
                raise ValueError("reading_chapter_scope")
            labels = tuple(x for p in doc.points for x in p.labels) + tuple(heading_ids)
            if doc.grid:
                doc.grid.verify(by_label)
                labels += doc.grid.labels()
            if doc.source.identity:
                labels += (doc.source.identity,)
            if any(
                lab not in by_label or by_label[lab].version_id != doc.source.version_id for lab in labels
            ):
                raise ValueError("reading_reference_scope")
            used.update(labels)
        if not has_grid and any(r.cell for r in self.references):
            raise ValueError("reading_orphan_cell")
        if used != set(by_label) or any(lab not in used for c in self.claims for lab in c.labels):
            raise ValueError("reading_unsupported_label")
        if self.calculation:
            expected = tuple(c.quotes[0] for c in self.claims if len(c.quotes) == 1)
            actual = tuple(m.label for m in self.calculation.measures)
            if (
                actual != expected
                or len(actual) != len(self.documents)
                or any(
                    by_label[label].version_id != doc.source.version_id
                    for label, doc in zip(actual, self.documents, strict=True)
                )
            ):
                raise ValueError("reading_operand_scope")
        for claim in self.claims:
            if claim.quotes and not any(
                p.labels[-len(p.continuation) - 1 :] == claim.quotes and set(p.labels) <= set(claim.labels)
                for doc in self.documents
                for p in doc.points
            ):
                raise ValueError("reading_quotation_scope")
        return self


class ReadResult(Fixed):
    reading: Reading
    excerpts: tuple[Excerpt, ...]

    @model_validator(mode="after")
    def identities(self):
        if len(self.reading.references) != len(self.excerpts) or any(
            ref.label != excerpt.label or ref.text_sha256 != sha256(excerpt.text.encode()).hexdigest()
            for ref, excerpt in zip(self.reading.references, self.excerpts, strict=True)
        ):
            raise ValueError("reading_excerpt_mismatch")
        if any(c.marks for c in self.reading.claims) or self.reading.focus.amount_terms:
            from .amounts import matching_ranges

            terms = self.reading.focus.amount_terms
            if not terms or self.reading.focus.target != "money":
                raise ValueError("reading_amount_scope")
            by_label = {e.label: e.text for e in self.excerpts}
            for claim in self.reading.claims:
                if not claim.quotes or not claim.marks:
                    raise ValueError("reading_amount_unsupported")
                first = claim.quotes[0]
                if claim.marks != matching_ranges(by_label[first], terms, first):
                    raise ValueError("reading_amount_mark_invalid")
        if self.reading.choice and self.reading.choice.record_number:
            from .series import stamp

            source = self.reading.documents[0].source
            title = next((e.text for e in self.excerpts if e.label == source.identity), "")
            mark = stamp(title)
            if (
                title != source.label
                or not mark
                or mark.basis != "ordinal"
                or mark.number != self.reading.choice.record_number
            ):
                raise ValueError("reading_record_identity_invalid")
        if self.reading.record_order:
            from .series import arrange

            if arrange(self.reading, self.excerpts) != self.reading:
                raise ValueError("reading_record_order_invalid")
        if self.reading.compared:
            from .alignment import paired_sections

            if not self.reading.claims or self.reading.compared != paired_sections(
                self.reading, self.excerpts
            ):
                raise ValueError("reading_comparison_invalid")
        if self.reading.schedule:
            from .schedule import derive

            if self.reading.calculation or self.reading.schedule != derive(
                self.reading, self.excerpts, self.reading.schedule.query
            ):
                raise ValueError("reading_schedule_invalid")
        if self.reading.calculation:
            from .arithmetic import calculate

            if self.reading.calculation != calculate(self.reading, self.excerpts):
                raise ValueError("reading_calculation_invalid")
        return self


class ReadHistory(Fixed):
    id: UUID
    thread_id: UUID
    parent_id: UUID | None
    question: str
    title: str
    created_at: datetime
    source_count: int
    version_ids: tuple[UUID, ...] | None = None


class NearbyBlock(Fixed):
    ordinal: int
    location: str
    text: str
    selected: bool
    heading: bool
    cell: CellAddress | None = None


class ReadWindow(Fixed):
    reference: Reference
    blocks: tuple[NearbyBlock, ...]
    boxes: tuple[Box, ...] = ()
    skipped: int
    previous: int | None
    next: int | None
