"""Link independent evidence through literal operands in the admitted ranking."""

import re

from citeweave.passage_boundaries import EXAMPLE
from citeweave.passage_edges import paragraph, sequence
from citeweave.passage_evidence import words
from citeweave.passage_links import SUPPLEMENT_READ_LIMIT, offer
from citeweave.passage_units import RULE, SYMBOL
from citeweave.source_corridors import physical

OPTION = re.compile(r"(?<![\w-])--\w[\w-]*")
CLOCK = re.compile(r"\b\d{4}-\d{2}-\d{2}[ T]\d\d:\d\d:\d\d\b")
PREVIOUS = re.compile(r"\b(?:same|also|likewise|equally)\b.+\b(?:previous|preceding|above|earlier)\b", re.I)
ROLE = re.compile(r":(?:[\w]+:)?[\w]+:\x60~?([\w.]+)\x60")


def carry(regions, atoms, prior, query):
    """An explicit cross-reference after an already selected complete rule."""
    from citeweave.retained_passages import sentences

    focus = words(query)
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for tail in sentences(r, atoms):
            idx = ids.index(tail[0])
            if not idx or ids[idx - 1] not in prior or set(tail) <= prior:
                continue
            txt = " ".join(atoms[k].text.strip() for k in tail)
            names = set(ROLE.findall(txt))
            if (
                not PREVIOUS.search(txt)
                or not names
                or not any(t.split(".")[-1].lower() in focus for t in names)
            ):
                continue
            earlier = set(
                ROLE.findall(" ".join(atoms[e].text for e in ids[:idx] if e in prior and e in r["selected"]))
            )
            attached = [ids[idx - 1], *tail]
            if names <= earlier and sequence(attached, atoms):
                yield offer("back_reference", pid, r, attached)


def neighborhoods(repo, children, ranked, atoms, version, audit, signal, *, lookbehind=2):
    """Ranked text nominates. Only physical rows from that exact child can confirm a hit."""
    for n, key in enumerate(ranked, 1):
        c = children[key]
        parent = c["parent"]
        if (
            parent.confidence != "FALLBACK_PAGE"
            or parent.kind not in {"partition", "page"}
            or not signal(c["row"].retrieval_text)
        ):
            continue
        rows = list(parent.content_ids)
        ids = c["span_ids"]
        if not ids or not set(ids) <= set(rows) or len(set(rows)) != len(rows):
            continue
        low = min(rows.index(e) for e in ids)
        high = max(rows.index(e) for e in ids)
        interval = rows[max(0, low - lookbehind) : high + 8]
        due = set(interval) - atoms.keys()
        if len(atoms) + len(due) > SUPPLEMENT_READ_LIMIT:
            if audit is not None:
                audit.setdefault("read_limit_skips", []).append(str(parent.id))
            continue
        if due:
            fresh = repo.atoms(due)
            if fresh.keys() != due:
                raise ValueError("incomplete_ranked_region")
            atoms.update(fresh)
            if audit is not None:
                audit["read"] = sorted(atoms)
        if not physical(set(interval), atoms, version):
            raise ValueError("unbound_ranked_region")
        yield (
            str(parent.id),
            dict(owner=key, owner_rank=n, ids=interval, selected=set(interval), rank=set(ids)),
        )


def switches(repo, children, ranked, atoms, prior, query, version, audit):
    """A requested executable plus long option followed by explanatory prose."""
    sought = set(OPTION.findall(query)) - set(OPTION.findall(" ".join(atoms[e].text for e in prior)))
    if not sought:
        return
    hits = {}
    for pid, r in neighborhoods(
        repo, children, ranked, atoms, version, audit, lambda s: sought.intersection(OPTION.findall(s))
    ):
        ids = r["ids"]
        for i, e in enumerate(ids):
            if not i or e not in r["rank"] or not EXAMPLE.fullmatch(atoms[ids[i - 1]].text.strip()):
                continue
            line = atoms[e].text.strip().removeprefix("$ ")
            opts = sought.intersection(OPTION.findall(line))
            if (
                not opts
                or not re.match(r"[\w.-]+\s+--", line)
                or not re.search(r"(?<!\w)" + re.escape(line.split()[0]) + r"(?!\w)", query)
            ):
                continue
            rest = paragraph(ids[i + 1 :], r["selected"], atoms)
            if not rest or not words(" ".join(atoms[t].text for t in rest)) & words(query):
                continue
            block = ids[i - 1 : i + 1] + rest
            if sequence(block, atoms):
                for op in sorted(opts):
                    hits.setdefault(op, {}).setdefault(e, offer("switch_effect", pid, r, block))
    seen = set()
    for values in hits.values():
        if len(values) == 1 and not seen.intersection(values):
            seen.update(values)
            yield next(iter(values.values()))


