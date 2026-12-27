"""Compare literal cells only after proving both axes, the field and the condition."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from .grouped_tables import HeaderTable
from .guide_papers import _METRICS, _UNIT, contains
from .guide_units import Guide, Paragraph, Pick, Rows, excerpt, sentences
from .sources import Document

_NUMBER = r"\d{1,18}(?:\.\d{1,18})?"
_DIMS = (
    *_METRICS,
    ("损耗", r"损耗|损失|\bloss\b"),
    ("功率", r"功率|\bpower\b"),
    ("温度", r"温度|\btemperature\b"),
)
_DIRECTION = re.compile(
    r"更[大小高低]|最[大小高低]|[谁哪个].{0,16}[大小高低]|(?:higher|larger|lower|smaller|greater)\b", re.I
)
_UNCLEAR = re.compile(
    r"不[大小高低]|是否|除了|假设|如果|平均|方差|标准差|之差|相差|实际|实测|至多|至少|[<>=~～±/%+\-]|\b(?:not|only|except|average|mean|variance|deviation|difference|measured|actual|between|approximately|under)\b",
    re.I,
)


def quantities(question: str) -> tuple[str, ...]:
    if not _DIRECTION.search(question) or _UNCLEAR.search(question):
        return ()
    matches = tuple(_UNIT.finditer(question))
    if len(matches) != 2 or not re.fullmatch(
        r"\s*(?:和|与|还是|、|跟|对比|比|或|versus|and|or|vs\.?)\s*",
        question[matches[0].end() : matches[1].start()],
        re.I,
    ):
        return ()
    items = tuple(m.groups() for m in matches)
    if (
        len(items) != 2
        or items[0][1] != items[1][1]
        or not all(re.fullmatch(_NUMBER, x) for x, _ in items)
        or Decimal(items[0][0]) == Decimal(items[1][0])
        or re.search(r"[0-9]", _UNIT.sub("", question))
    ):
        return ()
    return tuple(f"{n} {u}" for n, u in items)


@dataclass(frozen=True)
class Axis:
    scale: str
    proof: tuple[Pick, ...]
    limit: str


def _reference(rows: Rows, key: str, field: str, model: str, dimension: str) -> Axis | None:
    """A definition linking an explicitly modelled quantity to a reference term.

    The field, independent variable, subscript, unit and baseline must agree.
    No computation from a formula and no translation of an arbitrary acronym.
    """
    if any(not re.fullmatch(r"[A-Za-z]\w{0,17}", s, re.ASCII) for s in (key, field, model)):
        return None
    expr = re.compile(
        r"\b[A-Za-z]+_\{" + re.escape(model) + r"\}\(\s*" + re.escape(key) + r"\s*,\s*\w+\s*\)"
        r"\s*\[([A-Za-zμ°]{1,9})\]\s*=\s*"
        + re.escape(field)
        + r"\(\s*"
        + re.escape(key)
        + r"\s*,\s*(\w+_\{0\})\s*\)\s*\+"
    )
    options = []
    for i, row in enumerate(rows):
        if not i or row.heading:
            continue
        m = expr.search(row.text)
        if not m:
            continue
        unit, symbol = m.groups()
        term = re.compile(
            r"\b"
            + re.escape(field)
            + r"\(\s*"
            + re.escape(key)
            + r"\s*,\s*"
            + re.escape(symbol)
            + r"\s*\) is the [^.!?,;\n]{0,80}?\bat\b[^.!?,;\n]{0,50}?"
            + re.escape(symbol)
        )
        link = term.search(row.text)
        if (
            not link
            or not re.search(dimension, link[0], re.I)
            or re.search(r"\b(?:not|excluding|except)\b", link[0], re.I)
        ):
            continue
        previous = rows[i - 1]
        if not (
            row.follows(previous)
            and not previous.heading
            and previous.section == row.section
            and symbol in previous.text
            and re.search(r"\breference\b", previous.text, re.I)
            and re.search(dimension, previous.text, re.I)
        ):
            continue
        # A single chosen reference, not a hypothetical example or another study's setting.
        ref = re.compile(
            r"\bwe (?:use[sd]?|set|chose) (?:an? |the )?reference \w+\s+\("
            + re.escape(symbol)
            + r"\) (?:of|to) ("
            + _NUMBER
            + r"\s+[A-Za-zμ°]{1,10})(?:\.|$)",
            re.I,
        )
        adopted = [
            (r, a, b, g[1])
            for r in rows
            if not r.heading
            for a, b, t in sentences(r.text)
            if (g := ref.search(t)) and not re.search(r"\b(?:if|unless|could|assum\w*|might|not)\b", t, re.I)
        ]
        if len(adopted) != 1:
            continue
        base, a, b, condition = adopted[0]
        options.append(
            Axis(
                unit,
                (
                    excerpt("原文中的参考条件", base, a, b),
                    excerpt("量的定义和适用范围", previous),
                    excerpt(f"{field} 在 {model} 中的定义", row),
                ),
                f"只比较文中 {condition} 处的参考项。这个大小关系不能直接推广到其他条件或整组实测结果。",
            )
        )
    return options[0] if len(options) == 1 else None


def _axis(rows: Rows, key: str, field: str, model: str, dimension: str) -> Axis | None:
    # Prefer an explicit value header, including its own unit.
    label = re.fullmatch(r"(.{1,30}?)\s*\(([A-Za-zμ°]{1,9})\)", field)
    if label and re.fullmatch(dimension, label[1], re.I):
        return Axis(label[2], (), "比较限于这个表头下的两组数值。请核对试验条件后再外推。")
    return _reference(rows, key, field, model, dimension)


def _cell(doc: Document, pos: int) -> Paragraph:
    u = doc.units[pos]
    return Paragraph((pos,), u.text, False, u.section)


def _column(doc: Document, t: HeaderTable, j: int, axis: Axis, terms: tuple[str, ...]) -> Guide | None:
    points = []
    scores = []
    field, model = (_cell(doc, x).clean for x in t.columns[j])
    for term in terms:
        selected = []
        values = set()
        for data in t.rows:
            k = data[0]
            if k is None or not re.fullmatch(_NUMBER, doc.units[k].text.strip()):
                return None
            if Decimal(doc.units[k].text.strip()) != Decimal(term.split()[0]):
                continue
            p = data[j + 1]
            if p is None:
                return None
            value = doc.units[p].text.strip()
            if not re.fullmatch(r"-?" + _NUMBER, value):
                return None
            values.add(Decimal(value))
            selected.append((k, p))
        if len(values) != 1 or len(selected) > 4:
            return None
        (val,) = values
        scores.append(val)
        for k, p in selected:
            if p == k + 1:
                points.append(Pick(f"{term} · {val} {axis.scale}", (_cell(doc, k), _cell(doc, p)), "finding"))
            else:
                points.extend(
                    (
                        excerpt("这一行的条件", _cell(doc, k)),
                        excerpt(f"{term} · {val} {axis.scale}", _cell(doc, p), kind="finding"),
                    )
                )
    if scores[0] == scores[1]:
        title = f"在表中 {field} 的 {model} 列，两组数值相同"
    else:
        hi, lo = (0, 1) if scores[0] > scores[1] else (1, 0)
        title = f"{field} 的 {model} 列，{terms[hi]} 高于 {terms[lo]}"
    header = tuple(
        excerpt(role, _cell(doc, p), kind="identity")
        for role, p in zip(
            ("原表范围", "行变量", "指标", "分组"), (t.caption, t.key, *t.columns[j]), strict=True
        )
    )
    return Guide(title, axis.limit, ((*header, *points, *axis.proof),), "compare", terms=terms)


def compare_cells(
    doc: Document, tables: tuple[HeaderTable, ...], rows: Rows, question: str, names: tuple[str, ...]
) -> Guide | None:
    terms = quantities(question)
    if not terms:
        return None
    u = terms[0].split()[1]
    matches = [pat for _, pat in _DIMS if re.search(pat, question, re.I)]
    if len(matches) != 1:
        return None
    dimension = matches[0]
    found = []
    for t in tables:
        key = doc.units[t.key].text.strip()
        caption = doc.units[t.caption].text.strip()
        if not re.search(r"\(" + re.escape(key) + r" (?:in|以) " + re.escape(u) + r"\)", caption):
            continue
        for j, (a, b) in enumerate(t.columns):
            field, model = doc.units[a].text.strip(), doc.units[b].text.strip()
            if not all(n == u or contains(field + " " + model, n) for n in names):
                continue
            axis = _axis(rows, key, field, model, dimension)
            if axis:
                found.append((t, j, axis))
    if len(found) != 1:
        return None
    table, j, axis = found[0]
    return _column(doc, table, j, axis, terms)
