"""Compare authored recommendations under explicit, reversible search facets.

A missing word, a repeated conclusion or two differently scoped proposals do
not license a claim about a change, contradiction, or an adoption.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

from .approval import _TITLE, _signature
from .compose import BriefPlan, describe
from .contract import (
    ProposalHeading,
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    SearchFacet,
    SourceBrief,
)
from .explanation import declared_action
from .extract import _CUES, _FORWARD, _MARK, Item, _details, _inside, _status, topic_labels
from .focus import _QUOTED, _UNSUPPORTED, VOCABULARY, pattern
from .highlights import _claim
from .proposal_query import followup_term, proposal_subject
from .sources import Document, Unit
from .word_scope import SectionOwner, opening_owner, section_owners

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


def statements(doc: Document, *, keep_repeats: bool = False) -> tuple[Item, ...]:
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
        if keep_repeats or key not in seen:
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


def cited_proposals(prior: Reading) -> bool:
    """Use the committed claims, not every nearby point in the search result."""
    if (
        len(prior.effective_ids) < 2
        or tuple(d.source.version_id for d in prior.documents) != prior.effective_ids
    ):
        return False
    if any(d.source.kind != "VENDOR_CONTRIBUTION" for d in prior.documents):
        return False
    represented = set()
    for claim in prior.claims:
        matches = [
            (d.source.version_id, p)
            for d in prior.documents
            for p in d.points
            if p.quotation == claim.quotes and set(p.labels) <= set(claim.labels)
        ]
        if len(matches) != 1:
            return False
        version, point = matches[0]
        if point.category != "proposal" or point.proposal_heading:
            return False
        represented.add(version)
    return represented == set(prior.effective_ids)


def _prior_subject(prior: Reading) -> SearchFacet | None:
    f = prior.focus
    if f.target == "submissions" and f.origin in {"explicit", "continued"} and len(f.facets) == 1:
        return f.facets[0]
    # A general comparison can already be a comparison of proposals. It
    # supplies a previous topic only, never signatures or new evidence.
    if (
        f.target is None
        and f.origin == "explicit"
        and f.purpose == "compare"
        and f.topic
        and f.terms == (f.topic,)
        and not f.refinements
        and not f.amount_terms
        and not f.category
        and not f.aspects
        and not f.facets
        and not prior.choice
        and prior.effective_ids == prior.request.version_ids
        and cited_proposals(prior)
    ):
        return SearchFacet(name=f.topic, alternatives=f.terms)
    return None


def short_topic(
    request: ReadRequest, prior: Reading | None, aliases: dict[str, tuple[str, ...]]
) -> str | None:
    """A possible new term, before the checked author group is resolved."""
    if (
        not prior
        or len(prior.effective_ids) < 2
        or prior.request.version_ids != request.version_ids
        or prior.request.header_checks != request.header_checks
        or _UNSUPPORTED.search(request.question)
    ):
        return None
    term = followup_term(request.question)
    if not term or _criteria(term, aliases):
        return None
    previous = _prior_subject(prior)
    if (
        not previous
        or pattern(previous.alternatives).search(term)
        or any(term in s for s in previous.alternatives)
    ):
        return None
    return term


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


def _requested_facet(term: str, aliases: dict[str, tuple[str, ...]]) -> SearchFacet:
    # An existing vocabulary entry may expand only the entire requested facet.
    # When in doubt, keep the text the user can inspect and search for.
    candidates = [f for f in _criteria(term, aliases) if pattern(f.alternatives).fullmatch(term)]
    if len(candidates) == 1:
        return candidates[0]
    return SearchFacet(name=term, alternatives=(term,))


def proposal_focus(
    request: ReadRequest,
    initial: ReadingFocus,
    prior: Reading | None,
    turn: UUID,
    aliases: dict[str, tuple[str, ...]],
    *,
    subject: tuple[str, ...] = (),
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
    if subject and not initial.refinements:
        requested = tuple(_requested_facet(t, aliases) for t in subject)
        first = requested[0]
        return ReadingFocus(
            topic=first.name,
            terms=first.alternatives,
            origin="explicit",
            turn_id=turn,
            purpose="compare",
            target="submissions",
            refinements=tuple(f.name for f in requested[1:]),
            facets=requested,
        )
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


def matching_proposals(d: Document, focus: ReadingFocus) -> list[Item]:
    """All eligible authored proposals before ranking or limiting the short answer."""
    tests = tuple(pattern(x.alternatives) for x in focus.facets)
    return [p for p in statements(d) if p.kind == "proposal" and _support(p, tests)]


def declared_item(doc: Document, focus: ReadingFocus) -> Item | None:
    """An empty side may contribute one separately proved recommendation."""
    if focus.origin != "explicit" or focus.purpose != "compare" or not focus.facets:
        return None
    tests = tuple(pattern(x.alternatives) for x in focus.facets)
    found = None
    for row in doc.units:
        if not 8 <= len(row.text.strip()) <= 1250:
            continue
        action = declared_action(doc, row)
        if not action or not all(t.search(action) for t in tests):
            continue
        if found:
            return None
        found = Item(
            "proposal", row, qualifiers=_status(row.text), topics=topic_labels(row.text), signal=True
        )
    return found


def proposal_point(d: Document, item: Item, cite: Callable[[Unit], str]) -> ReadPoint:
    """Keep the same verified title, optional heading and full recommendation in either view."""
    titles = [
        u
        for u in d.units[:12]
        if u.eligible and not u.boundary and not u.table and _TITLE.fullmatch(u.text.strip())
    ]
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
    return ReadPoint(
        category=item.kind,
        summary=describe(item),
        qualifications=item.qualifiers,
        topics=item.topics,
        labels=(*labels, *continuation),
        continuation=continuation,
        marker=parent.marker,
    )


def heading_proposal(d: Document, focus: ReadingFocus) -> tuple[Item, SectionOwner] | None:
    """One unambiguous recommendation under the requested heading.

    The heading describes the section, not a missing predicate. Never look up
    multiple facets, a guessed common subject or a synonym of the user's term.
    The caller already checked the signature and exhausted direct matches.
    """
    if (
        focus.target != "submissions"
        or focus.origin not in {"explicit", "continued"}
        or len(focus.facets) != 1
        or focus.topic != focus.facets[0].name
        or focus.topic not in focus.facets[0].alternatives
        or d.source.format != "DOCX"
        or d.source.kind != "VENDOR_CONTRIBUTION"
    ):
        return None
    signature = _signature(d)
    if not signature:
        return None
    literal = pattern((focus.topic,))
    if not any(u.eligible and not u.table and literal.search(u.text) for u in d.units):
        return None
    items = [p for p in statements(d, keep_repeats=True) if p.kind == "proposal"]
    owners = section_owners(d, {u.block_id for p in items for u in (p.body, *p.details)})
    selected = None
    for p in items:
        owner = owners.get(p.body.block_id)
        if not owner or not literal.search(owner.heading.text):
            continue
        if (
            owner.heading.pos <= signature.pos
            or selected
            or any(owners.get(x.block_id) != owner for x in p.details)
        ):
            return None
        selected = p, owner
    return selected


def opening_proposal(d: Document, subject: str | None) -> tuple[Item, SectionOwner] | None:
    """Find the proposal immediately after one exact title, not a topical inference."""
    if not subject or d.source.kind != "VENDOR_CONTRIBUTION" or d.source.format != "DOCX":
        return None
    title = subject.strip().casefold()
    heads = [u for u in d.units if u.text.strip().casefold() == title]
    if len(heads) != 1:
        return None
    heading = heads[0]
    author = _signature(d)
    if not author or author.pos >= heading.pos or not heading.eligible or heading.table or heading.boundary:
        return None
    items = [p for p in statements(d, keep_repeats=True) if p.kind == "proposal"]
    lead = next((item for item in items if item.body.pos == heading.pos + 1), None)
    if not lead or sum(_surface(other) == _surface(lead) for other in items) != 1:
        return None
    owner = opening_owner(d, heading, (lead.body, *lead.details))
    return (lead, owner) if owner else None


def opening_focus(focus: ReadingFocus) -> bool:
    return (
        focus.target == "submissions"
        and focus.origin == "explicit"
        and len(focus.facets) == 1
        and focus.topic == focus.facets[0].name
        and focus.topic in focus.facets[0].alternatives
    )


def heading_point(
    match: tuple[Item, SectionOwner], cite: Callable[[Unit], str], *, opening: bool = False
) -> ReadPoint:
    item, owner = match
    label = cite(owner.heading)
    body = cite(item.body)
    rest = tuple(cite(k) for k in item.details)
    return ReadPoint(
        category="proposal",
        labels=(label, body, *rest),
        summary=describe(item),
        continuation=rest,
        marker=item.body.marker,
        qualifications=item.qualifiers,
        topics=item.topics,
        proposal_heading=ProposalHeading(
            label=label,
            level=owner.level,
            styles_sha256=owner.styles_sha256,
            revision="word-opening-v1" if opening else "word-outline-v1",
        ),
    )


def build_submissions(
    docs: tuple[Document, ...],
    focus: ReadingFocus,
    *,
    headings: bool = False,
    retain_empty: bool = False,
    openings: bool = False,
    declarations: bool = False,
) -> BriefPlan | None:
    if (
        not docs
        or focus.target != "submissions"
        or not focus.facets
        or any(d.source.kind != "VENDOR_CONTRIBUTION" for d in docs)
    ):
        return None
    pools = []
    signatures = []
    for d in docs:
        author = _signature(d)
        if not author:
            return None
        signatures.append(author)
        pools.append(matching_proposals(d, focus))
    shared = _common(pools, focus.facets)
    wanted: dict[tuple[UUID, int], str] = {}
    sides = []
    for d, group, author in zip(docs, pools, signatures, strict=True):

        def cite(u: Unit, v: UUID = d.source.version_id) -> str:
            return wanted.setdefault((v, u.pos), f"E{len(wanted) + 1}")

        byline = cite(author)
        points = [proposal_point(d, item, cite) for item in _ranked(group, shared)[:3]]
        s = d.source.model_copy(
            update={"label": d.source.publisher, "identity": byline, "matched": len(group)}
        )
        sides.append(
            SourceBrief(source=s, points=tuple(points), found=(("proposal", len(group)),) if group else ())
        )
    # Allocate the new labels last. Direct quotes and signatures on all sides
    # retain their exact numbering even when the first column was empty.
    extended = False
    if headings:
        for i, (d, group) in enumerate(zip(docs, pools, strict=True)):
            if group:
                continue
            match = heading_proposal(d, focus)
            if match:

                def extra(u: Unit, version: UUID = d.source.version_id) -> str:
                    return wanted.setdefault((version, u.pos), f"E{len(wanted) + 1}")

                sides[i] = sides[i].model_copy(update={"points": (heading_point(match, extra),)})
                extended = True

    # Reconstruct previously committed word-opening-v1 receipts only. New
    # requests can consult the title via find, independently of the answer.
    opened = False
    if headings and openings and len(docs) > 1 and opening_focus(focus):
        for i, (d, group) in enumerate(zip(docs, pools, strict=True)):
            side = sides[i]
            if not group and side.points:
                continue
            supplement = opening_proposal(d, focus.topic)
            if not supplement or any(p.body.pos == supplement[0].body.pos for p in group):
                continue

            def locate(u: Unit, v: UUID = d.source.version_id) -> str:
                return wanted.setdefault((v, u.pos), f"E{len(wanted) + 1}")

            point = heading_point(supplement, locate, opening=True)
            sides[i] = side.model_copy(update={"points": (*side.points, point)})
            opened = True
    # Bind after all ordinary positions. Even an empty first source must
    # not renumber the other sources when it acquires a new statement.
    linked = False
    if declarations and len(docs) > 1:
        for i, (d, side) in enumerate(zip(docs, sides, strict=True)):
            if side.points or not side.source.publisher or not (item := declared_item(d, focus)):
                continue

            def append_link(u: Unit, v: UUID = d.source.version_id) -> str:
                return wanted.setdefault((v, u.pos), f"E{len(wanted) + 1}")

            sides[i] = SourceBrief(
                source=side.source.model_copy(update={"matched": 1}),
                points=(proposal_point(d, item, append_link),),
                declaration="authored-list-1",
                found=(("proposal", 1),),
            )
            linked = True
    empty = not any(pools) and not (extended or opened or linked)
    within_subject = focus.origin == "continued" and len(focus.facets) > 1
    if empty and not (retain_empty and len(docs) > 1 and (focus.origin == "explicit" or within_subject)):
        return None
    axis = " · ".join(k.name for k in focus.facets)
    title = axis + (" · 各方建议" if len(sides) > 1 else " · 提案原文")
    guidance = "所列建议来自署名方，不能据此认定已被会议采纳或写入标准。"
    if shared:
        guidance = f"各方都提到了{shared}。以下按原文并列，不推断方案优劣。" + guidance
    if not all(d.points for d in sides):
        guidance = "部分材料中未定位到同时满足所问条件的明确提案。" + guidance
    if extended:
        guidance = "标为“该节下的提议”的条目，所问主题见小节标题。建议正文单独列出。" + guidance
    if opened:
        guidance = "同名小节的首条原文按标题位置补充，正文未直接提到检索词，需结合上下文判断。" + guidance
    suggestions: tuple[str, ...] = ("会上采纳了吗？",)
    if empty:
        # A signature is evidence of authorship only. Preserve all required
        # terms for the follow-up reader, without offering an adoption check.
        guidance = (
            "按上面的检索词，没有在同一条建议及其从属条件中找到全部所问内容。"
            "署名仅用于核对来源。可打开各份原文查找其他表述，不能据此判断各方立场。"
        )
        suggestions = ()
    if focus.origin == "matched":
        title = f"{axis} · 共同议题举例"
        guidance = "按各方都明确提到的议题并列，不能据此判断优劣或认定已获采纳。"
        if shared:
            suggestions = (f"那{shared}方面呢？", *suggestions)
    return BriefPlan(title, guidance, tuple(sides), suggestions, wanted)


def _separate_subject(docs: tuple[Document, ...], previous: SearchFacet, term: str) -> bool:
    """A shared new subject requires a direct lead in each signed source.

    If a matching recommendation also names the former subject, preserve
    both conditions. Neither a heading nor an observation is sufficient.
    """
    authors = {(d.source.publisher or "").strip().casefold() for d in docs}
    if "" in authors or len(authors) != len(docs):
        return False
    old = pattern(previous.alternatives)
    new = pattern((term,))
    for d in docs:
        seen = False
        for item in statements(d):
            if item.kind != "proposal" or not new.search(_surface(item)):
                continue
            text = item.body.text.strip()
            mark = _MARK.match(text)
            lead = text[mark.end() :].lstrip() if mark else text
            if not new.match(lead) or old.search(_surface(item)):
                return False
            seen = True
        if not seen:
            return False
    return True


def _followup_focus(
    docs: tuple[Document, ...], prior: Reading, term: str, turn: UUID, *, require_new: bool = False
) -> ReadingFocus | None:
    old = _prior_subject(prior)
    if old is None:
        return None
    new = SearchFacet(name=term, alternatives=(term,))
    switch = _separate_subject(docs, old, term)
    # No new authority from an uncertain request or a generic comparison.
    # Require an independent, literal subject in every checked byline.
    if (require_new or prior.focus.target is None) and not switch:
        return None
    return ReadingFocus(
        topic=term if switch else prior.focus.topic,
        terms=new.alternatives if switch else prior.focus.terms,
        origin="explicit" if switch else "continued",
        turn_id=turn if switch else prior.focus.turn_id,
        purpose="compare",
        target="submissions",
        facets=(new,) if switch else (old, new),
        refinements=() if switch else (term,),
    )


def proposal_plan(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    initial: ReadingFocus,
    aliases: dict[str, tuple[str, ...]],
    *,
    contrast: bool = False,
    headings: bool = False,
    explicit_proposals: bool = False,
    declarations: bool = False,
    original_request: ReadRequest | None = None,
) -> tuple[ReadingFocus, BriefPlan] | None:
    if not docs or not all(d.source.kind == "VENDOR_CONTRIBUTION" for d in docs):
        return None
    subject = (
        proposal_subject(request.question) if explicit_proposals and len(docs) > 1 and not contrast else ()
    )
    raw = original_request or request
    if (
        explicit_proposals
        and prior
        and not contrast
        and not subject
        and (
            (initial.origin == "continued" and initial.purpose == "find")
            or (initial.origin == "none" and initial.purpose == "clarify" and not initial.terms)
        )
        and not initial.refinements
        and not initial.category
        and raw.question == request.question
        and request.version_ids == prior.effective_ids == tuple(d.source.version_id for d in docs)
        and (term := short_topic(raw, prior, aliases))
    ):
        focus = _followup_focus(docs, prior, term, turn, require_new=initial.purpose == "clarify")
        if focus and (plan := build_submissions(docs, focus, retain_empty=True)):
            return focus, plan
    f = (
        common_focus(docs, turn)
        if contrast
        else proposal_focus(request, initial, prior, turn, aliases, subject=subject)
    )
    if f and (
        plan := build_submissions(
            docs,
            f,
            headings=headings,
            retain_empty=bool(subject),
            declarations=declarations and bool(subject),
        )
    ):
        return f, plan
    return None


def detailed_proposals(focus: ReadingFocus, docs: tuple[SourceBrief, ...]) -> bool:
    """Publish positions for an explicit comparison or its checked refinement.

    A source has at most three positions in the short answer. Detailed
    evidence search is independent and must not change the saved claim set.
    """
    return (
        focus.target == "submissions"
        and focus.purpose == "compare"
        and len(docs) > 1
        and bool(focus.facets)
        and (
            focus.origin == "explicit"
            or (
                focus.origin == "continued"
                and focus.turn_id is not None
                and focus.facets[0].name == focus.topic
                and focus.facets[0].alternatives == focus.terms
                and bool(focus.refinements)
                and tuple(f.name for f in focus.facets[1:]) == focus.refinements
            )
        )
        and all(
            d.source.kind == "VENDOR_CONTRIBUTION"
            and d.source.identity
            and len(d.points) <= 3
            and all(p.category == "proposal" and not p.proposal_heading for p in d.points)
            for d in docs
        )
        and any(len(d.points) > 1 for d in docs)
    )


def proposal_claims(b: Reading) -> tuple[ReadClaim, ...]:
    claims = []
    for d in b.documents:
        direct = [p for p in d.points if not p.proposal_heading]
        if b.revision == "signed-brief-2":
            claims.extend(_claim(b, d, p) for p in direct)
        elif direct:
            claims.append(_claim(b, d, direct[0]))
            if b.focus.origin == "continued" and len(b.documents) > 1:
                initial = set(re.findall(r"\w+", direct[0].summary))
                if other := next(
                    (p for p in direct[1:] if set(re.findall(r"\w+", p.summary)) != initial), None
                ):
                    claims.append(_claim(b, d, other))
        for point in d.points:
            if not point.proposal_heading:
                continue
            if not d.source.identity:
                raise ValueError("reading_submission_identity_missing")
            title = "同名小节的首条原文" if point.proposal_heading.is_opening else "该节下的提议"
            claims.append(
                ReadClaim(
                    text=d.source.label + " · " + title,
                    labels=(d.source.identity, *point.labels),
                    quotes=point.quotation,
                )
            )
        if not d.points and d.source.identity:
            claims.append(
                ReadClaim(
                    text=d.source.label + " · 未定位到符合全部条件的明确建议。", labels=(d.source.identity,)
                )
            )
    return tuple(claims)
