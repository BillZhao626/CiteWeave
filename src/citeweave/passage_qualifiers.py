"""Identify missing conditions in the loaded, scoped source. No new retrieval."""

import re

from citeweave.passage_boundaries import operands
from citeweave.passage_evidence import words
from citeweave.passage_units import page


def aligns_parameter(source, argument, question, declaration):
    """A named keyword cannot transfer an obligation to another API."""
    references = re.findall(r":ref:\x60([\w.]+)\s+ref\x60", source)
    call = re.search(r"(?<![\w.])([A-Za-z_][\w.]*)\s*\(([^()]*)\)", declaration)
    if not call or (references and references != [call[1]]):
        return False
    if call[1].split(".")[-1].casefold() not in words(question):
        return False
    return bool(re.search(r"(?:^|,)\s*" + re.escape(argument) + r"\s*=(?!=)", call[2]))


def introductions(r, atoms, prior, query):
    """The introduction directive belongs to this named definition, never its next method."""
    if not re.search(r"\b(?:version|introduced|released)\b", query, re.I):
        return
    from citeweave.passage_boundaries import DIRECTIVE

    ids = r["ids"]
    for n, i in enumerate(ids):
        if i not in r["selected"]:
            continue
        obj = DIRECTIVE.fullmatch(atoms[i].text.strip())
        if not obj or obj[1].split(".")[-1].casefold() not in words(query):
            continue
        indent = len(atoms[i].text) - len(atoms[i].text.lstrip())
        for k in range(n + 1, min(n + 7, len(ids))):
            e = ids[k]
            if (
                e not in r["selected"]
                or atoms[i].version_id != atoms[e].version_id
                or page(atoms[i]) != page(atoms[e])
            ):
                break
            line = atoms[e].text
            if len(line) - len(line.lstrip()) <= indent:
                break
            if not line.strip().startswith(".. "):
                continue
            if re.fullmatch(r"\.\. versionadded::\s+\d+(?:\.\d+)+", line.strip()):
                group = ids[n : k + 1]
                if not set(group) <= prior:
                    yield group
            break


def consequences(r, atoms, prior, query):
    """A qualified answer to 'can more ...?' needs the event before 'then'."""
    from citeweave.retained_passages import sentences

    # The intervening event can use vocabulary absent from the question.
    # Require a syntactic reference, an independently ranked restriction
    # and exact agreement on the thing being limited.
    if not re.search(r"\b(?:can|may|could|allow\w*)\b", query, re.I):
        return
    nouns = set(re.findall(r"\b(?:more|further|additional|new)\s+(\w+)\b", query.casefold()))
    if not nouns:
        return
    ids = r["ids"]
    prior_clause = None
    for group in sentences(r, atoms):
        event = prior_clause
        prior_clause = group
        if not event or ids.index(group[0]) != ids.index(event[-1]) + 1:
            continue
        clause = " ".join(atoms[z].text.strip() for z in group)
        m = re.match(r"^No (?:more|further|additional|new) (\w+) (?:may|can) then\b", clause)
        if not m or m[1].casefold() not in nouns or not any(z in r.get("rank", {}) for z in group):
            continue
        combined = event + group
        if len(combined) > 7 or set(combined) <= prior:
            continue
        before = " ".join(atoms[z].text.strip() for z in event)
        if (
            not re.match(r"^(?:If |Once |When |The (?:first|last) time )", before)
            or not (words(before) & words(query)) - nouns
        ):
            continue
        if len({(atoms[z].version_id, page(atoms[z])) for z in combined}) == 1:
            yield combined


def introductory_note(r, atoms, prior, query):
    """Preserve the full condition if the last anchored line breaks at a parenthesis."""
    ids = r["ids"]
    if len(ids) < 2 or not set(ids[-2:]) <= r["selected"]:
        return
    left, right = ids[-2:]
    if left not in prior or right in prior:
        return
    a, b = atoms[left], atoms[right]
    if a.version_id != b.version_id or page(a) != page(b):
        return
    if (
        re.search(r"\b(?:if|when|unless|while)\b.+\w$", a.text.strip(), re.I)
        and len(words(a.text) & words(query)) >= 2
        and re.fullmatch(r"\([^()]+\),", b.text.strip())
    ):
        yield [left, right]


def leading_condition(r, atoms, prior):
    """A selected consequence starting mid-clause must keep its own trigger."""
    from citeweave.retained_passages import sentences

    for g in sentences(r, atoms):
        if len(g) < 2 or g[0] in prior or not set(g[1:]) <= prior:
            continue
        first = atoms[g[0]].text.strip()
        continuation = atoms[g[1]].text.strip()
        if (
            re.match(r"^(?:(?:The )?(?:first|last) time |If |Once |When |Unless )", first)
            and re.match(r"^(?:with|without|of|and|or|for|under|in|on|to|from|except|by)\b", continuation)
            and len({(atoms[z].version_id, page(atoms[z])) for z in g}) == 1
        ):
            yield g


def literal_value(r, atoms, prior, query):
    """Close a key or path introduced by a selected caption, never open a command."""
    if not re.search(r"\b(?:where|location|path|key|directory)\b", query, re.I):
        return
    ids = r["ids"]
    for i in range(1, len(ids) - 2):
        lead, marker, value, tail = ids[i - 1 : i + 3]
        if not {lead, marker} <= prior or value in prior or not {lead, marker, value, tail} <= r["selected"]:
            continue
        body = atoms[value].text
        if (
            atoms[marker].text.strip() != ".. code-block:: console"
            or not re.search(r"\b(?:key|path|file|directory|location):$", atoms[lead].text.strip(), re.I)
            or not re.fullmatch(r"\s+[\w.~:$-]+(?:[\\/][\w.~$-]+)+", body.rstrip())
            or atoms[tail].text.startswith((" ", "\t"))
            or len({(atoms[z].version_id, page(atoms[z])) for z in [lead, marker, value, tail]}) != 1
        ):
            continue
        context = " ".join(atoms[z].text for z in ids[max(0, i - 4) : i] if z in r["selected"] and z in prior)
        if len(words(context) & words(query)) >= 2:
            yield [lead, marker, value]