def labelled(regions, atoms, prior, query):
    """Bind a symbol-prefixed path list to the count fields and to the local legend."""
    focus = words(query)
    if not focus & {"legend", "symbols", "prefix", "prefixes", "markers", "codes"}:
        return
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        used = r["selected"]
        for i, e in enumerate(ids):
            if not i or not {ids[i - 1], e} <= used or not EXAMPLE.fullmatch(atoms[ids[i - 1]].text.strip()):
                continue
            cmd = atoms[e].text
            if not cmd.lstrip().startswith("$ ") or not set(cmd.split()[2:]) & focus:
                continue
            syms = set()
            fields = 0
            end = i + 1
            while end < len(ids) and ids[end] in used:
                row = atoms[ids[end]].text
                if not row[:1].isspace() or row.strip().startswith("$ "):
                    break
                m = re.fullmatch(r"\s+(\S)\s+(/[^ \t].*)", row)
                if m:
                    if fields:
                        break
                    syms.add(m[1])
                elif re.match(r"^\s+[\w ]+:\s+\d", row):
                    fields += 1
                elif syms or end != i + 1:
                    break
                end += 1
            block = ids[i:end]
            if (
                end == len(ids)
                or ids[end] not in used
                or atoms[ids[end]].text[:1].isspace()
                or len(syms) < 2
                or fields < 2
                or not set(block) & r["rank"].keys()
                or not sequence(block, atoms)
            ):
                continue
            resolved = set()
            for t in prior:
                hit = SYMBOL.fullmatch(atoms[t].text.strip())
                if hit and hit[2] in syms:
                    resolved.add(hit[2])
            if not resolved:
                continue
            missing = {}
            for j in range(end + 1, len(ids) - 1):
                k = ids[j]
                if not set(ids[j - 1 : j + 2]) <= used:
                    continue
                q = SYMBOL.fullmatch(atoms[k].text.strip())
                if not q or q[2] not in syms - resolved:
                    continue
                if all(RULE.fullmatch(atoms[u].text.strip()) for u in (ids[j - 1], ids[j + 1])) and sequence(
                    ids[j - 1 : j + 2], atoms
                ):
                    missing.setdefault(q[2], []).append(k)
            if any(len(v) != 1 for v in missing.values()) or set(missing) | resolved != syms:
                continue
            tail = [v[0] for v in missing.values()]
            if not set(block + tail) <= prior:
                yield offer("coded_transcript", pid, r, block + tail, rows=tail)


def receipts(repo, children, ranked, atoms, prior, query, version, audit):
    """Find repeated clocked output for the same command and type on one page."""
    focus = words(query)
    if not focus & {"timestamps", "timestamp", "times", "timeline", "clock", "timings"}:
        return
    groups = {}
    for pid, r in neighborhoods(repo, children, ranked, atoms, version, audit, CLOCK.search):
        ids = r["ids"]
        for i, k in enumerate(ids):
            if k not in r["rank"] or k in prior:
                continue
            row = atoms[k].text
            head = re.match(r"^\s+([\w.-]+)\s+<([\w.-]+)\s+", row)
            if not head or not CLOCK.search(row) or not focus & words(head[2]):
                continue
            opening = next(
                (j for j in range(i - 1, -1, -1) if atoms[ids[j]].text.lstrip().startswith("$ ")), None
            )
            if opening is None:
                continue
            line = atoms[ids[opening]].text.split()
            if len(line) < 3:
                continue
            matches = frozenset(line[2:]) & focus
            if not matches:
                continue
            stop = i + 1
            if row.rstrip().endswith("> to"):
                if stop >= len(ids) or not atoms[ids[stop]].text.strip().startswith("/"):
                    continue
                stop += 1
            if not sequence(ids[opening:stop], atoms) or not re.search(
                r">\s+\S+", " ".join(atoms[t].text for t in ids[i:stop])
            ):
                continue
            sig = (pid, head.groups(), line[1], matches)
            groups.setdefault(sig, {}).setdefault(k, (r, ids[i:stop]))
    hits = [(pid, list(rows.values())) for (pid, *_), rows in groups.items() if len(rows) > 1]
    if len(hits) != 1:
        return
    pid, pairs = hits[0]

    def pos(pair):
        return atoms[pair[1][0]].evidence["boxes"][0]["top"]

    units = [rows for _, rows in sorted(pairs, key=pos)]
    yield offer("clocked_records", pid, pairs[0][0], [k for rows in units for k in rows], records=units)


