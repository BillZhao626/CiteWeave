"""Recover complementary lookups from already-read, ranked and version-bound text."""

import re
import shlex

from citeweave.passage_boundaries import EXAMPLE, operands
from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_links import offer
from citeweave.passage_units import RULE


def legend(pid, region, atoms, prior, query):
    """Lookup by descriptions rather than taking the symbols from the question."""
    focus = words(query)
    if not focus.intersection({"legend", "symbols", "codes", "markers"}):
        return
    ids = region["ids"]
    groups = []
    for i, e in enumerate(ids):
        row = atoms[e].text.strip() if e in region["selected"] else ""
        m = re.fullmatch(r"\|\s*(\x60{1,2})([^\s|\x60])\1\s*\|([^|]+)\|", row)
        if not m:
            continue
        match = words(m[3]) & focus
        if (
            not groups
            or i != groups[-1][-1][0] + 2
            or ids[i - 1] not in region["selected"]
            or not RULE.fullmatch(atoms[ids[i - 1]].text.strip())
        ):
            groups.append([])
        groups[-1].append((i, m[2], match))
    for group in groups:
        hits = [(i, m) for i, _, m in group if m and ids[i] in region["rank"]]
        if len(hits) < 2 or len({k for _, k, _ in group}) != len(group):
            continue
        if not any(a - b and b - a for _, a in hits for _, b in hits):
            continue
        block = ids[hits[0][0] : hits[-1][0] + 1]
        if not set(block) <= prior and sequence(block, atoms):
            yield offer("reverse_legend", pid, region, block)


def commands(children, regions, atoms, prior, query):
    """Compare distinct switches for the same quoted executable. Never execute text."""
    focus = words(query)
    if not focus.intersection({"command", "commands", "program", "invocation", "invocations"}):
        return
    if not focus.intersection(
        {"compare", "contrast", "both", "versus", "commands", "invocations", "each", "differ"}
    ):
        return
    variants = {}
    fence = re.compile(r"\x60{3}(?:sh|bash|shell)?")
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for i, e in enumerate(ids):
            if (
                not i
                or e not in r["rank"]
                or not {e, ids[i - 1]} <= r["selected"]
                or not fence.fullmatch(atoms[ids[i - 1]].text.strip())
            ):
                continue
            line = atoms[e].text.strip()
            if not line.endswith(("'", '"')) or not re.match(r"^[\w.-]+\s+-", line):
                continue
            try:
                fields = shlex.split(line)
            except ValueError:
                continue
            if (
                len(fields) < 3
                or not re.fullmatch(r"[-\w]+", fields[1])
                or not re.match(r"[\w.-]+ ", fields[-1])
            ):
                continue
            name = fields[-1].split()[0].casefold()
            if name not in focus:
                continue
            if i + 1 < len(ids):
                if ids[i + 1] not in r["selected"] or atoms[ids[i + 1]].text.strip() != "\x60\x60\x60":
                    continue
            elif (
                children[r["owner"]]["parent"].kind != "page"
                and children[r["owner"]].get("physical_edges", (None, None))[1] != e
            ):
                continue
            start = i - 1
            for j in range(max(0, i - 8), i - 2):
                if not set(ids[j:i]) <= r["selected"] or not fence.fullmatch(atoms[ids[j]].text.strip()):
                    continue
                operand = atoms[ids[j + 1]].text.strip()
                if (
                    operand
                    and operand in fields[2:-1]
                    and atoms[ids[j + 2]].text.strip() == "\x60\x60\x60"
                    and atoms[ids[i - 2]].text.rstrip().endswith(":")
                ):
                    start = j
                    break
            block = ids[start : i + 2]
            if not sequence(block, atoms):
                continue
            variants.setdefault((fields[0], name), []).append((fields[1], pid, r, block))
    for rows in variants.values():
        if len({x[0] for x in rows}) < 2:
            continue
        for _, pid, r, block in rows:
            if not set(block) <= prior:
                yield offer("compared_commands", pid, r, block)


