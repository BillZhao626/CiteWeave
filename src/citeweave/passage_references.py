"""Recover an explanation referencing both ends of a documented call."""

import re

from citeweave.passage_edges import sequence
from citeweave.passage_links import offer

DEFINITION = re.compile(r"^\s+(?:async )?def ([A-Za-z_]\w*)\([^)]*\)\s*:\s*$")
CALL = re.compile(r"^\s+((?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*)\(")
MARK = re.compile(r"^\.{2} code-block:: \w+\s*$")
QUOTED = re.compile(r"(?<!\x60)(\x60{1,2})([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)(?:\(\))?\1(?!\x60)")
EFFECT = re.compile(
    r"\b(?:why|after|subsequent|outcome|happens?|continue|effect|return|remaining|result)\b", re.I
)


def references(regions, atoms, prior, query):
    """Join when the following discussion cites the caller and the callee.

    The link is structural, never inferred from ordering alone. The caller
    must contain an actual call in the selected text. Only the matched
    discussion is added, never an intervening unrelated code example.
    """
    named = set(re.findall(r"(?<![.\w])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*\(", query))
    if not named or not EFFECT.search(query):
        return
    from citeweave.retained_passages import sentences

    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        visible = r["selected"]
        for paragraph in sentences(r, atoms):
            if set(paragraph) <= prior or atoms[paragraph[0]].text[:1].isspace():
                continue
            names = {m[2] for m in QUOTED.finditer(" ".join(atoms[e].text for e in paragraph))}
            if len(names) < 2:
                continue
            start = ids.index(paragraph[0])
            origin = []
            definitions = []
            for i in range(1, start):
                if ids[i] not in visible:
                    continue
                m = DEFINITION.match(atoms[ids[i]].text)
                if not m or m[1] not in names:
                    continue
                definitions.append(i)
                if (
                    ids[i] not in prior
                    or not set(ids[i - 1 : start]) <= visible
                    or not MARK.fullmatch(atoms[ids[i - 1]].text)
                ):
                    continue
                calls = set()
                guards = {m[1]}
                indent = len(atoms[ids[i]].text) - len(atoms[ids[i]].text.lstrip())
                for k in ids[i + 1 : start]:
                    row = atoms[k].text
                    if len(row) - len(row.lstrip()) <= indent:
                        break
                    check = re.match(
                        r"^\s+(?:if|elif|while)\s+(?:not\s+)?([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*\(", row
                    )
                    if k in prior and check:
                        guards.add(check[1])
                    hit = CALL.match(row)
                    if k in prior and hit and hit[1] in names - {m[1]}:
                        calls.add(hit[1])
                if (
                    len(calls) == 1
                    and (guards - calls) & named
                    and sequence(ids[i - 1 : start] + paragraph, atoms)
                ):
                    origin.append((i, calls))
            if len(origin) == len(definitions) == 1:
                yield offer("call_explanation", pid, r, paragraph)
