"""Unambiguous presentation conversion over an already observed whitelist."""

import re

GROUP = re.compile(
    r"\((E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)*)\)|（(E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)*)）|\[(E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)+)\]"
)
RANGE = re.compile(r"\[(E[1-9][0-9]*)(?:\][ \t]*[-–—][ \t]*\[|[ \t]*[-–—][ \t]*)(E[1-9][0-9]*)\]")
GROUP_OR_RANGE = re.compile(GROUP.pattern + "|" + RANGE.pattern)

# Explicit citation expressions inside a complete matching pair only. Bare E
# words and ordinary parenthetical prose remain ordinary answer text.
_TERM = r"E[0-9]+(?:[ \t]*[-–—][ \t]*E[0-9]+)?"
_EXPRESSION = rf"[ \t]*{_TERM}(?:[ \t]*[、,，][ \t]*{_TERM})*[ \t]*"
_PAREN_EXPRESSION = rf"\((?P<ascii_expression>{_EXPRESSION})\)|（(?P<wide_expression>{_EXPRESSION})）"
EXPRESSION_OR_LEGACY = re.compile(_PAREN_EXPRESSION + "|" + GROUP_OR_RANGE.pattern)


def normalize_observed_citations(answer, citations, *, ranges=False, expressions=False):
    available = {}
    for c in citations:
        if c.label in available and available[c.label] != c:
            raise ValueError("CITATION_ID_AMBIGUOUS")
        available[c.label] = c
    if expressions:
        if not ranges:
            raise ValueError("CITATION_EXPRESSION_REQUIRES_RANGES")
        return _normalize_expressions(answer, citations, available)
    changes = []

    def replace(match):
        is_range = ranges and match.group(4) is not None
        if is_range:
            start, end = int(match.group(4)[1:]), int(match.group(5)[1:])
            # Bound work before expansion; every intermediate label must exist.
            if not 1 <= end - start + 1 <= len(available):
                raise ValueError("CITATION_RANGE_INVALID")
            labels = ["E" + str(i) for i in range(start, end + 1)]
        else:
            labels = re.split(r"[、,，] *", next(g for g in match.groups() if g is not None))
        if any(label not in available for label in labels):
            raise ValueError("CITATION_ID_INVALID")
        replacement = "".join("[" + label + "]" for label in labels)
        changes.append(
            dict(
                start=match.start(),
                end=match.end(),
                original=match.group(),
                replacement=replacement,
                identities=[
                    dict(
                        label=label,
                        evidence_id=str(available[label].evidence_id),
                        version=str(available[label].span.scope.revision_id),
                    )
                    for label in labels
                ],
                **({"form": "observed-inclusive-range-v2"} if is_range else {}),
            )
        )
        return replacement

    return (GROUP_OR_RANGE if ranges else GROUP).sub(replace, answer), changes


def _expression_labels(expression, available):
    labels = []
    for term in re.split(r"[、,，]", expression):
        match = re.fullmatch(r"[ \t]*(E[0-9]+)(?:[ \t]*[-–—][ \t]*(E[0-9]+))?[ \t]*", term)
        if match is None:
            raise ValueError("CITATION_EXPRESSION_INVALID")
        start, end = match.group(1), match.group(2)
        endpoints = (start,) if end is None else (start, end)
        if any(not re.fullmatch(r"E[1-9][0-9]*", label) for label in endpoints):
            raise ValueError("CITATION_EXPRESSION_INVALID")
        if any(label not in available for label in endpoints):
            raise ValueError("CITATION_ID_INVALID")
        if end is None:
            expanded = (start,)
        else:
            first, last = int(start[1:]), int(end[1:])
            if not 1 <= last - first + 1 <= len(available):
                raise ValueError("CITATION_RANGE_INVALID")
            expanded = tuple("E" + str(i) for i in range(first, last + 1))
            if any(label not in available for label in expanded):
                raise ValueError("CITATION_ID_INVALID")
        # One expression binds a set of observed identities in first-use order.
        # Deduplicate repeated interval members to bound output by the whitelist.
        labels.extend(label for label in expanded if label not in labels)
    return labels


def _normalize_expressions(answer, citations, available):
    changes = []

    def replace(match):
        expression = match.group("ascii_expression") or match.group("wide_expression")
        if expression is None:
            # Existing square groups/ranges retain their exact established
            # conversion and identity proof under the new profile as well.
            replacement, legacy = normalize_observed_citations(match.group(), citations, ranges=True)
            for change in legacy:
                changes.append(
                    dict(change, start=match.start() + change["start"], end=match.start() + change["end"])
                )
            return replacement
        labels = _expression_labels(expression, available)
        replacement = "".join("[" + label + "]" for label in labels)
        changes.append(
            dict(
                start=match.start(),
                end=match.end(),
                original=match.group(),
                replacement=replacement,
                form="observed-parenthetical-expression-v3",
                identities=[
                    dict(
                        label=label,
                        evidence_id=str(available[label].evidence_id),
                        version=str(available[label].span.scope.revision_id),
                    )
                    for label in labels
                ],
            )
        )
        return replacement

    return EXPRESSION_OR_LEGACY.sub(replace, answer), changes
