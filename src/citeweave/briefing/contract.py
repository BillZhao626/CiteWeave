"""Immutable document briefs. No model or mutable conversation state is implied."""

import json
from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from citeweave.evidence import Box

from .study_contract import StudyChoice, StudyProof

PROSE_FORMATS = frozenset(("PDF", "DOCX", "MARKDOWN", "TEXT"))
Purpose = Literal["overview", "compare", "status", "find", "clarify"]
Category = Literal[
    "identity", "decision", "proposal", "observation", "open", "unapproved", "finding", "summary", "mention"
]
FilterCategory = Literal["decision", "proposal", "open", "unapproved"]
NotePipeline = Literal[
    "reading-clauses-v2", "reading-editor-v3", "reading-parallel-v1", "reading-scope-v4", "reading-record-v1"
]
ContextSource = Literal["explicit", "continued", "cleared", "none", "returned", "matched"]
Passage = Literal[
    "passage",
    "clock",
    "duration",
    "people",
    "money",
    "ratio",
    "study",
    "table",
    "recap",
    "assignments",
    "deadline",
    "agenda",
    "proceedings",
    "adoption",
    "submissions",
    "originals",
    "rationale",
    "section-guide-v1",
]
Rationale = Literal[
    "criteria_before", "reasons_before", "reasons_after", "benefits_after", "purpose", "cause", "unlinked"
]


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


class CoverLine(Fixed):
    text: str = Field(min_length=1, max_length=280)
    location: str = Field(min_length=1, max_length=200)


class CoverPreview(Fixed):
    """Literal file-picker evidence only. No role, permission or confirmation digest."""

    version_id: UUID
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    title: CoverLine
    byline: CoverLine
    purpose: CoverLine


class HeaderCheck(Fixed):
    """A consent for one exact, server-verified opening. No supplied role or issuer."""

    version_id: UUID
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class HeaderPreview(HeaderCheck):
    kind: Literal["MEETING_RECORD", "VENDOR_CONTRIBUTION"]
    title: str
    title_location: str
    publisher: str | None
    byline: str | None
    byline_location: str | None


class RevisionField(Fixed):
    column: int = Field(ge=1, le=16384)
    name: str


class RevisionFrame(Fixed):
    frame: str = Field(pattern="^[a-f0-9]{64}$")
    name: str
    fields: tuple[RevisionField, ...] = Field(min_length=3)


class RevisionColumns(Fixed):
    """Physical column numbers chosen by the reader. The first field is the row key."""

    frame: str = Field(pattern="^[a-f0-9]{64}$")
    kind: Literal["revision", "replacement"]
    previous: int = Field(ge=1, le=16384, strict=True)
    following: int = Field(ge=1, le=16384, strict=True)
    status: int | None = Field(default=None, ge=1, le=16384, strict=True)

    @model_validator(mode="after")
    def distinct(self):
        if len({self.previous, self.following, self.status}) != 3:
            raise ValueError("reading_revision_columns")
        return self


class RevisionStep(Fixed):
    """Each value names an excerpt in the same grid. Both directions must be present."""

    earlier: str
    later: str
    forward: str
    backward: str


class RevisionProof(Fixed):
    selected: str
    # Unlike steps, these are only cell-level leads. Never infer the missing row.
    unverified: tuple[str, ...] = Field(default=(), max_length=40, exclude_if=lambda rows: not rows)
    steps: tuple[RevisionStep, ...] = Field(max_length=190)


class ReadRequest(ReadingScope):
    question: str = Field(min_length=1, max_length=1200)
    thread_id: UUID | None = None
    expected_head: UUID | None = None
    study: StudyChoice | None = Field(default=None, exclude_if=lambda v: v is None)
    revision_columns: RevisionColumns | None = Field(default=None, exclude_if=lambda v: v is None)
    # Omit unset options so legacy request fingerprints stay byte-identical.
    reply_to: UUID | None = Field(default=None, exclude_if=lambda v: v is None)
    header_checks: tuple[HeaderCheck, ...] = Field(
        default_factory=tuple, max_length=4, exclude_if=lambda rows: not rows
    )

    @property
    def context_id(self) -> UUID | None:
        """Selected reading for interpretation. Only expected_head can authorize a write."""
        return self.reply_to or self.expected_head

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
        if self.reply_to is not None and (not self.expected_head or self.reply_to == self.expected_head):
            raise ValueError("reading_reply_requires_earlier_answer")
        if self.study and (
            self.revision_columns
            or self.reply_to
            or self.header_checks
            or {self.study.subject.version_id, self.study.baseline.version_id} != set(self.version_ids)
        ):
            raise ValueError("study_source_scope")
        if self.revision_columns and (len(self.version_ids) != 1 or self.reply_to or self.header_checks):
            raise ValueError("reading_revision_scope")
        checked = tuple(item.version_id for item in self.header_checks)
        if checked != tuple(v for v in self.version_ids if v in checked):
            raise ValueError("reading_header_scope")
        return self


class SearchFacet(Fixed):
    """A frozen set of literal alternatives, unique within a selected aspect."""

    name: str = Field(min_length=1, max_length=96)
    alternatives: tuple[str, ...] = Field(min_length=1, max_length=12)

    @field_validator("alternatives")
    @classmethod
    def bounded(cls, items):
        if any(not item.strip() or len(item) > 96 or any(c in item for c in "\r\n\x00") for item in items):
            raise ValueError("reading_search_term_invalid")
        return items


