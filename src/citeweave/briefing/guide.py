"""Build a bounded, replayable guide from a document's own statements.

The guide can interpret only an already authorized selection. It cannot change
a publisher, pick another version or restore a retired resource.
"""

from __future__ import annotations

import re
from collections import Counter
from hashlib import sha256
from uuid import UUID

from .compose import BriefPlan
from .contract import (
    DisplayRange,
    Excerpt,
    ReadClaim,
    Reading,
    ReadingFocus,
    ReadPoint,
    ReadRequest,
    SourceBrief,
    TraceAnswer,
)
from .extract import identity
from .focus import _COMPARE, _QUOTED, _SUMMARY, _UNSUPPORTED, _names
from .grouped_tables import HeaderTable
from .guide_article import article
from .guide_authored import authored
from .guide_comparison import within
from .guide_context import continued
from .guide_minutes import minutes
from .guide_origins import submissions
from .guide_papers import study
from .guide_procedures import procedure
from .guide_quantities import compare_cells
from .guide_records import records
from .guide_scopes import scoped_read
from .guide_units import Guide, Pick, paragraphs
from .sources import Document

_VERSION = re.compile(r"(?:新|旧|上(?:一)?|下(?:一)?)版|previous version|new(?:er)? version", re.I)
_WHY = re.compile(r"为什么|为何|动机|理由|原因|考虑|why\b|rationale", re.I)
_STATUS = re.compile(r"采纳|采用了|正式标准|最终标准|生效|批准|已(?:被)?通过|agreed|adopted|approved", re.I)
_LIMIT = 12000  # codepoints of actual quoted text across all files
_MAX_REFS = 56


def whole_record(docs: tuple[Document, ...], question: str, focus: ReadingFocus) -> ReadingFocus:
    """A meeting designator alongside the same verified ordinal names the file."""
    if (
        len(docs) != 1
        or docs[0].source.kind != "MEETING_RECORD"
        or focus.purpose != "overview"
        or focus.target
        or focus.category
        or focus.refinements
        or focus.aspects
        or focus.facets
        or not _SUMMARY.search(question)
        or not re.fullmatch(r"[A-Za-z]{2,16}[0-9]*", focus.topic)
        or _QUOTED.search(question)
        or _names(question) != (focus.topic,)
        or not re.search(re.escape(focus.topic) + r"\s*(?:会议|meeting\b)", question, re.I)
    ):
        return focus
    doc = docs[0]
    label, proof = identity(doc)
    m = re.match(r"第 (\d+) 次会议", label)
    if (
        not proof
        or not m
        or not re.search(
            r"(?<![A-Za-z0-9])" + re.escape(focus.topic) + r"\s*#\s*" + m[1] + r"(?![A-Za-z0-9])",
            doc.source.filename,
            re.I,
        )
    ):
        return focus
    return focus.model_copy(update=dict(topic="", terms=(), origin="none", turn_id=None))


def draft_titles(value: Reading, excerpts: tuple[Excerpt, ...]) -> tuple[str, ...]:
    if value.focus.target != "proceedings" or not value.record_digest:
        return ()
    text = {e.label: e.text for e in excerpts}
    return tuple(
        d.source.identity
        for d in value.documents
        if d.source.identity
        and re.search(r"\bdraft\b|草案|初稿", text.get(d.source.identity, ""), re.I)
        and d.source.kind == "MEETING_RECORD"
        and d.source.label.endswith("报告草案")
    )


def claims(documents: tuple[SourceBrief, ...]) -> tuple[ReadClaim, ...]:
    return tuple(
        ReadClaim(text=p.summary, labels=p.labels, quotes=p.quotation) for d in documents for p in d.points
    )


