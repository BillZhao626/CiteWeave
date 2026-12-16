"""Match requested arguments to complete and physically adjacent list entries."""

import ast
import re
from textwrap import dedent

from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_links import offer
from citeweave.passage_related import FUNCTION, OPTION, named_functions
from citeweave.retained_passages import END

LONG_ASSIGNMENT = re.compile(r"(?<![\w-])(--[a-zA-Z][\w-]*)[ =]([\w.-]*\w)\b")
ITEM = re.compile(r"^[*-] \x60{2}(--[a-zA-Z][\w-]*)[ =]([\w.-]*\w)\x60{2}(?: \([^)]+\))?:\s+\S")


def choices(regions, atoms, prior, query):
    """A comparison needs both values of the same switch, in the same list."""
    requested = {}
    for flag, value in LONG_ASSIGNMENT.findall(query):
        requested.setdefault(flag, set()).add(value)
    for name, names in requested.items():
        if len(names) < 2:
            continue
        matches = []
        for pid, r in regions.items():
            if r.get("code_only"):
                continue
            ids = r["ids"]
            for i, e in enumerate(ids):
                if e not in r["selected"]:
                    continue
                match = ITEM.match(atoms[e].text)
                if not match or match[1] != name or match[2] not in names:
                    continue
                records = []
                seen = set()
                j = i
                while j < len(ids) and ids[j] in r["selected"] and len(records) < len(names):
                    m = ITEM.match(atoms[ids[j]].text)
                    if not m or m[1] != name or m[2] in seen or m[2] not in names:
                        break
                    start = j
                    j += 1
                    while j < len(ids) and ids[j] in r["selected"] and atoms[ids[j]].text.startswith("  "):
                        j += 1
                    block = ids[start:j]
                    if (
                        j == len(ids)
                        or ids[j] not in r["selected"]
                        or atoms[ids[j]].text[:1].isspace()
                        or not END.search(atoms[block[-1]].text.rstrip())
                        or not set(block) & r["rank"].keys()
                    ):
                        break
                    seen.add(m[2])
                    records.append(block)
                block = ids[i:j]
                if seen == names and not set(block).intersection(prior) and sequence(block, atoms):
                    matches.append(
                        offer(
                            "paired_arguments",
                            pid,
                            r,
                            block,
                            records=records,
                            operation=name,
                            arguments=sorted(names),
                        )
                    )
        if len(matches) == 1:
            yield matches[0]


def platform_notes(regions, atoms, prior, query):
    """Carry the explicit refusal of support attached to a requested switch."""
    targets = set(OPTION.findall(query)) & set(OPTION.findall(" ".join(atoms[e].text for e in prior)))
    for pid, r in regions.items():
        if not targets or r.get("code_only"):
            continue
        ids = r["ids"]
        for n, e in enumerate(ids):
            if e not in r["rank"] or e in prior:
                continue
            row = atoms[e].text
            if not re.match(r"^\.\. (?:note|warning|important):: ", row) or not targets & set(
                OPTION.findall(row)
            ):
                continue
            j = n + 1
            while j < len(ids) and ids[j] in r["selected"] and atoms[ids[j]].text.startswith("  "):
                j += 1
            group = ids[n:j]
            if len(group) > 7 or j == len(ids) or ids[j] not in r["selected"] or not sequence(group, atoms):
                continue
            whole = " ".join(atoms[t].text.strip() for t in group)
            if not END.search(whole):
                continue
            match = re.search(
                r"\b(?:unsupported|unavailable|not supported|not available) (?:on|in|for) ([\w-]+)",
                whole,
                re.I,
            )
            if match and match[1].lower() in words(query):
                yield offer("switch_constraint", pid, r, group)


def scope_of_option(regions, atoms, prior, query):
    """A literal option can open a definition or provide a usage example at its end."""
    asked = set(OPTION.findall(query))
    provided = set(OPTION.findall(" ".join(atoms[e].text for e in prior)))
    markers = set(re.findall(r"(?<![\w-])-\w[\w-]*", query))
    if not (asked - provided or markers):
        return
    found = {}
    definitions = {}
    for pid, r in regions.items():
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for n, e in enumerate(ids):
            if e not in r["selected"] or e in prior:
                continue
            link = re.match(
                r"^The (?:argument passed to )?\x60\x60(--[\w-]+)\x60\x60 (?:option|must|is)\b", atoms[e].text
            )
            if not link:
                continue
            option = link[1]
            definitions.setdefault(option, set()).add(e)
            for j in range(n + 1, min(n + 10, len(ids))):
                if ids[j] not in r["selected"]:
                    break
                row = atoms[ids[j]].text
                if not re.match(r"^(?:[a-z]|\x60\x60[^\x60]+\x60\x60|\w+, |[A-Z]{2,}\s)", row):
                    break
                if not END.search(row.rstrip()) or re.search(r"(?:[A-Za-z]\.){2,}$", row.rstrip()):
                    continue
                block = ids[n : j + 1]
                if not set(block) & r["rank"].keys() or not sequence(block, atoms):
                    break
                text = " ".join(atoms[t].text for t in block)
                explicit = option in asked - provided and len(asked) > 1
                follow = set(re.findall(r"\x60\x60(-\w[\w-]*)\x60\x60", text)) & markers
                if explicit or (follow and set(block) & prior and re.search(r"\bThis option\b", text)):
                    found.setdefault(option, []).append(
                        {**offer("option_scope", pid, r, block, operation=option), "score": 102}
                    )
                break
    for name, values in found.items():
        if len(values) == 1 and len(definitions[name]) == 1:
            yield values[0]


