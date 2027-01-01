"""Durable user choices are independent of the immutable evidence they reference."""

import unicodedata
from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator

from .contract import Category, Fixed, NotationPart, ReadSource, Reference

Title = Annotated[str, Field(min_length=1, max_length=100)]
Slot = Annotated[str, Field(min_length=1, max_length=80)]
Selection = Annotated[tuple[Slot, ...], Field(min_length=1, max_length=24)]
Hash = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
MAX_PINS = 24


def _clean(value: str) -> str:
    if not value.strip() or any(unicodedata.category(c) in {"Cf", "Cc", "Cs"} and c != "\n" for c in value):
        raise ValueError("invalid_research_text")
    return value.strip()


class Origin(Fixed):
    kb_id: UUID
    reading_id: UUID
    slots: Selection

    @field_validator("slots")
    @classmethod
    def unique(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("duplicate_research_evidence")
        return value


class ProposalSelection(Origin):
    evidence_digest: Hash
    title: Title | None = None

    @field_validator("title")
    @classmethod
    def single_line(cls, value):
        if value is None:
            return None
        if "\n" in value:
            raise ValueError("invalid_research_title")
        return _clean(value)


class PdfArea(Fixed):
    """User mark in ten-thousandths of the upright, rendered physical page."""

    version_id: UUID
    source_sha256: Hash
    page: int = Field(ge=1, le=600, strict=True)
    left: int = Field(ge=0, le=9999, strict=True)
    top: int = Field(ge=0, le=9999, strict=True)
    right: int = Field(ge=1, le=10000, strict=True)
    bottom: int = Field(ge=1, le=10000, strict=True)

    @model_validator(mode="after")
    def nonempty(self) -> Self:
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("empty_pdf_area")
        return self


class AddArea(ProposalSelection):
    kind: Literal["pdf_area"]
    area: PdfArea


class _OriginalComparison(Fixed):
    kb_id: UUID
    title: Title
    question: str = Field(min_length=1, max_length=1200)
    areas: tuple[PdfArea, ...] = Field(min_length=2, max_length=2)
    note: str | None = Field(default=None, min_length=1, max_length=1800)

    @field_validator("title")
    @classmethod
    def single_line(cls, value: str) -> str:
        if "\n" in value:
            raise ValueError("invalid_research_title")
        return _clean(value)

    @field_validator("question", "note")
    @classmethod
    def visible(cls, value: str | None) -> str | None:
        return _clean(value) if value is not None else None


class StartPagePair(_OriginalComparison):
    """Create two single-file page records in one new research topic."""

    kind: Literal["pdf_pair"]

    @model_validator(mode="after")
    def separate(self) -> Self:
        if self.areas[0].version_id == self.areas[1].version_id:
            raise ValueError("distinct_page_versions_required")
        return self


class StartPageSpread(_OriginalComparison):
    """Keep two different regions from one reading of the same immutable PDF."""

    kind: Literal["pdf_spread"]
    reading_id: UUID | None = None

    @model_validator(mode="after")
    def same_original(self) -> Self:
        first, second = self.areas
        if first.version_id != second.version_id or first.source_sha256 != second.source_sha256:
            raise ValueError("one_page_version_required")
        if first == second:
            raise ValueError("distinct_pdf_regions_required")
        return self


class PageQuery(Fixed):
    version_id: UUID
    term: str = Field(min_length=1, max_length=128)
    include_positions: bool = Field(default_factory=bool, strict=True, exclude_if=lambda value: not value)


class PageLines(Fixed):
    """Distinct line centers, not occurrences, ranges or verified statements."""

    page: int = Field(ge=1, le=600, strict=True)
    centers: tuple[Annotated[int, Field(ge=0, le=10000, strict=True)], ...] = Field(
        min_length=1, max_length=10001
    )


class SearchPositions(Fixed):
    reading_id: UUID
    source_sha256: Hash
    term_sha256: Hash
    lines: tuple[PageLines, ...] = Field(max_length=600)


class PageHits(Fixed):
    version_id: UUID
    pages: tuple[int, ...]
    positions: SearchPositions | None = Field(default=None, exclude_if=lambda value: value is None)


class PageLead(Fixed):
    """Scroll target only. It cannot identify an excerpt or enter a study as a mark."""

    page: int = Field(ge=1, le=600, strict=True)
    y: int = Field(ge=0, le=10000, strict=True)
    terms: tuple[Annotated[str, Field(pattern=r"^[A-Za-z0-9._/-]{2,32}$")], ...] = Field(max_length=5)
    label: Annotated[str, Field(pattern=r"^[图表][0-9]{1,5}(\.[0-9]{1,5})?$")] | None


class PageLeads(Fixed):
    reading_id: UUID
    version_id: UUID
    source_sha256: Hash
    locations: tuple[PageLead, ...] = Field(max_length=3)


class SpanChoice(Fixed):
    version_id: UUID
    first: int = Field(ge=0, strict=True)
    last: int = Field(ge=0, strict=True)


class TableChoice(Fixed):
    version_id: UUID
    number: int = Field(ge=1, strict=True)
    layout: Literal["context-v1", "discussion-v1"]


class Anchor(Fixed):
    pin_id: UUID
    slot: Slot


class Follow(Fixed):
    topic_id: UUID
    revision_id: UUID
    source: Anchor
    focus: Literal["questions"] | None = Field(default=None, exclude_if=lambda x: x is None)


class Seek(Fixed):
    version_id: UUID
    query: str = Field(min_length=1, max_length=512)
    follow: Follow | None = None

    @field_validator("query")
    @classmethod
    def visible(cls, value):
        return _clean(value)


class Finding(Fixed):
    origin: Anchor
    role: Literal["proposal", "observation", "record", "open", "condition", "measurement", "reading"]
    text: str = Field(min_length=1, max_length=900)
    checked: bool = Field(strict=True)
    relates: tuple[Anchor, ...] = Field(default=(), max_length=6)

    @field_validator("text")
    @classmethod
    def visible(cls, value):
        return _clean(value)

    @model_validator(mode="after")
    def others(self) -> Self:
        if self.origin in self.relates or len(set(self.relates)) != len(self.relates):
            raise ValueError("invalid_finding_link")
        return self


class SetFinding(Finding):
    kind: Literal["finding"]


class DropFinding(Fixed):
    kind: Literal["withdraw"]
    origin: Anchor


class SavedFinding(Finding):
    review: bool = False


class AddEvidence(ProposalSelection):
    kind: Literal["pin"]


class AddExcerpt(ProposalSelection):
    kind: Literal["excerpt"]
    span: SpanChoice
    focus_label: Slot | None = Field(default=None, exclude_if=lambda x: x is None)


class AddSourceTable(ProposalSelection):
    kind: Literal["source_table"]
    table: TableChoice


class Judgment(Fixed):
    kind: Literal["note"]
    text: str = Field(min_length=1, max_length=1800)
    checked: bool = Field(strict=True)

    @field_validator("text")
    @classmethod
    def visible(cls, value):
        return _clean(value)


class Cursor(Fixed):
    pin_id: UUID
    label: Slot


class SetMarker(Cursor):
    kind: Literal["bookmark"]


class RemoveEvidence(Fixed):
    kind: Literal["remove"]
    pin_id: UUID


class ChosenRow(Fixed):
    label: Slot
    kind: Literal["condition", "metric"]


class SetRole(Fixed):
    kind: Literal["row"]
    pin_id: UUID
    label: Slot
    role: Literal["condition", "metric"] | None


class ClearNote(Fixed):
    kind: Literal["clear_note"]


class SetPageComparison(Fixed):
    """A reader's shortcut. Empty explicitly clears the selection."""

    kind: Literal["page_comparison"]
    pin_ids: tuple[UUID, ...] = Field(max_length=4)

    @field_validator("pin_ids")
    @classmethod
    def distinct(cls, ids: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if len(ids) == 1 or len(set(ids)) != len(ids):
            raise ValueError("invalid_page_comparison")
        return ids


PageNumber = Annotated[int, Field(ge=1, le=2147483647, strict=True)]


class PageLabel(Fixed):
    pin_id: UUID
    number: PageNumber


class PageNavigation(Fixed):
    """Label physical regions, but pin a comparison to the exact questions selected."""

    labels: tuple[PageLabel, ...] = Field(min_length=1, max_length=MAX_PINS)
    issued: PageNumber
    comparison: tuple[UUID, ...] = Field(max_length=4)
    interrupted: bool = Field(strict=True)


class UpdateTopic(Fixed):
    operation_id: UUID
    expected: UUID | None = None
    change: (
        AddExcerpt
        | AddArea
        | StartPagePair
        | StartPageSpread
        | AddSourceTable
        | SetFinding
        | DropFinding
        | AddEvidence
        | Judgment
        | SetMarker
        | SetPageComparison
        | RemoveEvidence
        | ClearNote
        | SetRole
    ) = Field(discriminator="kind")


class QuestionWindow(Fixed):
    """Original paragraph starts, in the order used to form a reading window."""

    layout: Literal["research-question-v1"]
    starts: tuple[Annotated[int, Field(ge=0, strict=True)], ...] = Field(min_length=1, max_length=2)


class WindowSpan(SpanChoice):
    """Persisted pins only. Public input never accepts a window or rank."""

    window: QuestionWindow


class Pin(Origin):
    id: UUID
    reading_hash: Hash
    evidence_hash: Hash
    roles: tuple[ChosenRow, ...] = ()
    span: SpanChoice | WindowSpan | None = Field(default=None, exclude_if=lambda x: x is None)
    table: TableChoice | None = Field(default=None, exclude_if=lambda x: x is None)
    area: PdfArea | None = Field(default=None, exclude_if=lambda x: x is None)

    @model_validator(mode="after")
    def unique_source(self) -> Self:
        if sum(x is not None for x in (self.area, self.span, self.table)) > 1:
            raise ValueError("ambiguous_research_source")
        return self


class PersonalNote(Fixed):
    text: str = Field(min_length=1, max_length=1800)
    checked: bool
    basis: tuple[UUID, ...]
    comparison_hash: Hash


class TopicState(Fixed):
    revision: Literal["topic-v1"] = "topic-v1"
    title: Title
    pins: tuple[Pin, ...] = Field(min_length=1, max_length=MAX_PINS)
    note: PersonalNote | None = None
    marker: Cursor
    findings: tuple[SavedFinding, ...] = Field(default=(), max_length=80, exclude_if=lambda x: not x)

    @model_validator(mode="after")
    def linked(self) -> Self:
        unique = {p.id for p in self.pins}
        if len(unique) != len(self.pins) or self.marker.pin_id not in unique:
            raise ValueError("invalid_research_marker")
        if any(p.area for p in self.pins) and (not all(p.area for p in self.pins) or self.findings):
            raise ValueError("mixed_area_topic")
        slots = {Anchor(pin_id=p.id, slot=s) for p in self.pins for s in p.slots}
        origins = {f.origin for f in self.findings}
        if (
            len(origins) != len(self.findings)
            or not origins <= slots
            or any(not set(f.relates) <= slots for f in self.findings)
        ):
            raise ValueError("invalid_research_finding")
        return self


class Original(Fixed):
    ref: Reference
    text: str
    notation: tuple[NotationPart, ...] = Field(default_factory=tuple, exclude_if=lambda x: not x)


class NativeCell(Fixed):
    column: int
    colspan: int
    rowspan: int
    labels: tuple[str, ...]
    held: bool


class TableMention(Fixed):
    """Position of the first literal label in the complete paragraph, in Unicode code points."""

    labels: tuple[str, ...] = Field(min_length=1)
    start: int = Field(ge=0)


class TableDiscussion(Fixed):
    """A search for an explicit caption label, not an inferred relationship."""

    marker: str | None
    status: Literal["single", "ambiguous", "unlabelled"]
    matches: int = Field(ge=0)
    paragraphs: tuple[TableMention, ...]


class SourceTable(Fixed):
    """Nearby text is cited separately. It is not an inferred title or a cell."""

    number: int
    width: int
    caption: bool
    list_items: tuple[str, ...]
    before: tuple[str, ...]
    after: tuple[str, ...]
    rows: tuple[tuple[NativeCell, ...], ...]
    discussion: TableDiscussion | None = Field(default=None, exclude_if=lambda x: x is None)


class EvidenceGroup(Fixed):
    key: Slot
    title: str
    role: Category | Literal["passage", "sheet", "register", "source_table", "pdf_area"]
    area: PdfArea | None = Field(default=None, exclude_if=lambda v: v is None)
    source: ReadSource
    labels: tuple[str, ...] = Field(min_length=1)
    identity: tuple[str, ...] = ()
    # Physical rows, never scores or inferred measurements. A blank corner stays blank.
    cells: tuple[tuple[str | None, ...], ...] = ()
    source_table: SourceTable | None = Field(default=None, exclude_if=lambda x: x is None)

    @model_validator(mode="after")
    def page_scope(self) -> Self:
        if bool(self.area) != (self.role == "pdf_area"):
            raise ValueError("invalid_pdf_area")
        if self.area and (
            self.labels != (self.key,)
            or self.identity
            or self.cells
            or self.source_table
            or self.source.format != "PDF"
            or self.area.version_id != self.source.version_id
            or self.area.source_sha256 != self.source.source_sha256
            or self.area.page > (self.source.review_pages or 0)
        ):
            raise ValueError("invalid_pdf_area")
        return self


class ResearchMaterial(Fixed):
    kb_id: UUID
    reading_id: UUID
    question: str
    title: str
    groups: tuple[EvidenceGroup, ...]
    originals: tuple[Original, ...]
    evidence_digest: Hash


class TableMatch(Fixed):
    choice: TableChoice
    material: ResearchMaterial
    in_cells: tuple[str, ...]
    above: tuple[str, ...]


class TableListing(Fixed):
    number: int
    height: int
    width: int
    caption: str


class TableDirectory(Fixed):
    count: int
    entries: tuple[TableListing, ...]


class RowHint(Fixed):
    """Directory table sharing a first-column heading and text with these cells."""

    number: int = Field(ge=1)
    anchors: tuple[str, ...] = Field(min_length=1)


class SourceTables(Fixed):
    version: ReadSource
    question: str
    total: int
    available: int
    matched: int
    candidates: tuple[TableMatch, ...]
    directory: TableDirectory | None = Field(default=None, exclude_if=lambda x: x is None)
    row_hints: tuple[RowHint, ...] | None = Field(default=None, exclude_if=lambda x: x is None)


class DatedOpening(Fixed):
    version_id: UUID
    start: date
    end: date
    when: Slot
    lines: tuple[Original, ...]


class QuestionFocus(Fixed):
    """Only terms present in the selected original, never reader judgments."""

    direct: bool
    earlier: tuple[str, ...]
    reading: tuple[str, ...]
    missing: tuple[str, ...]


class PreviewExcerpt(Fixed):
    revision_id: UUID
    version_id: UUID
    center: int | None = Field(default=None, ge=0, strict=True)
    ordinal: int = Field(ge=0, strict=True)
    text_sha256: Hash


class SourceExcerpt(Fixed):
    span: SpanChoice
    material: ResearchMaterial


class SuggestedExcerpt(SourceExcerpt):
    terms: tuple[str, ...]
    from_source: tuple[str, ...]
    shared: tuple[str, ...] = Field(default_factory=tuple, exclude_if=lambda x: not x)


class ExcerptResults(Fixed):
    request: Seek
    version: ReadSource
    paragraphs: int
    groups: int
    matched: int
    omitted: int
    missing_literals: tuple[str, ...]
    candidates: tuple[SuggestedExcerpt, ...]
    focus: QuestionFocus | None = Field(default=None, exclude_if=lambda x: x is None)


class NewVersion(Fixed):
    version_id: UUID
    sequence: int
    latest_sequence: int
    # Only disclose an identifier already present in the authorized topic.
    selected_version_id: UUID | None = Field(default=None, exclude_if=lambda v: v is None)


class Collected(Fixed):
    id: UUID
    focus_label: Slot | None = Field(default=None, exclude_if=lambda x: x is None)
    roles: tuple[ChosenRow, ...]
    material: ResearchMaterial
    updates: tuple[NewVersion, ...]
    openings: tuple[DatedOpening, ...] = Field(default_factory=tuple, exclude_if=lambda x: not x)


class TopicHeading(Fixed):
    topic_id: UUID
    revision_id: UUID
    title: str
    pins: int
    updated: AwareDatetime
    pdf_areas: bool = Field(default_factory=bool, exclude_if=lambda v: not v)
    figure_notes: Literal["start", "open"] | None = Field(default=None, exclude_if=lambda v: v is None)


class MarkProgress(Fixed):
    revision_id: UUID


class FindingStatus(Fixed):
    origin: Anchor
    hold: Literal["version", "related", "review", "unchecked"] | None
    change: Literal["added", "edited", "checked", "revisit"] | None


class ResearchBrief(Fixed):
    # The comparison point belongs to this workspace and topic. Its previous
    # payload and the text of removed interpretations are never returned.
    marked_at: AwareDatetime | None
    marked_here: bool
    removed: int
    sources_added: int
    sources_removed: int
    basis_changed: int
    items: tuple[FindingStatus, ...]


class ResearchTopic(TopicHeading):
    page_navigation: PageNavigation | None = Field(default=None, exclude_if=lambda v: v is None)
    entries: tuple[Collected, ...]
    note: PersonalNote | None
    marker: Cursor
    changed: bool
    brief: ResearchBrief | None = Field(default=None, exclude_if=lambda v: v is None)
    findings: tuple[SavedFinding, ...] = Field(default_factory=tuple, exclude_if=lambda x: not x)