class ReadingFocus(Fixed):
    topic: str
    terms: tuple[str, ...]
    origin: ContextSource
    turn_id: UUID | None
    purpose: Purpose
    refinements: tuple[str, ...] = ()
    aspects: tuple[str, ...] = ()
    report_view: Literal["section-v2", "overview-v2", "section-v3"] | None = None
    minutes_view: Literal["record", "outcomes", "actions"] | None = None
    amount_terms: tuple[str, ...] = ()
    facets: tuple[SearchFacet, ...] = Field(default=(), max_length=6)
    target: Passage | None = None
    category: FilterCategory | None = None

    def needs_parallel_topics(self, source_count: int) -> bool:
        """Only a two-source comparison can lead with an inferred shared attribute."""
        return (
            self.purpose == "compare"
            and source_count == 2
            and not (self.category or self.target or self.amount_terms)
        )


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
    review_pages: int | None = Field(default=None, ge=1, le=600, exclude_if=lambda v: v is None)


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


class ReadMethod(Fixed):
    """One checked detail, in source order and bound to that paragraph."""

    text: str = Field(min_length=6, max_length=240)
    text_sha256: str = Field(pattern="^[a-f0-9]{64}$")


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
    methods: tuple[ReadMethod, ...] = Field(default=(), max_length=14)

    @model_validator(mode="after")
    def split_scope(self):
        if self.methods and self.pipeline != "reading-record-v1":
            raise ValueError("reading_method_scope")
        return self


class ListMarker(Fixed):
    """Exact template, never a reconstructed list ordinal or body prefix."""

    number_id: int = Field(gt=0)
    definition: int = Field(ge=0)
    template: str = Field(min_length=3, max_length=48)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")


class ProposalHeading(Fixed):
    """Word section context, distinct from the recommendation's actual body."""

    label: str = Field(min_length=1)
    level: int = Field(ge=1, le=9)
    styles_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    revision: Literal["word-outline-v1", "word-opening-v1"] = "word-outline-v1"

    @property
    def is_opening(self) -> bool:
        return self.revision == "word-opening-v1"


class DisplayRange(Fixed):
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class ReadPoint(Fixed):
    category: Category
    summary: str
    # Optional display interval within one fully referenced native paragraph.
    # Unicode codepoints, half-open. It never changes a frozen evidence span.
    display_range: DisplayRange | None = Field(default=None, exclude_if=lambda x: x is None)
    labels: tuple[str, ...] = Field(min_length=1)
    qualifications: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    continuation: tuple[str, ...] = ()
    matches: tuple[str, ...] = ()
    note: ReadNote | None = None
    record_role: str | None = None
    chapter: str | None = None
    local_heading: str | None = None
    rationale: Rationale | None = Field(default=None, exclude_if=lambda x: x is None)
    marker: ListMarker | None = None
    proposal_heading: ProposalHeading | None = Field(default=None, exclude_if=lambda x: x is None)

    @model_validator(mode="after")
    def coherent(self):
        if self.rationale and (
            self.category != "proposal"
            or self.record_role
            or self.chapter
            or self.local_heading
            or self.marker
            or self.proposal_heading
            or self.matches
        ):
            raise ValueError("reading_rationale_invalid")
        if self.proposal_heading and (
            self.category != "proposal"
            or self.note
            or self.record_role
            or self.chapter
            or self.local_heading
            or self.matches
            or len(self.labels) != len(self.continuation) + 2
            or self.proposal_heading.label != self.labels[0]
        ):
            raise ValueError("reading_proposal_heading_invalid")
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
    def quotation(self) -> tuple[str, ...]:
        """A literal group starts at its lead, immediately before the continuation."""
        return self.labels[-len(self.continuation) - 1 :]

    @property
    def target(self) -> str:
        if self.rationale:
            return self.quotation[-1 if self.rationale.endswith("_before") else 0]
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
    # Only a newly recovered side opts into the extended selection on replay.
    declaration: Literal["authored-list-1"] | None = Field(default=None, exclude_if=lambda x: x is None)
    chapters: tuple[ReadChapter, ...] = ()
    agenda_sections: tuple[str, ...] = ()
    agenda_examples: tuple[ReadPoint, ...] = Field(default=(), max_length=3)
    points: tuple[ReadPoint, ...]
    found: tuple[tuple[Category, int], ...] = ()
    grid: ReadGrid | None = None


class QuoteMark(Fixed):
    """Half-open Unicode indices within an unchanged original paragraph."""

    label: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class RationaleReview(Fixed):
    """Revision and spans for the scoped reader, including negative decisions."""

    revision: Literal["bounded-clause-v1"]
    causes: tuple[QuoteMark, ...]


class Assignment(Fixed):
    """Only mark what can be rebound to this work clause in this quote."""

    actor: QuoteMark
    timing: QuoteMark | None = None
    relation: Literal["planned", "by"] | None = None


