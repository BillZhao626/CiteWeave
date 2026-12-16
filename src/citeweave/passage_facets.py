"""Recover an omitted pair or rule only from an existing physical ranking."""

import re
from itertools import pairwise

from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_links import offer
from citeweave.passage_related import FUNCTION, OPTION, ROLE, named_functions, neighborhoods
from citeweave.retained_passages import END, sentences

CELL = re.compile(r"\s*\|\s*`{2}([^\s|`]+)`{2}\s*\|\s*([^|]+?)\s*\|\s*")
FIELD = re.compile(r"\s*([A-Z][A-Z0-9]+(?:_[A-Z0-9]+){2,}) {2,}(.+?)\s*")
RULE = re.compile(r"\+[-=]+\+[-=]+\+")
FENCE = re.compile(r"`{3}(?:[a-zA-Z0-9_+-]+)?")


def descriptor(text, focus, table):
    m = (CELL if table else FIELD).fullmatch(text)
    if not m:
        return None
    desc = words(m[2])
    if table:
        if not (desc & focus) or len(desc - focus) > 1:
            return None
    else:
        parts = set(m[1].lower().split("_"))
        if not parts <= focus or not parts <= desc:
            return None
    return m[1], desc & focus


def definitions(repo, children, ranked, atoms, prior, query, version, audit):
    """Same table with distinct requested terms or adjacent keys with one namespace."""
    focus = words(query)
    table = bool(focus & {"legend", "symbols", "markers", "codes"})
    if not table and not (focus & {"fields", "variables", "variable", "keys"}):
        return

    def signal(text):
        return any(descriptor(line, focus, table) for line in text.splitlines())

    possible = {}
    for pid, r in neighborhoods(repo, children, ranked, atoms, version, audit, signal):
        ids = r["ids"]
        stride = 2 if table else 1
        for start, left in enumerate(ids[:-stride]):
            part = ids[start : start + stride + 1]
            right = part[-1]
            if (left not in r["rank"] and right not in r["rank"]) or prior.intersection(part):
                continue
            if table and not RULE.fullmatch(atoms[part[1]].text.strip()):
                continue
            a = descriptor(atoms[left].text, focus, table)
            b = descriptor(atoms[right].text, focus, table)
            if not a or not b or a[0] == b[0] or not (a[1] - b[1] and b[1] - a[1]):
                continue
            if not table and a[0].rsplit("_", 1)[0] != b[0].rsplit("_", 1)[0]:
                continue
            if sequence(part, atoms):
                possible.setdefault(tuple(part), offer("paired_definitions", pid, r, part))
    if len(possible) == 1:
        yield next(iter(possible.values()))


def terms(text):
    return words(text) | words(re.sub(r"(?<=\w)-(?=\w)", "", text))


def call_and_rule(regions, children, atoms, prior, query):
    """Identify an explicit invocation and the linked consequence of a named event."""
    names = set(re.findall(r"\b([A-Za-z_]\w*)\(", query))
    if not names:
        return
    focus = terms(query)
    for block in named_functions(regions, children, atoms, prior, query, include_calls=True):
        first = FUNCTION.fullmatch(atoms[block["ids"][0]].text)
        body = " ".join(atoms[k].text for k in block["ids"][1:])
        if first and first[2] in names and focus & words(body) - names:
            yield block
    absent = focus - terms(" ".join(atoms[k].text for k in prior))
    pairs = []
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        for before, after in pairwise(sentences(r, atoms)):
            joined = before + after
            if (
                len(joined) > 10
                or prior.intersection(joined)
                or not set(joined).intersection(r["rank"])
                or not sequence(joined, atoms)
            ):
                continue
            trigger = " ".join(atoms[k].text for k in before)
            effect = " ".join(atoms[k].text for k in after)
            if (
                re.match(r"\s*(?:When|If|Once|Unless)\b", trigger)
                and set(ROLE.findall(trigger)) & set(ROLE.findall(effect))
                and len(absent & terms(effect)) >= 2
            ):
                pairs.append(offer("linked_consequence", pid, r, joined))
    if len(pairs) == 1:
        yield pairs[0]


def fenced(regions, atoms, prior, query):
    """Option with a detached introduction, or a requested substitution template."""
    options = set(OPTION.findall(query))
    focus = words(query)
    seen = words(" ".join(atoms[k].text for k in prior))
    for pid, r in regions.items():
        ids = r["ids"]
        for j, key in enumerate(ids):
            if key not in r["selected"] or not FENCE.fullmatch(atoms[key].text.strip()):
                continue
            snippet = ids[j : j + 3]
            if (
                len(snippet) != 3
                or not set(snippet) <= r["selected"]
                or atoms[snippet[-1]].text.strip() != "```"
            ):
                continue
            code = atoms[snippet[1]].text
            names = set(re.findall(r"\{([a-zA-Z_]\w*)\}", code))
            template = names & (focus - seen)
            flag = OPTION.findall(code)
            linked = set(snippet) <= prior and set(flag) & options
            if not (linked or (template and not prior.intersection(snippet))):
                continue
            for start in range(j - 1, max(-1, j - 7), -1):
                e = ids[start]
                if e not in r["selected"] or e in prior:
                    break
                head = atoms[e].text.strip()
                if not head or head.startswith(("#", "* ", ".. ", "```")) or END.search(head):
                    break
                if not re.match(r"^[A-Z]", head):
                    continue
                intro = ids[start:j]
                text = " ".join(atoms[t].text for t in intro)
                block = intro + snippet
                if (
                    text.endswith(":")
                    and sequence(block, atoms)
                    and set(intro).intersection(r["rank"])
                    and (
                        linked
                        and set(OPTION.findall(text)) & options & set(flag)
                        or template
                        and len((focus - seen) & words(text)) >= 2
                    )
                ):
                    yield offer("fenced_premise", pid, r, block)
                break


def facets(repo, children, ranked, regions, atoms, prior, query, version, audit):
    # Lower precedence than every pending older unit. These cannot qualify for an extra anchor.
    for proposal in (
        definitions(repo, children, ranked, atoms, prior, query, version, audit),
        call_and_rule(regions, children, atoms, prior, query),
        fenced(regions, atoms, prior, query),
    ):
        for row in proposal:
            yield {**row, "score": -1}