def verify_quotes(value: Reading, excerpts: tuple[Excerpt, ...]) -> None:
    originals = {e.label: e.text for e in excerpts}
    refs = {r.label: r for r in value.references}
    if len(refs) > _MAX_REFS or sum(map(len, originals.values())) > _LIMIT:
        raise ValueError("reading_guide_size")
    for d in value.documents:
        for p in d.points:
            members = [refs[k] for k in p.labels]
            if any(b.ordinal != a.ordinal + 1 for a, b in zip(members, members[1:], strict=False)):
                raise ValueError("reading_guide_unrelated")
            if p.display_range:
                start, end = p.display_range.start, p.display_range.end
                if len({r.location for r in members}) != 1 or not 0 <= start < end <= sum(
                    len(originals[k]) for k in p.labels
                ):
                    raise ValueError("reading_guide_range_invalid")


def _version(previous: Reading, document: Document, picks: tuple[Pick, ...], question: str) -> str | None:
    old = previous.documents[0]
    a, b = old.source.sequence, document.source.sequence
    if not (
        b == a + 1
        if re.search(r"下(?:一)?版", question)
        else b == a - 1
        if re.search(r"上(?:一)?版|previous version", question, re.I)
        else b < a
        if re.search(r"旧版", question)
        else b > a
    ):
        return None
    # Only compare hashes of the earlier visible recommendations. No old
    # document body or unseen old paragraph enters the new selection.
    refs = {r.label: r.text_sha256 for r in previous.references}
    prior = {tuple(refs[k] for k in p.quotation) for p in old.points if p.category == "proposal"}
    now = {
        tuple(sha256(document.units[n].text.encode()).hexdigest() for n in p.members)
        for p in picks
        if p.kind == "proposal"
    }
    if not (prior and now):
        return None
    change = (
        f"上一答列出的 {len(prior)} 条建议，在所选版本中逐字相同。"
        if prior == now
        else "两次摘录不完全相同，仅凭摘录无法确定哪些建议发生了修改。"
    )
    return f"上次读的是 v{a}，现在读的是 v{b}。" + change + "比较范围仅限所列建议，不能据此判断全文一致。"


def _pack(
    docs: tuple[Document, ...], turn: UUID, guide: Guide, prior: Reading | None
) -> tuple[ReadingFocus, BriefPlan] | None:
    wanted: dict[tuple[UUID, int], str] = {}
    briefs = []
    total = 0
    for doc, group in zip(docs, guide.groups, strict=True):
        vid = doc.source.version_id
        points = []
        for pick in group:
            labels = []
            at = pick.members
            if not at or at != tuple(range(at[0], at[-1] + 1)):
                return None
            for n in at:
                key = (vid, n)
                if key not in wanted:
                    wanted[key] = f"E{len(wanted) + 1}"
                    total += len(doc.units[n].text)
                labels.append(wanted[key])
            points.append(
                ReadPoint(
                    category=pick.kind,
                    summary=pick.role,
                    labels=tuple(labels),
                    continuation=tuple(labels[1:]),
                    display_range=DisplayRange(start=pick.visible[0], end=pick.visible[1])
                    if pick.visible
                    else None,
                )
            )
        if not points or len(wanted) > _MAX_REFS or total > _LIMIT:
            return None
        source = doc.source.model_copy(
            update=dict(label=doc.source.filename, matched=sum(v == vid for v, _ in wanted))
        )
        briefs.append(
            SourceBrief(
                source=source, points=tuple(points), found=tuple(Counter(p.category for p in points).items())
            )
        )
    carry = guide.continued and prior is not None
    terms = guide.terms or (prior.focus.terms if carry and prior else ())
    focus = ReadingFocus(
        topic="、".join(terms),
        terms=terms,
        purpose=guide.purpose,
        target="section-guide-v1",
        origin="continued" if carry else "explicit" if terms else "none",
        turn_id=prior.id if carry and prior else turn if terms else None,
    )
    plan = BriefPlan(guide.title, guide.boundary, tuple(briefs), guide.suggestions, wanted)
    if guide.answer:
        # The exact same row object must be a member of one full selected
        # point. Paragraph numbers and even texts can repeat across files.
        source = guide.answer.source
        anchors = [
            wanted[doc.source.version_id, row.start]
            for doc, group in zip(docs, guide.groups, strict=True)
            for point in group
            if point.visible is None
            for row in point.rows
            if row is source
        ]
        if len(anchors) != 1:
            return None
        plan.trace_answer = TraceAnswer(label=anchors[0], text=guide.answer.text)
    return focus, plan


