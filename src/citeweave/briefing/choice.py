"""A request can narrow its checked versions, never grant access to another file.

Resolve names first. Only an explicit record selector needs verified titles. A document label is a selector,
never a fact and never evidence that a version supersedes another.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from .contract import Reading, ReadRequest, ReadSource, SourceChoice
from .focus import _QUOTED, _UNSUPPORTED, returning
from .series import record_hints, record_target

_CUE = re.compile(
    r"(?:只(?:想)?看|仅看|只用|只查|改看|换到|换成|切到|我(?:想)?问的是|按(?:照)?)(?:资料|文件|文档)?\s*$"
)
_SERIES_CUE = re.compile(_CUE.pattern + r"|(?:^那|^还是|^再看)\s*$")
_ALL = re.compile(
    r"(?:这)?(?P<count>两|二|三|四|全部|所有)(?:份|篇|个)?(?:资料|材料|文档|文件|版本)?(?:都看|一起看|都查|一起查|都用|一起用)|取消(?:单份|文件|资料)限定"
)
_LOOKUP = re.compile(r"[\u3400-\u9fffA-Za-z\d_-]{1,16}版(?=里|中|上|写|说|提|的|对|[，,。？！?\s]|$)")
_NAME_END = re.compile(r"里|中|上|写|说|提|的|对|[，,。？！?\s]|$|呢")
_CODE = re.compile(r"(?<![A-Za-z0-9])[A-D](?![A-Za-z0-9])")
_RECORD_UNKNOWN = (
    "所选资料的原文标题无法唯一对应这个序号。请核对标题，或按所选资料的编号指定“只看 A”或“只看 B”。"
)
_SWITCH = re.compile(r"(?:改看|换到|换成|切到|问的是|错了|更正|不对)")
_CORRECTION = re.compile(r"(?:那|请|麻烦|请问|我?(?:说|问|选|记|写)错了?|不对|更正一下|不好意思|抱歉)")
_UNKNOWN = "没能唯一确定要看的文件。请对照所选资料的编号，明确写出“只看 A”或“全部资料都看”，再附上问题。"


@dataclass(frozen=True)
class Resolved:
    request: ReadRequest
    choice: SourceChoice | None = None
    issue: str = ""


def _aliases(source: ReadSource) -> set[str]:
    stem = source.filename.rsplit(".", 1)[0].strip()
    parts = set(re.split(r"[（）()【】\[\] _—-]+", stem))
    parts.update((stem, source.filename, source.version_label or ""))
    return {s.strip() for s in parts if 2 <= len(s.strip()) <= 96}


def _targets(text: str, sources: tuple[ReadSource, ...]) -> set[tuple[int, int, UUID]]:
    hits: set[tuple[int, int, UUID]] = set()
    for i, s in enumerate(sources):
        for name in _aliases(s):
            for m in re.finditer(re.escape(name), text):
                start, end = m.span()
                cue = _CUE.search(text[:start])
                direct = name.endswith("版") and (start == 0 or text[start - 1] in "。！？；，,、 \n")
                if (cue or direct) and _NAME_END.match(text[end:]):
                    hits.add((cue.start() if cue else start, end, s.version_id))
        for m in _CODE.finditer(text):
            if (
                m[0] == chr(65 + i)
                and (cue := _CUE.search(text[: m.start()]))
                and _NAME_END.match(text[m.end() :])
            ):
                hits.add((cue.start(), m.end(), s.version_id))
    return hits


def _repeatable(prior: Reading | None, request: ReadRequest) -> str | None:
    """Carry the user's last standalone task on a source correction, never its answer."""
    if (
        not prior
        or not prior.choice
        or (
            request.expected_head != prior.id
            or request.thread_id != prior.thread_id
            or request.version_ids != prior.request.version_ids
            or not prior.choice.version_id
            or prior.focus.purpose not in {"find", "status"}
            or prior.focus.origin in {"returned", "continued", "cleared"}
            or prior.focus.target == "table"
        )
    ):
        return None
    # A legacy named turn without a recorded residual question may still
    # include the original file name. Do not promote it to a search term.
    body = prior.choice.task if prior.choice.state == "named" else prior.request.question
    return body if body and not _UNSUPPORTED.search(body) and not returning(body) else None


