"""Reader judgments have explicit source links. Document words never come from notes."""

from __future__ import annotations

from fastapi import HTTPException

from .research_contract import (
    Anchor,
    Collected,
    DropFinding,
    EvidenceGroup,
    ResearchTopic,
    SavedFinding,
    SetFinding,
    TopicState,
)
from .sources import require


def locate(topic: ResearchTopic, origin: Anchor) -> tuple[Collected, EvidenceGroup]:
    for entry in topic.entries:
        if entry.id == origin.pin_id:
            for group in entry.material.groups:
                if group.key == origin.slot:
                    return entry, group
    raise HTTPException(409, "research_anchor_missing")


def quoted(topic: ResearchTopic, origin: Anchor) -> str:
    entry, group = locate(topic, origin)
    require(not group.area, "research_area_has_no_text")
    source = {item.ref.label: item for item in entry.material.originals}
    # Use only explicit evidence from this group, never a title, an inferred
    # relationship, a saved interpretation or extra context from the same pin.
    # Physical neighbours aid reading but cannot silently steer later searches.
    labels = group.labels
    if grid := group.source_table:
        labels = tuple(s for row in grid.rows for cell in row if not cell.held for s in cell.labels)
    values = [source[s] for s in labels]
    require(all(o.ref.version_id == group.source.version_id for o in values), "research_scope_changed")
    return "\n".join("".join(p.value for p in o.notation) if o.notation else o.text for o in values)


def revise(snap: TopicState, change: SetFinding | DropFinding, topic: ResearchTopic) -> TopicState:
    origin = change.origin
    locate(topic, origin)
    prior = {f.origin: f for f in snap.findings}
    old = prior.pop(origin, None)
    before = set(old.relates) if old else set()
    next_item = None
    if isinstance(change, SetFinding):
        for a in change.relates:
            locate(topic, a)
        if len(prior) >= 80:
            raise HTTPException(413, "research_topic_too_large")
        next_item = SavedFinding.model_validate(change.model_dump(exclude={"kind"}))
    else:
        require(old is not None, "research_finding_missing")
    # A new interpretation or withdrawn link can invalidate adjacent checks.
    # Merely confirming the same wording cannot cause a ping-pong of reviews.
    after = set(next_item.relates) if next_item else set()
    changed = not (
        old and next_item and (old.text, old.role, before) == (next_item.text, next_item.role, after)
    )
    for key, value in prior.items():
        if changed and (key in before | after or origin in value.relates):
            prior[key] = value.model_copy(update={"review": True, "checked": False})
    if next_item:
        prior[origin] = next_item
    return snap.model_copy(update={"findings": tuple(prior.values())})
