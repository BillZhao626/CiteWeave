"""Close a source unit only when its structure ties it to an existing anchor."""

import re

from citeweave.passage_evidence import READ_CAP, words
from citeweave.source_corridors import physical

PROFILE = "retain-structures-v3"
SYMBOL = re.compile(r"^\|\s*([\x60]*)([\w+-]{1,8})\1\s*\|[^|]+\|\s*$")
RULE = re.compile(r"^\+(?:-+\+)+$")
NAME = re.compile(r"\b[A-Za-z_]\w{6,}\b")
DIRECTIVE = re.compile(r"^\.\. code-block:: (?:console|shell|bash)$")


def page(atom):
    return atom.evidence["boxes"][0]["page_index"]


def symbol_pairs(ids, selected, atoms, previous, question):
    """Both keys must be literal operands. Omit no intervening separator."""
    operands = set(re.findall(r"[\w+-]+", question))
    for a, b, c in zip(ids, ids[1:], ids[2:]):
        if not {a, b, c} <= selected or len(previous & {a, c}) != 1:
            continue
        left = SYMBOL.fullmatch(atoms[a].text.strip())
        right = SYMBOL.fullmatch(atoms[c].text.strip())
        if (
            left
            and right
            and left[2] != right[2]
            and {left[2], right[2]} <= operands
            and RULE.fullmatch(atoms[b].text.strip())
        ):
            yield [a, b, c]


def code_example(ids, atoms, previous):
    """A complete function and invocation followed by an explicit output block.

    Never concatenate incomplete functions across a PDF page break. Require a
    repeated identifier and executable lines before the indented output.
    """
    text = [atoms[e].text for e in ids]
    if not 5 <= len(text) <= 24:
        return
    label = next((i for i, line in enumerate(text) if line.strip() == ".. code-block:: text"), None)
    if not label or not text[label - 1].rstrip().endswith(":") or label >= len(text) - 1:
        return
    if not all(line.startswith(" ") and line.strip() for line in text[label + 1 :]):
        return
    start = next(
        (i for i, line in enumerate(text[:label]) if re.match(r"^\s*(?:async )?def \w+\(.*\):$", line)), None
    )
    if start is None or start + 2 >= label - 1:
        return
    indent = len(text[start]) - len(text[start].lstrip())
    if len(text[label - 2]) - len(text[label - 2].lstrip()) != indent or not text[label - 2].endswith(")"):
        return
    known = set(NAME.findall(" ".join(atoms[e].text for e in previous)))
    links = known.intersection(NAME.findall(" ".join(text[start : label - 1])))
    if any("_" in x or any(c.isupper() for c in x[1:]) for x in links):
        return ids[start:]


def discover(regions, repo, children, ranked, atoms, previous, version, audit):
    """Spend only unused read capacity, after all ordinary windows were read."""
    if not any(atoms[e].text.rstrip().endswith(":") for e in previous):
        return
    # Check a small start-of-page command example only after a retained lead-in.
    ends = {r["ids"][-1] for r in regions.values()} & previous
    extra = set()
    for r in regions.values():
        r["prior_ends"] = ends
        head = r["ids"][:3]
        if len(set(atoms) | extra | set(head)) <= READ_CAP:
            extra.update(head)
            r["selected"].update(head)
    # Repeated independent hits on a compact continuation page can be deep
    # in the rank order even when the declaring page was selected first.
    grouped = {}
    for k in ranked:
        node = children[k]["parent"]
        pid = str(node.id)
        if pid in regions or node.confidence != "FALLBACK_PAGE" or node.kind not in {"page", "partition"}:
            continue
        grouped.setdefault(pid, []).append(k)
    for pid, keys in grouped.items():
        ids = list(children[keys[0]]["parent"].content_ids)
        if len(keys) < 3 or not 5 <= len(ids) <= 24 or len(set(ids)) != len(ids):
            continue
        if len(set(atoms) | extra | set(ids)) > READ_CAP:
            if audit is not None:
                audit.setdefault("read_limit_skips", []).append(pid)
            continue
        extra.update(ids)
        regions[pid] = dict(ids=ids, owner=keys[0], rank={}, selected=set(ids), code_only=True)
    extra.difference_update(atoms)
    if extra:
        fetched = repo.atoms(extra)
        if fetched.keys() != extra:
            raise ValueError("incomplete_structure_membership")
        atoms.update(fetched)
    if not all(physical(r["selected"], atoms, version) for r in regions.values()):
        raise ValueError("invalid_structure_geometry")
    if audit is not None:
        audit.update(read=sorted(atoms), windows={pid: sorted(r["selected"]) for pid, r in regions.items()})


def units(r, atoms, previous, query):
    ids = r["ids"]
    for group in symbol_pairs(ids, r["selected"], atoms, previous, query):
        yield "paired_symbols", group
    if set(ids) <= r["selected"] and (unit := code_example(ids, atoms, previous)):
        marker = next(i for i, e in enumerate(unit) if atoms[e].text.strip() == ".. code-block:: text")
        output = words(" ".join(atoms[e].text for e in unit[marker + 1 :]))
        if output & words(query):
            yield "linked_code_and_output", unit
    if len(ids) >= 3 and set(ids[:3]) <= r["selected"] and DIRECTIVE.fullmatch(atoms[ids[0]].text.strip()):
        example = atoms[ids[1]].text.strip()
        if (
            example.startswith("-")
            and "=" in example
            and not example.endswith("\\")
            and not atoms[ids[2]].text.startswith((" ", "\t", "-"))
            and any(
                page(atoms[e]) + 1 == page(atoms[ids[0]]) and atoms[e].text.rstrip().endswith(":")
                for e in r.get("prior_ends", ())
            )
        ):
            options = set(re.findall(r"\b[a-zA-Z][\w.-]+\.", example))
            if any(x in atoms[e].text for e in previous for x in options):
                yield "command_after_lead", ids[:2]