def resolve_choice(
    sources: tuple[ReadSource, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    openings: Callable[[], tuple[str, ...]] | None = None,
) -> Resolved:
    if tuple(s.version_id for s in sources) != request.version_ids:
        raise ValueError("reading_scope_invalid")
    if any(s.kind != "UNCLASSIFIED" for s in sources):
        return Resolved(request)
    old = prior.choice if prior and prior.request.version_ids == request.version_ids else None
    raw = request.question
    text = _QUOTED.sub(lambda m: " " * len(m[0]), raw)
    blocked = _UNSUPPORTED.search(raw)

    def unclear() -> Resolved:
        return Resolved(request, SourceChoice(state="unclear", turn_id=turn), _UNKNOWN)

    def narrowed(choice: SourceChoice, start: int | None = None, end: int | None = None) -> Resolved:
        ask = raw
        if start is not None and end is not None:
            lead = raw[:start].strip(" ，：。！？,、;；?\n")
            if _CORRECTION.fullmatch(lead):
                start = 0
            ask = (raw[:start] + " " + raw[end:]).strip(" ，：。！？,、;；?\n")
            if not ask or ask in {"呢", "吧", "看看"}:
                if (
                    choice.version_id
                    and (ask == "呢" or _SWITCH.search(text[:end]))
                    and (body := _repeatable(prior, request))
                ):
                    ask = body
                    choice = choice.model_copy(update={"task": body, "repeated": True})
                else:
                    ask = "概括要点"
            elif choice.state == "named":
                choice = choice.model_copy(update={"task": ask})
        ids = (choice.version_id,) if choice.version_id else request.version_ids
        return Resolved(request.model_copy(update={"version_ids": ids, "question": ask}), choice)

    if not blocked:
        all_files = _ALL.search(text)
        hits = _targets(text, sources)
        records = record_hints(text, _SERIES_CUE if old and old.record_number else _CUE)
        # An exact full filename may itself contain an ordinal.
        if (
            records
            and len(hits) == 1
            and all(any(a <= h.start and e >= h.end for a, e, _ in hits) for h in records)
        ):
            records = ()
        if records:
            if not openings or hits or all_files or len(records) != 1:
                return unclear()
            target = records[0]
            lead = text[: target.start].strip(" ，：。！？,、;；?\n")
            if re.search(r"(?:不|别|并非|不要|不是|除了|排除|不看|以外|不要看)\s*$", lead) or re.match(
                r"以外|除外", text[target.end :]
            ):
                return unclear()
            titles = openings()
            if len(titles) != len(sources):
                raise ValueError("reading_scope_invalid")
            which = record_target(target, titles)
            if which is None:
                return Resolved(request, SourceChoice(state="unclear", turn_id=turn), _RECORD_UNKNOWN)
            start = target.start
            # A qualified series request must not open a different series
            # just because its number exists. Keep unrelated clauses intact.
            if (
                lead
                and not _CORRECTION.fullmatch(lead)
                and text.startswith("第", start)
                and not re.search("[，。！？,;；?]", lead)
            ):
                name = re.sub(r"^(?:请问|请)?(?:只看|改看|换到|按|看看)?", "", lead).strip()
                if name and not titles[which].strip().startswith(name + "第"):
                    return unclear()
                start = 0
            return narrowed(
                SourceChoice(
                    state="named",
                    version_id=sources[which].version_id,
                    turn_id=turn,
                    record_number=target.number,
                ),
                start,
                target.end,
            )
        if all_files:
            expected = {"两": 2, "二": 2, "三": 3, "四": 4}.get(all_files["count"] or "", len(sources))
            if expected != len(sources) or hits:
                return unclear()
            return narrowed(SourceChoice(state="all", turn_id=turn), *all_files.span())
        if hits:
            options = {v for _, _, v in hits}
            if len(options) != 1 or len({end for _, end, _ in hits}) != 1:
                return unclear()
            start, end, key = min(hits)
            if re.search(r"(?:不|别|并非|不要|不是)\s*$", text[:start]):
                return unclear()
            return narrowed(SourceChoice(state="named", version_id=key, turn_id=turn), start, end)
        for m in (*_LOOKUP.finditer(text), *_CODE.finditer(text)):
            if (
                _CUE.search(text[: m.start()])
                or (
                    m.re is _LOOKUP
                    and re.match(r"里|中|上|写|说|提|对", text[m.end() :])
                    and (m.start() == 0 or text[m.start() - 1] in "。！？；，,、 \n")
                )
                or (m.re is _LOOKUP and re.search(r"(?:只看|改看|问的是|换到|换成|只查|只用)", m[0]))
            ):
                return unclear()
    if old and old.state == "unclear":
        return unclear()
    if old and old.version_id:
        return narrowed(old.model_copy(update={"state": "continued", "task": None, "repeated": False}))
    return Resolved(request)