class ReadClaim(Fixed):
    text: str
    labels: tuple[str, ...] = Field(min_length=1)
    # A literal quotation is rehydrated, never copied to the journal.
    quotes: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    marks: tuple[QuoteMark, ...] = ()
    assignments: tuple[Assignment, ...] = ()
    axis: str | None = None

    @model_validator(mode="after")
    def cited(self):
        if self.options and (
            self.quotes
            or not set(self.options) <= set(self.labels)
            or len(set(self.options)) != len(self.options)
        ):
            raise ValueError("reading_unbound_options")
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
    state: Literal["named", "continued", "all", "unclear", "missing_reference"]
    record_number: int | None = Field(default=None, ge=1, le=9999)
    group: tuple[UUID, ...] = Field(default=(), max_length=4)
    task: str | None = Field(default=None, min_length=1, max_length=1200)
    repeated: bool = False
    ordered: bool = False
    version_id: UUID | None = None
    turn_id: UUID

    @model_validator(mode="after")
    def valid(self):
        if (
            self.task is not None and (self.state != "named" or not self.task.strip() or "\x00" in self.task)
        ) or (self.repeated and not self.task):
            raise ValueError("reading_repeat_invalid")
        if self.ordered and (
            self.version_id is None
            or self.state not in {"named", "continued"}
            or self.record_number is not None
        ):
            raise ValueError("reading_order_choice_invalid")
        if self.group and (
            len(self.group) < 2 or self.version_id or self.repeated or len(set(self.group)) != len(self.group)
        ):
            raise ValueError("reading_group_choice_invalid")
        if (self.state in {"named", "continued"}) != (self.version_id is not None or bool(self.group)) or (
            self.record_number is not None and self.version_id is None
        ):
            raise ValueError("reading_choice_invalid")
        return self

    def scope(self, ids: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if self.group:
            if tuple(v for v in ids if v in self.group) != self.group:
                raise ValueError("reading_choice_out_of_bounds")
            return self.group
        if self.version_id is not None:
            if self.version_id not in ids:
                raise ValueError("reading_choice_out_of_bounds")
            return (self.version_id,)
        return () if self.state in {"unclear", "missing_reference"} else ids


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


class RecordFinding(Fixed):
    """One short answer with direct anchors, in addition to the full cited rows."""

    subject: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=380)
    anchors: tuple[str, ...] = Field(min_length=1, max_length=12)
    kind: Literal["pair", "evaluation", "support", "open", "boundary"]


class RecordDigest(Fixed):
    revision: Literal["record-digest-v1"] = "record-digest-v1"
    mode: Literal["comparison", "progress", "status", "authority"]
    order: tuple[int, ...] = Field(min_length=1, max_length=2)
    findings: tuple[RecordFinding, ...] = Field(min_length=1, max_length=8)


STATUS_ROLES = frozenset({"会议记录", "待定", "研究事项", "含未决项"})


class ConditionCheck(Fixed):
    """A numerical test of one quoted exception, never proof of eligibility."""

    revision: Literal["reading-condition-1"] = "reading-condition-1"
    scope: QuoteMark
    action: QuoteMark
    asked: str = Field(min_length=1, max_length=48)
    limit: str = Field(min_length=1, max_length=48)
    outcome: Literal["inside", "outside", "mixed", "unit", "unresolved"]
    # Navigation hints used at creation, not a translated fact. Recheck that
    # both members were literally present even if the library later changes.
    terms: tuple[tuple[str, str], ...] = Field(default=(), max_length=6)
    explanation: str = Field(min_length=1, max_length=180)


class TraceAnswer(Fixed):
    """An optional direct answer with one primary location in the unchanged comparison."""

    label: str = Field(pattern=r"^E[1-9][0-9]*$")
    text: str = Field(min_length=1, max_length=720)


class NotationPart(Fixed):
    kind: Literal["text", "symbol", "sub", "sup"]
    value: str = Field(min_length=1)


class ConditionLine(Excerpt):
    notation: tuple[NotationPart, ...] = Field(default_factory=tuple, exclude_if=lambda x: not x)


class ConditionGroup(Fixed):
    anchor: int = Field(ge=0)
    references: tuple[Reference, ...] = Field(min_length=1, max_length=18)
    # Unicode coordinates within one complete, verified native paragraph.
    match_span: tuple[int, int] | None = Field(default=None, exclude_if=lambda v: v is None)


class DecisionSignal(Fixed):
    """A reading aid on one whole line, never a claim that a proposal passed."""

    label: str = Field(pattern=r"^Q[1-9][0-9]?$")
    kind: Literal["consensus-gap", "confirmation", "open", "option", "conditional", "support"]


class DecisionReview(Fixed):
    parent: UUID
    parent_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    signals: tuple[DecisionSignal, ...] = Field(max_length=72)


