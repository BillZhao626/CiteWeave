"""Check whether proposal files actually supply evidence of adoption.

Report the provenance and scope of a literal lookup. A missing identifier,
a register status, or a document submitted for decision never proves a vote.
"""

from __future__ import annotations

import re
from uuid import UUID

from .choice import _publisher_spans, approval_query
from .compose import BriefPlan
from .contract import ReadClaim, Reading, ReadingFocus, ReadPoint, SourceBrief
from .extract import identity
from .focus import _QUOTED, _UNSUPPORTED
from .sources import Document, Unit

_PROPOSAL = "VENDOR_CONTRIBUTION"
_REPORT = "MEETING_RECORD"
_STATUS = "仅凭提案无法确认会议是否采纳。请核对对应会议报告中的决定或通过清单。"
_ID = re.compile(r"[A-Za-z][A-Za-z0-9]{0,15}[-_/][0-9]{4,16}")
_ISSUER = re.compile(r"^\s*(?:source|submitted by|来源|提案单位|提交方)\s*[:：]\s*(.{2,120}?)\s*$", re.I)


def publisher_key(value: str) -> str:
    return re.sub(r"[\s，,、;；&/]+", " ", value).strip().casefold()


def _signature(d: Document) -> Unit | None:
    issuer = publisher_key(d.source.publisher or "")
    signatures = [
        (u, m[1])
        for u in d.units[:24]
        if u.eligible and not u.boundary and not u.table and (m := _ISSUER.fullmatch(u.text))
    ]
    if len(signatures) == 1 and issuer and publisher_key(signatures[0][1]) == issuer:
        return signatures[0][0]
    return None


_TITLE = re.compile(r"^\s*(?:title|subject|标题|题目)\s*[:：]\s*\S[^\r\n]{1,119}$", re.I)


def attach_byline(plan: BriefPlan, docs: tuple[Document, ...], focus: ReadingFocus) -> None:
    """Bind a general proposal to the same authored title as a topic lookup.

    Selection stays unchanged. The byline identifies the author, the title
    scopes the proposal, and a narrower section stays separately addressable.
    Never remove surrounding prose, a continuation, or a scope condition in
    order to match a reading aid.
    """
    if (
        focus.terms
        or focus.refinements
        or focus.target
        or focus.aspects
        or focus.purpose == "clarify"
        or not docs
        or any(d.source.kind != _PROPOSAL for d in docs)
    ):
        return
    positions = {label: pos for (_, pos), label in plan.wanted.items()}
    result = []
    for doc, brief in zip(docs, plan.documents, strict=True):
        signature = _signature(doc)
        titles = [
            u
            for u in doc.units[:12]
            if u.eligible and not u.boundary and not u.table and _TITLE.fullmatch(u.text.strip())
        ]
        if not signature or len(titles) != 1 or not brief.points:
            result.append(brief)
            continue
        title = titles[0]
        version = doc.source.version_id
        byline = plan.wanted.setdefault((version, signature.pos), f"E{len(plan.wanted) + 1}")
        local = []
        for point in brief.points:
            paragraph = doc.units[positions[point.labels[-1]]]
            anchor = point.labels[0] if len(point.labels) == 2 else None
            heading = doc.units[positions[anchor]] if anchor else None
            if (
                point.category == "proposal"
                and not point.continuation
                and len(point.labels) <= 2
                and paragraph.pos > max(title.pos, signature.pos)
                and (
                    heading is None
                    or (
                        heading.level
                        and heading.pos == paragraph.section
                        and title.pos < heading.pos < paragraph.pos
                        and len(heading.text.strip()) <= 160
                    )
                )
            ):
                scope = plan.wanted.setdefault((version, title.pos), f"E{len(plan.wanted) + 1}")
                point = point.model_copy(
                    update={
                        "local_heading": anchor,
                        "labels": (scope, point.labels[-1]),
                    }
                )
            local.append(point)
        signed = brief.source.model_copy(update={"identity": byline})
        result.append(brief.model_copy(update={"source": signed, "points": tuple(local)}))
    plan.documents = tuple(result)
    if all(b.source.identity and b.points and b.points[0].category == "proposal" for b in result):
        plan.title = "各方提案对照" if len(result) > 1 else f"{result[0].source.label} · 提案要点"
        plan.guidance = (
            "分别列出各方建议，所举条目可能针对不同问题，不能据此判断优劣。"
            if len(result) > 1
            else "以下只摘录署名方的建议。"
        ) + "提案不代表会议结论或现行标准。"
        plan.suggestions = ("会上采纳了吗？", "换个主题，概括全文")


