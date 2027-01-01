"""Only explicit choices and a personal judgment, never caller-supplied citations."""

from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator

from .contract import Fixed
from .research_contract import ResearchTopic, _clean


class PairChoice(Fixed):
    kind: Literal["pair"]
    figure_topic_id: UUID
    figure_revision_id: UUID
    selections: tuple[UUID, ...] = Field(min_length=1, max_length=4)
    note: str = Field(min_length=1, max_length=1800)
    checked: bool = Field(strict=True)

    @field_validator("note")
    @classmethod
    def visible(cls, value):
        return _clean(value)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len(set(self.selections)) != len(self.selections):
            raise ValueError("duplicate_figure_selection")
        return self


class Unpair(Fixed):
    kind: Literal["unpair"]


class SavePair(Fixed):
    operation_id: UUID
    expected: UUID | None
    text_revision_id: UUID
    change: PairChoice | Unpair = Field(discriminator="kind")


class PairedReading(Fixed):
    text: ResearchTopic
    revision_id: UUID | None
    updated: AwareDatetime | None
    status: Literal["empty", "recorded", "recheck", "unavailable"]
    figures: ResearchTopic | None = None
    selections: tuple[UUID, ...] = ()
    note: str | None = None
    checked: bool = False