class ConditionPassages(Fixed):
    """A separately bound source view. The ordinary claim vector is immutable."""

    method: Literal["quantity-context-v1", "quantity-context-v2", "value-locations-v1", "pending-context-v1"]
    review: DecisionReview | None = Field(default=None, exclude_if=lambda v: v is None)
    matched_paragraphs: int | None = Field(default=None, ge=1, le=100000, exclude_if=lambda v: v is None)
    expression: str = Field(min_length=1, max_length=1200)
    groups: tuple[ConditionGroup, ...] = Field(min_length=1, max_length=72)
    view_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    projection_stamp: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$", exclude_if=lambda v: v is None
    )

    def links(self) -> tuple[Reference, ...]:
        return tuple(r for g in self.groups for r in g.references)

    @model_validator(mode="after")
    def locked(self):
        if len(self.links()) > 72:
            raise ValueError("condition_view_overflow")
        if (self.method == "pending-context-v1") != bool(self.review):
            raise ValueError("condition_review_method")
        if self.review:
            selected = [s.label for s in self.review.signals]
            if self.projection_stamp or selected != [r.label for r in self.links() if r.label in selected]:
                raise ValueError("condition_review_selection")
        locations = self.method == "value-locations-v1"
        if locations != (self.matched_paragraphs is not None) or (
            locations
            and (
                len(self.links()) > 18
                or len(self.groups) > (self.matched_paragraphs or 0)
                or self.projection_stamp is not None
            )
        ):
            raise ValueError("condition_view_extent")
        seen: dict[UUID, int] = {}
        for g in self.groups:
            if (g.match_span is not None) != locations or (
                g.match_span is not None
                and (
                    g.anchor != g.references[0].ordinal
                    or not 0 <= g.match_span[0] < g.match_span[1] <= 5400
                    or len(g.references) > 6
                )
            ):
                raise ValueError("condition_view_span")
            start = g.references[0]
            if (
                start.ordinal <= seen.get(start.version_id, -1)
                or not start.ordinal <= g.anchor <= g.references[-1].ordinal
                or any(
                    r.version_id != start.version_id or r.ordinal != start.ordinal + i or r.cell is not None
                    for i, r in enumerate(g.references)
                )
            ):
                raise ValueError("condition_view_positions")
            seen[start.version_id] = g.references[-1].ordinal
        if any(r.label != f"Q{i}" for i, r in enumerate(self.links(), 1)):
            raise ValueError("condition_view_labels")
        return self


