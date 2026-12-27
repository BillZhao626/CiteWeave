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
from .proposal_query import party_count, proposal_subject, requested_parties
from .series import record_hints, record_target

_CUE = re.compile(
    r"(?:只(?:想)?看|仅看|只用|只查|改看|换到|换成|切到|我(?:想)?问的是|按(?:照)?)(?:资料|文件|文档)?\s*$"
    r"|^(?:请)?(?:更正(?:一?下)?|我?(?:说|选|记|问)错了?|不对)[，,。:：\s]*(?:请)?(?:看|读)\s*$"
)
_ORDERED = re.compile(
    r"(?:^|[，,。!?！？；;]\s*)(?:请)?(?:先|再|接着|然后)(?:只)?(?:看|读|用|查)(?:资料|文件|文档)?\s*$"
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
    contrast: bool = False


def _aliases(source: ReadSource) -> set[str]:
    stem = source.filename.rsplit(".", 1)[0].strip()
    parts = set(re.split(r"[（）()【】\[\] _—-]+", stem))
    parts.update((stem, source.filename, source.version_label or ""))
    return {s.strip() for s in parts if 2 <= len(s.strip()) <= 96}


def _targets(
    text: str, sources: tuple[ReadSource, ...], *, ordered: bool = False
) -> set[tuple[int, int, UUID]]:
    def signal(before: str):
        return _CUE.search(before) or (_ORDERED.search(before) if ordered else None)

    hits: set[tuple[int, int, UUID]] = set()
    for i, s in enumerate(sources):
        for name in _aliases(s):
            for m in re.finditer(re.escape(name), text):
                start, end = m.span()
                cue = signal(text[:start])
                direct = name.endswith("版") and (start == 0 or text[start - 1] in "。！？；，,、 \n")
                if (cue or direct) and _NAME_END.match(text[end:]):
                    hits.add((cue.start() if cue else start, end, s.version_id))
        for m in _CODE.finditer(text):
            if (
                m[0] == chr(65 + i)
                and (cue := signal(text[: m.start()]))
                and _NAME_END.match(text[m.end() :])
            ):
                hits.add((cue.start(), m.end(), s.version_id))
    return hits


def _repeatable(prior: Reading | None, request: ReadRequest, *, ordered: bool = False) -> str | None:
    """Carry the user's last standalone task on a source correction, never its answer."""
    if (
        not prior
        or not prior.choice
        or (
            request.context_id != prior.id
            or request.thread_id != prior.thread_id
            or request.version_ids != prior.request.version_ids
            or not prior.choice.version_id
            or (
                prior.focus.purpose not in {"find", "status"}
                and not (ordered and prior.focus.purpose == "overview")
            )
            or prior.focus.origin in {"returned", "continued", "cleared"}
            or prior.focus.target == "table"
        )
    ):
        return None
    # A legacy named turn without a recorded residual question may still
    # include the original file name. Do not promote it to a search term.
    body = prior.choice.task if prior.choice.state == "named" else prior.request.question
    return body if body and not _UNSUPPORTED.search(body) and not returning(body) else None


_PUBLISHER = re.compile(r"[,，、;/；&]|(?:\s+(?:and|与|和)\s+)", re.I)
_VENDOR_SET = re.compile(
    r"(?:各|哪|几|所有|全部|[两二三四])家|(?:所有|全部|各家)(?:提案|公司|厂商)|各方|\ball (?:sources|companies|proposals)\b",
    re.I,
)
_SWITCH_SPEAKER = re.compile(
    r"^(?:(?:那|请|那家|再看|(?:我)?只(?:想)?看|改看|换到|换成|我问的是|(?:请|我?想|我想先)?(?:比较|对比|对照)(?:一下)?|我说的是|问一下|看看|关于|那就|那看|说说|再看看)[ ，,]*){0,3}$"
)
_ABOUT = re.compile(
    r"^(?:[，,。？?！\s]|的|这家|这个|那份|提案|主要|观点|立场|具体|怎么|写了|说了|说的|都|建议|提了|哪些|呢|什么|是|有什么|有何|再说说|方案|内容|想法|情况|主张|意见|公司|看法|提出|请讲讲|请说说)*$"
)


_SEPARATOR = re.compile(r"\s*(?:和|及|与|以及|还有|、|，|,|跟|同|and|vs\.?)\s*", re.I)
_COMPARATIVE = re.compile(r"区别|比较|差异|各自|分别|对比|各有|方案|不同|意见|都提|提案|观点")
_ADOPTION = re.compile(
    r"(?:会上|会议|大会|最终|后来|已经|是否|有没|(?:这|那)(?:项|份|个)).{0,45}(?:采纳|同意|通过|接受|批准|标准)|(?:采纳|通过|接受|同意|批准)了[吗么没]?|(?:会上|会议|大会).{0,15}(?:定了|定下|定论|敲定)"
)


def approval_query(question: str) -> bool:
    return bool(_ADOPTION.search(question))


def _publisher_spans(
    sources: tuple[ReadSource, ...], aliases: dict[str, str], text: str
) -> list[tuple[int, int, set[UUID]]]:
    """A longer, complete registered name takes priority over a contained alias."""
    spellings: dict[str, set[UUID]] = {}

    def add(alias: str, version: UUID) -> None:
        if 2 <= len(alias) <= 80:
            spellings.setdefault(alias, set()).add(version)

    for s in sources:
        if s.kind != "VENDOR_CONTRIBUTION" or not s.publisher:
            continue
        names = {s.publisher.strip(), *(k.strip() for k in _PUBLISHER.split(s.publisher))}
        for n in names:
            add(n, s.version_id)
        for alias, name in aliases.items():
            if name.strip().casefold() in {n.casefold() for n in names}:
                add(alias.strip(), s.version_id)
    by_span: dict[tuple[int, int], set[UUID]] = {}
    for name, versions in spellings.items():
        for m in re.finditer(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", text, re.I):
            by_span.setdefault(m.span(), set()).update(versions)
    end = -1
    picks = []
    for a, b in sorted(by_span, key=lambda k: (k[0], -k[1])):
        if b <= end:
            continue
        picks.append((a, b, by_span[a, b]))
        end = b
    return picks


def _counted_parties(
    sources: tuple[ReadSource, ...],
    request: ReadRequest,
    turn: UUID,
    prior: SourceChoice | None,
    count: int,
) -> Resolved:
    # A prior group is usable only on the unchanged checked set. A number
    # neither identifies a subset of a larger group nor authorizes a new one.
    members = prior.group if prior and prior.group else request.version_ids
    publishers = {s.publisher.strip().casefold() for s in sources if s.version_id in members and s.publisher}
    if len(members) != count or len(publishers) != count or "" in publishers:
        return Resolved(
            request,
            SourceChoice(state="unclear", turn_id=turn),
            "提到的数量和可确定的署名范围不符。请说明要对照的署名，或重新勾选资料。",
        )
    if prior and prior.group:
        return Resolved(
            request.model_copy(update={"version_ids": members}),
            SourceChoice(state="continued", turn_id=prior.turn_id, group=members),
        )
    if prior and prior.version_id:
        return Resolved(request, SourceChoice(state="all", turn_id=turn))
    return Resolved(request)


def _publisher_choice(
    sources: tuple[ReadSource, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    aliases: dict[str, str],
    text: str,
    blocked: bool,
    continue_attribute: bool,
    explicit_proposals: bool,
) -> Resolved | None:
    """Only unambiguous registrar identities may narrow the checked set.

    Config keys are alternative spellings, never facts. For a joint
    contribution, always keep the full registered publisher in the response.
    """
    if blocked or not all(s.kind == "VENDOR_CONTRIBUTION" for s in sources):
        return None
    hits = _publisher_spans(sources, aliases, text)
    prior_scope = prior.choice if prior and prior.request.version_ids == request.version_ids else None
    if hits:
        ids = {i for _, _, options in hits for i in options}
        start, end = hits[0][0], hits[-1][1]
        rest = text[end:].strip(" ，,。!?！？")
        count = requested_parties(rest) if explicit_proposals else None
        if (
            (count is not None and count != len(ids))
            or any(len(v) != 1 for _, _, v in hits)
            or any(not _SEPARATOR.fullmatch(text[a[1] : b[0]]) for a, b in zip(hits, hits[1:]))
            or not _SWITCH_SPEAKER.fullmatch(text[:start].strip())
            or re.match(r"^(?:和|与|以及|还有|、|跟|同|and\b|vs\.?)", rest, re.I)
            or (len(ids) == 1 and _VENDOR_SET.search(rest))
            or (
                len(ids) > 1
                and not _COMPARATIVE.search(text)
                and not (explicit_proposals and proposal_subject(rest))
            )
        ):
            return Resolved(
                request,
                SourceChoice(state="unclear", turn_id=turn),
                "没有唯一对应的提案。请核对公司名称，或用资料编号指定一份。",
            )
        selected = tuple(v for v in request.version_ids if v in ids)
        left = request.question[end:].strip(" ，,。!?！？")
        if len(selected) > 1:
            contrast = False
            if re.fullmatch(
                r"(?:的|这两家|方案|建议|主要|提案|观点|意见|公司|都|分别|各自|有何|有什么|提了什么|区别|差异|不同|如何|在哪|哪里|对比|是|什么|呢|\s)*",
                left,
            ):
                contrast = bool(re.search("差异|区别|不同|对比|比较", text))
                left = "比较这几份提案，各方分别提了什么？"
            elif not re.search("提案|提议|提了|观点|建议", left):
                left = left + "，各方分别提了什么？"
            return Resolved(
                request.model_copy(update={"version_ids": selected, "question": left}),
                SourceChoice(state="named", turn_id=turn, group=selected, task=left),
                contrast=contrast,
            )
        version = selected[0]
        if not left or (len(left) <= 60 and _ABOUT.fullmatch(left)):
            left = "这份提案具体提了什么？"
        elif not re.search(r"提案|建议|提了|提议|观点|怎么说", left):
            left = left + "，有哪些提案？"
        choice = SourceChoice(state="named", version_id=version, turn_id=turn, task=left)
        return Resolved(request.model_copy(update={"version_ids": (version,), "question": left}), choice)
    if explicit_proposals and (requested := requested_parties(text)) is not None:
        return _counted_parties(sources, request, turn, prior_scope, requested)
    # A count recovers a file set, never a new search term. No arbitrary
    # subset is inferred from a bare number with several possible matches.
    if collection := re.match(
        r"^\s*(?:回到|改看|换回|再看|对照|比较)\s*(?:原来|之前)?(?:这|那)?([两二三四2-4])家(?:公司|厂商|的提案)?(?=[，,、。？?\s]|$)",
        text,
    ):
        count = party_count(collection[1])
        if count == len(sources) and len({s.publisher for s in sources}) == count:
            task = request.question[collection.end() :].strip(" ，,。!?！？")
            if not task or _ABOUT.fullmatch(task.replace("各自", "").replace("各方", "")):
                task = "比较全部提案，各家分别提了什么？"
            return Resolved(
                request.model_copy(update={"question": task}), SourceChoice(state="all", turn_id=turn)
            )
        if not prior_scope or len(prior_scope.group) != count:
            return Resolved(
                request,
                SourceChoice(state="unclear", turn_id=turn),
                "有多种可能的文件组合，请勾选资料或说明要比较的署名。",
            )
        return Resolved(
            request.model_copy(
                update={
                    "version_ids": prior_scope.group,
                    "question": request.question[collection.end() :].strip(" ，,。!?！？")
                    or "分别提了什么？",
                }
            ),
            SourceChoice(state="continued", turn_id=prior_scope.turn_id, group=prior_scope.group),
        )
    if not (_VENDOR_SET.search(text) or _ALL.search(text)):
        speaker = re.fullmatch(
            r"(?:那|只看|改看|再看|问的是)?([a-zA-Z][\w.-]{1,25}|[\u3400-\u9fff]{2,10})(?:这家|公司|厂商)?(?:具体)?(?:怎么说的?|提了什么|有何提案|的观点呢|的提案呢)[?？。\s]*",
            text,
        )
        if speaker and not re.search(
            r"他们|它们|这(?:家|份|个|次)|那(?:家|份|个|次)|该(?:公司|提案)|上面|刚才|几家|各方|各自|分别|材料|提案|具体|公司|怎么|内容",
            speaker[1],
        ):
            return Resolved(
                request,
                SourceChoice(state="unclear", turn_id=turn),
                "没有在所选提案的署名里定位到这家公司，请核对名称或指定资料编号。",
            )
    if (
        prior_scope
        and (prior_scope.version_id or prior_scope.group)
        and approval_query(text)
        and not (_VENDOR_SET.search(text) or _ALL.search(text))
    ):
        return Resolved(
            request.model_copy(update={"version_ids": prior_scope.scope(request.version_ids)}),
            SourceChoice(
                state="continued",
                turn_id=prior_scope.turn_id,
                version_id=prior_scope.version_id,
                group=prior_scope.group,
            ),
        )
    if prior_scope and prior_scope.group:
        if _ALL.search(text) or re.search("所有|全部|各家|几家公司", text):
            return Resolved(request, SourceChoice(state="all", turn_id=turn))
        # The number in an explicit plural reference constrains the group.
        # Never let "the two" silently select three or an arbitrary pair.
        previous_count = re.match(r"^\s*(?:这|那|刚才那)?([二两三四2-4])(?:家|份)", text)
        if previous_count:
            n = party_count(previous_count[1])
            if n != len(prior_scope.group):
                return Resolved(
                    request,
                    SourceChoice(state="unclear", turn_id=turn),
                    "提到的数量和刚才的范围不同。请说明要对照的署名，或重新勾选资料。",
                )
        if previous_count or continue_attribute or re.search("他们|它们|这几家|刚才那两", text):
            return Resolved(
                request.model_copy(update={"version_ids": prior_scope.group}),
                SourceChoice(state="continued", turn_id=prior_scope.turn_id, group=prior_scope.group),
            )
    if prior_scope and prior_scope.version_id:
        if _VENDOR_SET.search(text) or _ALL.search(text):
            return Resolved(request, SourceChoice(state="all", turn_id=turn))
        # Never carry a failed name lookup onto another company's answer.
        if re.fullmatch(
            r"(?:那|这|它|该|他们|它们|刚才|上面|再|还有|其中|这个|有关|该公司|这家|那家|这项|这个方案).{0,32}",
            text.strip(),
        ) and not re.search(
            r"(?:另一家|别家|其他公司|[a-zA-Z]{2,}.*(?:公司|厂商|呢)|^那.{2,12}(?:怎么说|具体|观点|呢))", text
        ):
            return Resolved(
                request.model_copy(update={"version_ids": (prior_scope.version_id,)}),
                SourceChoice(
                    state="continued", turn_id=prior_scope.turn_id, version_id=prior_scope.version_id
                ),
            )
    return None


def resolve_choice(
    sources: tuple[ReadSource, ...],
    request: ReadRequest,
    turn: UUID,
    prior: Reading | None,
    *,
    openings: Callable[[], tuple[str, ...]] | None = None,
    publisher_aliases: dict[str, str] | None = None,
    continue_attribute: bool = False,
    explicit_proposals: bool = False,
    ordered: bool = True,
    deictic: bool = False,
    edition: bool = False,
) -> Resolved:
    if tuple(s.version_id for s in sources) != request.version_ids:
        raise ValueError("reading_scope_invalid")
    old = prior.choice if prior and prior.request.version_ids == request.version_ids else None
    raw = request.question
    text = _QUOTED.sub(lambda m: " " * len(m[0]), raw)
    blocked = _UNSUPPORTED.search(raw)

    if any(s.kind != "UNCLASSIFIED" for s in sources):
        if publisher_aliases is None or not all(s.kind == "VENDOR_CONTRIBUTION" for s in sources):
            return Resolved(request)
        actual = _publisher_choice(
            sources,
            request,
            turn,
            prior,
            publisher_aliases,
            text,
            bool(blocked),
            continue_attribute,
            explicit_proposals,
        )
        if actual:
            return actual
        if old and not _targets(text, sources, ordered=ordered) and not _ALL.search(text):
            return Resolved(request)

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
                    and (ask == "呢" or _SWITCH.search(text[:end]) or choice.ordered)
                    and (body := _repeatable(prior, request, ordered=choice.ordered))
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
        hits = _targets(text, sources, ordered=ordered)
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
            directional = ordered and (start, end, key) not in _targets(text, sources)
            return narrowed(
                SourceChoice(state="named", version_id=key, turn_id=turn, ordered=directional), start, end
            )
        for m in (*_LOOKUP.finditer(text), *_CODE.finditer(text)):
            # An explicit change has already been resolved against one
            # checked version and the previous document's database identity.
            if (
                edition
                and deictic
                and len(sources) == 1
                and not old
                and m.re is _LOOKUP
                and not text[: m.start()].strip()
                and re.fullmatch(r"(?:请)?(?:改看|换到|换成|切到|回到)(?:新|旧|上(?:一)?|下(?:一)?)版", m[0])
                and not re.search(r"不看|排除|取消|换错|不要", text)
            ):
                continue
            # "In this edition" can name the currently checked file. Never
            # strip a specific edition, a negative correction or a file code.
            if (
                deictic
                and len(sources) == 1
                and sources[0].kind == "UNCLASSIFIED"
                and m.re is _LOOKUP
                and not old
                and re.fullmatch(r"(?:[一-鿿]{1,8}在)?(?:这(?:一)?|当前|本|所选)版", m[0])
                and not re.search(r"不|别|除|换|改|仅|只|版.+版", text)
            ):
                continue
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
