"""Compare authored recommendations under explicit, reversible search facets.

A missing word, a repeated conclusion or two differently scoped proposals do
not license a claim about a change, contradiction, or an adoption.
"""

from __future__ import annotations

import re
from dataclasses import replace
from uuid import UUID

from .approval import _TITLE, _signature
from .compose import BriefPlan, describe
from .contract import ReadClaim, Reading, ReadingFocus, ReadPoint, ReadRequest, SearchFacet, SourceBrief
from .extract import _CUES, _FORWARD, _MARK, Item, _details, _inside, _status, topic_labels
from .focus import _QUOTED, _UNSUPPORTED, VOCABULARY, pattern
from .highlights import _claim
from .sources import Document, Unit

_EVALUATION = (
    "评估",
    "评测",
    "评价",
    "测评",
    "evaluate",
    "evaluated",
    "evaluating",
    "evaluation",
    "evaluations",
    "assessment",
)
_MEASURE = {"评估": _EVALUATION, **VOCABULARY}
_QUESTION = re.compile(
    r"提议|各方|厂商|公司|提了|方案|主张|意见|和谁|比较|分别|看法|建议|提案|这家|他们|它们|想法|要求|如何|怎么|什么|哪些|什么区别|(?i:\b(?:propos\w+|recommend\w*|suggest\w*|views?)\b)"
)
_IDENTIFIER = re.compile(r"[a-zA-Z][\w.-]{1,40}", re.ASCII)


def _list_role(u: Unit) -> str | None:
    if not u.marker:
        return None
    role = u.marker.template.split("%1", 1)[0].strip()
    return next((k for k in ("proposal", "observation") if re.fullmatch(_CUES[k], role, re.I)), None)


def _closed(doc: Document, item: Item) -> Item | None:
    lead = item.body
    if lead.marker:
        after = doc.units[lead.pos + 1 : lead.pos + 14]
        children = []
        if not lead.numbering:
            return None
        for next_line in after:
            if (
                not next_line.numbering
                or next_line.numbering[0] != lead.numbering[0]
                or next_line.numbering[1] == 0
            ):
                break
            if not _inside(lead, next_line) or next_line.marker:
                return None
            children.append(next_line)
        if children:
            if len(children) > 12 or sum(len(k.text) for k in children) > 1800:
                return None
            qualifiers = tuple(
                dict.fromkeys((*item.qualifiers, *_status(" ".join(k.text for k in children))))
            )
            return replace(item, details=tuple(children), qualifiers=qualifiers)
        if after and _FORWARD.search(lead.text) and after[0].marker:
            return None
    complete = _details(doc, item)
    if (
        "清单未完整解析" in complete.qualifiers
        or any(u.marker for u in complete.details)
        or _FORWARD.search(lead.text)
        and not complete.details
    ):
        return None
    return complete


def statements(doc: Document) -> tuple[Item, ...]:
    """An observation never substitutes for an authored proposal."""
    out = []
    seen = set()
    for u in doc.units:
        if not u.eligible or u.boundary or u.table or u.level or not (8 <= len(u.text.strip()) <= 1250):
            continue
        literal = _MARK.match(u.text.strip())
        role = _list_role(u)
        if literal:
            if (role and literal.lastgroup != role) or len(u.text.strip()[literal.end() :].strip()) < 6:
                continue
            role = literal.lastgroup
        if role not in ("proposal", "observation"):
            continue
        line = Item(
            "proposal" if role == "proposal" else "observation",
            u,
            qualifiers=_status(u.text),
            topics=topic_labels(u.text),
            signal=True,
        )
        full = _closed(doc, line)
        if not full or re.search(r"[,，;；]\s*$", u.text) and not full.details:
            continue
        key = (role, u.section, tuple(" ".join(k.text.split()) for k in (u, *full.details)))
        if key not in seen:
            out.append(full)
            seen.add(key)
    return tuple(out)


def _surface(item: Item) -> str:
    return "\n".join(u.text for u in (item.body, *item.details))


def _support(item: Item, tests) -> bool:
    return all(t.search(_surface(item)) for t in tests)


