"""Bounded original-source links. No materialized answer or inferred authority."""

import re

from citeweave.passage_boundaries import EXAMPLE, operands
from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_qualifiers import introductory_note, table_terms
from citeweave.passage_units import page
from citeweave.source_corridors import physical

SUPPLEMENT_READ_LIMIT = 256


def offer(kind, pid, region, ids, **kwargs):
    return dict(
        unit=kind,
        parent=pid,
        anchor=region["owner"],
        ids=ids,
        rank=region.get("owner_rank"),
        new_terms=0,
        clauses=[],
        score=101,
        justify=True,
        outcome="pending",
        **kwargs,
    )


def interrupted(regions, children, atoms, prior, query):
    """An if-clause and a parenthetical note are not the complete conditional."""
    for pid, left in regions.items():
        if left.get("code_only"):
            continue
        child = children[left["owner"]]
        edge = child.get("physical_edges")
        if not edge or left["ids"][-1] != edge[1]:
            continue
        for prefix in introductory_note(left, atoms, prior, query):
            if not sequence(prefix, atoms):
                continue
            last = atoms[prefix[-1]]
            options = []
            for other, right in regions.items():
                if other == pid or right.get("code_only") or len(right["ids"]) < 2:
                    continue
                first, second = right["ids"][:2]
                ends = children[right["owner"]].get("physical_edges")
                if (
                    not ends
                    or first != ends[0]
                    or first in prior
                    or second not in prior
                    or not {first, second} <= right["selected"]
                    or not sequence([first, second], atoms)
                ):
                    continue
                curr = atoms[first]
                if (
                    curr.version_id == last.version_id
                    and page(curr) == page(last) + 1
                    and curr.evidence["boxes"][0]["top"] < last.evidence["boxes"][-1]["top"]
                    and re.match(r"^[a-z].+[.?!]$", curr.text.rstrip())
                    and words(curr.text) & words(query)
                ):
                    options.append((other, right, first))
            if len(options) == 1:
                other, right, first = options[0]
                yield offer(
                    "parenthetical_condition",
                    pid,
                    left,
                    [*prefix, first],
                    continuation=dict(parent=other, anchor=right["owner"], ids=[first]),
                )


def records(regions, atoms, prior, query):
    keys = operands(query)
    focus = words(query)
    content = " ".join(atoms[i].text for i in prior)
    known = set(re.findall(r"\b(?=[a-z0-9]*\d)[a-f0-9]{8,}\b", content, re.I))
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for n, e in enumerate(ids):
            if not n or e in prior or e not in r.get("rank", {}) or not {ids[n - 1], e} <= r["selected"]:
                continue
            line = atoms[e].text
            prev = ids[n - 1]
            if not sequence([prev, e], atoms):
                continue
            if prev in prior and known and line.startswith(" ") and atoms[prev].text.startswith(" "):
                fields = line.split()
                if (
                    len(fields) >= 3
                    and fields[0].casefold() in focus
                    and known.intersection(fields[1:])
                    and re.search(r"\d", atoms[prev].text)
                ):
                    yield offer("output_record", pid, r, [prev, e])
            if not (
                (focus & {"command", "commands", "pipe", "pipes", "pipeline", "invoke", "invocation"})
                and keys
                and line.strip().startswith("$ ")
                and EXAMPLE.fullmatch(atoms[prev].text.strip())
            ):
                continue
            if not keys & operands(line) or line.rstrip().endswith("\\") or len(focus & words(line)) < 3:
                continue
            if (
                n + 1 >= len(ids)
                or ids[n + 1] not in r["selected"]
                or atoms[ids[n + 1]].text.startswith((" ", "\t"))
            ):
                continue
            yield offer("argument_example", pid, r, [prev, e])


