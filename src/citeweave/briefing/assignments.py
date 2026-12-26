"""Find explicit work assignments in minutes without borrowing a nearby date."""

from __future__ import annotations

import re

from .contract import Assignment, QuoteMark

# Read roles in prose. A heading, a list of attendees, nomination, or a
# future-tense event alone cannot appoint somebody to a job.
_MOOD = re.compile(
    r"如果|若|如获|倘|一旦|假设|除非|待批|建议|提议|提案|拟由|提请|暂拟|设想|可能|考虑由|希望|拟请|尚未|待定|不再|尚无|未获|(?:没有|未)(?:通过|批准)|无需|不负责|拒绝|传闻|据说|未同意|[?？“”「」《》]"
)
_QUESTION = re.compile(r"是否|可否|能否")
_RETRACTED = re.compile(
    r"撤[销回]|取消(?:该|此|上述|原|了)|(?:安排|分工|任务|方案|计划|决定).{0,10}(?:作废|取消|撤销|失效)|改由|暂缓(?:执行|实施)|不再负责"
)
_HOLDER = re.compile(
    r"(?:队|部|组|方|处|科|办|局|公司|中心|委员会|办公室|团队|代表|人员?|者|商|师|主管|员|经理|秘书|主任|同学)$"
)
_PREFIX = r"(?:[•·\-–—]\s*|\d+[.、]\s*|[（(][一二三四五六七八九十\d]+[）)]\s*)?"
_DUTY = re.compile(
    _PREFIX + r"(?:(?P<by>由)|请)?(?P<actor>[\u3400-\u9fff]{2,16}?|[A-Za-z][A-Za-z0-9_-]{1,31})\s*"
    r"(?P<signal>将负责|负责|牵头|承诺|将|须|需|应当|必须|在|于|提供|承担|安排|落实|执行|提交|办理)"
    r"(?P<rest>.*)"
)
_INVALID = re.compile(
    r"(?:由|建议|会议|决定|提议|通知|请|按照|有关|随后|原来|已经|不得|如|假设|希望|不|是|按|协商|关于|未|参加|申请|以及|没有|计划|谁|某|暂|原定|在|与|和|及|或|应当|确定|需要|本次|各自|指派|安排|能否|那|应$|这项)"
)
_DATE = (
    r"(?:(?:\d{4}\s*年\s*)?\d{1,2}\s*月\s*\d{1,2}\s*[日号]|"
    r"(?:本|这|下)?(?:周|星期|礼拜)[一二三四五六日天]|(?:今|明|后)天|"
    r"(?:\d+|[一二两三四五六七八九十]+)\s*个?\s*(?:工作日|自然日|天|小时)(?=\s*内))"
)
_WHEN = re.compile(
    r"^(?:负责|安排)?(?:最迟|务必|不晚于)?(?:于|在)?\s*"
    rf"(?P<date>{_DATE}(?:\s*(?:上午|下午|中午|晚上))?(?:\s*\d{{1,2}}\s*(?:点|时)(?:半|\s*\d{{1,2}}分)?)?(?:\s*(?:之?前|以?内))?)"
)


def assignments(text: str, label: str, *, assigned_work: bool = True) -> tuple[Assignment, ...]:
    """Offsets are in the untouched excerpt. No cross-comma date transfer."""
    if len(text) > 820 or _RETRACTED.search(text):
        return ()
    result = []
    for sentence in re.finditer(r"[^。！？；;\n?]+[。！？；;\n?]?", text):
        if _MOOD.search(sentence[0]):
            continue
        for clause in re.finditer(r"[^，,。！？；;\n?]+", sentence[0]):
            fragment = clause[0]
            # Object before 由 stays in the visible quotation.
            start = fragment.find("由")
            if start == -1:
                start = len(fragment) - len(fragment.lstrip())
            m = _DUTY.fullmatch(fragment[start:])
            if (
                not m
                or _INVALID.search(m["actor"])
                or _QUESTION.search(sentence[0], 0, clause.start() + start + m.end("signal"))
                or (start > 0 and m["by"] and _INVALID.search(fragment[:start]))
            ):
                continue
            if assigned_work and re.fullmatch(
                "双方|各方|两方|我方|对方|各位|所有人|大家|个人|本人|他们|对接人|相关人员|有关人员",
                m["actor"],
            ):
                continue
            signal = m["signal"]
            tail = m["rest"].strip()
            named = bool(m["by"] or signal in {"承诺", "负责", "牵头", "承担", "将负责"})
            if not named and (
                signal not in {"将", "须", "必须", "应当", "需"} or not _HOLDER.search(m["actor"])
            ):
                continue
            if signal in {"在", "于"} and not m["by"]:
                continue
            if not m["by"] and (
                len(tail) < 2 or tail.startswith(("人员为", "人是", "方为", "吗", "的是谁", "由"))
            ):
                continue
            base = sentence.start() + clause.start() + start
            actor = QuoteMark(label=label, start=base + m.start("actor"), end=base + m.end("actor"))
            match = _WHEN.match(m["rest"]) if signal not in {"提交", "办理", "提供", "执行", "落实"} else None
            if (
                match
                and not m["rest"][match.end() :].lstrip().startswith("的")
                and len(m["rest"][match.end() :].strip()) >= 2
            ):
                begin = base + m.start("rest")
                timing = QuoteMark(
                    label=label, start=begin + match.start("date"), end=begin + match.end("date")
                )
                due = match["date"].endswith(("前", "内")) or "最迟" in match[0] or "不晚于" in match[0]
                result.append(Assignment(actor=actor, timing=timing, relation="by" if due else "planned"))
            else:
                # A general eligibility or attendance obligation does not
                # establish a discrete follow-up. Require a work signal, a
                # dated obligation or an express allocation to a party.
                if assigned_work and not named and signal != "将":
                    continue
                result.append(Assignment(actor=actor))
    return tuple(result)
