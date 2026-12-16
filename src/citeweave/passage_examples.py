"""Resolve an example clipped at a Pack edge. Never run or evaluate source code."""

import re

from citeweave.passage_boundaries import operands
from citeweave.passage_evidence import words
from citeweave.passage_qualifiers import (
    aligns_parameter,
    consequences,
    introductions,
    introductory_note,
    leading_condition,
    literal_value,
    missing_settings,
    split_definitions,
)
from citeweave.passage_units import page


def fragments(r, atoms, prior, query):
    from citeweave.retained_passages import sentences

    ids = r["ids"]
    rows = [atoms[i].text.strip() if i in r["selected"] else "" for i in ids]
    focus = words(query)
    for n, e in enumerate(ids):
        if e not in prior or not rows[n]:
            continue
        if rows[n] == ".. code-block:: python" and n and ids[n - 1] not in prior:
            if n + 1 < len(ids) and ids[n + 1] in prior and focus & words(rows[n + 1]):
                for g in sentences(r, atoms):
                    if g[-1] != ids[n - 1]:
                        continue
                    tokens = re.findall(r"\x60{2}(\w+)\x60{2}", " ".join(atoms[t].text for t in g))
                    if any(re.search(r"\b" + re.escape(k) + r"\s*=", rows[n + 1]) for k in tokens):
                        yield "argument_caption", [*g, e]
        if re.fullmatch(r"\x60{3}(?:bash|zsh|sh|shell)", rows[n]):
            # Only consider complete fences within the loaded window.
            for k in range(n + 1, min(n + 10, len(ids))):
                if not rows[k] or rows[k].startswith("#"):
                    break
                if rows[k] == "\x60" * 3:
                    group = ids[n : k + 1]
                    tail = " ".join(atoms[t].text for t in group if t not in prior)
                    if operands(query) & operands(tail):
                        yield "fenced_commands", group
                    break
        if not (m := re.match(r"^(?:async )?def (\w+)\(", rows[n])):
            continue
        if m[1].casefold() not in focus or not n or rows[n - 1] != ")" or ids[n - 1] not in prior:
            continue
        for k in range(n - 2, max(-1, n - 10), -1):
            if not rows[k]:
                break
            if re.match(r"^@[\w.]+\($", rows[k]):
                pad = atoms[ids[k]].text.split("@", 1)[0]
                if (
                    pad + rows[n] == atoms[e].text.rstrip()
                    and pad + ")" == atoms[ids[n - 1]].text.rstrip()
                    and all(atoms[t].text.startswith(pad + " ") for t in ids[k + 1 : n - 1])
                ):
                    yield "decorator_arguments", ids[k : n + 1]
                break


def more(regions, atoms, prior, query):
    yield from split_definitions(regions, atoms, prior, query)
    yield from missing_settings(regions, atoms, prior, query)
    for pid, kind, g in properties(regions, atoms, prior, query):
        r = regions[pid]
        yield dict(
            unit=kind,
            new_terms=0,
            justify=True,
            parent=pid,
            anchor=r["owner"],
            ids=g,
            clauses=[],
            score=98,
            rank=r.get("owner_rank"),
            outcome="pending",
        )
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        for kind, g in fragments(r, atoms, prior, query):
            if not set(g) <= prior and len({page(atoms[i]) for i in g}) == 1:
                yield dict(
                    unit=kind,
                    new_terms=0,
                    justify=True,
                    parent=pid,
                    anchor=r["owner"],
                    ids=g,
                    clauses=[],
                    score=99,
                    rank=r.get("owner_rank"),
                    outcome="pending",
                )
    for pid, e in qualified_rows(regions, atoms, prior, query):
        r = regions[pid]
        yield dict(
            unit="qualified_table_entry",
            new_terms=0,
            justify=True,
            parent=pid,
            anchor=r["owner"],
            ids=[e],
            clauses=[],
            score=99,
            rank=r.get("owner_rank"),
            outcome="pending",
        )