def caller(regions, children, atoms, prior, query):
    """Connect a named function to a named caller within one verified source example."""
    calls = set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", query))
    if not calls:
        return
    for block in named_functions(regions, children, atoms, prior, query, include_calls=True):
        first = FUNCTION.fullmatch(atoms[block["ids"][0]].text)
        if not first or first[2] not in calls:
            continue
        left = block["ids"]
        continuation = block["continuation"]
        right = regions[continuation["parent"]]
        if not set(left).isdisjoint(prior):
            continue
        window = right["ids"][len(continuation["ids"]) :][:16]
        if len(window) < 3 or window[0] not in right["selected"]:
            continue
        other = FUNCTION.fullmatch(atoms[window[0]].text)
        if not other or other[1] != first[1] or other[2] not in re.findall(r"\b\w+\b", query):
            continue
        stop = next(
            (
                i
                for i, t in enumerate(window[1:], 1)
                if t not in right["selected"] or not atoms[t].text.startswith(other[1] + " ")
            ),
            None,
        )
        if not stop or window[stop] not in right["selected"] or not sequence(window[: stop + 1], atoms):
            continue
        snippet = window[:stop]
        if set(snippet) & prior:
            continue
        source = "\n".join(atoms[key].text for key in window[: stop + 1])
        if len(source) > 2048 or "\t" in source:
            continue
        try:
            tree = ast.parse(dedent(source))
        except (SyntaxError, RecursionError, ValueError):
            continue
        if (
            len(tree.body) != 2
            or not isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef))
            or not isinstance(tree.body[1], ast.Expr)
        ):
            continue

        def uses(node, name):
            return any(
                isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id == name
                for arg in ast.walk(node)
            )

        if uses(tree.body[0], first[2]) and uses(tree.body[1], other[2]):
            yield {
                **block,
                "unit": "function_context",
                "ids": left + snippet,
                "continuation": {**continuation, "ids": continuation["ids"] + snippet},
                "callee": first[2],
                "caller": other[2],
            }


EXTRA_UNITS = {"paired_arguments", "option_scope", "function_context"}


def eligible_operand(entry, anchors):
    if entry.get("unit") not in EXTRA_UNITS:
        return False
    if entry["unit"] == "function_context":
        return entry["anchor"] in anchors and entry["continuation"]["anchor"] not in anchors
    return entry["anchor"] not in anchors and not entry.get("continuation")


def admit_operand_anchor(pack, cfg):
    """First validate the seventh anchor. verify() then reproduces every selection from PostgreSQL."""
    from citeweave.retained_passages import BLOCKS, FACETS, OPERANDS, REVISION

    with_block = cfg.structural_passage_selection == BLOCKS and len(pack.seed_child_ids) == 8
    if cfg.structural_passage_selection not in {FACETS, OPERANDS, BLOCKS} or not (
        with_block or len(pack.seed_child_ids) == 7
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
    if with_block:
        from citeweave.passage_blocks import closes_pair

        tail = chosen[-1]
        last = pack.seed_child_ids[-1]
        if (
            not closes_pair(tail)
            or last in pack.seed_child_ids[:-1]
            or tail.get("anchor") != last
            or not 2 <= len(chosen) <= 3
            or any(e.get("anchor") == last or e.get("unit") == tail["unit"] for e in chosen[:-1])
            or [s.evidence_id for s in pack.spans if s.seed_child_id == last] != tail["ids"]
            or [s.evidence_id for s in pack.spans[-len(tail["ids"]) :]] != tail["ids"]
        ):
            return False
        chosen = chosen[:-1]
    key = pack.seed_child_ids[6]
    extra = []
    for entry in chosen:
        side = entry.get("continuation", {})
        if not isinstance(side, dict):
            return False
        if key not in (entry.get("anchor"), side.get("anchor")):
            continue
        if not entry.get("anchor") or (entry.get("unit") == "function_context" and not side.get("anchor")):
            return False
        if not eligible_operand(entry, pack.seed_child_ids[:6]):
            return False
        ids = entry.get("ids")
        if not isinstance(ids, list) or len(ids) < 2:
            return False
        if entry["unit"] == "function_context":
            tail = side.get("ids")
            if (
                not entry.get("caller")
                or not entry.get("callee")
                or not isinstance(tail, list)
                or not 2 <= len(tail) < len(ids)
                or ids[-len(tail) :] != tail
            ):
                return False
            extra.append(tail)
        else:
            if not entry.get("operation"):
                return False
            extra.append(ids)
    return extra == [[s.evidence_id for s in pack.spans if s.seed_child_id == key]]


def operands(children, regions, atoms, prior, query):
    yield from choices(regions, atoms, prior, query)
    yield from caller(regions, children, atoms, prior, query)
    yield from platform_notes(regions, atoms, prior, query)
    yield from scope_of_option(regions, atoms, prior, query)