def named_outputs(regions, atoms, prior, query):
    """Require two different named operands and two distinct console blocks.

    Each side can be truncated at a different end. Collect an anchored
    prefix and a separately ranked field list as separate evidence units.
    A line-number gap must never certify physical continuity.
    """
    wanted = operands(query)
    if len(wanted) < 2:
        return
    blocks = []
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for i, e in enumerate(ids):
            if not i or not {e, ids[i - 1]} <= r["selected"]:
                continue
            before = atoms[ids[i - 1]].text.strip()
            line = atoms[e].text
            if not (EXAMPLE.fullmatch(before) or before.startswith("$ ")) or not re.match(r"^\s+\$ ", line):
                continue
            hit = wanted & operands(line)
            if not hit:
                continue
            stop = i + 1
            while stop < len(ids) and ids[stop] in r["selected"]:
                row = atoms[ids[stop]].text
                if not row.startswith((" ", "\t")) or row.strip().startswith("$ "):
                    break
                stop += 1
            if stop >= len(ids) or ids[stop] not in r["selected"]:
                continue
            run = ids[i:stop]
            fields = [
                n for n, k in enumerate(run) if re.match(r"^\s+[A-Za-z][A-Za-z ]{1,32}:\s+\d", atoms[k].text)
            ]
            if len(fields) < 2 or len(set(run) & prior) < 2:
                continue
            blocks.append((pid, r, hit, run, fields[0]))
    for pid, r, keys, run, first in blocks:
        if not any(keys - other and other - keys for _, _, other, _, _ in blocks):
            continue
        start = next(n for n, k in enumerate(run) if k in prior)
        end = max(n for n, k in enumerate(run) if k in prior)
        if start and sequence(run[: start + 1], atoms):
            yield offer("named_invocation", pid, r, run[: start + 1])
        if end < first and run[0] in prior:
            # A labelled summary is independently eligible if its very own
            # row ranked and all its rows run through to the next dedent.
            summary = run[first:]
            if not any(e in r["rank"] for e in summary) or not sequence(summary, atoms):
                continue
            prefix = run[end:first]
            if not sequence(prefix, atoms):
                continue
            if sequence(run[end:], atoms):
                yield offer("console_summary", pid, r, run[end:])
            else:
                yield offer("ranked_field_list", pid, r, summary)


def entry_points(regions, atoms, prior, query):
    """A single documented invocation of a named routine before the example's output."""
    focus = words(query)
    if not focus.intersection({"call", "invocation", "launch", "starts", "entry", "execute"}):
        return
    matches = []
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for n in range(len(ids) - 2):
            e = ids[n]
            if e in prior or not set(ids[n : n + 3]) <= r["selected"]:
                continue
            m = re.fullmatch(
                r"(?:(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*\()([A-Za-z_]\w*)\(\)\)", atoms[e].text.strip()
            )
            if not m or m[1].casefold() not in focus:
                continue
            if (
                not atoms[ids[n + 1]].text.rstrip().endswith(":")
                or atoms[ids[n + 2]].text.strip() != ".. code-block:: text"
            ):
                continue
            origin = [
                k
                for k in ids[:n]
                if k in r["selected"]
                and re.fullmatch(r"(?:async )?def " + re.escape(m[1]) + r"\(\):", atoms[k].text.strip())
            ]
            if len(origin) != 1:
                continue
            anchors = [j for j in range(ids.index(origin[0]) + 1, n) if ids[j] in prior]
            if not anchors:
                continue
            excerpt = ids[anchors[-1] : n + 1]
            if set(excerpt) <= r["selected"] and sequence([*excerpt, *ids[n + 1 : n + 3]], atoms):
                matches.append(offer("example_invocation", pid, r, excerpt))
    if len(matches) == 1:
        yield matches[0]


def lookups(children, regions, atoms, prior, query):
    for pid, r in regions.items():
        if not r.get("code_only"):
            yield from legend(pid, r, atoms, prior, query)
    yield from entry_points(regions, atoms, prior, query)
    yield from commands(children, regions, atoms, prior, query)
    yield from named_outputs(regions, atoms, prior, query)