def parallel(regions, atoms, prior, query):
    """If two selected rules use the same condition, retain both conclusions."""
    from citeweave.retained_passages import sentences

    if not words(query) & {"both", "each", "compare", "different", "respectively"}:
        return

    def stems(value):
        return {re.sub(r"(?:ing|ed|e)$", "", part) for part in words(value) if len(part) >= 4}

    focus = stems(query)
    seen = {}
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for group in sentences(r, atoms):
            n = ids.index(group[0])
            if n < 1 or ids[n - 1] not in prior or not sequence([ids[n - 1], *group], atoms):
                continue
            cond, sep, conclusion = " ".join(atoms[e].text.strip() for e in group).partition(",")
            if not sep or not conclusion.strip() or not re.match(r"^(?:If|When|Unless)\s", cond):
                continue
            if not re.search(r"\b(?:these|those|either|both|above)\b", cond, re.I):
                continue
            before = ids[max(0, n - 7) : n]
            if len(words(" ".join(atoms[e].text for e in before if e in prior)) & words(query)) < 2:
                continue
            seen.setdefault(cond, []).append((pid, r, group, conclusion))
    for pairs in seen.values():
        if len(pairs) != 2 or pairs[0][3] == pairs[1][3]:
            continue
        first, second = (stems(pair[3]) for pair in pairs)
        if not focus.intersection(first - second) or not focus.intersection(second - first):
            continue
        for i, (pid, r, group, _) in enumerate(pairs):
            if set(pairs[1 - i][2]) <= prior and not set(group) <= prior:
                last = r["ids"][r["ids"].index(group[0]) - 1]
                yield offer("parallel_condition", pid, r, [last, *group])


def partition_refs(regions, atoms, prior, query, children):
    for pid, r in regions.items():
        if r.get("code_only") or children[r["owner"]]["parent"].kind != "partition":
            continue
        ids = r["ids"]
        if len(ids) < 2 or ids[-1] in prior or ids[-2] not in prior or not set(ids[-2:]) <= r["selected"]:
            continue
        for other, side in regions.items():
            if pid == other or side.get("code_only") or children[side["owner"]]["parent"].kind != "partition":
                continue
            right = side["ids"][0]
            if right not in side["selected"] or not sequence([ids[-1], right], atoms):
                continue
            joined = {**r, "ids": ids + side["ids"], "selected": r["selected"] | side["selected"]}
            for hit in carry({pid: joined}, atoms, prior, query):
                if right not in hit["ids"]:
                    continue
                hit["continuation"] = dict(
                    parent=other, anchor=side["owner"], ids=[e for e in hit["ids"] if e in side["selected"]]
                )
                yield hit


