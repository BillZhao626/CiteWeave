"""Complete an open page edge or an explicitly requested section in a ranked window."""

import re

from citeweave.passage_evidence import words
from citeweave.passage_units import page


def sequence(ids, atoms):
    """Reject missing text, other versions, split lines and reversed geometry."""
    first = atoms[ids[0]]
    n = page(first)
    pos = None
    bottom = 0.0
    for key in ids:
        atom = atoms[key]
        m = re.fullmatch(r"page-(\d+)-line-(\d+)-part-0", atom.evidence.get("block_id", ""))
        if not m or atom.version_id != first.version_id or int(m[1]) != n or page(atom) != n:
            return False
        if pos is not None and int(m[2]) != pos + 1:
            return False
        if atom.evidence["boxes"][0]["top"] < bottom:
            return False
        pos, bottom = int(m[2]), atom.evidence["boxes"][-1]["bottom"]
    return True


def paragraph(ids, selected, atoms):
    from citeweave.retained_passages import END

    for i, e in enumerate(ids[:7]):
        if e not in selected:
            break
        line = atoms[e].text.rstrip()
        if not line or re.match(r"^(?:\s|\.{2} |[-#|*$=~>]|`{3})", line):
            break
        if END.search(line) and not re.search(r"(?:[A-Za-z]\.){2,}$", line):
            if sequence(ids[: i + 1], atoms):
                return ids[: i + 1]
            break
    return []


def page_edges(regions, children, atoms, prior, query):
    from citeweave.retained_passages import END

    focus = words(query)
    pages = {}
    for r in regions.values():
        ids = r["ids"]
        if r.get("code_only") or children[r["owner"]]["parent"].kind != "page":
            continue
        first = next((atoms[i] for i in ids if i in r["selected"]), None)
        if first:
            pages.setdefault((first.version_id, page(first)), []).append(r)
    for (version, n), before in pages.items():
        after = pages.get((version, n + 1), [])
        if len(before) != 1 or len(after) != 1:
            continue
        left, right = before[0], after[0]
        last, first = left["ids"][-1], right["ids"][0]
        if (
            last not in left["selected"]
            or last not in prior
            or first in prior
            or first not in right["selected"]
        ):
            continue
        head, tail = atoms[last], atoms[first]
        if head.version_id != version or tail.version_id != version or page(head) != n or page(tail) != n + 1:
            continue
        if head.evidence["boxes"][-1]["top"] <= tail.evidence["boxes"][0]["top"]:
            continue
        text = head.text.rstrip()
        if (
            not re.match(r"^[a-zA-Z]", text)
            or END.search(text)
            or not re.search(r"[a-z][a-z,]$", text)
            or not re.match(r"^[a-z]+\b", tail.text)
            or not sequence([last], atoms)
        ):
            continue
        rest = paragraph(right["ids"], right["selected"], atoms)
        if not rest:
            continue
        body = " ".join(atoms[k].text for k in rest)
        if not (focus & words(text)) or len(focus & words(text + " " + body)) < 2:
            continue
        yield "page_sentence", right, [last, *rest]


def section_bodies(regions, atoms, prior, query):
    focus = words(query)
    for r in regions.values():
        if r.get("code_only"):
            continue
        for i, key in enumerate(r["ids"]):
            if key not in r["selected"] or key not in r.get("rank", {}) or key in prior:
                continue
            title = atoms[key].text
            if not re.match(r"^#{1,6}\s+\w", title) or len(words(title) & focus) < 2:
                continue
            body = paragraph(r["ids"][i + 1 :], r["selected"], atoms)
            if not body or not sequence([key, *body], atoms):
                continue
            if not (focus - words(title)) & words(" ".join(atoms[k].text for k in body)):
                continue
            yield "named_section", r, [key, *body]


def edges(regions, children, atoms, prior, query):
    from itertools import chain

    for kind, r, ids in chain(
        page_edges(regions, children, atoms, prior, query),
        section_bodies(regions, atoms, prior, query),
    ):
        yield dict(
            unit=kind,
            new_terms=0,
            justify=True,
            parent=str(children[r["owner"]]["parent"].id),
            anchor=r["owner"],
            ids=ids,
            clauses=[],
            score=99,
            rank=r.get("owner_rank"),
            outcome="pending",
        )