def follow_comparison(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, prior: Reading | None
) -> tuple[ReadingFocus, BriefPlan] | None:
    value = continued(docs, request, turn, prior)
    return _pack(docs, turn, value, prior) if value else None


def author_comparison(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, prior: Reading | None
) -> tuple[ReadingFocus, BriefPlan] | None:
    value = authored(docs, request, turn, prior)
    return _pack(docs, turn, value, prior) if value else None


def within_document(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, prior: Reading | None
) -> tuple[ReadingFocus, BriefPlan] | None:
    value = within(docs, request, turn, prior)
    return _pack(docs, turn, value, prior) if value else None


def option_check(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID
) -> tuple[ReadingFocus, BriefPlan] | None:
    """A self-contained check in the selected report. Do not import the previous file."""
    from .covers import signed_opening
    from .guide_option_check import count_question, listed_count

    if (
        request.reply_to
        or request.header_checks
        or len(docs) != 1
        or request.version_ids != (docs[0].source.version_id,)
        or docs[0].source.format != "DOCX"
        or docs[0].source.gaps
        or not (asked := count_question(request.question))
        or not (page := signed_opening(docs[0]))
        or not (selected := listed_count(page, *asked))
    ):
        return None
    return _pack(docs, turn, selected, None)


def cover_list(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID
) -> tuple[ReadingFocus, BriefPlan] | None:
    """A literal inventory of the current files, independent of prior subjects."""
    from .covers import asks_for_openings, signed_opening

    if (
        request.reply_to
        or request.header_checks
        or tuple(d.source.version_id for d in docs) != request.version_ids
        or not asks_for_openings(request.question, len(docs))
        or any(d.source.format != "DOCX" for d in docs)
    ):
        return None
    groups = []
    for doc in docs:
        page = signed_opening(doc)
        if page is None:
            return None
        groups.append(page.head.show())
    selected = Guide(
        "所选文件的署名、题目与用途",
        f"按选择顺序列出 {len(docs)} 份原稿的题头。用途是提交时的说明，不能证明建议已经通过。",
        tuple(groups),
        "find",
    )
    return _pack(docs, turn, selected, None)


def contributions(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    direct: bool = False,
) -> tuple[ReadingFocus, BriefPlan] | None:
    from .guide_contributions import trace

    selected = trace(docs, request, prior, direct=direct)
    return _pack(docs, turn, selected, prior) if selected else None


def complete_contribution(
    docs: tuple[Document, ...], request: ReadRequest, turn: UUID, previous: Reading, task: Reading
) -> tuple[ReadingFocus, BriefPlan] | None:
    """Keep the actual new request; reconstruct the exact old question on the selected pages."""
    from .guide_contributions import supplement, trace

    value = supplement(request, previous)
    if not (
        value
        and previous.request.expected_head == task.id
        and task.thread_id == previous.thread_id
        and request.version_ids == task.request.version_ids == task.effective_ids
        and task.focus.purpose == "status"
        and task.guide_revision in ("contributions-v1", "contributions-v2", "contributions-reply-v1")
        and task.kb_id == previous.kb_id
        and not (task.request.reply_to or task.request.header_checks or task.choice)
    ):
        return None
    resumed = trace(docs, previous.request, task, direct=True, supplement_value=value)
    return _pack(docs, turn, resumed, previous) if resumed else None


def scoped(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    legacy_choices: bool = False,
    sources: bool = False,
    resume: Reading | None = None,
    legacy_continuation: bool = False,
) -> tuple[ReadingFocus, BriefPlan] | None:
    after_check = resume is not None and not legacy_continuation
    selected = scoped_read(
        docs,
        request,
        prior,
        legacy_choices=legacy_choices,
        sources=sources,
        resume=resume,
        after_check=after_check,
    )
    result = _pack(docs, turn, selected, resume or prior) if selected else None
    if after_check and result and result[0].origin == "continued":
        focus, plan = result
        return focus.model_copy(update={"origin": "returned"}), plan
    return result


