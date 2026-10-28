"""Bound reported review edits; structural accountability is not semantic entailment."""

import re

REVISION = "reported-review-edits-v1"
SIGNALS = {
    "normative": r"\b(?:MUST(?: NOT)?|SHOULD(?: NOT)?|MAY)\b|必须|不得|应当|不应|可以|允许|禁止",
    "condition": r"\b(?:if|unless|only|except|when|otherwise)\b|如果|若|除非|只有|仅当|否则|条件|前提",
    "negation": r"\b(?:not|never|no)\b|不|未|无",
    "actor_direction": r"\b(?:client|server|sender|receiver|send|receive)\b|客户端|服务器|服务端|发送|接收",
    "numeric": r"(?<![A-Za-z0-9_])(?:0x[0-9A-Fa-f]+|\d+(?:\.\d+)?)(?:ms|bytes|%)?",
}


def _signals(text):
    return {name: re.findall(pattern, text, flags=re.IGNORECASE) for name, pattern in SIGNALS.items()}


def audit_review_edits(draft, revised, findings):
    """Preserve every unreported byte and bind each changed region to one finding.

    Ambiguous/overlapping excerpts and repeated protected anchors fail closed.
    This intentionally does not translate sources or certify a reported change.
    """
    if len(draft) > 20000 or len(revised) > 20000:
        raise ValueError("generation_review_edit_bound")
    ranges = []
    for ordinal, finding in enumerate(findings):
        old = finding.draft_excerpt
        start = draft.find(old)
        if start < 0 or draft.find(old, start + 1) >= 0:
            raise ValueError("generation_review_edit_ambiguous")
        ranges.append((start, start + len(old), ordinal, finding))
    ranges.sort(key=lambda r: r[0])
    if not ranges or any(a[1] >= b[0] for a, b in zip(ranges, ranges[1:])):
        raise ValueError("generation_review_edit_overlap")
    prefix, suffix = draft[: ranges[0][0]], draft[ranges[-1][1] :]
    if (
        len(revised) < len(prefix) + len(suffix)
        or not revised.startswith(prefix)
        or not revised.endswith(suffix)
    ):
        raise ValueError("generation_review_unreported_edit")
    cursor = len(prefix)
    limit = len(revised) - len(suffix)
    changes = []
    for index, (start, end, ordinal, finding) in enumerate(ranges):
        if index + 1 < len(ranges):
            protected = draft[end : ranges[index + 1][0]]
            boundary = revised.find(protected, cursor, limit)
            if boundary < 0:
                raise ValueError("generation_review_unreported_edit")
            if revised.find(protected, boundary + 1, limit) >= 0:
                raise ValueError("generation_review_edit_ambiguous")
        else:
            protected, boundary = "", limit
        old, new = draft[start:end], revised[cursor:boundary]
        if old == new:
            raise ValueError("generation_review_finding_without_edit")
        before, after = _signals(old), _signals(new)
        changes.append(
            dict(
                finding_index=ordinal,
                category=finding.category,
                draft_start=start,
                draft_end=end,
                revised_start=cursor,
                revised_end=boundary,
                before=old,
                after=new,
                evidence=[e.model_dump(mode="json") for e in finding.evidence],
                changed_signal_categories=[k for k in SIGNALS if before[k] != after[k]],
                before_signals=before,
                after_signals=after,
            )
        )
        cursor = boundary + len(protected)
    if cursor != limit:
        raise ValueError("generation_review_unreported_edit")
    return dict(
        revision=REVISION,
        edits=changes,
        unchanged_bytes="ALL_OUTSIDE_REPORTED_UNAMBIGUOUS_FINDINGS",
        semantic_entailment="UNVERIFIED_SIGNALS_ARE_NOT_SEMANTIC_PROOF",
    )
