"""Consecutive worked examples for an operator shared by two input syntaxes."""

import re

from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_links import offer
from citeweave.passage_related import OPTION, neighborhoods
from citeweave.retained_passages import BLOCKS

EXTRA_LIMIT = 7168
UNIT = "operator_examples"
MAX_LINES = 14
TOKEN = re.compile(r"`{2}([^`\r\n]+)`{2}")


def bullets(rows, start):
    stop = start
    while stop < len(rows) and rows[stop].startswith("* "):
        if not TOKEN.search(rows[stop]):
            return None
        stop += 1
    # A known successor proves that this list ends here.
    if stop - start >= 2 and stop < len(rows) and re.match(r"^[A-Z]", rows[stop]):
        return stop
    return None


def units(region, atoms, prior, symbols, subjects):
    """Two enumerations linked by a complete rule. Never carry a partial final list."""
    ids = region["ids"]
    rows = [atoms[e].text.strip() for e in ids]
    for start, head in enumerate(rows):
        if (
            not re.match(r"^[A-Z]\w+\s", head)
            or not head.endswith(":")
            or not TOKEN.search(head)
            or head.split()[0].lower() not in subjects
        ):
            continue
        first = bullets(rows, start + 1)
        if not first:
            continue
        for i in range(first, min(len(ids), start + MAX_LINES)):
            if rows[i].startswith(("..", "* ", "#", "===", "---")):
                break
            if not rows[i].endswith(":"):
                continue
            second = bullets(rows, i + 1)
            if not second or second - start > MAX_LINES:
                break
            bridge = ids[first : i + 1]
            body = ids[start:second]
            matched = [
                e
                for e in bridge
                if e in region["rank"] and any(symbols.intersection(s) for s in TOKEN.findall(atoms[e].text))
            ]
            if matched and not prior.intersection(body) and sequence(ids[start : second + 1], atoms):
                yield body, [ids[start:first], bridge, ids[i + 1 : second]], matched
            break


def blocks(repo, children, ranked, atoms, prior, query, version, audit):
    # Only comparisons with multiple distinct switches and a nontrivial pattern operand.
    if len(set(OPTION.findall(query))) < 2:
        return
    symbols = set()
    if re.search(r"\w\*|\*\w", query):
        symbols.add("*")
    if re.search(r"\w\?\w", query):
        symbols.add("?")
    if not symbols:
        return

    def signal(text):
        return any(symbols.intersection(s) for s in TOKEN.findall(text))

    subjects = words(" ".join(atoms[k].text for k in prior))
    possible = {}
    for pid, r in neighborhoods(repo, children, ranked, atoms, version, audit, signal, lookbehind=6):
        for ids, records, matched in units(r, atoms, prior, symbols, subjects):
            candidate = offer(UNIT, pid, r, ids, records=records, matched=matched)
            possible.setdefault(tuple(ids), {**candidate, "score": -2})
    if len(possible) == 1:
        yield next(iter(possible.values()))


def closes_pair(entry):
    if not isinstance(entry, dict) or entry.get("unit") != UNIT or "continuation" in entry:
        return False
    rows = entry.get("records")
    if not isinstance(rows, list) or len(rows) != 3 or not all(isinstance(g, list) for g in rows):
        return False
    ids = entry.get("ids")
    match = entry.get("matched")
    return (
        len(rows[0]) >= 3
        and bool(rows[1])
        and len(rows[2]) >= 2
        and isinstance(ids, list)
        and len(ids) <= MAX_LINES
        and ids == sum(rows, [])
        and all(isinstance(x, str) for x in ids)
        and len(set(ids)) == len(ids)
        and isinstance(match, list)
        and bool(match)
        and all(e in rows[1] for e in match)
    )


def serialized_limit(pack, cfg):
    if getattr(cfg, "structural_passage_selection", None) == BLOCKS and len(pack.seed_child_ids) == 8:
        from citeweave.passage_operands import admit_operand_anchor

        if admit_operand_anchor(pack, cfg):
            return EXTRA_LIMIT
    return 6400
