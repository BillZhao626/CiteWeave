"""Local, conservative checks on a *single* translated evidence group.

These checks are necessary, never evidence of full semantic equivalence.
A failed sentence has no authority. The extract and its locators remain usable.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass

from .contract import ReadPoint, ReadResult
from .gloss import key, paragraph, targets

_GUARDS = (
    ("study", r"\b(?:study|studied|studying|investigate|explore)\b|研究|探讨", r"研究|探讨|讨论|考察|分析"),
    (
        "conditional",
        r"\bif\s+(?:\w+\s+)?introduced\b|若引入",
        r"(?:若|如|假设|在|倘若|一旦).{0,13}(?:引入|采用)|(?:引入|采用).{0,8}(?:时|后|情况下|前提)",
    ),
    (
        "condition",
        r"\b(?:if|unless|provided that|except|excepting|subject to)\b|如果|除非",
        r"如|若|假设|仅|当|一旦|除|前提|情况下|时|适用|条件|须|取决于",
    ),
    ("beyond", r"\bbeyond\b|超出", r"超过|超出|以外|之外|超越|外的|高于|更大|超越"),
    ("consider", r"\bconsider(?:s|ing|ed)?\b|应考虑", r"考虑|纳入|考量|参考|研究"),
    ("example", r"\be\.g\.|\bfor example\b|例如|举例", r"例如|比如|如|可通过|举例|例子|可以|可采用"),
    (
        "optional",
        r"\boptional(?:ly)?\b|可选",
        r"可选|自行选择|非必[选须需]|无须|不(?:是|作)?强制|可以选择|不必|不要求",
    ),
    (
        "open",
        r"\b(?:FFS|TBD|unresolved|no consensus|not agreed|not yet decided)\b|待定|未决",
        r"待定|仍待|待[研究讨确认明确决定商]|未[确决定]|不确定|未达成|有待|尚待|另议|未有定论|未解决|进一步[讨研]|悬而未决|未形成",
    ),
    ("direction", r"\b(?:UL|uplink)\b|上行", r"上行|(?<![A-Z])UL(?![A-Z])"),
    ("direction", r"\b(?:DL|downlink)\b|下行", r"下行|(?<![A-Z])DL(?![A-Z])"),
    (
        "band-limit",
        r"(?:\bup to\b|<=|≤|不超过)\s*\d",
        r"不(?:超过|大于|高于|多于)|至多|最多|上限|以内|及以下|小于或等于|≤|<=|最大为",
    ),
    ("mandatory", r"\b(?:mandatory|must)\b|必须", r"必须|应(?:当)?|强制|要求|须|必选|必需|需要|禁止|不得"),
    ("negative", r"\b(?:without|cannot|not|never)\b|不得|禁止", r"不|无|未|否|禁|避免|除|拒|免"),
    (
        "prohibition",
        r"\b(?:cannot|shall not|must not)\b|不得|禁止",
        r"不能|不应|不得|不可|禁止|不允许|不支持",
    ),
    (
        "uncertainty",
        r"\b(?:if any|as applicable|if applicable|where applicable|if available)\b",
        r"如|若|适用|当|可选|存在|有的话|视情况",
    ),
    ("evaluation", r"\bevaluat(?:e|ion|ed|ing)\b|评估", r"评估|评测|评价|测试|测量|考查|考察"),
)
_RULES = tuple((name, re.compile(left, re.I), re.compile(right, re.I)) for name, left, right in _GUARDS)
_DIGIT = re.compile(r"(?<![a-zA-Z])\d+(?:\.\d+)?")
_CODE = re.compile(
    r"(?<![a-zA-Z0-9])[A-Z]{2,}[A-Z0-9]*(?![a-zA-Z0-9])|(?<![a-zA-Z0-9])[A-Z]\d+(?![a-zA-Z0-9])"
)
_NUMBERED = re.compile(
    r"(?<![A-Za-z\d])(\d+(?:\.\d+)?)(?:\s*(?:~|至|—|–|-|to)\s*(\d+(?:\.\d+)?))?\s*[- ]?(bits?(?![A-Za-z])|比特|位|[KMGT]?Hz(?![A-Za-z])|dB(?![A-Za-z])|ms(?![A-Za-z])|毫秒|%|[天元周]|万元|个月|工作日|(?:business days?|working days?|days?|weeks?|months?)(?![A-Za-z]))",
    re.I,
)


# Count limits may be unitless. A retained larger bound cannot stand in
# for the smaller bound elsewhere in the same statement.
_BOUNDED = re.compile(
    r"(?i)(?:\b(?:at\s+(?:most|least)|up\s+to|no\s+more\s+than|fewer\s+than|more\s+than|above|below|within|minimum|maximum|max\.?|min\.?)|不超过|至少|最多|不少于|不得多于|[<>≤≥]=?)(?:\s+(?:of|is|be|the|a|number|equal|to)){0,4}\s*(\d+(?:\.\d+)?)(?![\dA-Za-z]|\.\d)"
)
_SCALAR = re.compile(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?(?![\d]|\.\d)")


def _units(s: str) -> set[tuple[str, str]]:
    result = set()
    for lo, hi, unit in _NUMBERED.findall(s):
        u = unit.casefold()
        u = {
            "bits": "bit",
            "比特": "bit",
            "位": "bit",
            "毫秒": "ms",
            "days": "天",
            "day": "天",
            "week": "周",
            "weeks": "周",
            "month": "个月",
            "months": "个月",
            "working days": "工作日",
            "working day": "工作日",
            "business days": "工作日",
            "business day": "工作日",
        }.get(u, u)
        result.add((lo, u))
        if hi:
            result.add((hi, u))
    return result


@dataclass(frozen=True)
class Review:
    point: ReadPoint
    text: str
    issues: tuple[str, ...]
    methods: tuple[str, ...] = ()


def _upgraded(evidence: str, text: str) -> bool:
    # A meeting may own a future decision without having made it. Allow
    # an assignment only when the source explicitly delegates that decision.
    delegated = re.search(
        r"\b(?:up to|left to|deferred to|for)\b[^.!?\n]{0,90}\b(?:decision|to decide|approval|determination)\b|交由[^。]{1,38}决定",
        evidence,
        re.I,
    )
    if re.search(
        "已(?:经)?(?:确定|同意|决定|批准|采纳|通过)|(?<!未)(?<!未能)达成共识|通过了|决定了|已正式", text
    ):
        return True
    assigned = re.compile(r"由[^。，；？！\n]{1,36}会议决定(?=[。；\s]|$)")
    clause = assigned.sub("", text) if delegated else text
    return bool(re.search("会议决定", clause))


_MONTHS = "January February March April May June July August September October November December".split()
_RELATIVE_MONTH = re.compile(r"\b(?i:(after|before))\s+(" + "|".join(_MONTHS) + r")\b(?![ \t]+\d)")
_MONTH_TARGET = re.compile(r"(?<!\d)(1[0-2]|[1-9])\s*月\s*(?:之|以)?(前|后)")


def _translated_months(source: str, translation: str) -> tuple[str, bool]:
    """Consume only proven calendar literals, never grant a new numeric value."""
    expected = [
        (_MONTHS.index(m[2]) + 1, "后" if m[1].casefold() == "after" else "前")
        for m in _RELATIVE_MONTH.finditer(source)
    ]
    actual = [(int(m[1]), m[2]) for m in _MONTH_TARGET.finditer(translation)]
    if not expected:
        return translation, True
    if actual != expected:
        return translation, False
    return _MONTH_TARGET.sub(" ", translation), True


def _proposal_limits(evidence: str, note: str) -> list[str]:
    """Preserve a recommendation and its comparator without inventing progress."""
    errors = []
    progress = re.search(
        r"(?:尚|仍|暂)?未(?:完成|结束|开始|进入|进行|开展|启动|通过|采纳)|已(?:经)?(?:完成|结束|开始|进入|开展|启动)|(?:研究|讨论|评估|试验|准备|实施|测试)(?:中|阶段)|正在(?:研究|评估|测试|进行)|尚待(?:确认|评估|研究)",
        note,
    )
    if progress and not re.search(
        r"\b(?:not yet|already|completed|under way|ongoing|in progress|phase|stage|under (?:study|evaluation|discussion))\b|尚未|已完成|阶段",
        evidence,
        re.I,
    ):
        errors.append("added_progress")
    for code in set(_CODE.findall(evidence)):
        if code not in _CODE.findall(note):
            errors.append("subject")
            break
    if _SCALAR.findall(evidence) != _SCALAR.findall(note):
        errors.append("parameter_order")
    if re.search(r"\b(?:as (?:a )?reference|for reference)\b", evidence, re.I):
        # Only verify explicitly separated sides of a recommendation. A
        # reference alternative cannot become the recommended primary.
        aside = re.split(r"\b(?:while|whereas|but)\b", evidence, flags=re.I)
        if "参考" not in note or re.search(r"\b(?:may|can)\b", evidence, re.I) and "可" not in note:
            errors.append("reference")
        if len(aside) == 2 and "reference" in aside[1].lower():
            left, right = (set(_CODE.findall(k)) for k in aside)
            titles = re.split(r"[;；,，。]|(?:而|但|同时)", note)
            if not any(
                "参考" in s
                and (right - left) <= set(_CODE.findall(s))
                and not (left - right) & set(_CODE.findall(s))
                for s in titles
            ):
                errors.append("reference")
    return errors


def assess(p: ReadPoint, excerpts: dict[str, str], text: str) -> Review:
    source = paragraph(p, excerpts)
    evidence = unicodedata.normalize("NFKC", "\n".join([source["entry"], *source["clauses"]]))
    if p.category == "open" and len(evidence) < 48:
        evidence = "\n".join([*source["scope"][-1:], evidence])
    x = unicodedata.normalize("NFKC", text).strip()
    errors = []
    if (
        not 6 <= len(x) <= 240
        or not re.search("[一-龥]", x)
        or re.search(
            r"[\x00-\x1f\u200b-\u200f\u202a-\u202e\u2066-\u2069]|<[a-z/]|https?://|\]\(|\[[A-Za-z]\d+\]", x
        )
    ):
        errors.append("text")
    if re.search(
        r"(?:如下|以下(?:内容|条款|选项|方案|建议)?|如下所示|具体如下|以下几点|有以下|[:：])\s*[。.]?$", x
    ):
        errors.append("unfinished")
    numeric_text = x
    if p.record_role:
        calendar = evidence
        if p.category == "summary" and source["scope"] and not _RELATIVE_MONTH.search(calendar):
            # Only the verified row key governs the period in a multicolumn
            # register. It does not supply numeric results or other conditions.
            calendar = source["scope"][-1]
        numeric_text, calendar_ok = _translated_months(calendar, x)
        if not calendar_ok:
            errors.append("date_order")
    if set(_DIGIT.findall(numeric_text)) - set(_DIGIT.findall(evidence)):
        errors.append("number")
    if _units(evidence) != _units(x) or set(_BOUNDED.findall(evidence)) - set(_SCALAR.findall(x)):
        errors.append("quantity")
    symbols = set(_CODE.findall(evidence))
    if p.record_role:
        symbols.update(re.findall(r"\b([A-Z]{2,})s\b", evidence))
    if set(_CODE.findall(x)) - symbols:
        errors.append("symbol")
    # Keeping the acronym while inventing a Chinese expansion passes the
    # set comparison above. Require the document to introduce the abbreviation.
    for code in re.findall(r"[\u4e00-\u9fff]{2,}\s*\(([A-Z]{2,}(?:[ \t]+[A-Z][A-Za-z0-9]*)*)\)", x):
        if not re.search(r"\(\s*" + re.escape(code) + r"\s*\)", evidence):
            errors.append("unverified_expansion")
            break
    for name, rx, want in _RULES:
        if rx.search(evidence) and not want.search(x):
            errors.append(name)
    if p.marker and p.category == "proposal":
        errors.extend(_proposal_limits(evidence, x))
    if p.category == "open" and not re.search("待|未|无共识|仍需|讨论|另议|悬而未决|不确定", x):
        errors.append("lost_open")
    if p.category != "decision" and _upgraded(evidence, x):
        errors.append("voice")
    if "清单未完整解析" in p.qualifications and re.search(
        r"(?:条件|细节|规定|结论|要求|方案).{0,8}未|清单|解析|未说明|未明确|待定|尚无|没有|无具体|并无|未给出|未提及|不详|未提供",
        x,
    ):
        errors.append("gap_inference")
    if not re.search(
        r"\b(?:if|when|subject to|unless|provided that|assuming|condition\w*)\b|如果|若|条件", evidence, re.I
    ) and re.search(r"在条件|如果|若满足|条件满足|视情况|前提是", x):
        errors.append("invented_condition")
    return Review(p, text.strip(), tuple(dict.fromkeys(errors)))


def inspect_notes(
    control: ReadResult, content: str, items: tuple[ReadPoint, ...] | None = None
) -> tuple[Review, ...]:
    items = targets(control) if items is None else items

    def unique(pairs):
        m = dict(pairs)
        if len(m) != len(pairs):
            raise ValueError("reading_note_keys")
        return m

    output = json.loads(content, object_pairs_hook=unique)
    if (
        not isinstance(output, dict)
        or set(output) != {key(i) for i in range(len(items))}
        or not all(isinstance(v, str) for v in output.values())
    ):
        raise ValueError("reading_note_schema")
    text = {e.label: e.text for e in control.excerpts}
    return tuple(assess(p, text, output[key(i)]) for i, p in enumerate(items))