def condition_digest(
    expression: str,
    groups: tuple[ConditionGroup, ...],
    lines: tuple[ConditionLine, ...],
    reading: "Reading | None" = None,
    matched: int | None = None,
    review: DecisionReview | None = None,
) -> str:
    # A compact, ordered array also verified by the reader. The raw text is
    # separately hashed, including any original OMML representation.
    rows = [
        [
            g.anchor,
            [
                [
                    r.label,
                    str(r.version_id),
                    r.ordinal,
                    r.block_id,
                    r.location,
                    r.section,
                    list(map(str, r.evidence_ids)),
                    r.text_sha256,
                ]
                for r in g.references
            ],
        ]
        for g in groups
    ]
    values = [[p.label, [[v.kind, v.value] for v in p.notation]] for p in lines]
    identity = (
        []
        if reading is None
        else [
            "quantity-context-v2" if matched is None else "value-locations-v1",
            reading.request.question,
            list(map(str, reading.request.version_ids)),
            reading.focus.topic,
            reading.focus.terms,
        ]
    )
    if review:
        if reading is None or matched is not None:
            raise ValueError("condition_review_context")
        identity[0] = "pending-context-v1"
        identity.extend(
            [
                str(review.parent),
                review.parent_sha256,
                [[s.label, s.kind] for s in review.signals],
            ]
        )
    if matched is not None:
        identity.extend([matched, [g.match_span for g in groups]])
    return sha256(
        json.dumps([*identity, expression, rows, values], ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


class Reading(Fixed):
    revision: Literal["document-brief-1", "signed-brief-2"] = "document-brief-1"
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
    record_digest: RecordDigest | None = None
    guide_revision: (
        Literal[
            "relations-v2",
            "questions-v3",
            "scopes-v4",
            "scopes-v5",
            "sources-v6",
            "cover-list-v1",
            "option-check-v1",
            "topic-return-v1",
            "within-document-v1",
            "author-comparison-v1",
            "comparison-context-v1",
            "contributions-v1",
            "contributions-v2",
            "contributions-reply-v1",
        ]
        | None
    ) = Field(default=None, exclude_if=lambda v: v is None)
    trace_answer: TraceAnswer | None = Field(default=None, exclude_if=lambda v: v is None)
    draft_titles: tuple[str, ...] | None = Field(
        default=None, min_length=1, max_length=4, exclude_if=lambda v: v is None
    )
    scope_notice: str | None = Field(default=None, exclude_if=lambda x: x is None)
    condition_check: ConditionCheck | None = Field(default=None, exclude_if=lambda x: x is None)
    rationale_review: RationaleReview | None = Field(default=None, exclude_if=lambda x: x is None)
    calculation: Calculation | None = None
    schedule: ScheduleAnswer | None = None
    meeting_revision: Literal["assigned-work-v1", "agenda-v1", "agenda-v2", "agenda-v3"] | None = None

    condition_passages: ConditionPassages | None = Field(default=None, exclude_if=lambda v: v is None)
    study_proof: StudyProof | None = Field(default=None, exclude_if=lambda v: v is None)
    revision_proof: RevisionProof | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def effective_ids(self) -> tuple[UUID, ...]:
        ids = self.request.version_ids
        return self.choice.scope(ids) if self.choice else ids

    @model_validator(mode="after")
    def chain(self):
        if paths := self.condition_passages:
            refs = paths.links()
            if (
                (paths.expression not in self.request.question and paths.review is None)
                or (
                    paths.review is not None
                    and (
                        paths.review.parent != self.request.context_id
                        or self.focus.turn_id != paths.review.parent
                        or self.focus.origin != "continued"
                        or self.focus.purpose != "status"
                        or self.focus.category != "open"
                        or self.focus.target
                        or self.choice
                        or self.claims
                        or self.references
                        or self.excluded
                    )
                )
                or (
                    paths.matched_paragraphs is not None
                    and (
                        len(self.request.version_ids) != 1
                        or self.request.expected_head
                        or self.request.reply_to
                    )
                )
                or not set(r.version_id for r in refs) <= set(self.effective_ids)
                or {r.label for r in refs}.intersection(r.label for r in (*self.references, *self.excluded))
            ):
                raise ValueError("condition_view_scope")
        if bool(self.request.study) != bool(self.study_proof):
            raise ValueError("study_result_missing")
        if self.study_proof and (
            self.focus.target != "table"
            or self.focus.purpose != "compare"
            or self.focus.origin != "explicit"
            or self.focus.turn_id != self.id
            or self.focus.terms
            or self.choice
            or self.excluded
            or self.guide_revision
            or self.scope_notice
            or self.schedule
            or self.calculation
            or self.condition_check
            or self.draft_titles
            or self.trace_answer
            or self.rationale_review
            or self.compared
            or self.claims
            or not self.references
            or any(
                d.source.format != "DOCX"
                or d.source.identity
                or d.grid
                or d.points
                or d.chapters
                or d.agenda_sections
                or d.agenda_examples
                or d.declaration
                for d in self.documents
            )
        ):
            raise ValueError("study_result_mixed")
        if bool(self.request.revision_columns) != bool(self.revision_proof):
            raise ValueError("reading_revision_missing")
        if self.revision_proof and (
            self.focus.target != "table"
            or self.focus.purpose != "find"
            or self.focus.origin != "explicit"
            or self.focus.turn_id != self.id
            or self.choice
            or self.excluded
            or self.guide_revision
            or self.scope_notice
            or self.schedule
            or self.calculation
            or self.condition_check
            or self.draft_titles
            or self.trace_answer
            or self.rationale_review
            or self.compared
            or len(self.documents) != 1
            or self.documents[0].source.format != "XLSX"
            or self.documents[0].grid is None
        ):
            raise ValueError("reading_revision_mixing")
        if self.guide_revision == "comparison-context-v1" and (
            not self.request.expected_head
            or self.focus.origin != "continued"
            or self.focus.turn_id != self.request.expected_head
            or self.focus.purpose != "find"
            or len(self.focus.terms) != 2
            or len(set(self.focus.terms)) != 2
            or not self.documents
            or not self.documents[0].points
            or self.documents[0].points[0].category != "summary"
            or any(p.category not in ("summary", "mention") for p in self.documents[0].points)
            or self.focus.topic != "、".join(self.focus.terms)
            or self.request.reply_to
            or self.request.header_checks
            or self.choice
            or len(self.request.version_ids) != 1
            or len(self.documents) != 1
            or self.documents[0].source.version_id != self.request.version_ids[0]
        ):
            raise ValueError("reading_comparison_history")
        if self.guide_revision in ("within-document-v1", "author-comparison-v1") and (
            len(self.request.version_ids) != 1
            or len(self.documents) != 1
            or self.documents[0].source.version_id != self.request.version_ids[0]
            or any(p.display_range for p in self.documents[0].points)
            or self.focus.purpose != "compare"
            or self.choice
            or self.request.reply_to
            or self.request.header_checks
        ):
            raise ValueError("reading_comparison_scope")
        if self.guide_revision == "option-check-v1" and (
            self.request.reply_to
            or self.request.header_checks
            or self.choice
            or self.focus.purpose != "status"
            or self.focus.origin != "explicit"
            or self.focus.turn_id != self.id
            or len(self.focus.terms) != 1
            or len(self.documents) != 1
            or len(self.documents[0].points) not in (3, 4)
            or self.documents[0].points[0].category != "decision"
            or len(self.documents[0].points[0].labels) < 5
            or any(p.display_range for p in self.documents[0].points)
            or any(p.category != "identity" for p in self.documents[0].points[1:])
        ):
            raise ValueError("reading_option_check")
        if self.guide_revision == "cover-list-v1" and (
            self.request.reply_to
            or self.request.header_checks
            or self.choice
            or self.focus.purpose != "find"
            or self.focus.origin != "none"
            or len(self.documents) not in (3, 4)
            or any(
                len(d.points) != 3
                or any(p.category != "identity" or len(p.labels) != 1 or p.display_range for p in d.points)
                for d in self.documents
            )
        ):
            raise ValueError("reading_cover_list")
        if self.guide_revision == "contributions-reply-v1" and (
            self.request.reply_to
            or not self.request.expected_head
            or self.request.header_checks
            or self.choice
            or self.focus.purpose not in ("status", "clarify")
            or self.focus.purpose == "status"
            and (self.focus.origin != "continued" or self.focus.turn_id != self.request.expected_head)
        ):
            raise ValueError("reading_trace_repair")
        if self.trace_answer:
            link = self.trace_answer.label
            if (
                self.guide_revision not in ("contributions-v2", "contributions-reply-v1")
                or self.focus.purpose != "status"
                or self.focus.origin != "continued"
                or sum(
                    link in p.labels
                    for d in self.documents
                    for p in d.points
                    if p.category in {"observation", "proposal", "decision", "open"} and not p.display_range
                )
                != 1
            ):
                raise ValueError("reading_trace_link")
        if self.guide_revision is not None and self.focus.target != "section-guide-v1":
            raise ValueError("reading_guide_revision")
        if self.focus.target == "section-guide-v1":
            if (self.guide_revision == "topic-return-v1") != (self.focus.origin == "returned"):
                raise ValueError("reading_guide_return")
            from .guide import claims

            if (
                not self.documents
                or self.claims != claims(self.documents)
                or self.revision != "document-brief-1"
                or any(
                    d.source.kind != "UNCLASSIFIED"
                    or d.source.format != "DOCX"
                    or not d.points
                    or d.agenda_examples
                    or d.chapters
                    or d.source.identity
                    or any(p.note or p.marker or p.quotation != p.labels for p in d.points)
                    for d in self.documents
                )
            ):
                raise ValueError("reading_guide_invalid")
        elif any(p.display_range for d in self.documents for p in (*d.points, *d.agenda_examples)):
            raise ValueError("reading_guide_range_invalid")
        if self.revision == "signed-brief-2":
            from .submissions import detailed_proposals

            if not detailed_proposals(self.focus, self.documents):
                raise ValueError("reading_signed_revision_invalid")
        if self.choice:
            c = self.choice
            if (
                (c.turn_id != self.id) != (c.state == "continued")
                or (c.state == "missing_reference" and len(self.request.version_ids) != 1)
                or (c.group and any(d.source.kind != "VENDOR_CONTRIBUTION" for d in self.documents))
                or ((c.state == "continued" or c.repeated) and self.request.expected_head is None)
                or (
                    c.state in {"unclear", "missing_reference"}
                    and (
                        self.focus.purpose != "clarify" or self.focus.terms or self.claims or self.references
                    )
                )
            ):
                raise ValueError("reading_choice_inconsistent")
        if bool(self.focus.facets) != (self.focus.target == "submissions") or any(
            p.marker
            and (
                self.focus.target not in {"submissions", "originals"}
                or p.category not in ("proposal", "observation")
                or d.source.format != "DOCX"
                or d.source.kind != "VENDOR_CONTRIBUTION"
            )
            for d in self.documents
            for p in (*d.points, *d.agenda_examples)
        ):
            raise ValueError("reading_list_proof_invalid")
        if bool(self.focus.minutes_view) != (self.meeting_revision in {"agenda-v2", "agenda-v3"}) or (
            self.focus.minutes_view and self.focus.target != "agenda"
        ):
            raise ValueError("reading_minutes_layout_invalid")
        if self.focus.report_view and (
            self.focus.target != "proceedings"
            or (
                self.focus.report_view == "overview-v2"
                and (len(self.documents) != 2 or any(not d.chapters for d in self.documents))
            )
        ):
            raise ValueError("reading_report_view")
        if self.focus.report_view == "section-v3" and (
            len(self.documents) != 2
            or self.focus.origin != "explicit"
            or self.focus.category
            or self.focus.refinements
            or self.focus.aspects
            or not all(d.points for d in self.documents)
            or any(p.record_role not in STATUS_ROLES for d in self.documents for p in d.points)
        ):
            raise ValueError("reading_status_pair_scope")
        if self.record_digest:
            shown = {key for c in self.claims for key in c.labels}
            if self.focus.target != "proceedings" or any(
                not set(f.anchors) <= shown or len(f.anchors) != len(set(f.anchors))
                for f in self.record_digest.findings
            ):
                raise ValueError("reading_digest_scope")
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
                or source.format not in PROSE_FORMATS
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
            if doc.declaration and (
                self.focus.target != "submissions"
                or self.focus.purpose != "compare"
                or self.focus.origin != "explicit"
                or not self.focus.facets
                or len(self.documents) < 2
                or not doc.source.identity
                or not doc.source.publisher
                or doc.source.kind != "VENDOR_CONTRIBUTION"
                or doc.source.matched != 1
                or len(doc.points) != 1
                or doc.points[0].category != "proposal"
                or doc.points[0].continuation
                or doc.points[0].marker
                or doc.points[0].proposal_heading
                or doc.found != (("proposal", 1),)
            ):
                raise ValueError("reading_declaration_invalid")
            if any(p.proposal_heading for p in doc.agenda_examples):
                raise ValueError("reading_proposal_heading_invalid")
            for p in doc.points:
                if p.proposal_heading:
                    opening = p.proposal_heading.is_opening
                    h = by_label.get(p.proposal_heading.label)
                    lead = by_label.get(p.quotation[0])
                    author = by_label.get(doc.source.identity or "")
                    if (
                        self.focus.target not in {"submissions", "originals"}
                        or self.focus.target == "submissions"
                        and (
                            len(self.focus.facets) != 1 or self.focus.origin not in {"explicit", "continued"}
                        )
                        or doc.source.kind != "VENDOR_CONTRIBUTION"
                        or doc.source.format != "DOCX"
                        or not doc.source.identity
                        or (not opening and (doc.source.matched or len(doc.points) != 1))
                        or (
                            opening
                            and (
                                p != doc.points[-1]
                                or sum(bool(other.proposal_heading) for other in doc.points) != 1
                                or self.focus.target == "submissions"
                                and (
                                    self.focus.origin != "explicit"
                                    or len(self.documents) < 2
                                    or len(doc.points) != min(doc.source.matched, 3) + 1
                                )
                            )
                        )
                        or h is None
                        or lead is None
                        or author is None
                        or not author.ordinal < h.ordinal < lead.ordinal
                        or (opening and h.ordinal + 1 != lead.ordinal)
                        or h.cell
                        or lead.cell
                        or doc.source.identity in p.labels
                    ):
                        raise ValueError("reading_proposal_heading_invalid")
            heading_ids = {s.label for s in doc.chapters}
            if doc.agenda_sections:
                if (
                    not doc.chapters
                    or doc.source.kind != "MEETING_RECORD"
                    or not doc.source.identity
                    or len(self.documents) != 1
                    or self.focus.purpose != "overview"
                    or self.focus.terms
                    or self.focus.target
                    or len(set(doc.agenda_sections)) != len(doc.agenda_sections)
                    or not 2 <= len(doc.agenda_sections) <= 24
                    or set(doc.agenda_sections)
                    != {c.label for c in doc.chapters if c.parent == doc.chapters[0].label}
                ):
                    raise ValueError("reading_agenda_sections")
            if (
                len(heading_ids) != len(doc.chapters)
                or any(
                    s.parent and (s.parent not in heading_ids or s.parent == s.label) for s in doc.chapters
                )
                or any(p.chapter and p.chapter not in heading_ids for p in doc.points)
            ):
                raise ValueError("reading_chapter_scope")
            if doc.agenda_examples:
                deep = {c.label for c in doc.chapters if c.parent in doc.agenda_sections}
                if (
                    not doc.agenda_sections
                    or len(set(p.chapter for p in doc.agenda_examples)) != len(doc.agenda_examples)
                    or any(
                        p.chapter not in deep
                        or p.chapter not in p.labels
                        or p.record_role not in {"评估候选", "阶段记录"}
                        for p in doc.agenda_examples
                    )
                ):
                    raise ValueError("reading_agenda_example")
            labels = tuple(x for p in (*doc.points, *doc.agenda_examples) for x in p.labels) + tuple(
                heading_ids
            )
            for p in doc.points:
                if p.local_heading is not None:
                    if (
                        doc.source.kind != "VENDOR_CONTRIBUTION"
                        or not doc.source.identity
                        or self.focus.terms
                        or self.focus.target
                        or p.category != "proposal"
                        or p.local_heading in p.labels
                        or len(p.labels) != 2
                        or p.continuation
                    ):
                        raise ValueError("reading_proposal_section_invalid")
                    labels += (p.local_heading,)
            if self.study_proof and self.request.study:
                labels += self.study_proof.labels_for(self.request.study, doc.source.version_id)
                if not labels:
                    raise ValueError("study_empty_side")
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
        if not has_grid and not self.study_proof and any(r.cell for r in self.references):
            raise ValueError("reading_orphan_cell")
        if used != set(by_label) or any(lab not in used for c in self.claims for lab in c.labels):
            raise ValueError("reading_unsupported_label")
        if self.rationale_review and self.focus.target != "rationale":
            raise ValueError("reading_rationale_scope")
        if self.focus.target == "rationale":
            from .rationale import verify_rationale

            verify_rationale(self)
        elif any(p.rationale for d in self.documents for p in (*d.points, *d.agenda_examples)):
            # A literal review keeps the same body intervals but no independent reasons.
            if self.focus.target != "originals" or any(
                not p.rationale or p.note for d in self.documents for p in d.points
            ):
                raise ValueError("reading_rationale_scope")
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
                p.quotation == claim.quotes and set(p.labels) <= set(claim.labels)
                for doc in self.documents
                for p in doc.points
            ):
                raise ValueError("reading_quotation_scope")
        return self


class ReadResult(Fixed):
    reading: Reading
    excerpts: tuple[Excerpt, ...]
    condition_lines: tuple[ConditionLine, ...] = Field(default_factory=tuple, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def identities(self):
        proof = self.reading.condition_passages
        if not proof and self.condition_lines:
            raise ValueError("condition_view_unbound")
        if proof and (
            len(self.condition_lines) != len(proof.links())
            or any(
                r.label != line.label or r.text_sha256 != sha256(line.text.encode()).hexdigest()
                for r, line in zip(proof.links(), self.condition_lines, strict=True)
            )
            or proof.view_sha256
            != condition_digest(
                proof.expression,
                proof.groups,
                self.condition_lines,
                self.reading if proof.method != "quantity-context-v1" else None,
                proof.matched_paragraphs,
                proof.review,
            )
        ):
            raise ValueError("condition_view_mismatch")
        if len(self.reading.references) != len(self.excerpts) or any(
            ref.label != excerpt.label or ref.text_sha256 != sha256(excerpt.text.encode()).hexdigest()
            for ref, excerpt in zip(self.reading.references, self.excerpts, strict=True)
        ):
            raise ValueError("reading_excerpt_mismatch")
        if self.reading.focus.target == "section-guide-v1":
            from .guide import verify_quotes

            verify_quotes(self.reading, self.excerpts)
        if self.reading.rationale_review is not None:
            from .rationale import review_clauses

            if self.reading.rationale_review != review_clauses(self.reading.documents, self.excerpts):
                raise ValueError("reading_cause_mismatch")
        if self.reading.scope_notice is not None:
            from .record_view import scope_notice

            if self.reading.scope_notice != scope_notice(self.reading):
                raise ValueError("reading_scope_notice_invalid")
        if self.reading.condition_check:
            from .conditions import verify_condition

            verify_condition(self.reading, self.excerpts)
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
        from .meeting import MEETING_TARGETS, meeting_claims

        points = [p for d in self.reading.documents for p in d.points]
        examples = [p for d in self.reading.documents for p in d.agenda_examples]
        if examples:
            from .report_index import example_text

            originals = {e.label: e.text for e in self.excerpts}
            if any(p.summary != example_text(p, originals) for p in examples):
                raise ValueError("reading_example_mismatch")
        for point in (*points, *examples):
            if point.note and point.note.methods:
                from .record_parts import checked_segments

                detail = point.note.methods
                if point.record_role != "评估候选" or (
                    self.reading.focus.target != "proceedings" and point not in examples
                ):
                    raise ValueError("reading_method_scope")
                hashes = {r.label: r.text_sha256 for r in self.reading.references}
                if (
                    tuple(m.text_sha256 for m in detail)
                    != tuple(hashes[k] for k in point.continuation[: len(detail)])
                    or checked_segments(self, point, point.note.text, tuple(m.text for m in detail)).issues
                ):
                    raise ValueError("reading_method_group")
        if self.reading.focus.target == "proceedings":
            from .record_view import record_claims

            if (
                self.reading.choice
                or self.reading.record_order
                or self.reading.compared
                or self.reading.calculation
                or self.reading.schedule
                or not all(d.source.kind == "MEETING_RECORD" for d in self.reading.documents)
                or any(not p.record_role for p in points)
                or self.reading.claims != record_claims(self.reading, self.excerpts)
            ):
                raise ValueError("reading_report_invalid")
        elif any(p.record_role for p in points) or any(c.options for c in self.reading.claims):
            raise ValueError("reading_report_scope")
        if self.reading.draft_titles:
            from .guide import draft_titles

            if self.reading.draft_titles != draft_titles(self.reading, self.excerpts):
                raise ValueError("reading_draft_identity_invalid")
        if self.reading.record_digest:
            from .record_digest import digest

            if self.reading.record_digest != digest(self.reading, self.excerpts):
                raise ValueError("reading_digest_mismatch")
        if any(p.local_heading for p in points):
            originals = {e.label: e.text.strip() for e in self.excerpts}
            refs = {ref.label: ref for ref in self.reading.references}
            for p in points:
                if p.local_heading:
                    area = refs[p.local_heading]
                    paragraph = refs[p.target]
                    if (
                        area.ordinal >= paragraph.ordinal
                        or area.version_id != paragraph.version_id
                        or originals[p.local_heading] != paragraph.section
                    ):
                        raise ValueError("reading_proposal_section_mismatch")
        if self.reading.focus.target == "submissions":
            from .submissions import proposal_claims

            if (
                not self.reading.documents
                or any(
                    d.source.kind != "VENDOR_CONTRIBUTION" or not d.source.identity
                    for d in self.reading.documents
                )
                or self.reading.claims != proposal_claims(self.reading)
            ):
                raise ValueError("reading_submission_claim_invalid")
        if self.reading.focus.target == "adoption":
            from .approval import status_claims

            if (
                not any(d.source.kind == "VENDOR_CONTRIBUTION" for d in self.reading.documents)
                or any(
                    d.source.kind not in {"MEETING_RECORD", "VENDOR_CONTRIBUTION"}
                    for d in self.reading.documents
                )
                or self.reading.claims != status_claims(self.reading)
            ):
                raise ValueError("reading_status_proof")
        if self.reading.focus.target in MEETING_TARGETS:
            if (
                self.reading.schedule
                or self.reading.calculation
                or self.reading.compared
                or self.reading.record_order
                or (self.reading.focus.target == "agenda")
                != (self.reading.meeting_revision in {"agenda-v1", "agenda-v2", "agenda-v3"})
                or self.reading.claims != meeting_claims(self.reading, self.excerpts)
            ):
                raise ValueError("reading_meeting_invalid")
        elif self.reading.meeting_revision or any(c.assignments for c in self.reading.claims):
            raise ValueError("reading_meeting_scope")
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


class ReadReceipt(Fixed):
    """A read-only observation. Null does not rule out an in-flight commit."""

    result: ReadResult | None


class ReadingLink(Fixed):
    """Workspace navigation only. A link never authorizes opening or continuing a turn."""

    id: UUID
    kb_id: UUID
    library: str
    created_at: datetime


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
    notation: tuple[NotationPart, ...] = Field(default_factory=tuple, exclude_if=lambda x: not x)


class OriginalParagraph(Fixed):
    """A fully displayed native Word paragraph. Not a new citation."""

    first: int = Field(ge=0)
    count: int = Field(ge=2, le=6)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SourceHeading(Fixed):
    """The actual title above the saved paragraph. Separate from the citation."""

    ref: Reference
    text: str


class ReadWindow(Fixed):
    reference: Reference
    blocks: tuple[NearbyBlock, ...]
    boxes: tuple[Box, ...] = ()
    skipped: int
    previous: int | None
    next: int | None
    # Optional research navigation. The reference and the surrounding window
    # still refer to the reader's own selection, even when jumping to a title.
    source_heading: SourceHeading | None = Field(default=None, exclude_if=lambda x: x is None)
    # Present only in research windows where explicit collection is enabled.
    capture_starts: tuple[int, ...] = Field(default_factory=tuple, max_length=13, exclude_if=lambda x: not x)
    paragraphs: tuple[OriginalParagraph, ...] = Field(
        default_factory=tuple, max_length=6, exclude_if=lambda x: not x
    )
