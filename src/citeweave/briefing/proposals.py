"""Read the full list of same-clause matches without changing a saved answer.

The brief may rank and excerpt a few proposals. This view keeps the eligible
positions in source order, with their conditions, even in a closing recap.
A lookup (F) can point to the same bytes as a citation (E), never mint one.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy.orm import Session

from .approval import _signature
from .contract import Fixed, ListMarker, Reading, ReadWindow, Reference
from .extract import Item
from .find_text import lookup_label
from .notes import proposal_aids
from .sources import Binding, Document, Unit, page_coordinates, references, require, resolved_blocks, window
from .submissions import (
    declared_item,
    heading_point,
    heading_proposal,
    matching_proposals,
    opening_proposal,
    proposal_point,
)

_PAGE = 6


class ProposalLine(Fixed):
    source: Reference
    text: str
    label: str | None


class ProposalAid(Fixed):
    version_id: UUID
    ordinals: tuple[int, ...] = Field(min_length=1)
    text: str = Field(min_length=6, max_length=240)


class ProposalGroup(Fixed):
    lines: tuple[ProposalLine, ...] = Field(min_length=1)
    marker: ListMarker | None
    repeated_from: str | None
    aid: ProposalAid | None = None


class ProposalPage(Fixed):
    turn_id: UUID
    version_id: UUID
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    groups: tuple[ProposalGroup, ...] = Field(max_length=_PAGE)
    previous_offset: int | None
    next_offset: int | None


@dataclass(frozen=True, slots=True)
class ProposalList:
    reading: Reading
    binding: Binding
    doc: Document
    items: tuple[Item, ...]
    prior: dict[int, Reference]

    @classmethod
    def check(cls, db: Session, reading: Reading, binding: Binding, doc: Document) -> ProposalList:
        v = doc.source.version_id
        if (
            reading.focus.target != "submissions"
            or not reading.focus.facets
            or v not in reading.effective_ids
            or v != binding.source.version_id
            or doc.source.kind != "VENDOR_CONTRIBUTION"
        ):
            raise HTTPException(404, "reading_match_not_found")
        brief = next((d for d in reading.documents if d.source.version_id == v), None)
        author = _signature(doc)
        if not brief or not author or not brief.source.identity:
            raise HTTPException(409, "reading_submission_changed")
        prior = {r.ordinal: r for r in reading.references if r.version_id == v}
        (proof,) = references(db, (doc,), {(v, author.pos): brief.source.identity})
        require(prior.get(author.pos) == proof, "reading_submission_changed")
        resolved_blocks(db, (binding,), (proof,))
        items = tuple(matching_proposals(doc, reading.focus))
        if brief.declaration:
            located = declared_item(doc, reading.focus)
            if items or not located:
                raise HTTPException(409, "reading_submission_changed")
            items = (located,)
        # Do not display a new interpretation under an older answer's count.
        require(len(items) == brief.source.matched, "reading_submission_changed")
        indexed = {x.body.pos: x for x in items}
        for point in brief.points:
            if point.proposal_heading:
                opening = point.proposal_heading.is_opening
                match = (
                    opening_proposal(doc, reading.focus.topic)
                    if opening
                    else heading_proposal(doc, reading.focus)
                )
                require(
                    (opening or not items)
                    and match
                    and match[0].body.pos not in indexed
                    and all(t.pos in prior for t in (match[1].heading, match[0].body, *match[0].details))
                    and heading_point(match, lambda row: prior[row.pos].label, opening=opening) == point,
                    "reading_submission_changed",
                )
                continue
            lead = next((pos for pos, ref in prior.items() if ref.label == point.quotation[0]), None)
            entry = indexed.get(lead) if lead is not None else None
            require(
                entry
                and point.marker == entry.body.marker
                and tuple(prior[row.pos].label for row in (entry.body, *entry.details)) == point.quotation,
                "reading_submission_changed",
            )
        return cls(reading, binding, doc, items, prior)

    def _references(self, db: Session, rows: tuple[Unit, ...]) -> tuple[Reference, ...]:
        v = self.doc.source.version_id
        refs = references(db, (self.doc,), {(v, u.pos): lookup_label(self.reading, v, u) for u in rows})
        for ref in refs:
            if earlier := self.prior.get(ref.ordinal):
                require(earlier.model_copy(update={"label": ref.label}) == ref, "reading_match_changed")
        return refs

    def page(self, db: Session, offset: int) -> ProposalPage:
        if offset < 0 or (offset and offset >= len(self.items)):
            raise HTTPException(404, "reading_match_not_found")
        entries = self.items[offset : offset + _PAGE]
        needed: dict[int, Unit] = {}

        def locate(u: Unit) -> str:
            needed.setdefault(u.pos, u)
            return lookup_label(self.reading, self.doc.source.version_id, u)

        points = tuple(proposal_point(self.doc, x, locate) for x in entries)
        refs = self._references(db, tuple(needed.values()))
        blocks = resolved_blocks(db, (self.binding,), refs)
        lines = {
            r.ordinal: ProposalLine(
                source=r,
                text=block.text,
                label=self.prior[r.ordinal].label if r.ordinal in self.prior else None,
            )
            for r, block in zip(refs, blocks, strict=True)
        }
        aids = (
            proposal_aids(
                db, self.binding, self.reading, refs, points, {x.source.label: x.text for x in lines.values()}
            )
            if entries
            else {}
        )
        # Equality here means identical paragraph text including continuations.
        # No dependence on publisher vocabulary, vector similarity or proximity.
        first: dict[tuple[str, ...], str] = {}
        groups = []
        for i, item in enumerate(self.items[: offset + len(entries)]):
            parts = (item.body, *item.details)
            signature = tuple(u.text for u in parts)
            earlier = first.get(signature)
            if i >= offset:
                note = aids.get(lines[item.body.pos].source.label)
                groups.append(
                    ProposalGroup(
                        aid=ProposalAid(
                            version_id=self.doc.source.version_id,
                            ordinals=tuple(u.pos for u in parts),
                            text=note,
                        )
                        if note
                        else None,
                        lines=tuple(lines[u.pos] for u in parts),
                        marker=item.body.marker,
                        repeated_from=earlier,
                    )
                )
            first.setdefault(signature, item.body.location)
        end = offset + len(entries)
        return ProposalPage(
            turn_id=self.reading.id,
            version_id=self.doc.source.version_id,
            total=len(self.items),
            offset=offset,
            groups=tuple(groups),
            previous_offset=max(0, offset - _PAGE) if offset else None,
            next_offset=end if end < len(self.items) else None,
        )

    def open(self, db: Session, ordinal: int, center: int | None) -> ReadWindow:
        row = next((u for x in self.items for u in (x.body, *x.details) if u.pos == ordinal), None)
        if row is None:
            raise HTTPException(404, "reading_match_not_found")
        (ref,) = self._references(db, (row,))
        (block,) = resolved_blocks(db, (self.binding,), (ref,))
        return window(self.doc, ref, center, boxes=page_coordinates(self.doc, ref, block))
