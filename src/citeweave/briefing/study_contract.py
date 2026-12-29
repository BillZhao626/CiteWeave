"""Reader decisions and evidence for a comparison of two table records.

The client can nominate a physical location and arithmetic, never an operand,
unit, mapping, document label, assessment or derived value.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator


class _Fixed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StudyRecord(_Fixed):
    version_id: UUID
    table: int = Field(strict=True, ge=1, le=100000)
    axis: Literal["row", "col"]
    headers: int = Field(strict=True, ge=0, le=4)
    position: int = Field(strict=True, ge=1, le=128)


class StudyBasis(_Fixed):
    """Selected by the reader on the subject side. Never inferred from the question."""

    method: Literal["basis-v1", "basis-v2"]
    conditions: tuple[StrictInt, ...] = Field(max_length=8)

    @model_validator(mode="after")
    def valid_fields(self):
        if self.conditions != tuple(sorted(set(self.conditions))) or any(
            not 1 <= n <= 128 for n in self.conditions
        ):
            raise ValueError("study_conditions_invalid")
        return self


class StudyRecords(_Fixed):
    subject: StudyRecord
    baseline: StudyRecord

    def same_grid(self) -> bool:
        a, b = self.subject, self.baseline
        return (a.version_id, a.table) == (b.version_id, b.table)

    def can_align(self) -> bool:
        a, b = self.subject, self.baseline
        return not self.same_grid() and a.axis == b.axis and a.headers == b.headers == 1


class StudyMatch(_Fixed):
    """An offer for review, never accepted back as input."""

    subject_position: int
    baseline_position: int
    heading: str
    unit: str
    subject_value: str
    baseline_value: str


class StudyChoice(StudyRecords):
    # Physical rows or logical columns on the subject side, not row-label matches.
    measures: tuple[StrictInt, ...] = Field(default=(), max_length=8)
    relative: bool = Field(default=False, strict=True)
    context: Literal["numbered"] | None = Field(default=None, exclude_if=lambda x: x is None)

    basis: StudyBasis | None = Field(default=None, exclude_if=lambda v: v is None)

    aligned: Literal["matched-v1"] | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def scope(self):
        a, b = self.subject, self.baseline
        if self.same_grid() and ((a.headers, a.axis) != (b.headers, b.axis) or a.position == b.position):
            raise ValueError("study_incompatible_records")
        if self.basis and set(self.basis.conditions).intersection(self.measures):
            raise ValueError("study_condition_is_measure")
        if len(set(self.measures)) != len(self.measures) or any(not 1 <= i <= 128 for i in self.measures):
            raise ValueError("study_repeated_measure")
        if self.aligned:
            if (
                not self.can_align()
                or not self.basis
                or self.basis.method != "basis-v2"
                or self.relative
                or not self.measures
                or tuple(sorted(self.measures)) != self.measures
            ):
                raise ValueError("study_alignment_unconfirmed")
        elif (self.measures and not self.same_grid()) or (self.relative and not self.measures):
            raise ValueError("study_unconfirmed_arithmetic")
        return self


class StudyFrame(_Fixed):
    version_id: UUID
    table: int
    basis: Literal["basis-v1", "basis-v2"] | None = Field(default=None, exclude_if=lambda v: v is None)
    aligned: Literal["matched-v1"] | None = Field(default=None, exclude_if=lambda v: v is None)
    height: int
    width: int
    # A bounded literal preview. Omitted cells never become selectable values.
    preview: tuple[tuple[str, ...], ...]
    held: int
    above: tuple[str, ...] = Field(default_factory=tuple, exclude_if=lambda x: not x)


class StudyValue(_Fixed):
    text: str
    labels: tuple[str, ...]
    gap: Literal["blank", "format", "shared"] | None = None


class StudyField(_Fixed):
    position: int
    heading: StudyValue
    value: StudyValue

    def labels(self) -> tuple[str, ...]:
        return self.heading.labels + self.value.labels


class StudyPair(_Fixed):
    subject: StudyField | None
    baseline: StudyField | None
    match: Literal["same", "different", "gap", "unpaired"]
    change: str | None = None
    percent: str | None = None
    reason: str | None = None


class StudyHeading(_Fixed):
    version_id: UUID
    table: int
    lines: tuple[StudyValue, ...] = Field(min_length=1, max_length=2)


class StudyCorner(_Fixed):
    version_id: UUID
    table: int
    heading: StudyValue


class StudyProof(_Fixed):
    corners: tuple[StudyCorner, ...] = Field(default_factory=tuple, max_length=2, exclude_if=lambda x: not x)
    above: tuple[StudyHeading, ...] = Field(default_factory=tuple, max_length=2, exclude_if=lambda x: not x)
    method: Literal["word-records-v1", "word-records-v2", "word-records-v3"] = "word-records-v1"
    subject: StudyValue
    baseline: StudyValue
    rows: tuple[StudyPair, ...] = Field(min_length=1, max_length=128)

    def labels_for(self, choice: StudyChoice, version: UUID) -> tuple[str, ...]:
        labels: list[str] = []
        for side in ("subject", "baseline"):
            if getattr(choice, side).version_id == version:
                labels.extend(getattr(self, side).labels)
                for row in self.rows:
                    if field := getattr(row, side):
                        labels.extend(field.labels())
        for title in self.above:
            if title.version_id == version:
                labels.extend(label for line in title.lines for label in line.labels)
        for corner in self.corners:
            if corner.version_id == version:
                labels.extend(corner.heading.labels)
        return tuple(dict.fromkeys(labels))