TABLE_SCOPE = re.compile(r"^\s*([A-Z][A-Z0-9_]+)\s{2,}([^()]+?)\s+\((only|except) ([\w.-]+)\)$")


def qualified_rows(regions, atoms, prior, query):
    """A fixed-column row can have a complementary restriction on another page."""
    rows = []
    for pid, region in regions.items():
        if region.get("code_only"):
            continue
        for e in region["ids"]:
            if e in region["selected"] and (m := TABLE_SCOPE.fullmatch(atoms[e].text.rstrip())):
                rows.append((pid, e, m))
    for pid, e, m in rows:
        if e in prior:
            continue
        desc = words(m[2])
        q = words(query)
        if not any(word.startswith(t) for word in desc for t in q if len(t) >= 4):
            continue
        paired = any(
            other in prior
            and m[1] != nm[1]
            and m[2] == nm[2]
            and m[3] != nm[3]
            and m[4] == nm[4]
            and m.start(2) == nm.start(2)
            and atoms[e].version_id == atoms[other].version_id
            and abs(page(atoms[e]) - page(atoms[other])) <= 1
            for _, other, nm in rows
        )
        specific = {word for word in desc if any(word.startswith(t) for t in q if len(t) >= 4)}
        generic = {
            "files",
            "file",
            "data",
            "value",
            "values",
            "option",
            "options",
            "name",
            "names",
            "path",
            "paths",
        }
        if paired or (m[3] == "only" and m[4].casefold() in q and specific - generic):
            yield pid, e


def properties(regions, atoms, prior, query):
    """Look for binding requirements or a clipped column. Offers still need full rebind."""
    from citeweave.retained_passages import sentences

    def forms(s):
        return {re.sub(r"(?:ency|ent)$", "", w) if len(w) > 7 else w for w in words(s)}

    # One noun/adjective inflection for high-overlap rows, never a replacement for rank.
    parts = forms(query)
    mandatory = bool(re.search(r"\b(?:require[ds]?|must|mandatory|necessary|need)\b", query, re.I))
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for group in introductions(r, atoms, prior, query):
            yield pid, "introduced_api", group
        for group in consequences(r, atoms, prior, query):
            yield pid, "event_and_restriction", group
        for group in introductory_note(r, atoms, prior, query):
            yield pid, "condition_note", group
        for group in leading_condition(r, atoms, prior):
            yield pid, "clipped_trigger", group
        for group in literal_value(r, atoms, prior, query):
            yield pid, "captioned_value", group
        for n, e in enumerate(ids):
            if e not in r["selected"] or e in prior:
                continue
            line = atoms[e].text.strip()
            m = re.fullmatch(r"([A-Z][A-Z0-9_]+)\s{2,}([A-Z][^()]+)", line)
            if m and len(forms(m[2]) & parts) >= 3 and m[1] not in query:
                if any(
                    x in prior
                    and x in r["selected"]
                    and (peer := re.match(r"^[A-Z][A-Z0-9_]+\s{2,}(\S)", atoms[x].text.strip()))
                    and peer.start(1) == m.start(2)
                    and atoms[e].version_id == atoms[x].version_id
                    and page(atoms[e]) == page(atoms[x])
                    and all(i in r["selected"] for i in ids[min(n, j) : max(n, j) + 1])
                    for j in range(max(0, n - 2), min(len(ids), n + 3))
                    for x in (ids[j],)
                ):
                    yield pid, "partial_table_row", [e]
        if not mandatory:
            continue
        for g in sentences(r, atoms):
            if (
                len({atoms[i].version_id for i in g}) != 1
                or set(g) <= prior
                or len({page(atoms[x]) for x in g}) != 1
            ):
                continue
            line = " ".join(atoms[x].text.strip() for x in g)
            param = re.search(
                r"\b(?:have to|has to|must|need to) (?:pass|set|provide|specify) (?:a |an |the )?(\w+)",
                line,
                re.I,
            )
            if not param:
                continue
            entries = [
                x
                for x in prior
                if x in atoms
                and atoms[x].version_id == atoms[g[0]].version_id
                and 0 <= page(atoms[g[0]]) - page(atoms[x]) <= 1
                and re.search(r"\b" + re.escape(param[1]) + r"\s*=(?!=)", atoms[x].text)
                and aligns_parameter(line, param[1], query, atoms[x].text)
            ]
            if entries:
                yield pid, "argument_obligation", g


