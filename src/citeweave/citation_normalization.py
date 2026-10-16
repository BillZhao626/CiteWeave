"""Unambiguous presentation conversion over an already observed whitelist."""

import re

GROUP = re.compile(
    r"\((E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)*)\)|（(E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)*)）|\[(E[1-9][0-9]*(?:[、,，] *E[1-9][0-9]*)+)\]"
)


def normalize_observed_citations(answer, citations):
    available = {}
    for c in citations:
        if c.label in available and available[c.label] != c:
            raise ValueError("CITATION_ID_AMBIGUOUS")
        available[c.label] = c
    changes = []

    def replace(match):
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
            )
        )
        return replacement

    return GROUP.sub(replace, answer), changes