def version_request(request: ReadRequest, prior: Reading | None) -> bool:
    return bool(
        prior
        and prior.focus.target == "section-guide-v1"
        and prior.thread_id == request.thread_id
        and request.context_id == prior.id
        and len(prior.documents) == len(request.version_ids) == 1
        and prior.effective_ids != request.version_ids
        and _VERSION.search(request.question)
    )


def build(
    docs: tuple[Document, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    same_document: bool = False,
    resolve_relations: bool = True,
    questions: bool = False,
    tables: tuple[HeaderTable, ...] = (),
) -> tuple[ReadingFocus, BriefPlan] | None:
    question = request.question
    if (
        not 1 <= len(docs) <= 2
        or any(d.source.format != "DOCX" or d.source.kind != "UNCLASSIFIED" for d in docs)
        or tuple(d.source.version_id for d in docs) != request.version_ids
        or request.header_checks
        or _UNSUPPORTED.search(question)
        or _QUOTED.search(question)
        or re.search(
            r"忽略|排除|不要|别看|撤回|改成只|仅限|只看|只查|表格|第\s*\d+\s*[页行表段]|instead of|ignore\b",
            question,
            re.I,
        )
    ):
        return None
    linked = bool(
        prior
        and request.context_id == prior.id
        and request.thread_id == prior.thread_id
        and prior.focus.target == "section-guide-v1"
        and prior.effective_ids == request.version_ids
        and prior.request.header_checks == request.header_checks
    )
    previous = ()
    if linked and prior:
        by_label = {r.label: r.ordinal for r in prior.references}
        previous = tuple(
            tuple(tuple(by_label[k] for k in p.labels) for p in d.points) for d in prior.documents
        )
    edition = bool(same_document and version_request(request, prior))
    if _VERSION.search(question) and not edition:
        return None
    names = tuple(dict.fromkeys(_names(question)))
    overview = bool(_SUMMARY.search(question))
    why = bool(_WHY.search(question))
    status = bool(_STATUS.search(question))
    compare = bool(_COMPARE.search(question))
    views = tuple(paragraphs(d) for d in docs)
    result = submissions(
        views,
        question,
        names,
        overview=overview,
        why=why,
        status=status,
        compare=compare,
        previous=previous,
        resolve_relations=resolve_relations,
        edition="待比对" if edition else None,
    )
    if edition:
        if not result or not prior or result.purpose != "find" or why:
            return None
        note = _version(prior, docs[0], result.groups[0], question)
        if not note:
            return None
        result = Guide(result.title, note, result.groups, "find")
    # Enhanced reads are explicit and stored by revision. Keep previously
    # authenticated proposal handling first. A specific record header beats
    # an incidental "Draft:" link when naming an agenda item.
    if questions and not result and not status:
        if not names:
            result = records(views, question, previous=previous)
        if tables and not result and len(views) == 1:
            result = compare_cells(docs[0], tables, views[0], question, names)
    if not result and not names and not status:
        result = minutes(
            views,
            question,
            overview=overview,
            compare=compare,
            linked=linked,
            resolve_relations=resolve_relations,
        )
    if not result and not status and len(views) == 1:
        result = article(
            views[0],
            question,
            names,
            overview=overview,
            why=why,
            selected=previous[0][-2:] if previous else (),
        )
    if questions and not result and not status and len(views) == 1:
        last = prior.request.question if linked and prior else None
        result = procedure(views[0], question, names, previous=last)
        if result is None:
            result = study(
                views[0],
                question,
                names,
                overview=overview,
                previous=last,
                previous_names=prior.focus.terms if linked and prior else (),
            )
    if not result or (result.continued and not linked):
        return None
    return _pack(docs, turn, result, prior)
