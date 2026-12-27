"""Explain a proposal that the user actually saw, with the author's own evidence.

An E-label belongs to one accepted answer. It is not a search term in this
operation. A changed selection, a non-proposal and an unidentified author
must not silently fall through to a broad search.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from .approval import _signature
from .choice import Resolved
from .compose import BriefPlan
from .contract import (
    Excerpt,
    QuoteMark,
    RationaleReview,
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    SourceBrief,
    SourceChoice,
)
from .explanation import cause_start, explanation
from .sources import Document, Unit, require

# A deliberately closed follow-up. Any additional subject, condition, negation,
# or quoted identifier is left to the normal reading route.
_ASK = re.compile(
    r"(?:请问|请解释一下|能否解释一下)?"
    r"(?:(?:引用|原文|第)?(?P<label>E[1-9]\d{0,3})[，,：:]?)?"
    r"(?:(?P<all>各家|各方|几家(?:公司|厂商)|各个厂商|每家(?:公司|厂商)?)|他们|它们|作者|对方|这家(?:公司|厂商)?)?"
    r"(?:(?:提出|给出|作出|采取|选择)(?:的)?)?"
    r"(?P<item>(?:这(?:条|个|项|份|一|些)?|上述|这些|该|此|刚才的|上面的)?(?:提议|提案|建议|做法|方案|措施))?"
    r"(?:为什么(?:要)?(?:这样|这么|如此)?(?:提议|建议|提|做|设计|考虑|安排|选择)(?:的)?"
    r"|(?:的|背后的|出于|是出于|是基于)?(?:主要)?(?:什么)?(?:原因|理由|依据|动机|考虑|出发点|设计目标|好处)(?:是什么|是什么呢|有哪些|有什么)?"
    r"|(?:这样|这么)(?:做|建议|设计|提议)(?:是)?(?:有什么好处|出于什么考虑|有什么依据|是为什么)"
    r"|有什么(?:好处|优点|理由|依据)|(?:是)?为什么)(?:呢|的)?",
    re.I,
)

_HELP = "请回到有提案的回答，按建议正文旁的引用编号提问。标题、署名和观察不能代替建议。"
_LIMIT = "本次只核对建议原段和它明确指向的完整列表。设计目标和预期好处属于提交方的表述，会议是否采纳需另查会议记录。"
_INCOMPLETE = "无法完整核对这条建议的署名或原段。请在提案里打开对应原文。"


def unavailable(request: ReadRequest, turn: UUID, message: str) -> Resolved:
    return Resolved(request, SourceChoice(state="unclear", turn_id=turn), message)


@dataclass(frozen=True)
class Selected:
    scope: Resolved
    parent: Reading
    points: tuple[tuple[SourceBrief, tuple[ReadPoint, ...]], ...]


def select_proposals(request: ReadRequest, turn: UUID, prior: Reading | None) -> Selected | Resolved | None:
    if not prior or len(request.question) > 120:
        return None
    question = re.sub(r"[ \t]+", "", request.question.strip(" \t\r\n？?。！!"))
    q = _ASK.fullmatch(question)
    if not q or not any(d.source.kind == "VENDOR_CONTRIBUTION" for d in prior.documents):
        return None
    if (
        prior.request.version_ids != request.version_ids
        or prior.request.header_checks != request.header_checks
    ):
        return unavailable(request, turn, "所选资料或版本已变。请打开原回答再追问这条建议。")
    if (
        request.context_id != prior.id
        or request.thread_id != prior.thread_id
        or prior.focus.target not in {None, "submissions"}
        or prior.focus.purpose == "clarify"
        or prior.focus.origin == "cleared"
    ):
        return unavailable(request, turn, _HELP)
    key = (q["label"] or "").upper()
    choices = []
    for d in prior.documents:
        points = tuple(p for p in d.points if p.category == "proposal" and (not key or key == p.quotation[0]))
        if not points:
            if key:
                continue
            return unavailable(request, turn, "部分资料没有可逐条核查的建议。" + _HELP)
        if d.source.kind != "VENDOR_CONTRIBUTION" or not d.source.publisher:
            return unavailable(request, turn, _HELP)
        if len(points) > 3 or any(
            p.rationale
            or p.record_role
            or p.marker
            or p.proposal_heading
            or p.local_heading
            or p.chapter
            or "清单未完整解析" in p.qualifications
            for p in points
        ):
            return unavailable(request, turn, _INCOMPLETE)
        choices.append((d, points))
    size = sum(len(p) for _, p in choices)
    if not size or (key and (size != 1 or q["all"])):
        return unavailable(request, turn, _HELP)
    singular = re.match(r"这[条个项份]|该|此", q["item"] or "")
    if (size > 1 and singular and not q["all"]) or (len(choices) > 1 and not q["all"]):
        return unavailable(request, turn, "有多条建议可供选择。请指出建议旁的引用编号，或明确要比较各家。")
    ids = tuple(d.source.version_id for d, _ in choices)
    choice = None
    if ids != prior.effective_ids:
        require(key and len(ids) == 1, "reading_rationale_scope")
        choice = SourceChoice(state="named", version_id=ids[0], turn_id=turn)
    elif prior.choice and (prior.choice.version_id or prior.choice.group):
        choice = prior.choice.model_copy(update={"state": "continued", "task": None, "repeated": False})
    return Selected(Resolved(request.model_copy(update={"version_ids": ids}), choice), prior, tuple(choices))


def rationale_plan(
    selected: Selected, docs: tuple[Document, ...], *, scoped: bool = False
) -> tuple[ReadingFocus, BriefPlan] | None:
    """Re-read original blocks on both publication and reopen. Preserve the
    parent labels, allocating fresh ones only for newly proved rows.
    """
    prior = selected.parent
    old = {r.label: r for r in prior.references}
    positions = {(r.version_id, r.ordinal): r.label for r in prior.references}
    if len(positions) != len(old):
        return None
    labels: dict[tuple[UUID, int], str] = {}
    next_id = max((int(k[1:]) for k in old if re.fullmatch(r"E[1-9]\d*", k)), default=0)
    originals = set()
    result = []
    for doc, (before, proposals) in zip(docs, selected.points, strict=True):
        v = doc.source.version_id
        signature = _signature(doc)
        if v != before.source.version_id or not signature:
            return None

        def cite(u: Unit) -> str:
            nonlocal next_id
            origin = v, u.pos
            if origin not in positions:
                next_id += 1
                positions[origin] = f"E{next_id}"
            lab = positions[origin]
            if ref := old.get(lab):
                require(
                    ref.block_id == u.block_id and ref.text_sha256 == sha256(u.text.encode()).hexdigest(),
                    "reading_rationale_changed",
                )
            labels[origin] = lab
            return lab

        author = cite(signature)
        points = []
        for p in proposals:
            k = p.quotation[0]
            anchored = doc.units[old[k].ordinal]
            if not anchored.eligible or anchored.boundary or anchored.table or anchored == signature:
                return None
            prefix = tuple(
                dict.fromkeys(
                    (
                        author,
                        *(cite(doc.units[old[label].ordinal]) for label in p.labels[: -len(p.quotation)]),
                    )
                )
            )
            kind, group = explanation(doc, anchored, scoped=scoped)
            body = tuple(cite(u) for u in group)
            if p.continuation and (kind not in {"benefits_after", "reasons_after"} or body != p.quotation):
                return None
            if set(body).intersection(prefix) or set(body).intersection(originals):
                return None
            originals.update(body)
            points.append(
                ReadPoint(
                    category="proposal",
                    summary=p.summary,
                    labels=prefix + body,
                    continuation=body[1:],
                    qualifications=p.qualifications,
                    note=p.note,
                    rationale=kind,
                )
            )
        src = before.source.model_copy(update={"matched": len(points), "identity": author})
        result.append(SourceBrief(source=src, points=tuple(points)))
    focus = ReadingFocus(
        topic=prior.focus.topic,
        terms=prior.focus.terms,
        origin="continued",
        turn_id=prior.id,
        purpose="find",
        target="rationale",
        refinements=prior.focus.refinements,
        aspects=prior.focus.aspects,
    )
    title = "各方为什么这样建议" if len(result) > 1 else "提案里的依据与目标"
    return focus, BriefPlan(title, _LIMIT, tuple(result), ("原文是哪几句？",), labels)


def review_clauses(documents: tuple[SourceBrief, ...], excerpts: tuple[Excerpt, ...]) -> RationaleReview:
    """Index the cause inside its existing quote. No new or detached wording."""
    text = {e.label: e.text for e in excerpts}
    clauses = []
    for d in documents:
        for p in d.points:
            if p.rationale != "cause":
                continue
            original = text.get(p.target, "")
            start = cause_start(original)
            if start is None:
                raise ValueError("reading_cause_unverified")
            clauses.append(QuoteMark(label=p.target, start=start, end=len(original)))
    return RationaleReview(revision="bounded-clause-v1", causes=tuple(clauses))


def describe(point: ReadPoint) -> str:
    kind = point.rationale
    n = len(point.continuation)
    if kind == "criteria_before":
        return f"建议要满足的 {n - 1} 项设计要求"
    if kind == "reasons_before":
        return f"建议前列出的 {n - 1} 条理由"
    if kind == "benefits_after":
        return f"提交方预期的 {n} 项好处"
    if kind == "reasons_after":
        return f"建议后列出的 {n} 条理由"
    if kind == "purpose":
        return "建议中写明的目标或预期效果"
    if kind == "cause":
        return "建议中写明的原因"
    return "这段只核到建议，未找到可以直接归给它的理由。"


def claims(documents: tuple[SourceBrief, ...]) -> tuple[ReadClaim, ...]:
    return tuple(
        ReadClaim(text=describe(p), labels=p.labels, quotes=p.quotation) for d in documents for p in d.points
    )


def verify_rationale(value: Reading) -> None:
    """Validation independent of service switches and projection caches."""
    by = {r.label: r for r in value.references}
    if (
        not value.documents
        or value.focus.turn_id != value.request.context_id
        or not value.request.expected_head
        or value.focus.origin != "continued"
        or value.focus.purpose != "find"
        or value.claims != claims(value.documents)
        or value.excluded
        or value.compared
        or value.schedule
        or value.calculation
        or value.condition_check
    ):
        raise ValueError("reading_rationale_invalid")
    claimed = set()
    for d in value.documents:
        if (
            not d.source.identity
            or not d.source.publisher
            or d.source.kind != "VENDOR_CONTRIBUTION"
            or not 1 <= len(d.points) <= 3
            or d.grid
            or d.chapters
        ):
            raise ValueError("reading_rationale_invalid")
        for p in d.points:
            units = [by[k].ordinal for k in p.quotation]
            if (
                not p.rationale
                or p.labels[0] != d.source.identity
                or p.category != "proposal"
                or d.source.identity in p.quotation
                or not _valid_run(p)
                or units != list(range(units[0], units[0] + len(units)))
                or claimed.intersection(p.quotation)
            ):
                raise ValueError("reading_rationale_invalid")
            claimed.update(p.quotation)


def _valid_run(p: ReadPoint) -> bool:
    n = len(p.continuation)
    if p.rationale in {"reasons_before", "criteria_before"}:
        return n >= 2
    if p.rationale in {"reasons_after", "benefits_after"}:
        return n >= 1
    return n == 0