def _criteria(q: str, aliases: dict[str, tuple[str, ...]]) -> tuple[SearchFacet, ...]:
    """Alternatives within a facet, intersection between distinct aspects."""
    terms = {}
    occupied: list[tuple[int, int]] = []
    for name, group in sorted({**_MEASURE, **aliases}.items(), key=lambda pair: -len(pair[0])):
        if not name.strip() or len(name) > 96 or len(group) > 11:
            continue
        choices = tuple(dict.fromkeys([name, *group]))
        if any(not x.strip() or len(x) > 96 or any(c in x for c in "\r\n\x00") for x in choices):
            continue
        match = pattern(choices).search(q)
        if not match or any(s <= match.start() and match.end() <= e for s, e in occupied):
            continue
        occupied.append(match.span())
        terms[name] = SearchFacet(name=name, alternatives=choices)
    return tuple(terms.values())


def continues_attribute(
    request: ReadRequest, prior: Reading | None, aliases: dict[str, tuple[str, ...]]
) -> bool:
    """Short elliptical questions can change the attribute without changing authors."""
    if (
        not prior
        or not prior.choice
        or not prior.choice.group
        or prior.request.version_ids != request.version_ids
        or prior.focus.target != "submissions"
    ):
        return False
    q = request.question.strip()
    if not re.fullmatch(
        r"(?:那|再看|还有|再说说|那就|那么)?[^。？！?，,]{1,52}(?:呢|方面|如何|怎么样)[？?。]?", q
    ):
        return False
    if (
        _QUOTED.search(q)
        or _UNSUPPORTED.search(q)
        or re.search(
            "公司|厂商|提案|一方|另一|换|全部|每家|其中|回到|只|取消|排除|不|改|撤|其他|关于|至于|来看|说的|的观点|怎么说",
            q,
        )
    ):
        return False
    facets = _criteria(q, aliases)
    if not facets:
        return False
    if re.fullmatch(r"(?:那|那么|再看).+方面(?:呢|如何|怎么样)?[？?。]?", q):
        return True
    for facet in facets:
        q = pattern(facet.alternatives).sub("", q)
    # An elliptical attribute may have a local qualifier ("average", etc.).
    # Only inherit if the words left over have no independent subject.
    return bool(
        re.fullmatch(
            r"(?:那|再看|还有|再说说|那就|那么)?(?:整体|平均|最大|最低|最小|最高|总|实际|每次)?(?:的)?(?:方面|上)?(?:呢|如何|怎么样)?[？?。]?",
            q.strip(),
        )
    )


def common_focus(docs: tuple[Document, ...], turn: UUID) -> ReadingFocus | None:
    """Choose a single illustrative comparison only with repeated independent anchors.

    Count distinct main statements within each submission. The weakest side
    determines support. A tie, an observation or a single isolated mention
    must not silently select a comparison on behalf of the reader.
    """
    if len(docs) < 2 or len({d.source.publisher for d in docs}) != len(docs):
        return None
    supported: list[dict[tuple[str, str], set[str]]] = []
    for d in docs:
        found: dict[tuple[str, str], set[str]] = {}
        for item in statements(d):
            if item.kind != "proposal":
                continue
            # Ignore automatic/literal list counters and repeated recaps.
            body = " ".join(_MARK.sub("", item.body.text.strip(), count=1).split())
            codes = set(re.findall(r"(?<![\w.-])[A-Z][A-Z0-9-]{1,24}(?![\w-])", body, re.ASCII))
            if not codes:
                continue
            for key, alternatives in _MEASURE.items():
                if pattern(alternatives).search(body):
                    for code in codes:
                        if code.casefold() not in {a.casefold() for a in alternatives}:
                            found.setdefault((code, key), set()).add(body.casefold())
        supported.append(found)
    common = set.intersection(*(set(k) for k in supported))
    levels = {k: min(len(side[k]) for side in supported) for k in common}
    best = max(levels.values(), default=0)
    keys = [k for k in levels if levels[k] == best]
    if best < 2 or len(keys) != 1:
        return None
    topic, measure = keys[0]
    return ReadingFocus(
        topic=topic,
        terms=(topic,),
        origin="matched",
        turn_id=turn,
        purpose="compare",
        target="submissions",
        refinements=(measure,),
        facets=(
            SearchFacet(name=topic, alternatives=(topic,)),
            SearchFacet(name=measure, alternatives=_MEASURE[measure]),
        ),
    )