def column_alias(repo, regions, atoms, prior, query, version, audit):
    """A variable name and its documented option are two sides of one entry."""
    if not re.search(r"\b(?:variable|variables)\b", query, re.I):
        return
    q = set(table_terms(query))
    if not q:
        return
    eligible = []
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        if any(
            i in prior
            and re.fullmatch(r"(?:[\w-]+ ){1,3}variables", atoms[i].text.strip(), re.I)
            and words(atoms[i].text) & words(query)
            for i in r["selected"]
        ):
            eligible.append((pid, r))
    if len(eligible) != 1:
        return
    pid, r = eligible[0]
    ids = r["ids"]
    debt = set(ids) - atoms.keys()
    if len(atoms) + len(debt) > SUPPLEMENT_READ_LIMIT:
        if audit is not None:
            audit.setdefault("read_limit_skips", []).append(pid)
        return
    if debt:
        more = repo.atoms(debt)
        if more.keys() != debt:
            raise ValueError("incomplete_table_window")
        atoms.update(more)
    if not physical(set(ids), atoms, version):
        raise ValueError("table_geometry")
    if audit is not None:
        audit.update(read=sorted(atoms), column_read=len(debt))
    for n, e in enumerate(ids):
        head = re.fullmatch(r"\s*([A-Z][A-Z0-9_]+)\s{2,}(\S.+)", atoms[e].text.rstrip())
        if not head or "_" not in head[1] or head[1].split("_")[-1].lower() not in q:
            continue
        group = [e]
        desc = head[2]
        if desc.count("(") > desc.count(")") or re.search(r"\b(?:for|and|the|a|of|to|set)$", desc, re.I):
            if n + 1 == len(ids) or re.match(r"\s*[A-Z][A-Z0-9_]+\s{2,}", atoms[ids[n + 1]].text):
                continue
            group.append(ids[n + 1])
            desc += " " + atoms[group[-1]].text.strip()
        if (
            not set(group) <= prior
            and sequence(group, atoms)
            and desc.count("(") == desc.count(")")
            and len(q.intersection(table_terms(desc))) >= 2
            and any(set(arg.lower().split("-")) <= q for arg in re.findall(r"(?<!\w)--([\w-]+)", desc))
        ):
            yield offer("field_option", pid, r, group)


def annotated_example(regions, atoms, prior, query):
    """Keep an explicit pipeline warning and the immediately following default."""
    names = operands(query)
    focus = words(query)
    if not names or not focus & {"pipe", "pipes", "pipeline", "piping"}:
        return
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for i in range(2, len(ids) - 1):
            cmd = ids[i]
            if cmd in prior or not set(ids[i - 2 : i + 2]) <= r["selected"]:
                continue
            line = atoms[cmd].text.strip()
            if (
                not line.startswith("$ ")
                or "|" not in line
                or line.endswith("\\")
                or not names & operands(line)
                or not EXAMPLE.fullmatch(atoms[ids[i - 2]].text.strip())
                or not atoms[ids[i - 1]].text.strip().startswith("#")
            ):
                continue
            if not (names & operands(atoms[ids[i + 1]].text)) or atoms[ids[i + 1]].text.startswith(" "):
                continue
            unit = ids[i - 2 : i + 2]
            if "default" in focus and i + 2 < len(ids) and ids[i + 2] in r["selected"]:
                from citeweave.passage_edges import paragraph

                body = paragraph(ids[i + 2 :], r["selected"], atoms)
                if body and "default" in words(atoms[body[0]].text):
                    unit += body
            if sequence(unit, atoms):
                yield offer("annotated_pipeline", pid, r, unit)


PUNCTUATION = {
    "slash": "/",
    "backslash": "\\",
    "hash": "#",
    "asterisk": "*",
    "dot": ".",
    "period": ".",
    "colon": ":",
    "comma": ",",
    "hyphen": "-",
    "minus": "-",
    "plus": "+",
    "underscore": "_",
    "tilde": "~",
}


def described_symbol(regions, atoms, prior, query):
    """A positional qualifier and a typeset punctuation literal must be bound together."""
    from citeweave.retained_passages import END

    focus = words(query)
    requested = {PUNCTUATION[t] for t in PUNCTUATION.keys() & focus}
    if len(requested) != 1:
        return
    symbol = next(iter(requested))
    positions = focus & {"leading", "trailing", "initial", "final", "prefix", "suffix"}
    if len(positions) != 1:
        return
    position = next(iter(positions))
    hits = []
    for pid, r in regions.items():
        if r.get("code_only") or not prior & r["selected"]:
            continue
        for e in r.get("rank", {}):
            if e in prior or e not in r["selected"]:
                continue
            value = atoms[e].text.strip()
            if not END.search(value) or not (focus - PUNCTUATION.keys() - positions) & words(value):
                continue
            if re.search(r"\b" + position + r"\s+(`{1,2})" + re.escape(symbol) + r"\1\s+\w", value, re.I):
                hits.append(offer("qualified_symbol", pid, r, [e]))
    if len(hits) == 1:
        yield hits[0]