def split_definitions(regions, atoms, prior, query):
    """Match a single definition across a partition, keeping both source owners."""
    if not re.search(r"\b(?:version|introduced|released)\b", query, re.I):
        return

    def coordinate(e):
        item = atoms[e]
        m = re.fullmatch(r"page-(\d+)-line-(\d+)-part-0", item.evidence.get("block_id", ""))
        if m and page(item) == int(m[1]):
            return item.version_id, int(m[1]), int(m[2])
        return None

    starts = {}
    for pid, r in regions.items():
        first = r["ids"][0]
        if not r.get("code_only") and first in r["selected"]:
            starts.setdefault(coordinate(first), []).append(pid)
    for pid, r in regions.items():
        last = r["ids"][-1]
        if r.get("code_only") or last not in r["selected"] or not (pos := coordinate(last)):
            continue
        version, num, line = pos
        matches = starts.get((version, num, line + 1), [])
        if len(matches) != 1 or matches[0] == pid:
            continue
        other = regions[matches[0]]
        if atoms[last].evidence["boxes"][-1]["bottom"] > atoms[other["ids"][0]].evidence["boxes"][0]["top"]:
            continue
        window = dict(ids=r["ids"][-6:] + other["ids"][:6], selected=r["selected"] | other["selected"])
        for g in introductions(window, atoms, prior, query):
            if last not in g or g[-1] not in other["selected"]:
                continue
            if any(coordinate(e) != (version, num, line + i - g.index(last)) for i, e in enumerate(g)):
                continue
            yield dict(
                unit="partitioned_api",
                new_terms=0,
                justify=True,
                parent=pid,
                anchor=r["owner"],
                ids=g,
                clauses=[],
                score=98,
                rank=r.get("owner_rank"),
                outcome="pending",
                continuation=dict(parent=matches[0], anchor=other["owner"], ids=g[g.index(last) + 1 :]),
            )


def table_terms(text):
    from citeweave.passage_evidence import STOP

    tokens = re.findall(r"[a-z0-9]+", text.casefold())
    return [
        v.removesuffix("s") if len(v) > 4 and not v.endswith(("ss", "us")) else v
        for v in tokens
        if len(v) > 1
        and v not in STOP
        and v not in {"set", "sets", "via", "only", "its", "which", "variables", "variable", "environment"}
    ]


def missing_settings(regions, atoms, prior, query):
    """Read ranked fixed-column entries as key plus definition, including wrapped qualifiers."""
    if not re.search(r"\b(?:environment|variables?)\b", query, re.I):
        return
    q = table_terms(query)
    bigrams = set(zip(q, q[1:]))
    keys = set(re.findall(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b", query))
    table = re.compile(r"^\s*([A-Z][A-Z0-9_]+)\s+([A-Z][^=]*)$")
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        matches = {
            n: m
            for n, i in enumerate(ids)
            if i in r["selected"] and (m := table.fullmatch(atoms[i].text.rstrip()))
        }
        for n, m in matches.items():
            i = ids[n]
            if i not in r.get("rank", {}) or "_" not in m[1]:
                continue
            desc = m[2]
            group = [i]
            if n + 1 < len(ids) and n + 1 not in matches:
                nxt = ids[n + 1]
                if nxt not in r["selected"]:
                    continue
                tail = atoms[nxt].text
                if desc.count("(") > desc.count(")") or re.search(r"\b(?:the|of|a|an|to|and|for)$", desc):
                    if not tail or tail.startswith(("..", "$", "#")) or table.fullmatch(tail.rstrip()):
                        continue
                    desc += " " + tail.strip()
                    group.append(nxt)
            if (
                set(group) <= prior
                or desc.count("(") != desc.count(")")
                or len({(atoms[j].version_id, page(atoms[j])) for j in group}) != 1
            ):
                continue
            if not any(
                abs(n - k) in (1, 2)
                and m.start(2) == peer.start(2)
                and all(j in r["selected"] for j in ids[min(k, n) : max(k, n) + 1])
                for k, peer in matches.items()
            ):
                continue
            seq = table_terms(desc)
            local = {p for p in bigrams & set(zip(seq, seq[1:])) if not any(re.search(r"\d", s) for s in p)}
            reversed_pair = any((b, a) in bigrams and min(len(a), len(b)) >= 6 for a, b in zip(seq, seq[1:]))
            terms = set(seq) & set(q)
            if m[1] not in keys and not ((local and len(terms) >= 3) or reversed_pair):
                continue
            yield dict(
                unit="ranked_setting",
                new_terms=0,
                justify=True,
                parent=pid,
                anchor=r["owner"],
                ids=group,
                clauses=[],
                score=98,
                rank=r["rank"][i],
                outcome="pending",
            )


def detached_supported(candidate, query, atoms, prior):
    """Do not join unrelated sentences on the strength of disconnected query words."""
    if candidate.get("unit") or candidate.get("criterion") or set(candidate["ids"]) & prior:
        return True
    terms = words(query) - {
        "use",
        "used",
        "uses",
        "flag",
        "flags",
        "example",
        "examples",
        "option",
        "options",
        "built",
        "given",
        "using",
    }
    text = " ".join(atoms[i].text.strip() for i in candidate["ids"])

    if operands(query) & operands(text):
        return True
    return any(len(words(s) & terms) >= 2 for s in re.split(r"(?<=[.!?])\s+", text))
