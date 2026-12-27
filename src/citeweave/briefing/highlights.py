"""Render an answer from the same bound points the reader will see.

A literal lead is represented by its original block labels. A machine note is
a reading aid. Neither authorizes a conclusion about adoption or chronology.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from uuid import UUID

from .amounts import matching_ranges
from .bounds import Bound, ask, paired, relation, source_limit
from .clauses import SPLIT_VERSION
from .contract import Excerpt, ReadClaim, Reading, ReadPoint, SourceBrief
from .related import RELATED
from .series import arrange

_ROLE = {
    "open": "待定",
    "unapproved": "未获批准",
    "proposal": "提议",
    "observation": "观察",
    "decision": "共识",
    "finding": "结论",
    "summary": "摘要",
}
_DIRECTION = {"UL": "上行", "DL": "下行"}
_DEPENDENT = re.compile(r"上述|前述|该[一-龥]{1,10}|这种|此类|这一|其(?:中|他|在|应)")
_NO_AXIS = {
    "评估",
    "长度",
    "条件",
    "数量",
    "研究",
    "NR",
    "UE",
    "5G",
    "6G",
    "FFS",
    "RAN",
    "RAN1",
    "TR",
    "WI",
    "NOTE",
}


def _has_subject(note: str) -> bool:
    """A dependent opening needs other context. A later pronoun after
    a full conditional subject needn't suppress the whole statement.
    """
    head = re.split("[:：]", note, maxsplit=1)[-1].strip()
    first = re.split("[，。；]", head, maxsplit=1)[0]
    return bool(first) and not _DEPENDENT.search(first)


def _attributes(point: ReadPoint) -> set[str]:
    return {
        _DIRECTION.get(t, t)
        for t in point.topics
        if t not in _NO_AXIS and not t[:1].isdigit() and not re.fullmatch(r"[A-Z]\d+", t)
    }


def parallel(a: SourceBrief, b: SourceBrief) -> tuple[str, ReadPoint, ReadPoint] | None:
    """A unique common attribute plus independent subject evidence.

    The labels describe the intersection. They are never used to join facts.
    A one-to-many match, opposite directions, or an incomplete list abstains.
    """

    def eligible(doc):
        return [
            (p, _attributes(p))
            for p in doc.points
            if "清单未完整解析" not in p.qualifications and p.category not in ("mention", "identity")
        ]

    left, right = eligible(a), eligible(b)
    lc = Counter(x for _, values in left for x in values)
    rc = Counter(x for _, values in right for x in values)
    pairs = []
    directions = set(_DIRECTION.values())
    for p, x in left:
        for q, y in right:
            shared = x & y
            if len(shared) < 2 or directions & x != directions & y:
                continue
            if not any(lc[key] == rc[key] == 1 for key in shared):
                continue
            axis = " · ".join(sorted(shared, key=lambda w: (w not in directions, w))[:3])
            pairs.append((axis, p, q))
    return pairs[0] if len(pairs) == 1 else None


def _constraint(b: Reading, point: ReadPoint) -> tuple[Bound, Bound, list[str]] | None:
    """A lead needs two matching clauses. Only the same endpoint can
    be selected with the note alone. Production also verifies the source.
    """
    note = point.note
    if not note or note.pipeline != SPLIT_VERSION:
        return None
    cells = note.text.rstrip("。").split("。")
    if len(cells) < 2 or "可选" not in cells[1] or _DEPENDENT.search(cells[1]):
        return None
    if "除" not in cells[0] or "强制" not in cells[0]:
        return None
    limit = paired((cells[0], cells[1]))
    if not limit:
        return None
    value = ask(b.request.question, b.focus.refinements, cells[1])
    if not value or value.unit.casefold() != limit.unit.casefold():
        return None
    return value, limit, cells


def _exception(
    b: Reading, point: ReadPoint, *, constraint: tuple[Bound, Bound, list[str]] | None = None
) -> str | None:
    checked = constraint or _constraint(b, point)
    if checked:
        value, limit, cells = checked
        if value.number == limit.number and relation(value, limit) == "inside":
            return cells[1] + "。"
    return None


def _explain(value: Bound, limit: Bound, cells: list[str], where: str) -> str:
    if where == "inside":
        return f"{value.text()}在“{limit.text()}”的范围内。{cells[1]}。"
    if where == "outside":
        extra = "".join(c + "。" for c in cells[2:])
        return f"不能据此改按可选处理。{cells[0]}。{extra}"
    if value.number == limit.number and value.sign in {"≥", "≤"} and limit.sign in {"≤", "≥"}:
        other = "超过" if limit.sign == "≤" else "低于"
        endpoint = f"{limit.number}{limit.unit}"
        return f"正好{endpoint}符合数值条件，{other}{endpoint}则不符合。{cells[1]}。"
    return f"“{value.text()}”包含符合和不符合“{limit.text()}”的情况，需要知道具体数值。{cells[1]}。"


def _bounded(
    b: Reading,
    excerpts: tuple[Excerpt, ...],
    claims: list[ReadClaim],
    eligible_clauses: frozenset[tuple[UUID, tuple[int, ...]]] = frozenset(),
) -> Reading | None:
    if b.focus.purpose != "find" or len(claims) != 1:
        return None
    found = [d for d in b.documents if d.points]
    if len(found) != 1 or len(found[0].points) != 1:
        return None
    doc = found[0]
    point = doc.points[0]
    if len(b.documents) > 1:
        at = {r.label: r.ordinal for r in b.references}
        if (doc.source.version_id, tuple(at[k] for k in point.quotation)) not in eligible_clauses:
            return None
    if not point.note or point.note.pipeline != SPLIT_VERSION or not point.continuation:
        return None
    quote = next((e.text for e in excerpts if e.label == point.continuation[0]), None)
    if not quote or not (limit := source_limit(quote)):
        return None
    checked = _constraint(b, point)
    if not checked or checked[1] != limit:
        return None
    value, _, cells = checked
    where = relation(value, limit)
    if not where:
        return None
    body = _exception(b, point, constraint=checked)
    exact = body is not None
    if not body:
        body = _explain(value, limit, cells, where)
    role = (
        "适用例外"
        if exact
        else {"inside": "符合数值条件", "outside": "不在这条例外内", "mixed": "还要看具体数值"}[where]
    )
    lead = claims[0].model_copy(update={"text": f"{doc.source.label} · {role}　{body}"})
    guidance = (
        "仅在列明的条件下适用。完整的一般要求、例外与附注可在下方核查。"
        if exact
        else "这里只核对这条数值条件。适用对象、其他限制与附注见下方原文。"
    )
    if len(b.documents) > 1:
        guidance = "只按这份资料核对，不能将条件用于其余文件。" + guidance
    return b.model_copy(update={"claims": (lead,), "guidance": guidance})


def _claim(b: Reading, d: SourceBrief, p: ReadPoint, axis: str | None = None) -> ReadClaim:
    source = d.source
    name = source.label
    if b.focus.target and source.label == source.filename:
        name = re.sub(r"\.(?:docx?|pdf|xlsx?)$", "", name, flags=re.I)
    if source.identity and "草案" not in name:
        name = name.split(" · ")[0]
    role = _ROLE.get(p.category, "原文")
    if RELATED in p.qualifications:
        heading = next(r.section for r in b.references if r.label == p.labels[1])
        role = f"另见《{heading}》"
    if p.category == "decision" and "研究" in p.qualifications:
        role = "研究事项"
    before = tuple(x for x in (source.identity, p.chapter, p.local_heading) if x)
    scope = tuple(dict.fromkeys(before + p.labels))
    if p.note:
        if p.note.pipeline == SPLIT_VERSION:
            role = "记录中的支持意见"
        return ReadClaim(text=f"{name} · {role}　{p.note.text}", labels=scope, axis=axis)
    if p.matches:
        name = "、".join(p.matches)
    group = p.labels[-len(p.continuation) - 1 :]
    return ReadClaim(text=f"{name} · {role}", labels=scope, quotes=group, axis=axis)


def _amount_claims(b: Reading, excerpts: tuple[Excerpt, ...]) -> Reading:
    terms = b.focus.amount_terms
    texts = {e.label: e.text for e in excerpts}
    claims = []
    gaps = []
    for d in b.documents:
        covered: set[str] = set()
        for p in d.points:
            claim = _claim(b, d, p)
            label = claim.quotes[0]
            marks = matching_ranges(texts[label], terms, label)
            if not marks:
                raise ValueError("reading_amount_unresolved")
            for m in marks:
                covered.update(v for v in terms if v in texts[label][m.start : m.end])
            claims.append(claim.model_copy(update={"marks": marks}))
        missing = ["赔偿" if k == "赔" else k for k in terms if k not in covered]
        if missing:
            prefix = d.source.filename + " · " if len(b.documents) > 1 else ""
            gaps.append(prefix + "未找到直接说明“" + "、".join(missing) + "”金额或处理方式的原文。")
    guidance = (
        " ".join(gaps) + " 不能用其他费用推断这个金额。"
        if gaps
        else "标出的是与所问费用直接对应的语句。金额和适用条件请结合整段核对。"
    )
    return b.model_copy(update={"claims": tuple(claims), "guidance": guidance})


def _extracted(b: Reading) -> Reading:
    leads: list[ReadClaim] = []
    for d in b.documents:
        if b.focus.target == "study" or b.focus.purpose == "overview" and not b.focus.terms:
            show = d.points[: 6 if len(b.documents) == 1 else 3]
        elif b.focus.aspects:
            show = d.points
        elif b.focus.purpose == "status":
            show = d.points[: 4 if len(b.documents) == 1 else 2]
        else:
            show = d.points[:2] if b.focus.purpose == "compare" and not b.focus.terms else d.points[:1]
        show += tuple(p for p in d.points if RELATED in p.qualifications and p not in show)
        leads.extend(_claim(b, d, p) for p in show)
    changes: dict[str, object] = {"claims": tuple(leads)}
    if all(d.points for d in b.documents):
        if b.focus.target == "study":
            changes["guidance"] = "以下摘自作者的方法、结果或限定说明。观察到的差异本身不足以证明因果关系。"
        elif b.focus.purpose == "status":
            changes["guidance"] = "按各份原文的表述核对。一个段落中可能同时包含已确定和待讨论的事项。"
        elif b.focus.purpose == "compare":
            changes["guidance"] = (
                "未得到可直接对齐的完整章节。先分别列出原文，请核对标题、时间和适用条件。"
                if not b.focus.terms
                else "按选中的版本分别引用原文，先核对各自的适用时间和条件。"
            )
    if any(RELATED in p.qualifications for d in b.documents for p in d.points):
        changes["title"] = "规则与相关条款" if len(b.documents) == 1 else "各份资料的规则与相关条款"
        changes["guidance"] = "请核对适用对象和附加条件。" + (
            "本轮未摘出例外的文件仍可查阅全文。" if len(b.documents) > 1 else ""
        )
    return b.model_copy(update=changes)


def highlights(
    b: Reading,
    excerpts: tuple[Excerpt, ...] = (),
    *,
    eligible_clauses: frozenset[tuple[UUID, tuple[int, ...]]] = frozenset(),
    condition_aliases: Mapping[str, tuple[str, ...]] | None = None,
    prior: Reading | None = None,
) -> Reading:
    if b.focus.amount_terms:
        return _amount_claims(b, excerpts)
    if not any(d.points for d in b.documents):
        return b
    if b.focus.target:
        if view := arrange(b, excerpts):
            return view
        from .alignment import is_comparison, paired_sections

        if is_comparison(b):
            compared = paired_sections(b, excerpts)
            literal: list[ReadClaim] = []
            for pair in compared:
                for doc, heading in zip(b.documents, pair.headings, strict=True):
                    literal.extend(
                        ReadClaim(
                            text=_ROLE.get(p.category, "原文"),
                            labels=tuple(dict.fromkeys((heading, *p.labels))),
                            quotes=(p.target,),
                        )
                        for p in doc.points
                        if p.chapter == heading
                    )
            return b.model_copy(update={"claims": tuple(literal), "compared": compared})
        return _extracted(b)
    if b.focus.needs_parallel_topics(len(b.documents)):
        shared = parallel(*b.documents)
        if shared:
            axis, left, right = shared
            paired = tuple(_claim(b, d, p, axis) for d, p in zip(b.documents, (left, right), strict=True))
            return b.model_copy(
                update=dict(
                    claims=paired,
                    guidance="两份材料分别列出同一议题的表述。草案、提议或待定项仍以各自原文为准。",
                )
            )
    claims: list[ReadClaim] = []
    unresolved: list[ReadClaim] = []
    for d in b.documents:
        if not d.points:
            continue
        if (
            d.chapters
            and b.focus.purpose == "overview"
            and d.source.kind not in ("VENDOR_CONTRIBUTION", "RESEARCH_PROPOSAL")
        ):
            # A map is followed by examples from different sections. The reader
            # can inspect the entire qualified item in its original language.
            available = [p for p in d.points if p.category != "open"]
            if d.source.kind == "MEETING_RECORD":
                available.sort(key=lambda p: (p.note is None, p.category != "summary"))
            for p in available[:2]:
                claims.append(_claim(b, d, p))
            if pending_item := next((p for p in d.points if p.category == "open"), None):
                unresolved.append(_claim(b, d, pending_item))
            continue
        first_kind = d.points[0].category
        primary = [p for p in d.points if p.category == first_kind]
        # Do not promote an ambiguous pronoun or an unfinished declaration.
        primary.sort(
            key=lambda p: (
                "清单未完整解析" in p.qualifications,
                p.note is None,
                bool(p.note and _DEPENDENT.search(p.note.text)),
            )
        )
        limit = 2 if len(b.documents) == 1 and b.focus.purpose != "status" else 1
        signed = d.source.kind == "VENDOR_CONTRIBUTION" and d.source.identity
        candidates = primary[:limit]
        if signed and first_kind == "proposal":
            independent = [p for p in primary if p.note and _has_subject(p.note.text)]
            if independent:
                candidates = independent[:limit]
        if b.focus.category == "open" and b.focus.purpose == "status":
            # Show the other checked pending questions instead of silently
            # implying that the first example is the only unresolved one.
            candidates += [p for p in primary[limit:] if p.note and _has_subject(p.note.text)][:2]
        if not b.focus.category and first_kind == "decision":
            pending = [p for p in d.points if p.category == "open"]
            if pending and not any("含待定项" in p.qualifications for p in candidates):
                open_point = next((p for p in pending if p.note), pending[0])
                # A pending paragraph can be qualified by a different decision
                # than the leading example. Use only its own bound antecedent.
                if b.focus.purpose == "status":
                    support = set(open_point.labels[: -len(open_point.quotation)])
                    candidates.extend(
                        p
                        for p in primary
                        if p not in candidates
                        and set(p.quotation) <= support
                        and "清单未完整解析" not in p.qualifications
                    )
                candidates.append(open_point)
        for p in candidates:
            target = unresolved if p.category == "open" and not b.focus.refinements else claims
            target.append(_claim(b, d, p))
    changes: dict[str, object] = {"claims": tuple(claims + unresolved)}
    tailored = _bounded(b, excerpts, claims + unresolved, eligible_clauses)
    if condition_aliases is not None:
        from .conditions import assess, linked

        candidate = b.model_copy(update=changes)
        if (check := assess(candidate, excerpts, condition_aliases)) and linked(prior, candidate):
            # Preserve the verified rendition when both proofs agree.
            if tailored and check.outcome not in {"unit", "unresolved"}:
                return tailored
            return candidate.model_copy(update={"condition_check": check})
    elif tailored:
        return tailored
    if any(d.chapters for d in b.documents) and all(d.points for d in b.documents):
        changes["guidance"] = (
            "按可读正文块数列出主要章节，子节已计入上级。示例仅代表所列段落，篇幅不表示重要性。"
        )
    return b.model_copy(update=changes)
