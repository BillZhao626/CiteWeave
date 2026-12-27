"""A test value can be compared with a source limit without translating a rule.

The two sides of the exception must repeat the same beneficiary and action.
Nothing here establishes that the reader is in that group, that a proposal
was adopted, or that a neighbouring note creates a different exception.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .bounds import _SIGNS, Bound, _parse, ask, paired, relation
from .clauses import restatement
from .contract import ConditionCheck, Excerpt, QuoteMark, Reading, ReadingFocus, ReadRequest
from .focus import _QUANTITY, clause_matches, pattern

if TYPE_CHECKING:
    from .compose import BriefPlan
    from .sources import Document


# Extract one affirmative, parallel rule. Reject compound or negative
# restatements instead of constructing a rule from bag-of-words overlap.
_NOT_SIMPLE = re.compile(
    r"\b(?:not|never|unless|either|or|only if|excluding|however|except|approximately|about|nearly|between|roughly)\b|"
    r"并非|无需|并不|不是|不得|或者|除非|大约|约为|左右|[;；。!?！？±~～]|(?<!\d)[.,，](?!\d)",
    re.I,
)
_EN = re.compile(r"(?P<action>[A-Za-z0-9][\w /-]{0,90}?)\s+is\s+optional\s+for\s+(?P<scope>.{2,280})", re.I)
_ZH = re.compile(r"(?P<scope>.{2,180}?)可选(?:择)?(?P<action>[^，。：,;；]{1,48})")
_FEATURES = (
    r"最大|最高|\bmax(?:imum)?\b",
    r"最低|最小|\bmin(?:imum)?\b",
    r"平均|均值|\b(?:mean|average)\b",
    r"合计|累计|总计|总量|\b(?:total|combined|aggregate)\b",
    r"中位|\bmedian\b",
    r"每人|\bper person\b",
    r"单次|每次|\bper visit\b",
    r"每天|每日|\bdaily\b",
    r"每月|\bmonthly\b",
)
_MODIFIERS = tuple(re.compile(v, re.I) for v in _FEATURES)


@dataclass(frozen=True)
class Witness:
    limit: Bound
    action: QuoteMark
    scope: QuoteMark


def _repeat(left: str, match: re.Match, english: bool) -> bool:
    subject, action = match["scope"].strip(), match["action"].strip()
    if not action or not subject or _NOT_SIMPLE.search(subject) or _NOT_SIMPLE.search(action):
        return False
    # A second numeral can have a unit outside the parser's lexicon.
    # Never ignore it merely because the first measurement parsed.
    if re.search(r"(?<![A-Za-z0-9])\d", _QUANTITY.sub("", subject)):
        return False
    # Compare identifiers and quantity symbols exactly, including case.
    if english:
        rule = re.fullmatch(
            r"(?i:(?:supporting\s+)?)"
            + re.escape(action)
            + r"(?i:\s+is\s+mandatory(?:\s+(?:with|for)\s+[^,;]{1,96})?\s*,?\s*except\s+(?:for\s+)?)"
            + re.escape(subject),
            left,
        )
    else:
        rule = re.fullmatch(
            r"(?:[^，。：；]{1,14}：)?"
            + re.escape(action)
            + r"(?:是|为)?强制(?:要求|的)?[，,]\s*除"
            + re.escape(subject)
            + r"(?:之)?外",
            left,
        )
    return bool(rule)


def witness(text: str, label: str) -> Witness | None:
    if len(text) > 1024 or not (pair := restatement(text)) or not (limit := paired(pair)):
        return None
    left, right = (s.strip().rstrip(".。") for s in pair)
    if (
        not right
        or len(str(limit.number)) > 24
        or re.search(
            r"\b(?:not|never|no longer|unless|but|depending|alternatively|except if)\b|并非|不是|并不|尚未|不再|但|非强制|不强制",
            left,
            re.I,
        )
        or re.search(
            r"\b(?:if|unless|or|except|until|plus|provided|whenever|whereas)\b|除非|否则|同时|只有|只要|至少.*(?:不超过|至多)",
            right,
            re.I,
        )
    ):
        return None
    match = _EN.fullmatch(right) or _ZH.fullmatch(right)
    if not match or not _repeat(left, match, match.re is _EN):
        return None
    pos = text.rfind(right)
    if pos < 0:
        return None

    def mark(name: str) -> QuoteMark:
        return QuoteMark(label=label, start=pos + match.start(name), end=pos + match.end(name))

    return Witness(limit, mark("action"), mark("scope"))


def _term_pairs(
    question: str, group: str, aliases: Mapping[str, tuple[str, ...]]
) -> tuple[tuple[str, str], ...] | None:
    matches = []
    for term in sorted(aliases):
        if not term or not pattern((term,)).search(question):
            continue
        value = pattern((term, *aliases[term])).search(group)
        if not value or len(matches) >= 6:
            return None
        matches.append((term, value[0]))
    return tuple(matches)


def _followup(q: str) -> str:
    # "What about" introduces a follow-up. Bare "about" is approximate.
    return re.sub(r"^\s*(?:what|how)\s+about\s+", "", q, flags=re.I)


def _covers(
    question: str, group: str, value: Bound, focus: tuple[str, ...], matches: tuple[tuple[str, str], ...]
) -> bool:
    # Inspect the whole question. Discarding everything before the last
    # comma, or everything after the number, silently changes the subject.
    if any(m.search(question) and not m.search(group) for m in _MODIFIERS):
        return False
    question = _followup(question)
    if not ask(question, focus, group, discovery=True):
        return False
    if re.search(
        r"(?i)大概|可能|多(?:出|了)|上下浮动|差值|相差|超过了多少|多长|加上|减去|翻倍|更换|改成|换成|不是|[+*/×÷]|(?:\band\b|\bor\b|\binstead\b)",
        question,
    ):
        return False
    number = _QUANTITY.search(question)
    assert number
    before = question[: number.start()]
    after = question[number.end() :].strip(" ?？.。，,！!")
    # Descriptions outside an attested metric are never interpreted as
    # an eligible person, institution, device or version.
    if after and not re.fullmatch(
        r"(?:及以上|及以下|以内|或更少|或更多)?(?:呢|吗|了呢|还(?:能|会|是)?(?:适用|符合)(?:这个|该|这条)?(?:例外|条件)?吗?)?",
        after,
    ):
        if not (matches and re.fullmatch(r"的[\u4e00-\u9fff]{1,8}呢", after)):
            return False

    # Removing an already parsed operator is safe, interpreting any
    # unrecognised noun as a universal wildcard is not.
    if value.sign in _SIGNS:
        before = re.sub("(?:" + _SIGNS[value.sign] + r")\s*$", "", before, flags=re.I)
    for term, _ in matches:
        before = pattern((term,)).sub(" ", before)
    for term in focus:
        if not _QUANTITY.fullmatch(term) and clause_matches(term, group):
            before = before.replace(term, " ")
    for modifier in _MODIFIERS:
        before = modifier.sub(" ", before)
    rest = re.sub(
        r"如果|假如|要是|那么|那|只有|请问|刚好|正好|恰好|我说的|具体|what\s+if|[\s，,：:]",
        "",
        before,
        flags=re.I,
    )
    return not rest or (len(rest) >= 2 and rest in group)


def _message(outcome: str, value: Bound, limit: Bound) -> str:
    test = value.text()
    target = limit.text()
    if outcome == "unit":
        return "问题和原文中的单位写法不同。未换算，不能直接比较。"
    if outcome == "unresolved":
        return "这段只说明下列对象和指标。无法确认你问的情形适用这条例外。"
    if outcome == "inside":
        return f"按原文限定的指标，{test}符合“{target}”。还需满足原文列出的对象和范围。"
    if outcome == "outside":
        return f"{test}不符合“{target}”，不能依据这条例外按可选处理。"
    if value.number == limit.number and value.sign in ("≥", "≤") and limit.sign in ("≥", "≤"):
        other = "超过" if limit.sign == "≤" else "低于"
        edge = f"{limit.number}{limit.unit}"
        return f"正好{edge}满足数值条件，{other}{edge}则不满足。还需核对适用对象。"
    return f"“{test}”包含符合和不符合“{target}”的情况，需要具体数值。"


def assess(
    b: Reading, excerpts: tuple[Excerpt, ...], aliases: Mapping[str, tuple[str, ...]]
) -> ConditionCheck | None:
    """The usual authorized quote and whole-claim checks remain in force."""

    f = b.focus
    if (
        f.purpose != "find"
        or f.origin != "continued"
        or f.category
        or f.target
        or not f.turn_id
        or not b.request.context_id
        or b.calculation
        or b.schedule
        or len(b.claims) != 1
    ):
        return None
    points = [(d, p) for d in b.documents for p in d.points]
    if len(points) != 1:
        return None
    doc, point = points[0]
    if (
        point.category != "decision"
        or "清单未完整解析" in point.qualifications
        or not point.continuation
        or not set(point.labels) <= set(b.claims[0].labels)
    ):
        return None
    label = point.continuation[0]
    if not any(r.label == label and r.version_id == doc.source.version_id for r in b.references):
        return None
    original = next((e.text for e in excerpts if e.label == label), None)
    return _comparison(original, label, b.request.question, f, aliases)


def _comparison(
    original: str | None,
    label: str,
    q: str,
    f: ReadingFocus,
    aliases: Mapping[str, tuple[str, ...]],
) -> ConditionCheck | None:
    rule = witness(original, label) if original else None
    parsed = _parse(_followup(q))
    if not rule or not original or not parsed or len(str(parsed[0].number)) > 24:
        return None
    value = parsed[0]
    terms = tuple(k for k in f.refinements if _QUANTITY.fullmatch(k))
    if len(terms) != 1 or not clause_matches(terms[0], q):
        return None
    group = original[rule.scope.start : rule.scope.end]
    answer = relation(value, rule.limit)
    if not answer:
        return None
    hints = _term_pairs(q, group, aliases)
    if value.unit != rule.limit.unit:
        answer = "unit"
    elif not _covers(q, group, value, f.refinements, hints or ()):
        # Even without library aliases the unexplained words are visible.
        # Persist only this reproducible warning, never a partial mapping.
        answer = "unresolved"
    elif hints is None:
        # An alias conflict alone cannot be replayed from the source.
        return None
    return ConditionCheck(
        scope=rule.scope,
        action=rule.action,
        asked=value.text(),
        limit=rule.limit.text(),
        outcome=answer,
        terms=hints or (),
        explanation=_message(answer, value, rule.limit),
    )


def recover_condition(
    docs: tuple[Document, ...],
    request: ReadRequest,
    prior: Reading | None,
    routed: ReadingFocus,
    bound: ReadingFocus,
    plan: BriefPlan,
    aliases: Mapping[str, tuple[str, ...]],
    *,
    verify_exact: bool = False,
) -> BriefPlan | None:
    """A generic prose lookup can miss a reader's hypothetical test value.

    Only a miss permits a second search. An exact original group can
    receive the same checks without selecting different passages.
    Keep the original binding for changed subjects, quotes and other targets.
    """
    from .compose import compose
    from .revisit import linked_clauses

    if (
        len(docs) != 1
        or (plan.wanted and not verify_exact)
        or plan.excluded
        or not prior
        or not routed.turn_id
        or prior.focus.turn_id != routed.turn_id
        or routed.target
        or bound != routed.model_copy(update={"target": "passage"})
    ):
        return None
    groups = linked_clauses(prior, request, routed, single=True)
    if len(groups) != 1:
        return None
    doc = docs[0]
    candidate = (
        plan if plan.wanted else compose(docs, routed, "", question=request.question, eligible_clauses=groups)
    )
    points = [p for d in candidate.documents for p in d.points]
    if len(points) != 1:
        return None
    point = points[0]
    if point.category != "decision" or not point.continuation or "清单未完整解析" in point.qualifications:
        return None
    positions = {label: pos for (vid, pos), label in candidate.wanted.items() if vid == doc.source.version_id}
    if (doc.source.version_id, tuple(positions[k] for k in point.quotation)) not in groups:
        return None
    label = point.continuation[0]
    original = doc.units[positions[label]].text
    if not _comparison(original, label, request.question, routed, aliases):
        return None
    return candidate


def verify_condition(b: Reading, excerpts: tuple[Excerpt, ...]) -> None:
    stored = b.condition_check
    if not stored:
        return
    aliases = {term: (alias,) for term, alias in stored.terms}
    if stored != assess(b, excerpts, aliases):
        raise ValueError("reading_condition_invalid")


def linked(prior: Reading | None, current: Reading) -> bool:
    """The semantic parent may be a specific answer; its topic can be older."""
    from .revisit import linked_clauses

    if (
        not prior
        or prior.focus.turn_id != current.focus.turn_id
        or current.request.version_ids != current.effective_ids
        or current.kb_id != prior.kb_id
        or current.thread_id != prior.thread_id
    ):
        return False
    groups = linked_clauses(prior, current.request, current.focus, single=True)
    cited = {r.label: r.ordinal for r in current.references}
    points = [(d.source.version_id, p.quotation) for d in current.documents for p in d.points]
    if len(points) != 1:
        return False
    version, labels = points[0]
    return (version, tuple(cited[k] for k in labels)) in groups
