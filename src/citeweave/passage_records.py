"""Complete a selected source record only when its own closing evidence can be proved."""

import re
from itertools import chain

from citeweave.passage_edges import sequence
from citeweave.passage_links import offer
from citeweave.passage_qualifiers import introductions, split_definitions
from citeweave.passage_related import neighborhoods

TRACE = re.compile(r"_{3,}\s+([A-Za-z_]\w*)(\[[^\n]*\])?\s+_{3,}")
OPEN = re.compile(r"(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\([^)]*\):")
MARKED = re.compile(r">\s+assert\s+\S")
ERROR = re.compile(r"E\s+([A-Za-z_]\w*):\s+.+")
LOCATION = re.compile(r"(\S+\.py):\d+:\s+([A-Za-z_]\w*)")
SUMMARY = re.compile(r"FAILED\s+(\S+\.py)::(\S+)(?:\s.*)?")
TOTAL = re.compile(r"(?:=+\s*)?\d+\s+failed(?:,\s+\d+\s+\w+)*\s+in\s+\d+(?:\.\d+)?s(?:\s*=+)?")
INTENT = re.compile(r"\b(?:fails?|failed|failures?|failing|assert(?:ion)?s?|tracebacks?|errors?)\b", re.I)


def records(region, atoms, prior):
    ids = region["ids"]
    lines = [atoms[e].text.strip() for e in ids]
    for start, text in enumerate(lines):
        header = TRACE.fullmatch(text)
        if not header or ids[start] not in prior:
            continue
        name = header[1]
        identity = name + (header[2] or "")
        for j in range(start + 1, min(len(ids) - 3, start + 6)):
            if not re.fullmatch(r"[A-Za-z_]\w*\s*=\s*.+", lines[j]):
                break
        else:
            continue
        declaration = OPEN.fullmatch(lines[j])
        if (
            not declaration
            or declaration[1] != name
            or ids[j] not in prior
            or not MARKED.match(lines[j + 1])
            or ids[j + 1] in prior
            or ids[j + 1] not in region["rank"]
        ):
            continue
        error = ERROR.fullmatch(lines[j + 2])
        if not error:
            continue
        for k in range(j + 3, min(len(ids) - 3, j + 10)):
            if not re.match(r"E\s+", lines[k]):
                break
        else:
            continue
        location = LOCATION.fullmatch(lines[k])
        if (
            not location
            or location[2] != error[1]
            or not re.fullmatch(r"=+ short test summary info =+", lines[k + 1])
        ):
            continue
        summary = SUMMARY.fullmatch(lines[k + 2])
        group = ids[start : k + 4]
        if (
            TOTAL.fullmatch(lines[k + 3])
            and summary
            and summary.groups() == (location[1], identity)
            and sequence(group, atoms)
        ):
            yield group


def diagnostics(repo, children, ranked, atoms, prior, query, version, audit):
    if not INTENT.search(query) or not any(TRACE.fullmatch(atoms[e].text.strip()) for e in prior):
        return
    found = {}
    for pid, r in neighborhoods(
        repo,
        children,
        ranked,
        atoms,
        version,
        audit,
        lambda t: bool(re.search(r">\s+assert\s+", t)),
        lookbehind=6,
    ):
        for ids in records(r, atoms, prior):
            found.setdefault(tuple(ids), offer("failure_record", pid, r, ids))
    if len(found) == 1:
        yield next(iter(found.values()))


def definitions(regions, atoms, prior, query):
    for pid, r in regions.items():
        for group in introductions(r, atoms, prior, query):
            if group[0] in prior and sequence(group, atoms):
                yield offer("introduced_api", pid, r, group)
    for item in split_definitions(regions, atoms, prior, query):
        if item["ids"][0] in prior and sequence(item["ids"], atoms):
            yield item


# Only contrast complete field definitions with matching descriptions and opposite scope.
QUALIFIED_FIELD = re.compile(
    r"\s*([A-Z][A-Z0-9_]*)[ \t]{2,}([^()\n]{1,160}?)\s+\((only|except)\s+([^()\n]+)\)\s*"
)


def qualifier_pair(repo, children, ranked, atoms, prior, query, version, audit):
    """Allow two existing ranked fields together. Never infer the opposite branch from one."""
    from citeweave.passage_evidence import words
    from citeweave.passage_units import page

    # Context added to a search query must not supply either side of the lookup.
    clauses = [words(c) for c in re.split(r"[?.!;]", query.splitlines()[0])]

    def relevant(text):
        m = QUALIFIED_FIELD.fullmatch(text)
        if not m:
            return None
        scope = words(m[4])
        desc = words(m[2])
        if not scope or not any(scope <= c and len(c & (desc - scope)) >= 2 for c in clauses):
            return None
        return m

    def signal(text):
        return any(relevant(s) for s in text.splitlines())

    hits = {}
    for pid, region in neighborhoods(repo, children, ranked, atoms, version, audit, signal):
        for key in region["ids"]:
            if key not in region["rank"] or key in hits:
                continue
            m = relevant(atoms[key].text)
            if m and sequence([key], atoms):
                hits[key] = (m, pid, region)
    if len(hits) != 2 or set(hits) <= prior:
        return
    (i, (m, pid, left)), (j, (n, qid, right)) = hits.items()
    if not (m[1] != n[1] and m[2] == n[2] and m[4] == n[4] and m[3] != n[3]):
        return
    a, b = page(atoms[i]), page(atoms[j])
    if abs(a - b) > 1:
        return
    if a == b:
        if pid != qid:
            return
        if sequence([j, i], atoms):
            i, j, left = j, i, right
        if not sequence([i, j], atoms):
            return
        yield offer("opposite_qualifiers", pid, left, [i, j])
        return
    if pid == qid or left["owner"] == right["owner"]:
        return
    if a > b:
        i, j, pid, qid, left, right = j, i, qid, pid, right, left
    if (
        children[left["owner"]]["parent"].content_ids[-1] != i
        or children[right["owner"]]["parent"].content_ids[0] != j
    ):
        return
    yield offer(
        "opposite_qualifiers",
        pid,
        left,
        [i, j],
        continuation=dict(parent=qid, anchor=right["owner"], ids=[j]),
    )


def close_records(repo, children, ranked, regions, atoms, prior, query, version, audit):
    for r in regions.values():
        r["owner_rank"] = ranked.index(r["owner"]) + 1
    return chain(
        definitions(regions, atoms, prior, query),
        diagnostics(repo, children, ranked, atoms, prior, query, version, audit),
        qualifier_pair(repo, children, ranked, atoms, prior, query, version, audit),
    )