ALIAS = re.compile(r"^[-*]\s+\x60{2}(--[\w-]+)\x60{2}\s*/\s*\x60{2}(-\w)\x60{2}\s+(.+)$")


def option_context(repo, children, ranked, atoms, version, query, prior, audit):
    """Pair a long/short option bullet with the sentence specifying its operation.

    Only use a single ranked child, never a generated label or a cached text projection.
    """
    from citeweave.passage_evidence import READ_CAP
    from citeweave.retained_passages import sentences
    from citeweave.source_corridors import physical

    additional = 7  # one bounded sentence unit, on top of the general read limit
    focus = words(query) - {"without", "would", "during", "before", "about", "via", "under", "over"}
    names = set(re.findall(r"--[\w-]+", " ".join(atoms[i].text for i in prior)))
    ask_option = bool(re.search(r"\b(?:which|what)\b[^.?!]*?\b(?:flag|option|switch)\b", query, re.I))
    flags = set(re.findall(r"--[\w-]+", query))

    def relevant(alias, explanation):
        if flags:
            return alias in flags
        if ask_option and alias in names:
            return True
        # A shared container noun alone is weak evidence. Require the
        # matching verb and a second literal for action questions.
        terms = words(explanation)
        return bool(
            (terms & focus)
            and any(
                verb.endswith("ing") and (verb[:-3] in focus or verb[:-3] + "e" in focus)
                for verb in terms
                if len(verb) > 5
            )
        )

    for key in ranked:
        row = children[key]
        passage = row["row"].retrieval_text
        if not any(ALIAS.fullmatch(s.strip()) for s in passage.splitlines()) or not focus & words(passage):
            continue
        node = row["parent"]
        pid = str(node.id)
        ids = list(node.content_ids)
        wanted = set(row["span_ids"])
        if (
            node.confidence != "FALLBACK_PAGE"
            or node.kind not in {"page", "partition"}
            or not wanted
            or len(wanted) > additional
            or not wanted <= set(ids)
            or len(ids) != len(set(ids))
            or len(set(atoms) | wanted) > READ_CAP + additional
        ):
            continue
        missing = wanted - atoms.keys()
        if missing:
            found = repo.atoms(missing)
            if found.keys() != missing:
                raise ValueError("unverified_option_region")
            atoms.update(found)
        if not wanted <= atoms.keys() or not physical(wanted, atoms, version):
            raise ValueError("unverified_option_region")
        if audit is not None:
            audit["read"] = sorted(atoms)
        local = dict(ids=ids, selected=wanted)
        for group in sentences(local, atoms):
            pos = ids.index(group[-1]) + 1
            if pos == len(ids) or ids[pos] not in wanted:
                continue
            e = ids[pos]
            part = [*group, e]
            definition = ALIAS.fullmatch(atoms[e].text.strip())
            lead = " ".join(atoms[g].text.strip() for g in group)
            if (
                not definition
                or set(part) <= prior
                or len({page(atoms[i]) for i in part}) != 1
                or not focus & words(lead)
                or not relevant(definition[1], definition[3])
            ):
                continue
            return dict(
                unit="option_with_scope",
                new_terms=0,
                justify=True,
                parent=pid,
                anchor=key,
                ids=part,
                clauses=[],
                score=98,
                rank=ranked.index(key) + 1,
                outcome="pending",
            )
        # Even a non-matching read consumes the one optional child.
        return None
    return None
