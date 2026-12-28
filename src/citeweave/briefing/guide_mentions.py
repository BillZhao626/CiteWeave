"""Read an attributed option in a report without mistaking a list of papers for a decision."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .contract import Reading
from .guide_decisions import (
    _NEGATED,
    _NOTE,
    _OPTION,
    Interval,
    Report,
    _body,
    _effect,
    _interval,
    _prior,
    _report,
)
from .guide_scopes import Paper
from .guide_units import Guide, Paragraph, Pick, Rows, consecutive, excerpt

_REGISTER = re.compile(
    r"^(?:(?:relevant|related|submitted|supporting) (?:t?docs?|documents?|papers?|submissions?|contributions?)|相关(?:材料|提案|文稿))\s*[:：]?$",
    re.I,
)
_CODE = re.compile(r"[A-Z][A-Z0-9]{0,10}[-/][A-Z0-9]{2,16}", re.ASCII)
_QUERY = re.compile(
    r"建议|提案|方案|采纳|通过|提到|意见|采用|决定|定了|呢[？?]?$|adopted|proposed|decided|what about", re.I
)
_ELSEWHERE = re.compile(
    r"上一?次|别的|上一场|为什么|相比|哪份|哪篇|哪家|反对|立场|具体原因|同时|除了|previous|elsewhere|\bwhy\b",
    re.I,
)
_OBSERVATION = re.compile(r"(?:observation|finding|观察|观察结果)\s*[:：]?", re.I)
_CANDIDATE = re.compile(r"\b(?:candidates?|alternatives?)\b|备选|候选", re.I)
_ALL = re.compile(
    r"^(?:note|qualification|注)\s*\d*\s*[:：]\s*(?:for\s+)?(?:the\s+)?(?:above\s+)?(?:options|alternatives)\b|^注\s*[:：]关于(?:上述|以上)选项",
    re.I,
)
_END = re.compile(r"(?:conclusion|next steps|结论|下一步)\s*[:：]?", re.I)
_CONFLICT = re.compile(
    r"\b(?:withdraw\w*|adopted|approved|rejected|rescinded|suspended|superseded)\b|作废|撤回|通过|被否决",
    re.I,
)


@dataclass(frozen=True)
class Entry:
    label: Paragraph
    item: Paragraph
    code: str
    author: str

    def show(self) -> tuple[Pick, ...]:
        return (
            excerpt("清单标题", self.label, kind="identity"),
            excerpt("清单中的文号和署名", self.item, kind="mention"),
        )


def _entries(rows: Rows) -> list[Entry]:
    """Only explicit, tab-separated document numbers, titles and authors."""
    out = []
    label = last = None
    for row in rows:
        if _REGISTER.fullmatch(row.clean):
            label = last = row
            continue
        if not label or not last:
            continue
        parts = [s.strip() for s in re.split(r"\t+", row.text.strip())]
        if not row.follows(last) or len(parts) != 3 or not all(parts) or not _CODE.fullmatch(parts[0]):
            label = last = None
            continue
        last = row
        if len(parts[2]) <= 100 and not re.search(r"[<>@]|https?://", parts[2], re.I):
            out.append(Entry(label, row, parts[0], parts[2]))
    return out


def _select(rows: Rows, q: str, size: Interval, previous: Reading) -> Entry | None:
    items = _entries(rows)
    found = []
    for e in items:
        who = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(e.author) + r"(?![A-Za-z0-9_-])", re.I)
        if len(e.author) < 2 or not who.search(q):
            continue
        other = who.sub("", q)
        obj = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(size.name) + r"(?![A-Za-z0-9_-])", re.I)
        if not obj.search(other) and previous.focus.terms[1:] != (size.name,):
            continue
        rest = obj.sub("", other)
        # Only one source and an optional bound object. Reject unresolved
        # comparisons, negation or content about a different task.
        residue = re.sub(
            r"\b(?:the|of|has|is|was|did|recommendation|option|adopted|proposed|approved|what|about)\b",
            "",
            rest,
            flags=re.I,
        )
        if re.search(
            r"[a-zA-Z0-9]|长|更大|其它|其他|[和与及或、]|除了|不是|不看|并非|版本|标题|日期|文件名", residue
        ):
            continue
        if sum(x.code == e.code for x in items) != 1:
            return None
        found.append(e)
    return found[0] if len(found) == 1 else None


def _observations(
    p: Paper, chapter: Paragraph, size: Interval, until: int
) -> list[tuple[Paragraph, Paragraph]]:
    """The scope can be two paragraphs inside a single framed Word cell.

    No data table or generic cell is made eligible as prose. Table/row/column
    identity comes from the native locator, never the displayed coordinates.
    """
    units = p.units
    groups = []
    plain = {r.start for r in p.rows if len(r.at) == 1 and r.section == chapter.start}
    for i in range(chapter.at[-1] + 1, until - 1):
        left, right = units[i : i + 2]
        if (
            left.section != chapter.start
            or right.section != chapter.start
            or not _OBSERVATION.fullmatch(left.text.strip())
        ):
            continue
        if not all(
            u.eligible and not u.boundary and not u.level and not u.verbatim_only and not u.cell
            for u in (left, right)
        ):
            continue
        if left.table or right.table:
            address = left.prose_cell
            if not (
                left.table
                and right.table
                and address
                and address[0] == "callout"
                and address[2:] == (0, 0)
                and address == right.prose_cell
            ):
                continue
        elif i not in plain or i + 1 not in plain:
            continue
        if (
            _interval(right.text) == size
            and _CANDIDATE.search(right.text)
            and not _NEGATED.search(right.text)
        ):
            groups.append(
                (
                    Paragraph((i,), left.text, False, chapter.start),
                    Paragraph((i + 1,), right.text, False, chapter.start),
                )
            )
    return groups


def _attribution(
    r: Report,
    chapter: Paragraph,
    pending: Paragraph,
    size: Interval,
    entry: Entry,
    rows: Rows,
) -> tuple[Pick, ...] | None:
    examples = _observations(r.page, chapter, size, pending.start)
    if len(examples) != 1:
        return None
    label, scope = examples[0]
    middle = tuple(x for x in rows if scope.start < x.start < pending.start)
    if not middle or not _END.fullmatch(middle[-1].clean):
        return None
    # No unmatched qualification or later disposition between the
    # decision text and the reference list, including hidden/missing blocks.
    if _NEGATED.search(pending.clean) or not entry.label.follows(pending):
        return None
    span = r.page.units[scope.at[-1] + 1 : pending.start]
    if any(not u.eligible or u.boundary or u.level or u.section != chapter.start for u in span):
        return None
    if any(u.text.strip() for u in r.page.units[middle[-1].at[-1] + 1 : pending.start]):
        return None
    if any(
        _CONFLICT.search(x.clean) or _OBSERVATION.fullmatch(x.clean) or _END.fullmatch(x.clean)
        for x in middle[:-1]
    ):
        return None
    link = re.compile(
        r"(?:[(,;])\s*" + re.escape(entry.author) + r"\s+" + re.escape(entry.code) + r"(?=\s*[,;)])", re.I
    )
    hits = [i for i, x in enumerate(middle) if link.search(x.clean)]
    if len(hits) != 1:
        return None
    hit = hits[0]
    # The local option must be present in full. Later options may themselves
    # contain numeric grids, which are neither joined to this option nor quoted.
    options = [i for i, x in enumerate(middle) if _OPTION.match(x.clean)]
    previous = [i for i in options if i <= hit]
    if not previous or not options or not middle[0].follows(scope) or options[0] != 0:
        return None
    root = previous[-1]
    end = next((i for i in options if i > hit), len(middle) - 1)
    local = middle[root:end]
    if not consecutive(middle[: end + 1]) or any(_NEGATED.search(x.clean) for x in local):
        return None
    if any(_CANDIDATE.search(x.clean) and _interval(x.clean) not in (None, size) for x in middle):
        return None
    # Attribute just the cited line. Adjacent companies are alternatives.
    detail = middle[hit]
    # Distinct paragraphs can share a display location inside Word.
    # Keep both individually addressable even in the collapsed view.
    evidence = [
        excerpt("记录类别", label, kind="observation"),
        excerpt("报告记录的候选范围", scope, kind="observation"),
    ]
    if root != hit:
        evidence.append(excerpt("所属选项", middle[root], kind="observation"))
    evidence.append(excerpt("列有该文号的具体做法", detail, kind="observation"))
    for x in middle:
        if _ALL.match(x.clean):
            evidence.append(excerpt("选项的适用说明", x, kind="open"))
        elif x in local and _NOTE.match(x.clean):
            evidence.append(excerpt("同一选项的附注", x, kind="open"))
    evidence.append(excerpt("报告给出的下一步", pending, kind="open"))
    return tuple(evidence)


def mentioned(pages: tuple[Paper, ...], q: str, prior: Reading | None) -> Guide | None:
    if (
        len(pages) != 1
        or not prior
        or prior.effective_ids != (pages[0].version,)
        or not _QUERY.search(q)
        or _ELSEWHERE.search(q)
    ):
        return None
    r = _report(pages[0])
    if not r or not (bound := _prior(r, prior)):
        return None
    chapter, pending, size = bound
    rows = _body(r, chapter)
    if not (item := _select(rows, q, size, prior)):
        return None
    evidence = _attribution(r, chapter, pending, size, item, rows)
    if evidence:
        title = f"{item.author} 的文号出现在候选说明中"
        note = f"报告把 {item.code} 列为下方做法的来源之一，不能据此认定会上已采纳。" + _effect(pending, size)
        terms = (chapter.clean, size.name)
    else:
        title = f"{item.author} 列在相关材料清单里"
        note = (
            f"这份记录能核实文号 {item.code} 和题目。仅凭清单无法判断具体做法是否被采纳或否决。"
            "请对照该文稿和对应议题的决定记录。"
        )
        terms = (chapter.clean,)
    return Guide(
        title,
        note,
        ((*(evidence or ()), *item.show(), *r.cover(chapter)),),
        "status",
        terms=terms,
        continued=True,
    )