def assess_sources(docs: tuple[Document, ...], turn: UUID) -> tuple[ReadingFocus, BriefPlan] | None:
    papers = [d for d in docs if d.source.kind == _PROPOSAL]
    minutes = [d for d in docs if d.source.kind == _REPORT]
    if not papers or len(papers) + len(minutes) != len(docs):
        return None
    codes = [d.source.version_label or "" for d in papers]
    # Linking a report to a proposal requires a stable, unique identifier.
    # Checking the limits of signed proposals alone only needs their bylines.
    if minutes and (not all(_ID.fullmatch(x) for x in codes) or len(set(codes)) != len(codes)):
        return None
    expressions = []
    for k in codes if minutes else []:
        number = k[len(k.rstrip("0123456789")) :]
        expressions.append(re.escape(k[: -len(number)]) + r"[ \t]*" + number)
    search = re.compile(r"(?<![\w-])(?:" + "|".join(expressions) + r")(?![\w-])", re.I | re.ASCII)
    refs: dict[tuple[UUID, int], str] = {}
    parts = []
    seen = False
    for d in docs:

        def cite(u: Unit, vid: UUID = d.source.version_id) -> str:
            return refs.setdefault((vid, u.pos), f"E{len(refs) + 1}")

        name, header = identity(d)
        found = 0
        points = []
        if d.source.kind == _PROPOSAL:
            header = _signature(d)
            if not header:
                return None
            key = cite(header)
            points.append(ReadPoint(labels=(key,), summary="原文署名", category="identity"))
        else:
            if not header:
                return None
            key = cite(header)
            for item in d.units:
                if not item.eligible or item.boundary or not search.search(item.text):
                    continue
                found += 1
                if len(points) < 2:
                    points.append(
                        ReadPoint(labels=(cite(item),), summary="提案编号所在段落", category="mention")
                    )
            seen = seen or found > 0
        source = d.source.model_copy(update={"label": name, "identity": key, "matched": found})
        parts.append(SourceBrief(source=source, points=tuple(points)))
    if minutes:
        status = (
            "所选会议报告提到了提案编号。提及编号不足以证明会议已经采纳，请核对处理结果和具体条款。"
            if seen
            else "无法从所选报告确认采纳。未检出编号不等于方案被否决，也不能排除改名、修订或未解析的段落。请查对应会议的处理记录。"
        )
    else:
        status = _STATUS
    f = ReadingFocus(topic="", terms=(), origin="explicit", purpose="status", turn_id=turn, target="adoption")
    return f, BriefPlan(
        "提案是否已获采纳",
        status,
        tuple(parts),
        ("这份提案的主要建议是什么？",) if len(papers) == 1 and not minutes else (),
        refs,
    )


def proposal_status(
    docs: tuple[Document, ...], question: str, turn: UUID, aliases: dict[str, str]
) -> tuple[ReadingFocus, BriefPlan] | None:
    if not approval_query(question) or _UNSUPPORTED.search(question):
        return None
    papers = tuple(d.source for d in docs if d.source.kind == _PROPOSAL)
    if not papers:
        return None
    mentions = _publisher_spans(papers, aliases, _QUOTED.sub(" ", question))
    ids = {k for _, _, matches in mentions for k in matches}
    if mentions and (ids != {s.version_id for s in papers} or any(len(h[2]) != 1 for h in mentions)):
        return None
    if not mentions and not re.search(
        r"(?:^|这|那|该|其|各|上述|他们|刚才)(?:一?份|些|几家|家|项|个)?(?:会上|会议|提案|方案|建议|观点|采纳|有没|通过|是否|后来|最终|被)",
        question,
    ):
        return None
    return assess_sources(docs, turn)


def status_claims(b: Reading) -> tuple[ReadClaim, ...]:
    lines = []
    codes = "、".join(d.source.version_label or "" for d in b.documents if d.source.kind == _PROPOSAL)
    for d in b.documents:
        s = d.source
        if not s.identity:
            raise ValueError("reading_issuer_missing")
        if s.kind == _PROPOSAL:
            message = (
                f"{s.label} 的提案编号为 {s.version_label}。"
                if _ID.fullmatch(s.version_label or "")
                else f"原文署名为 {s.label}。署名只标明提案来源。"
            )
            if s.catalogue_status:
                message += f"登记状态为“{s.catalogue_status}”。这是文件登记信息，不能代替会议决定。"
            lines.append(ReadClaim(text=message, labels=(s.identity,)))
        else:
            locations = tuple(p.target for p in d.points)
            scoped = f"{s.label} · 在可核验的正文段落中查找 {codes}"
            message = f"，有 {s.matched} 段命中。" if locations else "，未定位到该编号。"
            lines.append(
                ReadClaim(text=scoped + message, labels=tuple(dict.fromkeys((s.identity, *locations))))
            )
    return tuple(lines)