def seams(repo, children, regions, atoms, prior, query, version, audit):
    """One exact quoted name at the end of a physical page, and a complete continuation."""
    from citeweave.passage_units import page
    from citeweave.retained_passages import END

    for pid, r in regions.items():
        if r.get("code_only") or children[r["owner"]]["parent"].kind != "page":
            continue
        ids = r["ids"]
        last = ids[-1]
        if last not in r["selected"]:
            continue
        head = atoms[last].text.rstrip()
        if END.search(head):
            continue
        keys = re.findall(r"\x60\x60([^\s\x60]{1,96})\x60\x60", head)
        if not any(
            (re.fullmatch(r"[A-Za-z_]\w+", s) and "_" in s and s in words(query))
            or (len(s) == 1 and not s.isalnum() and re.search(r"(?<!\w)" + re.escape(s) + r"[/\\]", query))
            for s in keys
        ):
            continue
        prev = next((i for i in range(len(ids) - 1, max(-1, len(ids) - 8), -1) if ids[i] in prior), None)
        if prev is None or not set(ids[prev:]) <= r["selected"] or not sequence(ids[prev:], atoms):
            continue
        matches = []
        for other, side in regions.items():
            if side.get("code_only") or children[side["owner"]]["parent"].kind != "page":
                continue
            start = side["ids"][0]
            if (
                start in prior
                or start not in side["selected"]
                or page(atoms[start]) != page(atoms[last]) + 1
                or not re.match(r"^[a-z]+\b", atoms[start].text)
            ):
                continue
            if (
                atoms[last].version_id != atoms[start].version_id
                or atoms[last].evidence["boxes"][-1]["top"] <= atoms[start].evidence["boxes"][0]["top"]
            ):
                continue
            matches.append((other, side))
        if len(matches) != 1:
            continue
        other, side = matches[0]
        prefix = side["ids"][:7]
        need = set(prefix) - atoms.keys()
        if len(atoms) + len(need) > SUPPLEMENT_READ_LIMIT:
            continue
        if need:
            fresh = repo.atoms(need)
            if fresh.keys() != need:
                raise ValueError("page_head_incomplete")
            atoms.update(fresh)
            if audit is not None:
                audit["read"] = sorted(atoms)
        if not physical(set(prefix), atoms, version):
            raise ValueError("page_head_identity")
        continuation = paragraph(prefix, set(prefix), atoms)
        if continuation:
            yield offer(
                "named_page_edge",
                pid,
                r,
                ids[prev:] + continuation,
                continuation=dict(parent=other, anchor=side["owner"], ids=continuation),
            )


def short_examples(regions, atoms, prior, query):
    if (
        not words(query) & {"switch", "option", "flag"}
        or not words(query) & {"summary", "detail", "details", "breakdown"}
        or OPTION.search(query)
    ):
        return
    focus = {w.removesuffix("s") for w in words(query) if len(w) > 4}
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for i, e in enumerate(ids):
            if (
                i < 3
                or e in prior
                or not {e, ids[i - 1]} <= r["selected"]
                or not EXAMPLE.fullmatch(atoms[ids[i - 1]].text.strip())
            ):
                continue
            m = re.match(r"^\s+(\w+)\s+(-[A-Za-z])[A-Za-z]+\s+#(.+)$", atoms[e].text)
            if not m:
                continue
            for j in range(i - 2, max(-1, i - 10), -1):
                if ids[j] not in r["selected"]:
                    break
                text = atoms[ids[j]].text
                if text.startswith((" ", ".. ")):
                    break
                if not re.match(r"^(?:When|If|For)\b", text):
                    continue
                intro = " ".join(atoms[t].text for t in ids[j : i - 1])
                target = words(m[3])
                labels = re.findall(r"\*\*(\w{3,})\*\*", intro)
                if (
                    any(v.lower() + "ed" in target for v in labels)
                    and m[2] in intro
                    and len(focus & {w.removesuffix("s") for w in words(intro)}) >= 2
                    and sequence(ids[j : i + 1], atoms)
                ):
                    yield offer("commented_switch", pid, r, ids[j : i + 1])
                break


FUNCTION = re.compile(r"^( *)(?:async +)?def +([a-zA-Z_]\w*)\(([^()]*)\):\s*$")


def at_edge(r, children, side):
    child = children[r["owner"]]
    if child["parent"].kind == "page":
        return True
    edges = child.get("physical_edges")
    return bool(edges and r["ids"][side] == edges[side])


