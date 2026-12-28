"""Compare a submission and the corresponding meeting record in one reading."""

from __future__ import annotations

import re

from .contract import Reading, ReadRequest
from .focus import _QUOTED, _UNSUPPORTED, pattern
from .guide_decisions import _CODE, Report, _report
from .guide_origins import opening
from .guide_register import Register, Submission, register, submission, treatment
from .guide_scopes import Paper
from .guide_units import Guide, excerpt, paragraphs
from .sources import Document
from .submission_argument import argument

_ASK = re.compile(
    r"会里|会上|会议|采纳|通过|提案|建议|方案|同意|选定|决定|定了|达成|"
    r"\b(?:adopted|approved|propos\w*|meeting|decision|agreed)\b",
    re.I,
)
_FOLLOW = re.compile(
    r"为何|为什么|原因|理由|依据|解决|原文|确认|前提|条件|下次|哪一|哪边|例外|照做|算哪|"
    r"\b(?:why|reason|source|exception|next|confirm|scope)\b",
    re.I,
)
_BAD = re.compile(
    r"不要|排除|忽略|假如|假设|如果|撤回|取消|上次|另一版|上个|上一场|现行|标准|规范|"
    r"表格|第\s*\d+\s*[页行表段]|谁反对|谁支持|谁最|ignore|instead|what if|previous|withdraw",
    re.I,
)
_CHANGE = re.compile(r"(?:换成|换了|改选|选错|重选|换报告|切到|switch|replace)", re.I)
_ONLY = re.compile(r"(?:仅|只)(?:看|读|选|查)|\bonly\b", re.I)


_SUPPLEMENT = re.compile(
    r"(?:(?:我?(?:说|问|指)的(?:是)?|应该是|更正为|改为|I (?:meant|mean))\s*)?"
    r"(?P<value>[+\-−]?\s*\d+(?:\.\d+)?\s*[a-z\u3400-\u9fff]{1,16}"
    r"|[a-z\u3400-\u9fff][\w.-]*(?: [\w.-]+){0,7})[。.]?",
    re.I,
)


def supplement(request: ReadRequest, previous: Reading | None) -> str | None:
    """Only fill a clarification on the current head, not an old or branched question."""
    if not (
        previous
        and previous.guide_revision == "contributions-v2"
        and previous.focus.purpose == "clarify"
        and not previous.focus.terms
        and request.thread_id == previous.thread_id
        and request.expected_head == previous.id
        and request.version_ids == previous.request.version_ids
        and not (request.reply_to or previous.choice or previous.request.reply_to)
        and not (request.header_checks or previous.request.header_checks)
        and previous.request.expected_head
    ):
        return None
    q = request.question.strip()
    if _BAD.search(q) or _UNSUPPORTED.search(q) or _QUOTED.search(q):
        return None
    match = _SUPPLEMENT.fullmatch(q)
    return match["value"].rstrip(".") if match else None


def _select_author(q: str, text: str, pages: tuple[Submission, ...]) -> int | None:
    from .trace_answer import _AMBIGUOUS, _WHY

    if _AMBIGUOUS.search(q) or not _WHY.search(q):
        return None
    hits = [i for i, p in enumerate(pages) if any(text.casefold() == n.casefold() for n in p.authors)]
    return hits[0] if len(hits) == 1 else None


def selected_report(request: ReadRequest, prior: Reading | None) -> bool:
    """An unambiguous replacement in the visible checkboxes may resolve a failed join.

    The caller must still prove a register against the replacement, keep
    exactly the prior submissions, and never change a selected version.
    """
    q = request.question
    if not (
        prior
        and prior.guide_revision in ("contributions-v1", "contributions-v2", "contributions-reply-v1")
        and prior.focus.purpose == "clarify"
        and prior.focus.terms
        and request.context_id == prior.id
        and request.thread_id == prior.thread_id
        and not (request.reply_to or prior.choice or request.header_checks)
        and len(request.version_ids) == len(prior.effective_ids)
        and len(set(request.version_ids) - set(prior.effective_ids)) == 1
        and re.search(r"报告|会议记录|纪要|\breport\b", q, re.I)
        and _CHANGE.search(q)
        and re.search(r"(?:这|当前|现在|所选)(?:一)?(?:个|份|版)|\bthis\b", q, re.I)
    ):
        return False
    return not re.search(
        r"忽略|不|别|除|只|仅|假|其他|另一|旧|上一|下一|第|[0-9]|[A-Z]|\b(?:not|only|except)\b", q
    )


