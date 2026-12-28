"""What the selected originals say about themselves, apart from decisions in the body."""

from __future__ import annotations

import re

from .contract import Reading, ReadRequest
from .focus import _SUMMARY
from .guide_decisions import Report, _report
from .guide_scopes import Paper
from .guide_units import Guide, Pick, excerpt

_OBJECT = r"报告|会议记录|纪要|文件|文稿|材料|文档|资料|[份篇]|(?:document|report|paper|submission)s?\b"
_COVER = re.compile(_OBJECT, re.I)
_SIGNATURE = re.compile(
    r"署名|提交人|提交单位|提案方|谁.{0,5}(?:写|交|提交|起草|提出)|\b(?:authors?|submitted by|who submitted)\b",
    re.I,
)
_KIND = re.compile(
    r"草案|草稿|正式(?:发布|版|标准|规范)|现行(?:的)?(?:标准|规范)|文件性质|"
    r"作为.{0,4}(?:规范|标准)|\b(?:draft|official standard|in force)\b",
    re.I,
)
_METADATA = re.compile(r"(?:版本|版号|日期|哪天|用途|提交目的|\b(?:versions?|dates?|purpose)\b)", re.I)
_SUBJECT = re.compile(
    r"为什么|为何|建议|方案|条款|进展|哪些|参数|理由|采用|采纳|决议|何时生效|是否生效|"
    r"\b(?:proposals?|rules?|items?|support|options?|recommendations?|why|adopted)\b",
    re.I,
)
_DRAFT = re.compile(
    r"^(?:(?:revised |first |second )?draft (?:report|minutes|proceedings)\b|"
    r"(?:会议报告|报告|会议记录|会议纪要)(?:[（(]?草案[）)]?)|(?:草案|初稿)(?:报告|会议记录))",
    re.I,
)
_RELEASE = re.compile(r"\b(v\d+(?:\.\d+){1,4})$", re.I | re.ASCII)
_UNCERTAIN = re.compile(
    r"\b(?:revoked|withdraw\w*|cancelled|replaced|superseded|not|approved|erratum|final)\b|撤回|作废|已批准|定稿",
    re.I,
)
# A date/edition comparison is about the two mastheads. A technical "what
# changed" question must stay with the body of the report.
_DATE = re.compile(r"日期|哪天|何时开|哪一天|\bdates?\b", re.I)
_VERSION = re.compile(r"版号|版本|\bversions?\b", re.I)
_INDEX = re.compile(r"第\s*([一二12])\s*[份篇]")


def wants_cover(q: str) -> bool:
    # A noun such as "draft" does not redirect a content summary. A
    # masthead's meeting date is neither publication nor legal effect.
    if _SUMMARY.search(q) or re.search(
        r"哪几|生效日期|发布日期|发行日期|撤回|废止|到期|\b(?:published|publication|effective|withdrawn|expiry)\b",
        q,
        re.I,
    ):
        return False
    return bool(
        not _SUBJECT.search(q)
        and (
            _SIGNATURE.search(q)
            or (_COVER.search(q) and (_KIND.search(q) or _METADATA.search(q)))
            or (_VERSION.search(q) and _DATE.search(q))
        )
    )


def _consistent(papers: tuple[Paper, ...], request: ReadRequest, prior: Reading | None) -> bool:
    q = request.question
    if re.search(r"(?:上次|上一次|上一场|上回|另一|previous|other)", q, re.I) and len(papers) != 2:
        return False
    slots = _INDEX.findall(q)
    if slots:
        if len(slots) != 1 or len(papers) != 1 or not prior or len(prior.effective_ids) != 2:
            return False
        idx = int(slots[0] in ("2", "二"))
        if prior.effective_ids[idx] != papers[0].version:
            return False
    # A named task, person, date or edition cannot be resolved by a bare
    # pronoun. The fields can be inspected directly without an inferred answer.
    bare = _INDEX.sub("", q)
    return not re.search(r"\d|[A-Z]{2,}", bare)


def _cover(p: Paper, report: Report | None) -> tuple[Pick, ...]:
    parts = p.head.show()
    if report and report.when:
        parts = (*parts, excerpt("会议日期", report.when, kind="identity"))
    return parts


def _editions(reports: tuple[Report, ...]) -> Guide | None:
    if len(reports) != 2 or len({r.family for r in reports}) != 1 or len({r.serial for r in reports}) != 2:
        return None
    items = []
    for r in reports:
        match = _RELEASE.search(r.page.head.subject)
        if not match or not r.date or _UNCERTAIN.search(r.page.head.subject):
            return None
        items.append((r.date, r.serial, match[1]))
    (earlier, a, v), (later, b, w) = sorted(items)
    if earlier == later:
        return None
    order = f"先是 #{a}（{earlier[0]} 年 {earlier[1]} 月），再是 #{b}（{later[0]} 年 {later[1]} 月）。"
    editions = f"两份题名都标为 {v}。" if v == w else f"题名里的版本分别是 {v} 和 {w}。"
    return Guide(
        "两次会议的日期和报告版本",
        order + editions + "它们属于不同场次。文件名下方的版本是本地入库次序。",
        tuple(
            (
                excerpt("题名与文内版本", r.page.head.title, kind="identity"),
                excerpt("会议日期", r.when, kind="identity"),
            )
            for r in reports
            if r.when
        ),
        "compare",
    )


def identity(papers: tuple[Paper, ...], request: ReadRequest, prior: Reading | None) -> Guide | None:
    """Quote only the identity fields. They are never an authority for a technical rule."""
    q = request.question
    if not wants_cover(q) or not _consistent(papers, request, prior):
        return None
    reports = tuple(_report(p) for p in papers)
    if len(papers) == 2 and (_DATE.search(q) or _VERSION.search(q)):
        return _editions(tuple(r for r in reports if r))
    groups = tuple(_cover(p, r) for p, r in zip(papers, reports, strict=True))
    if _KIND.search(q):
        if not all(_DRAFT.match(p.head.subject) and not _UNCERTAIN.search(p.head.subject) for p in papers):
            return None
        lead = "这份材料的题名标明它是报告草案。" if len(papers) == 1 else "两份材料的题名都标明是报告草案。"
        return Guide(
            "题名标为草案，不能当作现行标准",
            lead + "可以引用它说明会议记录了什么。要确认现行要求，请核对正式规范、版本和适用范围。",
            groups,
            "status",
        )
    if _SIGNATURE.search(q) and not _METADATA.search(q):
        return Guide(
            "文件上列出的提交方",
            "以下保留署名栏原文。署名不代表会议认可了提交方的意见。",
            tuple(
                (
                    excerpt("原文署名", p.head.by, kind="identity"),
                    excerpt("对应题目", p.head.title, kind="identity"),
                )
                for p in papers
            ),
            "find",
        )
    if _DATE.search(q) and any(not r or not r.when for r in reports):
        return None
    if _VERSION.search(q) and any(not _RELEASE.search(p.head.subject) for p in papers):
        return None
    return Guide(
        "原文署名、题目与提交用途",
        "核对题名里的版本和原始用途。提交讨论或决定，并不能证明已经通过。",
        groups,
        "find",
    )
