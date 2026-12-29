"""Compare two explicit reading positions. Never use a previous assertion as current text."""

from datetime import datetime
from uuid import UUID

from .research_contract import (
    Anchor,
    Collected,
    FindingStatus,
    ResearchBrief,
    SavedFinding,
    TopicState,
)
from .sources import require


def _change(now: SavedFinding, old: SavedFinding | None):
    if old is None:
        return "added"
    if (now.text, now.role, set(now.relates)) != (old.text, old.role, set(old.relates)):
        return "edited"
    if (now.checked, now.review) != (old.checked, old.review):
        return "checked" if now.checked and not now.review else "revisit"
    return None


def _hold(item: SavedFinding, newer: set[Anchor]):
    if item.origin in newer:
        return "version"
    if not newer.isdisjoint(item.relates):
        return "related"
    if item.review:
        return "review"
    if not item.checked:
        return "unchecked"
    return None


def _sources(snap: TopicState):
    return {Anchor(pin_id=p.id, slot=s) for p in snap.pins for s in p.slots}


def _conditions(snap: TopicState):
    return {p.id: {(x.label, x.kind) for x in p.roles} for p in snap.pins}


def summarize(
    current: TopicState,
    entries: tuple[Collected, ...],
    revision_id: UUID,
    previous: tuple[UUID, datetime, TopicState] | None,
) -> ResearchBrief:
    # A reference points to a slot *on this pin*. Different readings commonly
    # reuse the same local evidence label and slot, even on adjacent sources.
    anchors = {
        Anchor(pin_id=e.id, slot=g.key): any(u.version_id == g.source.version_id for u in e.updates)
        for e in entries
        for g in e.material.groups
    }
    require(set(anchors) == _sources(current), "research_history_invalid")
    newer = {a for a, changed in anchors.items() if changed}
    then = previous[2] if previous else current
    old = {f.origin: f for f in then.findings}
    before = _sources(then)
    now = _conditions(current)
    prior = _conditions(then)
    return ResearchBrief(
        marked_at=previous[1] if previous else None,
        marked_here=bool(previous and previous[0] == revision_id),
        removed=len(set(old) - {f.origin for f in current.findings}),
        sources_added=len(anchors.keys() - before),
        sources_removed=len(before - anchors.keys()),
        basis_changed=sum(now[k] != prior[k] for k in now.keys() & prior.keys()),
        items=tuple(
            FindingStatus(
                origin=f.origin,
                hold=_hold(f, newer),
                change=_change(f, old.get(f.origin)),
            )
            for f in current.findings
        ),
    )
