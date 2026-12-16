"""Resolve explicitly named manual entries in the authorized ranked parents.

A retrieval partition is a storage boundary, not an authored entry. Require
one marked declaration, its same-page extent and original membership on both
sides. No new query, new document, synthetic heading or answer feedback.
"""

import re
from collections import Counter

from citeweave.passage_evidence import READ_CAP
from citeweave.physical_context import BLOCK
from citeweave.source_corridors import physical

PROFILE = "retain-named-entries-v4"
RANKED = "retain-ranked-entries-v4"
HEADING = re.compile(r"#{1,6}\s+(.+)")
SYMBOLS = re.compile(r"\x60[^\x60]+\x60(?:\s*,\s*\x60[^\x60]+\x60)*")
NAME = re.compile(r"(?:--)?[A-Za-z_][\w.-]*")
FIELD = re.compile(r"[A-Za-z][\w -]*:\s*([\w-]+)$")


def declared(title):
    heading = HEADING.fullmatch(title)
    label = heading[1] if heading else title
    if SYMBOLS.fullmatch(label):
        values = re.findall(r"\x60([^\x60]+)\x60", label)
    elif heading and NAME.fullmatch(label):
        values = [label]
    else:
        return set()
    return {v.split("(", 1)[0].strip() for v in values if NAME.fullmatch(v.split("(", 1)[0].strip())}


def families(children, ranked, seeds):
    """Only one complete page or both edge partitions with ranked anchors."""
    grouped = {}
    for key in dict.fromkeys([*seeds, *ranked]):
        child = children[key]
        node = child["parent"]
        ids = list(node.content_ids)
        if node.confidence != "FALLBACK_PAGE" or node.kind not in {"page", "partition"} or not ids:
            continue
        if not child["span_ids"] or not set(child["span_ids"]) <= set(ids):
            continue
        edges = (ids[0], ids[-1]) if node.kind == "page" else child.get("physical_edges")
        if not edges:
            continue
        grouped.setdefault(edges, {}).setdefault(str(node.id), dict(parent=str(node.id), anchor=key, ids=ids))
    for (head, tail), parents in grouped.items():
        if len(parents) > 2:
            continue
        parts = sorted(parents.values(), key=lambda p: p["ids"][0] != head)
        ids = [e for part in parts for e in part["ids"]]
        if ids[0] == head and ids[-1] == tail and len(set(ids)) == len(ids):
            yield parts, ids


def whole(ids, atoms, version):
    if not physical(ids, atoms, version):
        return False
    prev = None
    for eid in ids:
        row = atoms[eid].evidence
        line = BLOCK.fullmatch(row["block_id"])
        if not line or row["start_offset"] != 0 or row["canonical_text_sha256"] != row["quote_sha256"]:
            return False
        if prev and (int(line[2]) != prev[0] + 1 or min(b["top"] for b in row["boxes"]) < prev[1]):
            return False
        prev = (int(line[2]), max(b["bottom"] for b in row["boxes"]))
    return True


def with_tails(repo, children, ranked, seeds):
    """Only a selected leading partition can request its own physical endpoint."""
    missing = {}
    represented = {children[k]["parent"].content_ids[-1] for k in ranked if children[k]["parent"].content_ids}
    for k in seeds:
        node = children[k]["parent"]
        edges = children[k].get("physical_edges")
        if (
            edges
            and node.kind == "partition"
            and node.confidence == "FALLBACK_PAGE"
            and node.content_ids
            and edges[0] == node.content_ids[0]
            and edges[1] not in represented
        ):
            missing[edges[1]] = (edges, node.parent_node_id)
    if not missing:
        return children, ranked
    extra = {}
    for k, c in repo.page_ends(set(missing)).items():
        parent = c["parent"]
        if not parent.content_ids:
            continue
        end = parent.content_ids[-1]
        if (
            end in c["span_ids"]
            and end in missing
            and (c.get("physical_edges"), parent.parent_node_id) == missing[end]
        ):
            extra[k] = c
    return {**children, **extra}, [*ranked, *sorted(extra)]


def admits_seventh(pack, cfg):
    """A provisional shape check. Acceptance independently rebuilds from PG."""
    if cfg.structural_passage_selection != RANKED or len(pack.seed_child_ids) != 7:
        return False
    from citeweave.retained_passages import REVISION

    proofs = [p for p in pack.decisions if p.get("reason") == REVISION]
    if len(proofs) != 1 or proofs[0].get("profile") != RANKED:
        return False
    ids = pack.seed_child_ids
    original = proofs[0].get("original_seeds")
    selected = proofs[0].get("selected")
    if (
        not isinstance(original, list)
        or not 1 <= len(original) <= 6
        or original != ids[: len(original)]
        or len(set(ids)) != 7
        or not isinstance(selected, list)
        or not 1 <= len(selected) <= 3
    ):
        return False
    anchors = original[:]
    for item in selected:
        if (
            not isinstance(item, dict)
            or item.get("unit") != "named_entry"
            or item.get("outcome") != "selected"
        ):
            return False
        for part in [item] + ([item["continuation"]] if "continuation" in item else []):
            if not isinstance(part, dict) or part.get("anchor") not in ids:
                return False
            if part["anchor"] not in anchors:
                anchors.append(part["anchor"])
    return anchors == ids and any(s.seed_child_id == ids[-1] for s in pack.spans)