def _standalone(text: str) -> bool:
    return bool(_IDENTIFIER.fullmatch(text) and (text.isupper() or any(c.isdigit() for c in text)))


def proposal_focus(
    request: ReadRequest,
    initial: ReadingFocus,
    prior: Reading | None,
    turn: UUID,
    aliases: dict[str, tuple[str, ...]],
) -> ReadingFocus | None:
    q = request.question.strip()
    if (
        _UNSUPPORTED.search(q)
        or initial.category not in (None, "proposal")
        or initial.amount_terms
        or _QUOTED.search(q)
        or initial.origin == "cleared"
        or re.search(r"共识|通过了吗|标准|采纳|撤回|撤销|观察结果|否决|拒绝|不支持|不要|换个话题", q)
    ):
        return None
    follow = bool(
        prior
        and prior.focus.target == "submissions"
        and set(request.version_ids).issubset(prior.effective_ids)
        and not re.search(r"换个|改为|先不|不再|取消|全部|所有|另一个|切换|改问", q)
    )
    if not (follow or _QUESTION.search(q)):
        return None
    filters = list(_criteria(q, aliases))
    # Older generic navigation can copy the last refinement via a pronoun
    # before it sees a new, more specific object in the local glossary.
    # Never drop explicit filters, numbers or a real change of subject.
    if initial.refinements and not (
        follow
        and prior
        and filters
        and initial.origin == "continued"
        and initial.refinements == prior.focus.refinements
    ):
        return None
    topic = ""
    terms: tuple[str, ...] = ()
    origin = "explicit"
    owner = turn
    if initial.origin == "explicit" and len(initial.terms) == 1 and _standalone(initial.topic):
        topic, terms = initial.topic, initial.terms
    elif initial.origin == "explicit" and initial.terms and initial.topic not in _MEASURE:
        # Never silently drop another explicit object or turn a conjunction
        # of unrelated product identifiers into an OR query.
        if not any(initial.topic in x.alternatives for x in filters):
            return None
    if (
        not terms
        and follow
        and prior
        and _standalone(prior.focus.topic)
        and (filters or re.search("他们|这两家|它们|这一项", q))
    ):
        topic, terms = prior.focus.topic, prior.focus.terms
        origin = "continued"
        owner = prior.focus.turn_id or prior.id
    if not filters and not terms:
        return None
    if not terms:
        primary = filters.pop(0)
        topic, terms = primary.name, primary.alternatives
    facets = [SearchFacet(name=topic, alternatives=terms)]
    facets.extend(x for x in filters if not set(x.alternatives) & set(terms))
    if len(facets) > 6:
        return None
    return ReadingFocus(
        topic=topic,
        terms=terms,
        origin=origin,
        turn_id=owner,
        purpose="compare" if len(request.version_ids) > 1 else "find",
        target="submissions",
        refinements=tuple(x.name for x in facets[1:]),
        facets=tuple(facets),
    )


def _common(pools: list[list[Item]], facets: tuple[SearchFacet, ...]) -> str | None:
    """Prefer a shared, explicit attribute over the first independent match.

    Co-occurrence is a navigation aid only. Evidence remains on its own side.
    """
    if len(pools) < 2 or not all(pools):
        return None
    asked = {x.name for x in facets}
    for key, values in _MEASURE.items():
        if key in asked:
            continue
        rx = pattern(values)
        if all(any(rx.search(item.body.text) for item in group) for group in pools):
            return key
    return None


def _ranked(entries: list[Item], shared: str | None) -> list[Item]:
    rx = pattern(_MEASURE[shared]) if shared else None
    ranked = sorted(entries, key=lambda u: (bool(rx and not rx.search(u.body.text)), u.body.pos))
    # The same sentence in a closing summary is not an independent idea.
    unique: dict[str, Item] = {}
    for u in ranked:
        text = " ".join(_surface(u).split())
        unique.setdefault(text, u)
    primary: list[Item] = []
    remaining: list[Item] = []
    covered: set[tuple] = set()
    for item in unique.values():
        # Prefer distinct evidence over a nearly repeated recap. Repetition
        # never licenses merging two clauses or their source locations.
        key = (frozenset(re.findall(r"\w+", _surface(item))), item.qualifiers)
        (remaining if key in covered else primary).append(item)
        covered.add(key)
    return primary + remaining


