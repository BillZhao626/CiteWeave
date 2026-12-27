"""Self-attributed documents. Group the evidence by file, not by nearby keywords."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .explanation import _DENIED, _NEGATED, cause_start
from .focus import pattern
from .guide_relations import section_observation
from .guide_units import Guide, Paragraph, Pick, Rows, consecutive, excerpt, shared_title, words

_TITLE = re.compile(r"^(?:title|标题|题目)\s*[:：]\s*(\S.{2,220})$", re.I)
_BY = re.compile(
    r"^(?:source|submitted by|submitting organization|提交单位|提案方|来源)\s*[:：]\s*(\S.{0,140})$", re.I
)
_INTENT = re.compile(r"^(?:document for|purpose|用途|提交目的)\s*[:：]\s*\S", re.I)
_SUMMARY = re.compile(r"\b(?:summary|synthesis|compilation|recap)\b|汇总|小结|讨论纪要", re.I)
_LIST = re.compile(
    r"^(?:(?:proposals?|recommendations?)\s*(?:\d+[a-z.\d-]*)?|(?:建议|提案)\s*\d*)\s*[:：]\s*\S", re.I
)
_VOICE = re.compile(r"^(?:.{1,64}[,，]\s*)?(?:we\s+(?:propose|recommend)\b|我们(?:提议|建议))", re.I)
_CONSIDER = re.compile(
    r"\b(?:taking into account|weighing|balanc(?:e|ing) the|trade[- ]offs? between)\b|权衡|考虑到", re.I
)
_PURPOSE = re.compile(
    r"\b(?:in order to|so that|with the aim of)\b|,\s+to (?:achieve|ensure|avoid|enable|reduce|improve|have more)\b|以便|为了",
    re.I,
)
_WITHDRAWN = re.compile(r"\b(?:withdraw\w*|withdrew|revok\w*|retracted|rescinded)\b|撤回|撤销", re.I)
_PROMISE = re.compile(
    r"(?:following (?:reasons|considerations|motivations|rationale|facts)|(?:理由|考虑)如下)\s*[:：]$", re.I
)


@dataclass(frozen=True)
class Opening:
    title: Paragraph
    by: Paragraph
    purpose: Paragraph
    name: str
    subject: str

    def show(self) -> tuple[Pick, ...]:
        return (
            excerpt("原文署名", self.by, kind="identity"),
            excerpt("题目", self.title, kind="identity"),
            excerpt("文件用途", self.purpose, kind="identity"),
        )


def opening(rows: Rows) -> Opening | None:
    """Unordered, unique masthead fields. No registry change or publisher alias."""
    front = []
    for r in rows:
        if r.start >= 12 or r.heading:
            break
        front.append(r)
    titles = [(r, m[1]) for r in front if (m := _TITLE.fullmatch(r.clean))]
    names = [(r, m[1]) for r in front if (m := _BY.fullmatch(r.clean))]
    purpose = [r for r in front if _INTENT.match(r.clean)]
    if len(titles) != 1 or len(names) != 1 or len(purpose) != 1:
        return None
    ((title, subject),) = titles
    ((by, name),) = names
    low, high = sorted((by.start, title.start))
    field_group = tuple(
        r for r in front if min(low, purpose[0].start) <= r.start <= max(high, purpose[0].start)
    )
    if not consecutive(field_group) or re.search(r"[<>@]|https?://", name, re.I):
        return None
    return Opening(title, by, purpose[0], name, subject)


def _proposals(rows: Rows, head: Opening) -> Rows:
    start = max(head.title.start, head.by.start, head.purpose.start)
    seen = set()
    chosen = []
    for r in rows:
        if r.start <= start or r.heading or _WITHDRAWN.search(r.clean):
            continue
        if not (_LIST.match(r.clean) or _VOICE.match(r.clean)):
            continue
        if r.clean.endswith((":", "：")) or r.clean in seen or len(r.clean) > 1100:
            continue
        seen.add(r.clean)
        chosen.append(r)
    return tuple(chosen)


def _basis(text: str) -> str | None:
    # An occurrence of "since" is not evidence of a cause. Share the signed
    # reader's decision, and keep objectives distinct from causal claims.
    if _WITHDRAWN.search(text):
        return None
    if cause_start(text) is not None:
        return "建议和原因"
    if _DENIED.search(text) or _NEGATED.search(text):
        return None
    if _CONSIDER.search(text):
        return "建议中要求权衡的因素"
    if _PURPOSE.search(text):
        return "建议和预期目的"
    return None


def _reason(row: Paragraph, rows: Rows) -> tuple[Pick, ...]:
    if label := _basis(row.text):
        return (excerpt(label, row, kind="proposal"),)
    if _DENIED.search(row.clean) or _NEGATED.search(row.clean):
        return ()
    # Scope closes at another statement, a section break, any gap, or table.
    index = rows.index(row)
    for k in range(index - 1, max(-1, index - 8), -1):
        prev = rows[k]
        if (
            not rows[k + 1].follows(prev)
            or prev.heading
            or _NEGATED.search(prev.clean)
            or _DENIED.search(prev.clean)
            or _LIST.match(prev.clean)
            or _VOICE.match(prev.clean)
        ):
            break
        if _PROMISE.search(prev.clean) and k < index - 1:
            reasons = rows[k:index]
            if sum(len(p.text) for p in reasons) <= 1600:
                return (
                    excerpt("对应建议", row, kind="proposal"),
                    Pick("文中紧接这条建议之前的考虑", reasons),
                )
            break
    return ()


def _discussion(rows: Rows) -> tuple[Pick, ...]:
    """Keep the framing and the first concrete observation, including its subject."""
    first = rows[:20]
    scope = next(
        (
            r
            for r in first
            if not _TITLE.match(r.clean)
            and re.search(
                r"\b(?:this (?:document|report)|here)\b.{0,92}\bsummary\b|本文.{0,40}汇总", r.clean, re.I
            )
        ),
        None,
    )
    if not scope:
        return ()
    out = [excerpt("文件开头", rows[0]), excerpt("讨论范围", scope)]
    draft = next(
        (r for r in first if re.search(r"\bdraft\b.{0,50}\bproposals?\b|提案草案", r.clean, re.I)), None
    )
    if draft:
        out.append(excerpt("提议状态", draft))
    for i, r in enumerate(rows):
        if not re.match(r"^(?:observations?|findings?|观察|发现)(?:\s|[:：])", r.clean, re.I):
            continue
        # Some summaries put the marker on its own line, followed by a
        # lead-in and a numbered observation. Include all three together.
        following = rows[i : i + 4]
        for j, item in enumerate(following):
            if not consecutive(following[: j + 1]) or item.heading:
                break
            if item.clean.endswith((".", "。", "!", "！", "?", "？", ":", "：")) and not re.fullmatch(
                r"(?:observations?|findings?|观察|发现)\s*[:：]", item.clean, re.I
            ):
                if item.clean.endswith((":", "：")):
                    if (
                        j + 1 >= len(following)
                        or not following[j + 1].follows(item)
                        or following[j + 1].heading
                    ):
                        break
                    j += 1
                    if (
                        j + 1 < len(following)
                        and following[j + 1].follows(following[j])
                        and len(following[j].text) < 90
                    ):
                        j += 1
                out.append(Pick("讨论中的一项观察", following[: j + 1], "observation"))
                return tuple(out)
    return ()


@dataclass(frozen=True)
class _Explanation:
    quotes: tuple[Pick, ...]
    related: bool
    count: int


def _explain_each(offers: list[Paragraph], rows: Rows, filters: tuple[str, ...]) -> _Explanation:
    # A visible pair must not silently collapse to the first offer which
    # happens to have an explanation. Limit to explicit literals if present.
    result = []
    supported = related_found = False
    count = 0
    for offer in offers:
        if not all(pattern((s,)).search(offer.clean) for s in filters):
            continue
        count += 1
        if relation := _reason(offer, rows):
            result.extend(relation)
            supported = True
        elif related := section_observation(offer, rows):
            related_found = True
            heading, observation = related
            result.extend(
                (
                    excerpt("对应建议", offer, kind="proposal"),
                    excerpt("参数所在章节", heading),
                    excerpt("作者对同一参数的判断", observation),
                )
            )
            supported = True
        else:
            result.append(excerpt("这条建议的依据未定位", offer, kind="proposal"))
    return _Explanation(tuple(result) if supported else (), related_found, count)


def submissions(
    views: tuple[Rows, ...],
    question: str,
    names: tuple[str, ...],
    *,
    overview: bool,
    why: bool,
    status: bool,
    compare: bool,
    previous: tuple[tuple[tuple[int, ...], ...], ...],
    edition: str | None = None,
    resolve_relations: bool = True,
) -> Guide | None:
    heads = tuple(h for rows in views if (h := opening(rows)))
    if not heads or len(heads) != len(views):
        return None
    covers = tuple(h.show() for h in heads)
    if status:
        return Guide(
            "能证明会议采纳或标准生效吗",
            "这些文件给出了署名、题目和提交用途。仅凭它们无法确认哪项提议已通过。请核对对应会议的结论，标准要求还要核对正式规范和版本。",
            covers,
            "status",
            continued=bool(previous),
        )
    paired = len(views) > 1
    if all(_SUMMARY.search(h.subject) for h in heads):
        if (
            not (overview or compare)
            or why
            or (paired and (len(heads) != 2 or not shared_title(heads[0].subject, heads[1].subject)))
        ):
            return None
        sections = tuple(_discussion(rows) for rows in views)
        if not all(sections):
            return None
        return Guide(
            "两份小结各在讨论什么" if paired else "讨论范围和一项具体观察",
            ("按勾选顺序并列同一主题的讨论记录。后文没再提到的内容不能据此认定已经取消。" if paired else "")
            + "小结中的提议、观察和讨论意见都不能单独证明标准生效。",
            tuple(a + b for a, b in zip(covers, sections, strict=True)),
            "compare" if paired else "overview",
            ("这些提议已经被采纳了吗？",),
        )
    if not (overview or why or edition or re.search(r"建议|提议|观点|主张|recommend|propos", question, re.I)):
        return None
    if any(_SUMMARY.search(h.subject) for h in heads):
        return None
    offers = tuple(_proposals(r, h) for r, h in zip(views, heads, strict=True))
    if not all(offers):
        return None
    groups = []
    explanation = None
    for idx, (rows, head, all_offers, cover) in enumerate(zip(views, heads, offers, covers, strict=True)):
        if why:
            if not previous:
                return None
            chosen = [r for r in all_offers if r.at in previous[idx]]
            if resolve_relations:
                terms = tuple(s for s in names if not pattern((s,)).search(head.name))
                explanation = _explain_each(chosen, rows, terms)
                reason = explanation.quotes
            else:
                # Reconstruct records saved by the original selector.
                reason = next((p for r in chosen if (p := _reason(r, rows))), None)
            if not reason:
                return None
            groups.append((cover[0], *reason))
            continue
        literals = [pattern((s,)) for s in names if not pattern((s,)).search(head.name)]
        subset = [r for r in all_offers if all(p.search(r.clean) for p in literals)]
        if not subset and overview and all(p.search(head.subject) for p in literals):
            subset = list(all_offers)
        if not subset:
            return None
        if paired:
            # For a side-by-side view prefer an explicit rationale, then shared
            # terminology. Common words do not imply agreement or opposition.
            other = {w for j, group in enumerate(offers) if j != idx for p in group for w in words(p.clean)}
            subset.sort(key=lambda p: (bool(_basis(p.text)), len(words(p.clean) & other)), reverse=True)
        chosen = subset[: 1 if paired or not (overview or edition) else 2]
        groups.append((*cover, *(excerpt("文中建议", r, kind="proposal") for r in chosen)))
    if why:
        if explanation and not paired:
            several = explanation.count > 1
            if several or explanation.related:
                return Guide(
                    "分别核对每条建议的依据" if several else "这条建议与作者的判断",
                    ("按上一答分开核对各项建议。" if several else "")
                    + (
                        "同一小节的判断只说明对应参数的适用条件，不能把它当成整项提案的原因。"
                        if explanation.related
                        else "未找到明确依据的建议单独标出。"
                    ),
                    tuple(groups),
                    "find",
                    continued=True,
                )
        return Guide(
            "各自的考虑" if paired else "这条建议的依据",
            "以下按原文列出与上次建议相连的考虑。不同建议的目标和限制分别看。",
            tuple(groups),
            "compare" if paired else "find",
            continued=True,
        )
    if edition:
        return Guide("核对所选版本的原文", edition, tuple(groups), "find")
    examples = (
        "各自的建议摘自不同材料。不能仅凭并列就判断两方意见相反。"
        if paired
        else "按所选文件的原文署名列出建议。"
    )
    return Guide(
        "对照署名和建议" if paired else "这份材料主张什么",
        examples + "这些是作者的建议，不能据此认定会议已经采纳。",
        tuple(groups),
        "compare" if paired else "overview",
        ("哪些已被会议采纳？",),
        names,
    )
