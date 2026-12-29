"""Two reader-selected records. Associate the literal headers first, then calculate."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from uuid import UUID

from sqlalchemy.orm import Session

from .compose import BriefPlan
from .contract import Reading, ReadingFocus, ReadRequest, SourceBrief
from .sources import Binding, Document, require, study_tables
from .study_contract import (
    StudyChoice,
    StudyCorner,
    StudyField,
    StudyFrame,
    StudyHeading,
    StudyMatch,
    StudyPair,
    StudyProof,
    StudyRecord,
    StudyValue,
)
from .study_tables import Cell, Table

_NUMBER = re.compile(r"([+-]?[0-9]{1,12}(?:\.[0-9]{1,9})?)(%?)")
_UNIT_PERCENT = re.compile(r"(?:^| / |\(|\[|（)%[\]）)]?$")
_NON_RATIO = re.compile(r"(?<![A-Za-z])(?:dB[A-Za-z]*|pH|°[CF]|℃|℉|log[0-9]*)(?![A-Za-z])", re.I)


def available(
    db: Session,
    bound: tuple[Binding, ...],
    docs: tuple[Document, ...],
    *,
    basis: bool = False,
    aligned: bool = False,
) -> list[StudyFrame]:
    result = []
    budget = 240000
    for b, doc in zip(bound, docs, strict=True):
        for table in study_tables(db, b, doc, line_breaks=basis):
            preview = table.preview(doc)
            if basis:
                preview = preview.model_copy(update={"basis": "basis-v2"})
                if aligned:
                    preview = preview.model_copy(update={"aligned": "matched-v1"})
            budget -= len(preview.model_dump_json().encode())
            require(budget >= 0, "study_preview_too_large")
            result.append(preview)
    return result


def load(
    db: Session, bound: tuple[Binding, ...], docs: tuple[Document, ...], choice: StudyChoice
) -> dict[tuple[UUID, int], Table]:
    needed = {(s.version_id, s.table) for s in (choice.subject, choice.baseline)}
    found = {}
    for b, doc in zip(bound, docs, strict=True):
        for t in study_tables(db, b, doc, line_breaks=choice.basis is not None):
            key = doc.source.version_id, t.number
            if key in needed:
                found[key] = t
    require(set(found) == needed, "study_table_unavailable")
    return found


@dataclass(frozen=True, slots=True)
class Record:
    title: StudyValue
    fields: tuple[StudyField, ...]
    # Separate hierarchy components. A single header "a / b" is not two levels.
    paths: tuple[tuple[str, ...], ...]
    shared: frozenset[int]
    title_path: tuple[str, ...] = ()
    stub: str | None = None


def _read_value(
    d: Document,
    s: StudyRecord,
    wanted: dict[tuple[UUID, int], str],
    cells: tuple[Cell, ...],
    *,
    heading: bool = False,
) -> tuple[StudyValue, tuple[str, ...]]:
    if any(c.held for c in cells):
        return StudyValue(text="", labels=(), gap="format"), ()
    parts = []
    labels = []
    for c in dict.fromkeys(cells):
        if not c.blocks:
            continue
        parts.append("\n".join(d.units[i].text.strip() for i in c.blocks))
        for i in c.blocks:
            k = (s.version_id, i)
            labels.append(wanted.setdefault(k, f"E{len(wanted) + 1}"))
    if not labels:
        return StudyValue(text="", labels=(), gap="blank"), ()
    return StudyValue(text=(" / " if heading else "\n").join(parts), labels=tuple(labels)), tuple(parts)


def _capture_corners(
    choice: StudyChoice,
    sources: dict[UUID, Document],
    tables: dict[tuple[UUID, int], Table],
    wanted: dict[tuple[UUID, int], str],
) -> tuple[StudyCorner, ...]:
    """Keep the physical intersection of the top headers and the stub.

    The same corner can describe the column names or the row keys. Preserve
    placement without inferring a semantic relation from proximity.
    """
    if not choice.basis or choice.basis.method != "basis-v2":
        return ()
    corners = []
    records = (choice.subject,) if choice.same_grid() else (choice.subject, choice.baseline)
    for s in records:
        if s.axis != "col" or not s.headers:
            continue
        rows = tables[s.version_id, s.table].rows
        top = tuple(row[0] for row in rows[: s.headers])
        if any(cell.span != 1 for cell in top):
            continue
        heading, _ = _read_value(sources[s.version_id], s, wanted, top, heading=True)
        if heading.labels:
            corners.append(StudyCorner(version_id=s.version_id, table=s.table, heading=heading))
    return tuple(corners)


def _record(
    t: Table, s: StudyRecord, d: Document, wanted: dict[tuple[UUID, int], str], *, for_match: bool = False
) -> Record:
    rows, h, p = t.rows, s.headers, s.position
    by_row = s.axis == "row"
    require(
        h < len(rows) and (h < p <= len(rows) and h > 0 if by_row else 2 <= p <= t.width),
        "study_record_invalid",
    )
    require(h > 0 or t.width == 2, "study_header_missing")
    require(all(c.row > h for c in rows[h]), "study_split_header")
    require(by_row or all(row[0].span == 1 for row in rows[h:]), "study_shared_heading")
    require(len(rows) - h <= 64 or by_row, "study_record_too_large")

    def read(cells: tuple[Cell, ...], *, heading: bool = False) -> tuple[StudyValue, tuple[str, ...]]:
        return _read_value(d, s, wanted, cells, heading=heading)

    def column(n: int) -> tuple[Cell, ...]:
        return tuple(row[n - 1] for row in rows[:h])

    title, title_path = read((rows[p - 1][0],) if by_row else column(p), heading=True)
    fields = []
    paths = []
    shared = set()
    counts = Counter(c for row in rows for c in row)
    for i in range(1 if by_row else h + 1, (t.width if by_row else len(rows)) + 1):
        headers = column(i) if by_row else (rows[i - 1][0],)
        cell = rows[p - 1][i - 1] if by_row else rows[i - 1][p - 1]
        name, path = read(headers, heading=True)
        if cell.span > 1:
            data = StudyValue(text="", labels=(), gap="shared")
        else:
            data, _ = read((cell,))
        if counts[cell] > 1:
            shared.add(i)
        fields.append(StudyField(position=i, heading=name, value=data))
        paths.append(path)
    require(any(f.value.labels for f in fields), "study_record_empty")
    stub = _flat_stub(t, s, d, counts) if for_match else None
    return Record(title, tuple(fields), tuple(paths), frozenset(shared), title_path, stub)


# This is deliberately a small set of single, printed units, not a parser
# for arbitrary expressions. No implicit scales, unit conversion or ranking.
_SYMBOL = (
    r"%|ns|µs|μs|us|ms|s|mm|cm|km|m|mW|kW|W|kJ|J|kPa|MPa|Pa|"
    r"(?:[kMG]?Hz|[kMG]?(?:bit/s|bps))"
)
_UNIT = re.compile(rf"^([^\n\r()\[\]（）%％]{{1,80}}?)(?:\(({_SYMBOL})\)|（({_SYMBOL})）|\[({_SYMBOL})\])$")
_SCALE = re.compile(
    rf"[/\\×^%％‰]|(?<![a-zA-Z])(?:{_SYMBOL}|min|dBm?|million|thousands?)(?![a-zA-Z])"
    r"|倍|万|千|毫秒|微秒|百分|[0-9]+\s*[eE][+-]?[0-9]"
)


def _flat_stub(t: Table, s: StudyRecord, d: Document, counts: Counter[Cell]) -> str | None:
    """A conservative common frame for new offers; leave old pairings intact."""
    if s.headers != 1 or any(n != 1 or c.span != 1 or c.held for c, n in counts.items()):
        return None
    rows = t.rows
    titles = rows[0] if s.axis == "col" else tuple(row[0] for row in rows)
    if any(len(cell.blocks) != 1 for cell in titles):
        return None
    names = [d.units[c.blocks[0]].text.strip() for c in titles]
    key, title = names[0], names[s.position - 1]
    if not key or not title or len(key) > 100 or len(title) > 100 or names.count(title) != 1:
        return None
    if any(_SCALE.search(v) or _NON_RATIO.search(v) or _BRACKET.search(v) or "\n" in v for v in (key, title)):
        return None
    if any(_SCALE.search(d.units[i].text) or _NON_RATIO.search(d.units[i].text) for i in t.leading):
        return None
    return key


def _matched_unit(a: StudyField, b: StudyField) -> str | None:
    """Called only on full, unique heading paths from _pairs."""
    if min(a.position, b.position) <= 1:
        return None
    if any(len(v.labels) != 1 or v.gap for v in (a.heading, a.value, b.heading, b.value)):
        return None
    label = _UNIT.fullmatch(a.heading.text)
    if not label or not label[1].strip() or _SCALE.search(label[1]) or _NON_RATIO.search(label[1]):
        return None
    # A percent sign in both the value and the header is not interpreted.
    for field in (a, b):
        number = _NUMBER.fullmatch(field.value.text)
        if not number or number[2]:
            return None
    return label[2] or label[3] or label[4]


def _offers(pairs: tuple[StudyPair, ...], left: Record, right: Record) -> dict[int, StudyMatch]:
    if not left.stub or left.stub != right.stub:
        return {}
    offers = {}
    for row in pairs:
        a, b = row.subject, row.baseline
        if not a or not b or not (unit := _matched_unit(a, b)):
            continue
        offers[a.position] = StudyMatch(
            subject_position=a.position,
            baseline_position=b.position,
            heading=a.heading.text,
            unit=unit,
            subject_value=a.value.text,
            baseline_value=b.value.text,
        )
    return offers


def _apply_matches(
    pairs: tuple[StudyPair, ...], left: Record, right: Record, choice: StudyChoice
) -> tuple[StudyPair, ...]:
    offers = _offers(pairs, left, right)
    require(set(choice.measures) <= offers.keys(), "study_matches_changed")
    result = []
    for row in pairs:
        a, b = row.subject, row.baseline
        if a and b and a.position in choice.measures:
            unit = offers[a.position].unit
            diff = _delta(a, b, False)["change"]
            if unit != "%":
                diff += " " + unit
            row = row.model_copy(update={"change": diff})
        result.append(row)
    return tuple(result)


def matches(
    docs: tuple[Document, ...], tables: dict[tuple[UUID, int], Table], choice: StudyChoice
) -> list[StudyMatch]:
    """Read-only preview. Rebind, select and verify independently on submission."""
    require(choice.can_align() and not choice.measures, "study_alignment_unconfirmed")
    sources = {d.source.version_id: d for d in docs}
    wanted: dict[tuple[UUID, int], str] = {}
    left, right = (
        _record(tables[s.version_id, s.table], s, sources[s.version_id], wanted, for_match=True)
        for s in (choice.subject, choice.baseline)
    )
    _within_limit(wanted, sources)
    return list(_offers(_pairs(left, right, choice), left, right).values())


def _within_limit(wanted: dict[tuple[UUID, int], str], sources: dict[UUID, Document]) -> None:
    require(
        len(wanted) <= 384 and sum(len(sources[v].units[p].text) for v, p in wanted) <= 40000,
        "study_record_too_large",
    )


def _delta(a: StudyField, b: StudyField, relative: bool) -> dict[str, str]:
    x = _NUMBER.fullmatch(a.value.text)
    y = _NUMBER.fullmatch(b.value.text)
    if not x or not y or x[2] != y[2]:
        return {"reason": "需要两个同单位的单一十进制数"}
    with localcontext() as ctx:
        ctx.prec = 40
        ctx.rounding = ROUND_HALF_UP
        left, right = Decimal(x[1]), Decimal(y[1])
        amount = left - right
        unit = " 个百分点" if x[2] or _UNIT_PERCENT.search(a.heading.text) else ""
        delta = (format(amount.normalize(), "+f") if amount else "0") + unit
        out = {"change": delta}
        if relative:
            if right <= 0 or left < 0 or _NON_RATIO.search(a.heading.text):
                out["reason"] = "参照非正、读数为负或不是比例尺度，不算相对差"
            else:
                percent = (amount * 100 / right).quantize(Decimal("0.01"))
                out["percent"] = f"{percent:+.2f}%" if percent else ("不足 0.01%" if amount else "0%")
        return out


# Directions are explicit. A field name describes a column on a row comparison,
# but often only names the test point when the user selects two columns.
# Never extract operands or infer a shared scale from two arbitrary captions.
_BRACKET = re.compile(r"[（(\[]([^()（）\[\]]{1,48})[）)\]]")
_REFERENCE = re.compile(r"\[[0-9]+(?:\s*[,;–-]\s*[0-9]+)*\]")
_PERCENT = re.compile(r"[%％]")
_SIMPLE_PERCENT = re.compile(r"(?:^|[\s(（\[])\s*[%％]\s*[)）\]]?\s*$")


def _reported_difference(
    a: StudyField, b: StudyField, left: Record, right: Record, choice: StudyChoice, *, replay_v1: bool = False
) -> dict[str, str]:
    """Extra eligibility checks, not a unit converter or a claim of comparable experiments."""
    axis = choice.subject.axis
    # A symbol in a subject name can change the unit or the measurement
    # type. Use physical header levels, never split text on a slash.
    signal = a.heading.text
    titles = (left.title.text, right.title.text)
    no_difference = {"reason": "无法从共同表头确认同一指标和单位，仅列原读数"}
    if axis == "col":
        if left.title.gap or right.title.gap:
            return no_difference
        x, y = left.title_path, right.title_path
        common = len(x) >= 2 and len(y) >= 2 and x[-1] == y[-1]
        if common:
            signal = x[-1]
            parents = (" / ".join(x[:-1]), " / ".join(y[:-1]))
        else:
            parents = titles
        # Distinct columns are not automatically two measurements of
        # the same quantity. Require a unit on the shared physical field.
        # A bibliographic number by itself is not evidence of a scale.
        # Keep the original profile only for replaying saved turns.
        annotated = signal if replay_v1 else _REFERENCE.sub("", signal)
        if not (_BRACKET.search(annotated) or _SIMPLE_PERCENT.search(annotated)):
            return no_difference
        if any(
            _BRACKET.search(_REFERENCE.sub("", t)) or _PERCENT.search(t) or _NON_RATIO.search(t)
            for t in parents
        ):
            return no_difference
    diff = _delta(a, b, choice.relative)
    if "change" not in diff:
        return diff
    if _PERCENT.search(signal):
        if not _SIMPLE_PERCENT.search(signal) or len(_PERCENT.findall(signal)) != 1:
            return {"reason": "百分号可能属于测试条件，仅列原读数"}
        if not diff["change"].endswith(" 个百分点"):
            diff["change"] += " 个百分点"
    if "percent" in diff and _NON_RATIO.search(signal):
        diff.pop("percent")
        diff["reason"] = "表头包含非比例尺度，不能按显示值计算相对差"
    return diff


def _basis_summary(pairs: tuple[StudyPair, ...], choice: StudyChoice) -> str:
    if not choice.basis or not choice.basis.conditions:
        return ""
    checks = choice.basis.conditions
    selected = [p for p in pairs if p.subject and p.subject.position in checks]
    require(len(selected) == len(checks), "study_condition_missing")
    same = sum(p.match == "same" for p in selected)
    different = sum(p.match == "different" for p in selected)
    missing = len(checks) - same - different
    counts = "、".join(
        f"{n} 项{label}"
        for n, label in [(different, "原文不同"), (missing, "需核对"), (same, "原文相同")]
        if n
    )
    return f"你选的 {len(checks)} 项比较前提中，{counts}。" + (
        "请先核对差异和缺口，再解释读数。" if different or missing else "这些文字一致，仍需核实其他条件。"
    )


def _pairs(
    left: Record, right: Record, choice: StudyChoice, *, publishing: bool = False
) -> tuple[StudyPair, ...]:
    # Same grid uses the field position and its entire heading. Across tables,
    # even whitespace, case, qualifiers and units can matter. Do not fuzzy-join.
    a_counts, b_counts = Counter(left.paths), Counter(right.paths)
    other = {
        path: f for f, path in zip(right.fields, right.paths, strict=True) if path and b_counts[path] == 1
    }
    used = set()
    pairs = []
    require(set(choice.measures) <= {f.position for f in left.fields}, "study_measure_missing")
    for n, (a, path) in enumerate(zip(left.fields, left.paths, strict=True)):
        if choice.same_grid():
            b = right.fields[n]
            require(a.position == b.position and path == right.paths[n])
        else:
            b = other.get(path) if a_counts[path] == 1 else None
        if not b:
            pairs.append(StudyPair(subject=a, baseline=None, match="unpaired"))
            continue
        used.add(b.position)
        complete = bool(path and not a.value.gap and not b.value.gap)
        same = a.value.text == b.value.text
        row = StudyPair(subject=a, baseline=b, match=("same" if same else "different") if complete else "gap")
        if a.position in choice.measures and not choice.aligned:
            if (
                not complete
                or a.position in left.shared
                or b.position in right.shared
                or a_counts[path] != 1
                or b_counts[path] != 1
                or len(a.value.labels) != 1
                or len(b.value.labels) != 1
            ):
                updates = {"reason": "字段重复、合并、缺失或含多个段落，仅对照原表"}
            else:
                if choice.basis:
                    updates = _reported_difference(
                        a,
                        b,
                        left,
                        right,
                        choice,
                        replay_v1=not publishing and choice.basis.method == "basis-v1",
                    )
                    if publishing and choice.basis.method == "basis-v1":
                        prior = _reported_difference(a, b, left, right, choice, replay_v1=True)
                        require(prior == updates, "study_scale_unclear")
                else:
                    updates = _delta(a, b, choice.relative)
                    if publishing and "change" in updates:
                        # Old turns use their original arithmetic on replay.
                        # Older clients may not publish an unsafe result today.
                        safe = _reported_difference(a, b, left, right, choice)
                        require(
                            all(safe.get(k) == updates.get(k) for k in ("change", "percent")),
                            "study_scale_unclear",
                        )
            row = row.model_copy(update=updates)
        pairs.append(row)
    pairs.extend(
        StudyPair(subject=None, baseline=b, match="unpaired") for b in right.fields if b.position not in used
    )
    require(
        any(p.subject and p.subject.heading.labels for p in pairs)
        and any(p.baseline and p.baseline.heading.labels for p in pairs),
        "study_field_missing",
    )
    if choice.aligned:
        return _apply_matches(tuple(pairs), left, right, choice)
    return tuple(pairs)


def _one_row(proof: StudyProof, choice: StudyChoice) -> str:
    """Name the operands instead of placing a numeric row key next to a signed delta."""
    if len(proof.corners) != 1 or not choice.same_grid() or len(choice.measures) != 1:
        return ""
    row = next((p for p in proof.rows if p.change), None)
    if not row or not row.subject or not row.baseline:
        return ""
    a, b = proof.subject, proof.baseline
    if not (a.labels and b.labels) or a.text == b.text:
        return ""
    parts = [proof.corners[0].heading.text, row.subject.heading.text, a.text, b.text]
    if any(len(text) > 80 or "「" in text or "」" in text for text in parts):
        return ""
    corner, at, left, right = (s.replace("\n", " ") for s in parts)
    pct = f"（相对参照 {row.percent}）" if row.percent else ""
    return (
        f"原表左上方标注「{corner}」。在「{at}」这一行，"
        f"「{left}」为 {row.subject.value.text}，「{right}」为 {row.baseline.value.text}。"
        f"按表中显示值，前者减后者为 {row.change}{pct}。"
    )


def _summary(proof: StudyProof, choice: StudyChoice) -> str:
    pairs = proof.rows
    basis = _basis_summary(pairs, choice)
    considered = choice.measures + (choice.basis.conditions if choice.basis else ())
    context = [p for p in pairs if not p.subject or p.subject.position not in considered]
    same = sum(p.match == "same" for p in context)
    different = sum(p.match == "different" for p in context)
    lost = sum(p.match in ("gap", "unpaired") for p in context)
    details = []
    directions = set()
    for row in pairs:
        if row.change and row.subject:
            name = row.subject.heading.text
            if len(name) <= 100:
                pct = f"（相对参照 {row.percent}）" if row.percent else ""
                if choice.aligned and row.baseline:
                    details.append(
                        f"{name} 为 {row.subject.value.text} 减 {row.baseline.value.text}，差值 {row.change}"
                    )
                elif choice.basis and choice.basis.method == "basis-v2" and choice.subject.axis == "col":
                    details.append(f"第 {row.subject.position} 行（{name}）的差值为 {row.change}{pct}")
                else:
                    details.append(f"{name} {row.change}{pct}")
            if row.change[0] in ("+", "-"):
                directions.add(row.change[0])
    changes = basis
    if choice.aligned and choice.basis:
        conditions = set(choice.basis.conditions)
        for pair in pairs:
            a, b = pair.subject, pair.baseline
            if a and b and a.position in conditions and pair.match == "different":
                parts = (a.heading.text, a.value.text, b.value.text)
                if all(len(v) <= 40 and not set("「」\n\r").intersection(v) for v in parts):
                    changes += f"「{parts[0]}」在关注项为「{parts[1]}」，参照项为「{parts[2]}」。"
    if sentence := _one_row(proof, choice):
        changes += sentence
    elif details:
        changes += "按表中显示值，关注项减去参照项，" + "，".join(details) + "。"
    if len(directions) == 2:
        changes += "所选指标的差值方向相反，请分开看各自的口径。"
    counts = []
    if same:
        counts.append(f"{same} 项原文相同")
    if different:
        counts.append(f"{different} 项原文不同")
    if lost:
        counts.append(f"{lost} 项未能完整配对")
    if counts:
        changes += ("其余字段中，" if considered else "") + "，".join(counts) + "。"
    if not choice.same_grid():
        changes += "跨表只对齐层级、文字都相同且唯一的字段。"
    return changes + "单凭这两组读数无法确认测试条件等价，也不能据此排名。"


def compare(
    docs: tuple[Document, ...],
    tables: dict[tuple[UUID, int], Table],
    request: ReadRequest,
    turn: UUID,
    *,
    publishing: bool = False,
) -> tuple[ReadingFocus, BriefPlan, StudyProof]:
    choice = request.study
    if not choice:
        raise ValueError("study_required")
    sources = {doc.source.version_id: doc for doc in docs}
    require(tuple(sources) == request.version_ids)
    wanted: dict[tuple[UUID, int], str] = {}
    a, b = (
        _record(
            tables[s.version_id, s.table], s, sources[s.version_id], wanted, for_match=bool(choice.aligned)
        )
        for s in (choice.subject, choice.baseline)
    )
    above = []
    if choice.context == "numbered":
        for version, n in dict.fromkeys((i.version_id, i.table) for i in (choice.subject, choice.baseline)):
            positions = tables[version, n].leading
            if positions:
                lines = tuple(
                    StudyValue(
                        text=sources[version].units[pos].text.strip(),
                        labels=(wanted.setdefault((version, pos), f"E{len(wanted) + 1}"),),
                    )
                    for pos in positions
                )
                above.append(StudyHeading(version_id=version, table=n, lines=lines))
    corners = _capture_corners(choice, sources, tables, wanted)
    _within_limit(wanted, sources)
    rows = _pairs(a, b, choice, publishing=publishing)
    proof = StudyProof(
        method="word-records-v3"
        if choice.aligned
        else ("word-records-v2" if choice.basis else "word-records-v1"),
        subject=a.title,
        baseline=b.title,
        rows=rows,
        above=tuple(above),
        corners=corners,
    )
    focus = ReadingFocus(
        topic="原表对照", terms=(), purpose="compare", origin="explicit", turn_id=turn, target="table"
    )
    plan = BriefPlan(
        title="原表对照",
        guidance=_summary(proof, choice),
        documents=tuple(SourceBrief(source=doc.source, points=()) for doc in docs),
        suggestions=(),
        wanted=wanted,
    )
    return focus, plan, proof


def verify(db: Session, bound: tuple[Binding, ...], docs: tuple[Document, ...], value: Reading) -> None:
    choice = value.request.study
    if not choice:
        raise ValueError("study_required")
    focus, plan, proof = compare(docs, load(db, bound, docs, choice), value.request, value.id)
    require(
        proof == value.study_proof
        and focus == value.focus
        and plan.documents == value.documents
        and (plan.title, plan.guidance, plan.suggestions) == (value.title, value.guidance, value.suggestions)
        and plan.wanted == {(r.version_id, r.ordinal): r.label for r in value.references}
        and len(value.references) == len(plan.wanted)
        and all(
            r.block_id == doc.units[r.ordinal].block_id
            and r.cell == doc.units[r.ordinal].cell
            and r.location == doc.units[r.ordinal].location
            for doc in docs
            for r in value.references
            if r.version_id == doc.source.version_id
        ),
        "study_proof_changed",
    )
