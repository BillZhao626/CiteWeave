"""Recover a ranked interior qualifier only with its verified physical sentence."""

import re

from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_links import offer


def interiors(regions, atoms, prior, query):
    """The seed may contain only the middle of a rule. Never match by repeated text alone."""
    from citeweave.retained_passages import sentences

    hits = []
    q = words(query)
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        rows = list(sentences(r, atoms))
        for i, ids in enumerate(rows):
            if len(ids) < 3 or ids[0] in prior or ids[-1] in prior or not sequence(ids, atoms):
                continue
            visible = [e for e in ids if e in prior]
            if not visible or not any(e in r["rank"] for e in visible):
                continue
            interior = " ".join(atoms[e].text.strip() for e in visible)
            if (
                not interior.endswith(",")
                or not re.search(
                    r"(?i)\b(?:other than|unless|never|excluding|except|without|only if|provided|otherwise|not)\b",
                    interior,
                )
                or len(q & words(interior)) < 2
            ):
                continue
            if not re.search(
                r"(?i)\b(?:first|when|if|once|after|each|every|whenever|while|before)\b", atoms[ids[0]].text
            ):
                continue
            if not re.match(r"^[a-z]", atoms[ids[-1]].text.strip()):
                continue
            group = ids.copy()
            if i + 1 < len(rows):
                nxt = rows[i + 1]
                text = " ".join(atoms[e].text.strip() for e in nxt)
                if (
                    not prior.intersection(nxt)
                    and re.search(r"\bthen\b", text, re.I)
                    and re.search(r"(?i)^(?:no|only|this|it)\b", text)
                    and words(text) & q
                    and sequence([*ids, *nxt], atoms)
                ):
                    group.extend(nxt)
            hits.append(offer("interior_condition", pid, r, group))
    if len(hits) == 1:
        yield hits[0]