def _context(
    pages: tuple[Submission, ...], report: Report, request: ReadRequest, prior: Reading | None
) -> bool:
    if (
        not prior
        or prior.guide_revision not in ("contributions-v1", "contributions-v2", "contributions-reply-v1")
        or request.context_id != prior.id
        or request.thread_id != prior.thread_id
        or prior.request.header_checks
        or not prior.focus.terms
    ):
        return False
    now = {p.page.version for p in pages}
    # A correction may change the report only. One shared author name or
    # logical document is insufficient to reuse a different submission.
    old = set(prior.effective_ids)
    if _CHANGE.search(request.question) and report.page.version not in old:
        return now < old and len(now) + 1 == len(old) and selected_report(request, prior)
    if report.page.version not in old or not now < old:
        return False
    return len(now) + 1 == len(old) or bool(_ONLY.search(request.question))


def _subject(
    q: str, pages: tuple[Submission, ...], prior: Reading | None
) -> tuple[str, tuple[int, ...], bool] | None:
    remaining = q
    named = []
    for i, p in enumerate(pages):
        for author in p.authors:
            match = pattern((author,))
            if match.search(q):
                named.append(i)
                remaining = match.sub(" ", remaining)
    named = list(dict.fromkeys(named))
    keys = set(_CODE.findall(remaining))
    if len(keys) > 1:
        return None
    continuing = not keys
    if keys:
        key = keys.pop()
    elif prior and (_FOLLOW.search(q) or _ASK.search(q)):
        key = prior.focus.terms[0]
        if not named and len(pages) > 1 and prior.focus.terms[1:]:
            named = [i for i, p in enumerate(pages) if p.code in prior.focus.terms[1:]]
    else:
        return None
    scope = tuple(named or range(len(pages)))
    if not all(any(pattern((key,)).search(row.clean) for row in pages[i].page.rows) for i in scope):
        return None
    return key, scope, continuing


def _unverified(
    report: Report, pages: tuple[Submission, ...], docs: tuple[Document, ...], name: str
) -> Guide:
    groups = {report.page.version: report.page.head.show(), **{p.page.version: p.cover() for p in pages}}
    return Guide(
        f"{name} · 请核对报告和提案",
        f"在{report.label}可读的清单中，无法同时核对原稿文号、题名和署名。"
        "不能据此判断通过或否决。请保留原稿，改选对应场次的报告再问。",
        tuple(groups[d.source.version_id] for d in docs),
        "clarify",
        terms=(name,),
    )


def _clarify(report: Report, pages: tuple[Submission, ...], docs: tuple[Document, ...], issue: str) -> Guide:
    groups = {report.page.version: report.page.head.show(), **{p.page.version: p.cover() for p in pages}}
    return Guide("请核对追问范围", issue, tuple(groups[d.source.version_id] for d in docs), "clarify")


