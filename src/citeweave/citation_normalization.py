"""Unambiguous presentation conversion over an already observed whitelist."""

import re

GROUP = re.compile(
    r"\((E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)*)\)|（(E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)*)）|\[(E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)+)\]"
)
RANGE = re.compile(r"\[(E[1-9][0-9]*)(?:\][ \t]*[-–—][ \t]*\[|[ \t]*[-–—][ \t]*)(E[1-9][0-9]*)\]")
GROUP_OR_RANGE = re.compile(GROUP.pattern + "|" + RANGE.pattern)


def normalize_observed_citations(answer, citations, *, ranges=False):
    available = {}
    for c in citations:
        if c.label in available and available[c.label] != c:
            raise ValueError("CITATION_ID_AMBIGUOUS")
        available[c.label] = c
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
