"""Read author-labelled procedure steps and conditional changes in place.

Headers have to bind their own clauses. A matching word elsewhere cannot
supply an exception, a denominator or the authority of a recommendation.
"""

from __future__ import annotations

import re

from .guide_papers import contains
from .guide_units import Guide, Paragraph, Pick, Rows, consecutive, excerpt

_STEP = re.compile(r"^\*\*([^*:\n]{1,80}?)\.?\*\*\s+\S")
_DECIDE = re.compile(r"共识|决策|做决定|作决定|如何决定|decision|consensus", re.I)
_VOTE = re.compile(r"投票|表决|计票|得票|\b(?:voting|votes?|ballots?)\b", re.I)
_QUORUM = re.compile(r"法定人数|出席|quorum", re.I)
_THRESHOLD = re.compile(r"多数|[多得]票|majority|plurality|threshold|supermajority|percent|\d\s*%", re.I)
_CHANGE = re.compile(r"^(?:#+\s*)?(major|minor|breaking|non-breaking)\s+change\s*[:：]\s*(.+)$", re.I)
_ADD = re.compile(r"添加|新增|增加|加上|加个|加入|\badd(?:ing)?\b", re.I)
_ALREADY = re.compile(r"已有|已经有|原(?:先|来)有|存在|already|existing", re.I)
_PRIVATE = re.compile(r"私有|\bprivate\b", re.I)
_EMPTY = re.compile(
    r"\b(?:no (?:existing )?private \w+|all (?:current |existing )?\w+ (?:are |were )?public)\b", re.I
)
_PRESENT = re.compile(r"\b(?:one|some|at least one|another|an? private \w+) (?:already )?exists?\b", re.I)
_TYPES = (
    ("字段", "field"),
    ("方法", "method"),
    ("成员", "member"),
    ("参数", "parameter"),
    ("属性", "property"),
    ("接口", "interface"),
)
_NEGATION = re.compile(
    r"没有|不含|并非|不存在|不再|不新增|未有|删除|移除|\b(?:without|no|not|never|remove|delete)\b", re.I
)


def _procedure(rows: Rows, voting: bool, carry: bool) -> Guide | None:
    # Keep the whole labelled step, including qualifications after the number.
    groups: dict[int, list[tuple[str, Paragraph]]] = {}
    for r in rows:
        if not r.heading and r.section is not None and (m := _STEP.match(r.clean)):
            groups.setdefault(r.section, []).append((m[1], r))
    options = []
    for steps in groups.values():
        topics = (_VOTE, _QUORUM) if voting else (_DECIDE, _VOTE)
        a, b = ([r for name, r in steps if query.search(name)] for query in topics)
        if len(a) != 1 or len(b) != 1 or not b[0].follows(a[0]):
            continue
        if voting and not all(_THRESHOLD.search(r.clean) for r in (a[0], b[0])):
            continue
        if not voting and not _DECIDE.search(b[0].clean):
            continue
        options.append((a[0], b[0]))
    if len(options) != 1:
        return None
    first, second = options[0]
    if voting:
        return Guide(
            "表决怎样才算通过",
            "先看哪种票进入结果，再核对到会要求。成员在一段时间内的参与要求需要另看。",
            ((excerpt("决定结果的计票规则", first), excerpt("法定人数与参与要求", second)),),
            "find",
            continued=carry,
        )
    return Guide(
        "从讨论到形成决定",
        "先看共识如何形成，再看谁可以提请表决、通过前还需要什么手续。",
        ((excerpt("讨论与共识", first), excerpt("发起表决的条件与程序", second)),),
        suggestions=("投票时怎样才算通过？",),
    )


def _changes(rows: Rows, question: str, previous: str | None) -> Guide | None:
    """Offer distinct cases, leaving the user's unspecified precondition open."""
    if _NEGATION.search(question):
        return None
    carry = bool(
        previous and not _ADD.search(question) and _ALREADY.search(question) and _PRIVATE.search(question)
    )
    basis = previous if carry else question
    if not basis or not _ADD.search(basis) or not re.search(r"兼容|破坏|打破|breaking|compatib", basis, re.I):
        return None
    if _NEGATION.search(basis):
        return None
    nouns = [(zh, en) for zh, en in _TYPES if zh in basis or re.search(rf"\b{en}s?\b", basis, re.I)]
    if len(nouns) != 1 or any(z in question and z != nouns[0][0] for z, _ in _TYPES):
        return None
    noun, en = nouns[0]
    existing = bool(_ALREADY.search(question) and _PRIVATE.search(question))
    if _PRIVATE.search(question) and not existing:
        return None
    items = []
    for i, heading in enumerate(rows):
        if not heading.heading or not (m := _CHANGE.match(heading.clean)):
            continue
        condition = m[2]
        if not _ADD.search(condition) or not re.search(rf"\b{en}s?\b", condition, re.I):
            continue
        if existing:
            if not _PRESENT.search(condition) or not _PRIVATE.search(condition) or _EMPTY.search(condition):
                continue
        elif not _EMPTY.search(condition) or _PRESENT.search(condition):
            continue
        body = []
        for j in range(i + 1, len(rows)):
            if rows[j].heading:
                break
            body.append(rows[j])
        if not body or len(body) > 4 or not consecutive((heading, *body)):
            return None
        items.append((heading, m[1], tuple(body)))
    if not 1 <= len(items) <= 3 or not consecutive(
        tuple(r for head, _, body in items for r in (head, *body))
    ):
        return None
    points = []
    for h, severity, body in items:
        start = h.text.find(severity)
        if start < 0:
            return None
        points.append(excerpt("文档分类和前提", h, start, kind="finding"))
        points.append(Pick("理由和适用边界", body, "observation"))
    if existing:
        title = f"已有私有{noun}时，按新增内容区分"
        scope = f"以下只覆盖标题明确列出的变更。请核对变更前后的私有{noun}条件和正文里的例外。"
    else:
        title = f"新增{noun}时，先检查原有{noun}是否全公开"
        scope = f"下面是原来没有私有{noun}时的情形。外层对象公开不代表其中每个{noun}都公开。"
    return Guide(title, scope + " 这里按所选文档的分类解读。", (tuple(points),), "find", continued=carry)


def procedure(rows: Rows, question: str, names: tuple[str, ...], *, previous: str | None) -> Guide | None:
    if names and not all(any(contains(r.clean, n) for r in rows[:10]) for n in names):
        return None
    if _VOTE.search(question) or _QUORUM.search(question):
        return _procedure(rows, True, bool(previous and _DECIDE.search(previous)))
    if _DECIDE.search(question):
        return _procedure(rows, False, False)
    return _changes(rows, question, previous)