def entries(repo, children, ranked, seeds, prior, query, version, audit, *, linked=False):
    symbols = set(re.findall(r"(?<![\w-])(?:--)?[A-Za-z_][\w-]*(?:\.[\w-]+)*(?![\w-])", query))
    if not symbols:
        return {}, []
    explicit = set(re.findall(r"(?<![\w-])--[\w-]+|(?<=\x60)[\w.-]+(?=\x60)|(?<![\w-])[\w.-]+(?=\()", query))
    ranked_rows = {e for key in ranked for e in children[key]["span_ids"]}
    population = ranked
    if linked:
        children, population = with_tails(repo, children, ranked, seeds)
    pages = list(families(children, population, seeds))
    heads = {ids[0] for _, ids in pages}
    wanted = heads | prior
    if linked:
        # An alias and a long option declaration may occupy consecutive fields.
        wanted.update(ids[1] for _, ids in pages if len(ids) > 1)
    if len(wanted) > READ_CAP:
        return {}, []
    atoms = repo.atoms(wanted)
    candidates = []
    reserved = set(wanted)
    for parts, ids in pages:
        title = atoms[ids[0]].text.strip()
        # Metadata can prompt a bounded read but cannot prove a declaration.
        field = FIELD.fullmatch(title)
        seeded = linked and ids[0] in prior and ids[0] in ranked_rows
        if linked and field and len(ids) > 1:
            alias = FIELD.fullmatch(atoms[ids[1]].text.strip())
            if alias and "--" + alias[1] in symbols:
                field = alias
        if not (
            (declared(title) if seeded else declared(title) & symbols)
            or (field and "--" + field[1] in symbols)
        ):
            continue
        if len(reserved.union(ids)) > READ_CAP:
            if audit is not None:
                audit.setdefault("read_limit_skips", []).append(parts[0]["parent"])
            continue
        reserved.update(ids)
        candidates.append((parts, ids))
    if due := reserved - wanted:
        atoms.update(repo.atoms(due))
    if audit is not None:
        audit.update(read=sorted(atoms), heads=sorted(heads))
    proposals = []
    for parts, ids in candidates:
        headings = [i for i, e in enumerate(ids) if HEADING.fullmatch(atoms[e].text.strip())]
        if len(headings) > 1:
            continue
        start = headings[0] if headings else 0
        members = ids[start:]
        names = declared(atoms[members[0]].text.strip())
        if linked and members[0] in prior and members[0] in ranked_rows:
            # A selected declaration can lack the literal name in the question.
            # Require an authored example, not a bare homonymous page title.
            names = {
                n
                for n in names
                if n in symbols
                or any(
                    re.match(
                        r"^(?:program|command|expression):\s+" + re.escape(n) + r"(?![\w.-])", atoms[e].text
                    )
                    for e in members[1:]
                )
            }
            explicit.update(names)
        else:
            names &= symbols
        if linked and (members[0] in ranked_rows or prior.intersection(members)):
            explicit.update(
                n
                for n in names
                if any(
                    e in ranked_rows
                    and re.match(
                        r"^(?:program|command|expression):\s+" + re.escape(n) + r"(?![\w.-])", atoms[e].text
                    )
                    for e in members[1:]
                )
            )
        # Bare prose can share a word with an API. Require an independently
        # ranked use in this same entry unless the question names code.
        names = {
            name
            for name in names
            if name in explicit
            or (
                members[0] in ranked_rows
                and any(
                    e in ranked_rows
                    and re.search(r"(?<![\w-])" + re.escape(name) + r"(?=\(|\x60)", atoms[e].text)
                    for e in members[1:]
                )
            )
        }
        if not names or len(members) < 2 or not whole(members, atoms, version):
            continue
        if any(declared(atoms[e].text) for e in members[1:]):
            continue
        owners = [p for p in parts if set(p["ids"]) & set(members)]
        first = owners[0]
        if first["anchor"] not in ranked:
            continue
        p = dict(
            unit="named_entry",
            ids=members,
            parent=first["parent"],
            anchor=first["anchor"],
            outcome="pending",
            score=-min(ranked.index(o["anchor"]) for o in owners if o["anchor"] in ranked),
            justify=True,
            symbols=sorted(names),
            heading=members[0],
        )
        if len(owners) > 1:
            p["continuation"] = owners[1]
        proposals.append(p)
    # Expand ambiguous prose only as a fallback. An independently proved,
    # explicitly named entry takes priority. The original ranked Pack stays
    # intact even for a bare homonym that is not expanded.
    has_explicit = any(explicit.intersection(p["symbols"]) for p in proposals)
    counts = Counter(name for p in proposals for name in p["symbols"])
    for p in proposals:
        if any(counts[name] > 1 for name in p["symbols"]):
            p["outcome"] = "ambiguous_declaration"
        elif has_explicit and not explicit.intersection(p["symbols"]):
            p["outcome"] = "implicit_name_only"
    return atoms, proposals