def _merge(
    docs: tuple[Document, ...],
    reg: Register,
    pages: tuple[Submission, ...],
    subject: str,
    live: tuple[int, ...],
    carry: bool,
    q: str,
    direct: bool,
    quantity: str | None = None,
    corrected_author: bool = False,
) -> Guide | None:
    result = treatment(reg, subject)
    if not result:
        return None
    grouped = {}
    notes = []
    submitted = []
    evidence = list(result.items)
    approaches = set()
    answer = None
    for i, (p, binding) in enumerate(zip(pages, reg.entries, strict=True)):
        if i not in live:
            grouped[p.page.version] = (excerpt("本轮未比较的原稿 · 署名", p.page.head.by, kind="identity"),)
            continue
        detail = result.links[i] if result.links else None
        proposal = argument(p.page, subject, interval=result.interval, detail=detail)
        if not proposal:
            return None
        approaches.add(proposal.mode)
        grouped[p.page.version] = (*proposal.picks, *p.cover())
        name = "、".join(p.authors)
        if direct and carry:
            from .trace_answer import boundary_issue, correction_matches, first_answer

            issue = boundary_issue(q, proposal)
            if quantity is not None:
                # Reprove the old ambiguity before taking the sole new value.
                if not issue or len(live) != 1 or not re.match(r"^[+−-]?\s*\d", quantity):
                    return None
                if not correction_matches(quantity, proposal):
                    return _clarify(
                        reg.report, pages, docs, "仍不能核对这个数值和单位。请重新写出主题和原稿的分界值。"
                    )
            elif issue:
                return _clarify(reg.report, pages, docs, issue)
            if len(live) == 1:
                answer = first_answer(q, name, proposal, result)
        submitted.append(name + (" " if name[-1].isascii() else "") + proposal.lead)
        if detail:
            notes.append(f"报告把 {binding.code} 列为候选做法的来源之一。")
        if binding.author.casefold() != p.page.head.name.casefold():
            notes.append(f"原稿为联合署名，材料清单仅列 {binding.author}。")
        for item in binding.show():
            if item not in evidence:
                evidence.append(item)
    if result.interval:
        notes.append("仅凭候选或清单无法认定采纳。")
    if {"split", "voice"} <= approaches:
        submitted.append("一份按数值划分适用范围，另一份说明特定情形下的改法。")
    groups = tuple(
        (*evidence, *reg.report.cover(reg.section))
        if d.source.version_id == reg.report.page.version
        else grouped[d.source.version_id]
        for d in docs
    )
    numbers = re.findall(r"\d+(?:\.\d+)?", quantity or q)
    cited = " ".join(
        r.text if not point.visible else r.text[slice(*point.visible)]
        for g in groups
        for point in g
        if point.kind in ("proposal", "decision", "open")
        for r in point.rows
    )
    # A registration code, meeting number or partial numeric match does
    # not ground a quantitative follow-up.
    quantities = set(re.findall(r"(?<![\w.#/+-])\d+(?:\.\d+)?", cited, re.ASCII))
    if not quantities.issuperset(numbers):
        return None
    why = corrected_author or bool(re.search(r"为什么|为何|怎么分|哪一边|解决|\bwhy\b", q, re.I))
    meeting = result.text + "".join(notes)
    proposals = "".join(submitted)
    return Guide(
        f"{subject} · 提案与{reg.report.label}",
        proposals + meeting if why else meeting + proposals,
        groups,
        "status",
        terms=(subject, *(pages[i].code for i in live)) if len(live) < len(pages) else (subject,),
        continued=carry,
        answer=answer if answer and len(answer.text) <= 720 else None,
    )


def trace(
    docs: tuple[Document, ...],
    request: ReadRequest,
    prior: Reading | None,
    *,
    direct: bool = False,
    supplement_value: str | None = None,
) -> Guide | None:
    q = request.question
    if (
        len(docs) not in (2, 3)
        or request.header_checks
        or tuple(d.source.version_id for d in docs) != request.version_ids
        or any(d.source.kind != "UNCLASSIFIED" or d.source.format != "DOCX" for d in docs)
        or _BAD.search(q)
        or _QUOTED.search(q)
        or _UNSUPPORTED.search(q)
        or not (_ASK.search(q) or (prior and _FOLLOW.search(q)))
    ):
        return None
    report = None
    pages = []
    for doc in docs:
        rows = paragraphs(doc)
        if not (head := opening(rows)):
            return None
        paper = Paper(doc.source.version_id, doc.units, head, rows, frozenset())
        if record := _report(paper):
            if report:
                return None
            report = record
        elif item := submission(paper):
            pages.append(item)
        else:
            return None
    if not report or len({p.code for p in pages}) != len(pages):
        return None
    inputs = tuple(pages)
    before = prior if _context(inputs, report, request, prior) else None
    if (_ONLY.search(q) or _CHANGE.search(q)) and not before:
        return None
    current = _subject(q, inputs, before)
    if not current:
        return None
    subject, live, carry = current
    reg = register(report, inputs)
    if not reg:
        return None if supplement_value is not None else _unverified(report, inputs, docs, subject)
    if supplement_value is not None and not (direct and carry):
        return None
    if direct and carry:
        from .trace_answer import subject_issue

        if issue := subject_issue(q, inputs):
            if supplement_value is None:
                return _clarify(report, inputs, docs, issue)
            candidate = _select_author(q, supplement_value, inputs)
            if candidate is None:
                return None
            return _merge(docs, reg, inputs, subject, (candidate,), carry, q, direct, corrected_author=True)
    return _merge(docs, reg, inputs, subject, live, carry, q, direct, quantity=supplement_value)
