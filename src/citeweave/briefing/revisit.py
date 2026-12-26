"""A request for the last answer's originals is a read of its evidence, not a new search.

Bind only the immediately preceding, committed answer in this exact selection.
Every quoted block is resolved again by the normal publication transaction.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from .choice import Resolved
from .compose import BriefPlan
from .contract import (
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    Reference,
    SourceBrief,
    SourceChoice,
)
from .sources import Document, require

# Intentionally a closed request grammar. Anything that adds an object,
# quantity, negation or action must still pass through ordinary interpretation.
# Politeness and viewpoint may modify the action. They cannot introduce a
# file name, a new technical noun, a test value or a second task.
_LEAD = (
    r"(?:(?:请问|麻烦|请|我想|我|你)?(?:能不能|能否|能|可不可以|可以|可否|方便)?"
    r"(?:请|你)?(?:帮我|给我|让我|我)?(?:再)?)"
)
_ACTION = (
    r"(?:看(?:看|一下|一眼|一看)?|查(?:看|一下)?|核对(?:一下)?|对照(?:一下)?"
    r"|展示(?:一下)?|显示|贴(?:出|一下|出来)?|引用(?:一下)?|找(?:到|一下)?)?"
)
_POINTER = (
    r"(?:(?:(?:上面|前面|刚才|上一轮|上轮|上个回答|上一个回答|刚刚|前一轮|你刚说的)的?(?:这|那)?|这|那)"
    r"(?:一)?(?:条|点|项|句|段|个)?"
    r"(?:结论|说法|回答|建议|依据|条件|例外|要求|规则|规定|话|表述|限制|内容|观点)?的?)?"
)
_OBJECT = r"(?:对应的?|相关的?)?(?:原文|原句|出处|原话|原始段落|依据)"
_ENDING = (
    r"(?:具体)?(?:是)?(?:怎么(?:说|写|表述)的?|哪(?:一)?(?:句|段|条|几句|几段)|在(?:哪[里儿]?|什么地方)"
    r"|什么|在哪一段|给我看看|是什么|说了什么|看一下|发我看看|在哪(?:一)?页|给我看一下)?(?:呢|吗|嘛|吧|可以吗)?"
)
_REQUEST = re.compile(
    _LEAD
    + _ACTION
    + _POINTER
    + _OBJECT
    + _ENDING
    + r"|(?:(?:could|can) you |please )?(?:show(?: me)?|quote|where is|what is)(?: the)? (?:original (?:text|wording|passage)|source|exact quote)(?: for (?:that|this))?",
    re.I,
)
_LABEL = re.compile(r"(?:^|\s|原文|核对|查看)(E[1-9]\d{0,3})(?=原文|的原文|\s|$)", re.I)
_HELP = "上轮有多处不同的依据。请回到上一答，点击想核对的引用编号。"
_MISSING = "当前选择里没有能直接核对的上一答。请先提问，或打开原来的导读再点引用。"
_CHANGED = "资料或版本已改变。请回到原先的回答核对引文，或明确说明新资料里要查的内容。"


def source_request(question: str) -> str | None:
    original = question.strip(" \t\n，,。！!？?")
    if len(original) > 96:
        return None
    key = ""
    if match := _LABEL.search(original):
        key = match[1].upper()
        a, b = match.span(1)
        original = original[:a] + original[b:].lstrip().removeprefix("的")
    clean = original.strip()
    if re.search(r"[\u3400-\u9fff]", clean):
        clean = re.sub(r"[ \t]+", "", clean)
    return key if _REQUEST.fullmatch(clean) else None


@dataclass(frozen=True)
class Review:
    scope: Resolved
    focus: ReadingFocus
    plan: BriefPlan
    claims: tuple[ReadClaim, ...]
    links: tuple[Reference, ...]

    def verify(self, docs: tuple[Document, ...], value: Reading) -> None:
        require(
            self.scope.choice == value.choice
            and value.focus == self.focus
            and value.documents == self.plan.documents
            and value.references == self.links
            and value.claims == self.claims
            and value.title == self.plan.title
            and value.guidance == self.plan.guidance
            and value.suggestions == self.plan.suggestions,
            "reading_source_review_changed",
        )
        anchors = {r.label: r for r in value.references}
        for doc, brief in zip(docs, value.documents, strict=True):
            require(doc.source.version_id == brief.source.version_id, "reading_source_review_changed")
            for point in brief.points:
                if point.marker:
                    unit = doc.units[anchors[point.quotation[0]].ordinal]
                    require(unit.marker == point.marker, "reading_source_review_changed")
        originals = {doc.source.version_id: doc for doc in docs}
        for ref in self.links:
            unit = originals[ref.version_id].units[ref.ordinal]
            require(
                unit.eligible
                and unit.block_id == ref.block_id
                and unit.location == ref.location
                and sha256(unit.text.encode()).hexdigest() == ref.text_sha256,
                "reading_source_review_changed",
            )


def review(request: ReadRequest, turn: UUID, prior: Reading | None) -> Review | Resolved | None:
    key = source_request(request.question)
    if key is None:
        return None

    def clarify(reason: str) -> Resolved:
        # A failed link to older evidence does not by itself make the
        # currently selected file ambiguous. Do not relax an unresolved
        # file choice or infer a subset from multiple checked versions.
        unresolved = (
            prior is not None
            and prior.request.version_ids == request.version_ids
            and prior.choice is not None
            and prior.choice.state == "unclear"
        )
        choice = (
            SourceChoice(state="missing_reference", turn_id=turn)
            if len(request.version_ids) == 1 and not unresolved
            else SourceChoice(state="unclear", turn_id=turn)
        )
        return Resolved(request, choice, reason)

    if not prior or request.expected_head != prior.id or request.thread_id != prior.thread_id:
        return clarify(_MISSING)
    if (
        prior.request.version_ids != request.version_ids
        or prior.request.header_checks != request.header_checks
    ):
        return clarify(_CHANGED)
    if key and key not in {r.label for r in prior.references}:
        return clarify(f"上一答没有引用 {key}。引用编号只在对应的回答中有效，请回到那一答核对。")
    if not prior.claims or prior.focus.purpose == "clarify" or any(d.grid for d in prior.documents):
        return clarify(_MISSING)

    # Do not quote a chapter title, byline, search hit or an unrelated
    # neighbouring paragraph as the support for a claim.
    documents = []
    claims = []
    used = set()
    for d in prior.documents:
        selected = [
            p
            for p in d.points
            if (not key or key in p.quotation) and any(set(p.labels) <= set(c.labels) for c in prior.claims)
        ]
        if not selected and key:
            continue
        if len(selected) != 1:
            return clarify(_HELP)
        p = selected[0]
        if "清单未完整解析" in p.qualifications or len(p.quotation) > 12:
            return clarify(_HELP)
        before = tuple(k for k in (p.chapter, p.local_heading) if k and k not in p.labels)
        point = ReadPoint(
            category=p.category,
            summary="上轮引用的原文",
            labels=before + p.labels,
            continuation=p.continuation,
            marker=p.marker,
        )
        docs_labels = ((d.source.identity,) if d.source.identity else ()) + point.labels
        used.update(docs_labels)
        documents.append(SourceBrief(source=d.source, points=(point,)))
        name = d.source.label
        if d.source.version_label and d.source.version_label not in name:
            name += f" · {d.source.version_label}"
        claims.append(
            ReadClaim(
                text=name,
                labels=tuple(dict.fromkeys(docs_labels)),
                quotes=point.quotation,
            )
        )
    if not claims or key and len(claims) != 1:
        return clarify("上轮没有与该编号对应的唯一正文。请回到原回答，点击所需的引用。")
    links = tuple(r for r in prior.references if r.label in used)
    ids = tuple(d.source.version_id for d in documents)
    choice = None
    if ids != prior.effective_ids:
        choice = SourceChoice(state="named", turn_id=turn, version_id=ids[0])
    elif prior.choice and (prior.choice.version_id or prior.choice.group):
        choice = prior.choice.model_copy(update={"state": "continued", "task": None, "repeated": False})
    scope = Resolved(request.model_copy(update={"version_ids": ids}), choice)
    focus = ReadingFocus(
        topic=prior.focus.topic,
        terms=prior.focus.terms,
        aspects=prior.focus.aspects,
        refinements=prior.focus.refinements,
        origin="continued",
        turn_id=prior.id,
        purpose="find",
        target="originals",
    )
    plan = BriefPlan(
        "上一答的原文",
        "仅列出上轮引用的正文及连续条件。点击段落可核对上下文。",
        tuple(documents),
        (),
        {(r.version_id, r.ordinal): r.label for r in links},
    )
    return Review(scope, focus, plan, tuple(claims), links)


def linked_clauses(
    prior: Reading | None, request: ReadRequest, focus: ReadingFocus
) -> frozenset[tuple[UUID, tuple[int, ...]]]:
    """Only already cited, complete conditions can bridge a different test value."""
    from .focus import _QUANTITY

    if (
        prior is None
        or len(request.version_ids) < 2
        or request.thread_id != prior.thread_id
        or request.expected_head != prior.id
        or request.header_checks != prior.request.header_checks
        or request.version_ids != prior.effective_ids
        or focus.origin != "continued"
        or focus.purpose != "find"
        or focus.target
        or focus.category
        or not focus.terms
        or focus.terms != prior.focus.terms
        or sum(bool(_QUANTITY.fullmatch(x)) for x in focus.refinements) != 1
    ):
        return frozenset()
    at = {r.label: r.ordinal for r in prior.references}
    return frozenset(
        (d.source.version_id, tuple(at[k] for k in p.quotation))
        for d in prior.documents
        for p in d.points
        if p.continuation and any(set(p.labels) <= set(c.labels) for c in prior.claims)
    )