def named_functions(regions, children, atoms, prior, query, *, include_calls=False):
    """Require the exact definition, proven page edges and a closed suite ending in dedent."""
    import ast
    from textwrap import dedent

    from citeweave.passage_units import page

    if not include_calls and not words(query) & {
        "definition",
        "function",
        "inside",
        "body",
        "coroutine",
        "method",
    }:
        return
    requested = set(re.findall(r"\b[A-Za-z_]\w*\b", query))
    found = {}
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        for j, e in enumerate(r["ids"]):
            if e not in r["selected"]:
                continue
            m = FUNCTION.fullmatch(atoms[e].text)
            if m and m[2] in requested:
                found.setdefault(m[2], []).append((pid, r, j, m))
    for choices in found.values():
        if len(choices) != 1:
            continue
        pid, r, j, m = choices[0]
        end = r["ids"][j:]
        if (
            not 2 <= len(end) <= 8
            or not set(end) <= r["selected"]
            or not sequence(end, atoms)
            or not at_edge(r, children, -1)
        ):
            continue
        last = atoms[end[-1]]
        joined = []
        for other, side in regions.items():
            if (
                other == pid
                or (side.get("code_only") and not include_calls)
                or not at_edge(side, children, 0)
            ):
                continue
            head = side["ids"][:8]
            if head[0] not in side["selected"]:
                continue
            first = atoms[head[0]]
            if (
                page(first) != page(last) + 1
                or last.version_id != first.version_id
                or first.evidence["boxes"][0]["top"] >= last.evidence["boxes"][-1]["top"]
            ):
                continue
            for i, k in enumerate(head):
                if k not in side["selected"]:
                    break
                if atoms[k].text.startswith(m[1] + " "):
                    continue
                close = FUNCTION.fullmatch(atoms[k].text)
                if not i or not close or close[1] != m[1] or not sequence(head[: i + 1], atoms):
                    break
                block = end + head[:i]
                source = "\n".join(atoms[key].text for key in block)
                if len(source) > 2048 or "\t" in source or set(block) <= prior:
                    break
                try:
                    tree = ast.parse(dedent(source))
                except (SyntaxError, ValueError, RecursionError):
                    break
                if len(tree.body) != 1 or not isinstance(
                    tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    break
                args = {p.arg for p in tree.body[0].args.args}
                if not args & set(re.findall(r"\b\w+\b", " ".join(atoms[t].text for t in head[:i]))):
                    break
                joined.append(
                    offer(
                        "named_function",
                        pid,
                        r,
                        block,
                        continuation=dict(parent=other, anchor=side["owner"], ids=head[:i]),
                    )
                )
                break
        if len(joined) == 1:
            yield joined[0]


def related(repo, children, ranked, regions, atoms, prior, query, version, audit):
    yield from named_functions(regions, children, atoms, prior, query)
    yield from parallel(regions, atoms, prior, query)
    yield from carry(regions, atoms, prior, query)
    yield from labelled(regions, atoms, prior, query)
    yield from switches(repo, children, ranked, atoms, prior, query, version, audit)
    yield from receipts(repo, children, ranked, atoms, prior, query, version, audit)
    yield from partition_refs(regions, atoms, prior, query, children)
    yield from seams(repo, children, regions, atoms, prior, query, version, audit)
    yield from short_examples(regions, atoms, prior, query)


def admit_clock_anchor(pack, cfg):
    """Check local shape only. Durable acceptance also reconstructs the complete pack."""
    from citeweave.retained_passages import BLOCKS, FACETS, OPERANDS, RELATED, REVISION

    if (
        cfg.structural_passage_selection not in {RELATED, OPERANDS, FACETS, BLOCKS}
        or len(pack.seed_child_ids) != 7
    ):
        return False
    proofs = [d for d in pack.decisions if d.get("reason") == REVISION]
    if (
        len(proofs) != 1
        or proofs[0].get("profile") != cfg.structural_passage_selection
        or proofs[0].get("original_seeds") != pack.seed_child_ids[:6]
    ):
        return False
    chosen = proofs[0].get("selected")
    if not isinstance(chosen, list) or not chosen or not all(isinstance(e, dict) for e in chosen):
        return False
    extra = [e for e in chosen if e.get("anchor") == pack.seed_child_ids[-1]]
    if len(extra) != 1 or extra[0].get("unit") != "clocked_records":
        return False
    records = extra[0].get("records")
    if (
        not isinstance(records, list)
        or len(records) < 2
        or not all(isinstance(v, list) and v for v in records)
    ):
        return False
    ids = [e for v in records for e in v]
    return (
        ids
        == extra[0].get("ids")
        == [s.evidence_id for s in pack.spans if s.seed_child_id == pack.seed_child_ids[-1]]
    )