def diagnostics(repo, regions, children, ranked, atoms, prior, query, version, audit):
    """Pair the marked source line and diagnostic footer only at proved physical endpoints."""
    if not words(query) & {"line", "lines", "location", "locations", "traceback", "tracebacks"}:
        return
    if not words(query) & {
        "traceback",
        "tracebacks",
        "trace",
        "traces",
        "assertion",
        "assertions",
        "failure",
        "failures",
    }:
        return
    for pid, r in regions.items():
        if r.get("code_only") or children[r["owner"]]["parent"].kind != "page":
            continue
        start = r["ids"][0]
        if start in prior or start not in r["rank"] or start not in r["selected"]:
            continue
        first = atoms[start]
        intro = re.match(r"^\s+E\s+(\w+):\s+\w", first.text)
        if not intro:
            continue
        block = []
        for key in r["ids"][:7]:
            if key not in r["selected"]:
                break
            block.append(key)
            if re.match(r"^\s+E\s+", atoms[key].text):
                continue
            if not re.fullmatch(r"\s+\S+\.\w+:\d+: " + re.escape(intro[1]), atoms[key].text.rstrip()):
                break
            if not sequence(block, atoms):
                break
            # Use already ranked text only to nominate the terminal line. Read source to prove it.
            targets = {}
            for k in ranked:
                c = children[k]
                parent = c["parent"]
                if (
                    parent.kind != "page"
                    or parent.confidence != "FALLBACK_PAGE"
                    or not parent.content_ids
                    or parent.content_ids[-1] not in c["span_ids"]
                    or not re.search(r">\s+\w+", c["row"].retrieval_text)
                ):
                    continue
                targets.setdefault(parent.content_ids[-1], k)
            if not 0 < len(targets) <= 3 or len(set(atoms) | targets.keys()) > SUPPLEMENT_READ_LIMIT:
                break
            missing = targets.keys() - atoms.keys()
            if missing:
                fetched = repo.atoms(missing)
                if fetched.keys() != missing:
                    raise ValueError("diagnostic_source")
                atoms.update(fetched)
            if audit is not None:
                audit.update(read=sorted(atoms), diagnostic_read=len(missing))
            candidates = [
                t
                for t in targets
                if t not in prior
                and physical({t}, atoms, version)
                and page(atoms[t]) + 1 == page(first)
                and atoms[t].evidence["boxes"][-1]["top"] > first.evidence["boxes"][0]["top"]
                and re.match(r"^\s+>\s+\w+", atoms[t].text)
                and sequence([t], atoms)
            ]
            if len(candidates) == 1:
                t = candidates[0]
                k = targets[t]
                yield offer(
                    "diagnostic_frame",
                    str(children[k]["parent"].id),
                    {"owner": k, "owner_rank": ranked.index(k) + 1},
                    [t, *block],
                    continuation=dict(parent=pid, anchor=r["owner"], ids=block),
                )
            break


def transcript_starts(regions, atoms, prior):
    """Put each requested block of numbers back under its own command."""
    windows = []
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for n in range(1, len(ids)):
            e = ids[n]
            if not {e, ids[n - 1]} <= r["selected"] or not EXAMPLE.fullmatch(atoms[ids[n - 1]].text.strip()):
                continue
            if not atoms[e].text.strip().startswith("$ "):
                continue
            run = [e]
            for item in ids[n + 1 : n + 25]:
                if item not in r["selected"]:
                    break
                row = atoms[item].text
                if not row.startswith((" ", "\t")) or row.lstrip().startswith("$ "):
                    break
                run.append(item)
            seen = [k for k in run if k in prior]
            if len(seen) < 2 or e in prior:
                continue
            labels = set()
            for item in seen:
                row = atoms[item].text.strip()
                head = re.match(r"([A-Za-z][A-Za-z ]{1,32}):?\s+\d", row)
                if head and len(re.findall(r"\b\d+", row)) >= 2:
                    labels.add(head[1].strip().casefold())
            if len(labels) < 2:
                continue
            prefix = run[: run.index(seen[0]) + 1]
            if len(prefix) <= 10 and sequence(prefix, atoms):
                windows.append((pid, r, prefix, labels))
    for pid, r, prefix, labels in windows:
        if any(prefix != p and len(labels & others) >= 2 for _, _, p, others in windows):
            yield offer("transcript_start", pid, r, prefix)


def supplements(repo, children, ranked, regions, atoms, prior, query, version, audit):
    yield from transcript_starts(regions, atoms, prior)
    yield from interrupted(regions, children, atoms, prior, query)
    yield from records(regions, atoms, prior, query)
    yield from described_symbol(regions, atoms, prior, query)
    yield from annotated_example(regions, atoms, prior, query)
    yield from diagnostics(repo, regions, children, ranked, atoms, prior, query, version, audit)
    yield from column_alias(repo, regions, atoms, prior, query, version, audit)
