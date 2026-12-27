"""Bound an explicit topic in a request for a signed recommendation.

The same grammar is used after resolving publisher names and before selecting
recommendations. It cannot select a version, authorize a file or supply evidence.
"""

from __future__ import annotations

import re

# Keep the user's noun phrase intact. In particular, never match a familiar
# substring inside an unfamiliar phrase and silently discard its qualifier.
_REQUEST = re.compile(
    r"(?:请问\s*)?(?:各方|(?P<both>双方)|各家|(?:这|那)?(?P<count>[几两二三四2-4])家(?:公司|厂商)?)?\s*"
    r"(?:对(?:于)?|针对|关于)\s*(?P<subject>[A-Za-z0-9_.\u3400-\u9fff -]{2,70}?)\s*"
    r"(?:分别|各自|都)?(?:有|提出了?|提了|给出了?)(?:什么|哪些|何)(?:具体)?(?:建议|提议|提案)[？?。]?"
)
_OBJECT = re.compile(r"([A-Za-z][A-Za-z0-9_.-]{1,39})(?:(?: *的 *| +)?([\u3400-\u9fff]{2,28}))?")
_NOUN = re.compile(r"[\u3400-\u9fff]{2,28}")
_OTHER = re.compile(
    r"这|那|它|他们|什么|哪|所有|全部|其他|取消|撤|不|没|排除|除了|以及|和|或者|分别|是否|采纳|共识|通过|标准"
)


def party_count(token: str) -> int:
    """Read a validated number of distinct submissions, never a rank."""
    return int(token) if token.isascii() else "一二三四".index(token.replace("两", "二")) + 1


def followup_term(question: str) -> str | None:
    """Preserve the whole potentially new phrase. An operator or referent is not a new topic."""
    match = re.fullmatch(r"(?:那么|那|还有)\s*([\u3400-\u9fff]{2,28})\s*呢[？?。]?", question.strip())
    if not match:
        return None
    term = match[1]
    if _OTHER.search(term) or re.search(
        r"它|他们|刚才|谁|哪|之前|上次|前者|后者|切换|原文|文档|文件|资料|公司|厂商|家$|家[的说提]|提案|建议|改看|改为|只看|全文|恢复|另外|方面$|^个",
        term,
    ):
        return None
    return term


def requested_parties(question: str) -> int | None:
    """A quantified question can limit an existing set but cannot create one."""
    match = _REQUEST.fullmatch(question.strip())
    if not match:
        return None
    if match["both"]:
        return 2
    if match["count"] and match["count"] != "几":
        return party_count(match["count"])
    return None


def proposal_subject(question: str) -> tuple[str, ...]:
    """Return a literal subject or one identifier plus one required aspect."""
    match = _REQUEST.fullmatch(question.strip())
    if not match:
        return ()
    subject = match["subject"].strip()
    if _OTHER.search(subject):
        return ()
    if _NOUN.fullmatch(subject):
        return (subject,)
    if identifier := _OBJECT.fullmatch(subject):
        name, aspect = identifier.groups()
        if name.isupper() or any(c.isdigit() for c in name):
            return (name, aspect) if aspect else (name,)
    return ()
