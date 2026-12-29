"""Reader-confirmed, same-version references in an explicit revision register."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import replace
from graphlib import CycleError, TopologicalSorter
from uuid import UUID

from fastapi import HTTPException

from .compose import BriefPlan
from .contract import (
    Reading,
    ReadingFocus,
    ReadRequest,
    RevisionColumns,
    RevisionField,
    RevisionFrame,
    RevisionProof,
    RevisionStep,
)
from .grids import Frame, frames, linked_rows
from .sources import Document, require

# IDs are opaque and case-sensitive. Never extract a suffix from a different ID.
_KEY = re.compile(r"[a-zA-Z0-9]+(?:[-./_:][a-zA-Z0-9]+)*")


def available(doc: Document) -> tuple[RevisionFrame, ...]:
    """The operator chooses the semantics, including direction. Never infer them from row order."""
    return tuple(
        RevisionFrame(
            frame=f.key,
            name=f.name,
            fields=tuple(RevisionField(column=i, name=cell.text) for i, cell in f.head.items()),
        )
        for f in frames(doc)
        if doc.source.format == "XLSX" and len(f.head) >= 3
    )


def _field(view: Frame, row: int, column: int) -> str:
    value = view.rows[row].get(column)
    return value.text if value else ""


def _targets(text: str) -> tuple[str, ...]:
    if not text.strip():
        return ()
    return tuple(dict.fromkeys(re.split(r"(?:\s*[,;，；]\s*|\s+)", text.strip())))


def _component(
    view: Frame, columns: RevisionColumns, question: str
) -> tuple[str, tuple[int, ...], tuple[tuple[int, int], ...]]:
    """Close over *both* sets of declarations before checking symmetry.

    A backward-only reference to an apparently terminal record must not
    turn into a claim that there is no continuation. Unrelated damage on a
    different component should not disable an otherwise verifiable chain.
    """
    keys = {v[view.first].text: i for i, v in view.rows.items()}
    require(len(keys) == len(view.rows) and all(_KEY.fullmatch(key) for key in keys), "reading_revision_keys")
    tokens = set(_KEY.findall(question))
    named = keys.keys() & tokens
    if len(named) != 1 or any(any(c.isdigit() for c in x) for x in tokens - named):
        raise HTTPException(409, "reading_revision_one_key")
    start = next(iter(named))
    # Pair only reciprocal references. Keep malformed declarations in the
    # adjacency index so a one-sided or unresolved edge cannot be hidden.
    forward = set()
    backward = set()
    neighbors: dict[str, set[str]] = defaultdict(set)
    for key, row in keys.items():
        for column, reverse in ((columns.following, False), (columns.previous, True)):
            for other in _targets(_field(view, row, column)):
                if reverse:
                    backward.add((other, key))
                else:
                    forward.add((key, other))
                neighbors[key].add(other)
                neighbors[other].add(key)
    pending = [start]
    seen: set[str] = set()
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        if key not in keys:
            require(_KEY.fullmatch(key), "reading_revision_incomplete")
            # Do not merge components through a common absent target.
            continue
        seen.add(key)
        require(len(seen) <= 20, "reading_revision_capacity")
        pending.extend(neighbors[key] - seen)
    links = {(left, right) for left, right in forward if left in seen and right in seen}
    require(
        links == {(left, right) for left, right in backward if left in seen and right in seen},
        "reading_revision_incomplete",
    )
    # Direction is fixed by fields. The sheet's physical order is only
    # used to present tied records consistently and to preserve the grid.
    rows = tuple(sorted(keys[k] for k in seen))
    edges = sorted((keys[a], keys[b]) for a, b in links)
    order: TopologicalSorter[int] = TopologicalSorter()
    for i in rows:
        order.add(i)
    for a, b in edges:
        order.add(b, a)
    try:
        rank = {row: i for i, row in enumerate(order.static_order())}
    except CycleError as exc:
        raise HTTPException(409, "reading_revision_cycle") from exc
    return start, rows, tuple(sorted(edges, key=lambda edge: (rank[edge[0]], rank[edge[1]])))


def trace(doc: Document, request: ReadRequest, turn: UUID) -> tuple[ReadingFocus, BriefPlan, RevisionProof]:
    columns = request.revision_columns
    if columns is None or doc.source.format != "XLSX" or request.version_ids != (doc.source.version_id,):
        raise HTTPException(409, "reading_revision_scope")
    view = next((f for f in frames(doc) if f.key == columns.frame), None)
    if view is None:
        raise HTTPException(409, "reading_revision_frame")
    required = {columns.previous, columns.following}
    if columns.status is not None:
        required.add(columns.status)
    require(view.first not in required and required <= view.head.keys(), "reading_revision_columns")
    key, rows, edges = _component(view, columns, request.question)
    plan = linked_rows(doc, view, rows, required)

    def label(row: int, column: int) -> str:
        return plan.wanted[doc.source.version_id, view.rows[row][column].pos]

    root = next(row for row in rows if _field(view, row, view.first) == key)
    present = {_field(view, i, view.first) for i in rows}
    unverified = tuple(
        (row, c)
        for row in rows
        for c in (columns.previous, columns.following)
        if set(_targets(_field(view, row, c))) - present
    )
    proof = RevisionProof(
        selected=label(root, view.first),
        unverified=tuple(label(row, c) for row, c in unverified),
        steps=tuple(
            RevisionStep(
                earlier=label(a, view.first),
                later=label(b, view.first),
                forward=label(a, columns.following),
                backward=label(b, columns.previous),
            )
            for a, b in edges
        ),
    )
    kind = "修订" if columns.kind == "revision" else "替代"
    if edges:
        action = "修订为" if columns.kind == "revision" else "被后者取代"
        sequence = tuple(dict.fromkeys(x for pair in edges for x in pair))
        linear = all(left[1] == right[0] for left, right in zip(edges, edges[1:], strict=False))
        if linear:
            ordered = " → ".join(_field(view, i, view.first) for i in sequence)
            answer = f"本表可追溯的{kind}顺序为 {ordered}。"
            if columns.status is not None:
                field = view.head[columns.status].text
                status = _field(view, sequence[-1], columns.status)
                answer += f"末项的「{field}」为 {status}。" if status else f"末项的「{field}」未核实。"
        else:
            answer = f"本表的{kind}关系有多条分支。每组记录均从旧到新，箭头表示“{action}”。"
    else:
        answer = "" if unverified else f"在本表所选两列中，未查到 {key} 的前身或后续{kind}记录。"
        if columns.status is not None and (status := _field(view, root, columns.status)):
            answer += f"本行的「{view.head[columns.status].text}」为 {status}。"
    if unverified:
        answer += "以下单元格含本表未找到的编号，只能作为线索。"
        answer += (
            "、".join(
                f"{_field(view, i, view.first)} 的「{view.head[c].text}」记为 {_field(view, i, c)}"
                for i, c in unverified
            )
            + "。"
        )
    answer += "确认技术方案是否采纳或生效，还需查正式结论或规范正文。"
    focus = ReadingFocus(
        topic=key, terms=(key,), purpose="find", origin="explicit", turn_id=turn, target="table"
    )
    return focus, replace(plan, title=f"{key} 的{kind}记录", guidance=answer, suggestions=()), proof


def verify(value: Reading, doc: Document) -> None:
    focus, plan, proof = trace(doc, value.request, value.id)
    require(
        proof == value.revision_proof
        and focus == value.focus
        and plan.documents == value.documents
        and (plan.title, plan.guidance, plan.suggestions) == (value.title, value.guidance, value.suggestions)
        and plan.wanted == {(r.version_id, r.ordinal): r.label for r in value.references},
        "reading_revision_changed",
    )