def build_submissions(docs: tuple[Document, ...], focus: ReadingFocus) -> BriefPlan | None:
    if (
        not docs
        or focus.target != "submissions"
        or not focus.facets
        or any(d.source.kind != "VENDOR_CONTRIBUTION" for d in docs)
    ):
        return None
    tests = tuple(pattern(x.alternatives) for x in focus.facets)
    pools = []
    signatures = []
    for d in docs:
        author = _signature(d)
        if not author:
            return None
        signatures.append(author)
        pools.append([p for p in statements(d) if p.kind == "proposal" and _support(p, tests)])
    if not any(pools):
        return None
    shared = _common(pools, focus.facets)
    wanted: dict[tuple[UUID, int], str] = {}
    sides = []
    for d, group, author in zip(docs, pools, signatures, strict=True):

        def cite(u: Unit, v: UUID = d.source.version_id) -> str:
            return wanted.setdefault((v, u.pos), f"E{len(wanted) + 1}")

        titles = [
            u
            for u in d.units[:12]
            if u.eligible and not u.boundary and not u.table and _TITLE.fullmatch(u.text.strip())
        ]
        byline = cite(author)
        points = []
        for item in _ranked(group, shared)[:3]:
            parent = item.body
            labels = []
            if len(titles) == 1 and titles[0].pos < parent.pos:
                labels.append(cite(titles[0]))
            if parent.section is not None:
                u = d.units[parent.section]
                if u.eligible and u.level and not u.boundary and u.pos < parent.pos and u not in titles:
                    labels.append(cite(u))
            labels.append(cite(parent))
            continuation = tuple(cite(u) for u in item.details)
            points.append(
                ReadPoint(
                    category=item.kind,
                    summary=describe(item),
                    qualifications=item.qualifiers,
                    topics=item.topics,
                    labels=(*labels, *continuation),
                    continuation=continuation,
                    marker=parent.marker,
                )
            )
        s = d.source.model_copy(
            update={"label": d.source.publisher, "identity": byline, "matched": len(group)}
        )
        sides.append(
            SourceBrief(source=s, points=tuple(points), found=(("proposal", len(group)),) if group else ())
        )
    axis = " · ".join(k.name for k in focus.facets)
    title = axis + (" · 各方建议" if len(sides) > 1 else " · 提案原文")
    guidance = "所列建议来自署名方，不能据此认定已被会议采纳或写入标准。"
    if shared:
        guidance = f"各方都提到了{shared}。以下按原文并列，不推断方案优劣。" + guidance
    if not all(pools):
        guidance = "部分材料中未定位到同时满足所问条件的明确提案。" + guidance
    suggestions: tuple[str, ...] = ("会上采纳了吗？",)
    if focus.origin == "matched":
        title = f"{axis} · 共同议题举例"
        guidance = "按各方都明确提到的议题并列，不能据此判断优劣或认定已获采纳。"
        if shared:
            suggestions = (f"那{shared}方面呢？", *suggestions)
    return BriefPlan(title, guidance, tuple(sides), suggestions, wanted)


def proposal_plan(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    initial: ReadingFocus,
    aliases: dict[str, tuple[str, ...]],
    *,
    contrast: bool = False,
) -> tuple[ReadingFocus, BriefPlan] | None:
    if not docs or not all(d.source.kind == "VENDOR_CONTRIBUTION" for d in docs):
        return None
    f = common_focus(docs, turn) if contrast else proposal_focus(request, initial, prior, turn, aliases)
    if f and (plan := build_submissions(docs, f)):
        return f, plan
    return None


def proposal_claims(b: Reading) -> tuple[ReadClaim, ...]:
    claims = []
    for d in b.documents:
        if d.points:
            claims.append(_claim(b, d, d.points[0]))
            if b.focus.origin == "continued" and len(b.documents) > 1:
                initial = set(re.findall(r"\w+", d.points[0].summary))
                if other := next(
                    (p for p in d.points[1:] if set(re.findall(r"\w+", p.summary)) != initial), None
                ):
                    claims.append(_claim(b, d, other))
        elif d.source.identity:
            claims.append(
                ReadClaim(
                    text=d.source.label + " · 未定位到符合全部条件的明确建议。", labels=(d.source.identity,)
                )
            )
    return tuple(claims)
