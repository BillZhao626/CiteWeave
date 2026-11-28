"""A one-hop read for adjacent sections explicitly named together in a visible rule."""

import re
import unicodedata
from types import SimpleNamespace

from citeweave.navigation_crossrefs import (
    COORDINATED_REFERENCE_PROFILE,
    OMISSION_REVISION,
    REFERENCE,
    DependencyBudgetRejected,
    _install_dependency_pack,
    _nodes,
    _omission_base,
    _read,
    _section_children,
    acquire_dependencies,
    dependency_envelope,
)
from citeweave.navigation_units import (
    CLOSED_GOVERNED_LIST_REVISION,
    COORDINATED_PAGE_BREAK_REVISION,
    EXTERNAL_LIST_REVISION,
    route_units,
)

_PAIR = re.compile(r"\b[A-Z][A-Za-z]+\s+and\s+[A-Z][A-Za-z]+\b")


def _words(title):
    return re.findall(r"[A-Za-z]+", unicodedata.normalize("NFKC", title))


def paired_entities(first, second, origin):
    """Bind one differing title position to a literal ordered conjunction."""
    a, b = _words(first.title), _words(second.title)
    if len(a) != len(b) or len(a) < 3 or a[0] != b[0] or a[-1] != b[-1]:
        return None
    differences = [(x, y) for x, y in zip(a, b, strict=True) if x != y]
    if len(differences) != 1:
        return None
    left, right = differences[0]
    if not left[0].isupper() or not right[0].isupper():
        return None
    return [left, right] if re.search(rf"\b{left}\s+and\s+{right}\b", origin) else None


def _leaf(node, nodes):
    return (
        node.kind in {"section", "clause"}
        and node.confidence == "VERIFIED_RULE"
        and 0 < len(node.content_ids) <= 24
        and not any(n.parent_node_id == node.id for n in nodes)
    )


def _origins(pack, spans, selection):
    offered = {str(n.node_id) for n in selection.catalogue.nodes}
    covered = {s.evidence_id: s.seed_child_id for s in spans}
    recorded = next(d["units"] for d in pack.decisions if "selected_unit_ids" in d and "units" in d)
    for unit in recorded:
        references = list(REFERENCE.finditer(unit["text"]))
        if (
            unit["parent_id"] in offered
            and set(unit["evidence_ids"]) <= covered.keys()
            and any(covered[e] == unit["anchor_child_id"] for e in unit["evidence_ids"])
            and len(references) == 1
            and references[0][2]
            and _PAIR.search(unit["text"][: references[0].start()])
        ):
            yield unit


def _plan(repository, selection, unit, atoms, nodes):
    parent_id = unit["parent_id"]
    original_version = str(atoms[unit["evidence_ids"][0]].version_id)
    originals = nodes[original_version]
    parent = next(n for n in originals if str(n.id) == parent_id)
    if not _leaf(parent, originals):
        return None
    refs, additional, acquisition = acquire_dependencies(
        repository, selection, [unit], atoms, series=True, visible_locator=parent_id
    )
    if len(refs) != 1 or acquisition["unresolved"]:
        return None
    literal = refs[0]
    version = literal["target_version_id"]
    if version == original_version or len(literal["node_ids"]) != 1:
        return None
    targets = nodes[version]
    target = next(n for n in targets if str(n.id) == literal["node_ids"][0])
    if not _leaf(target, targets) or target.parent_node_id is None:
        return None
    siblings = [n for n in targets if n.parent_node_id == target.parent_node_id and n.kind == target.kind]
    position = siblings.index(target)
    if position + 1 == len(siblings):
        return None
    other = siblings[position + 1]
    prefix, separator, ordinal = (target.number or "").rpartition(".")
    if (
        not separator
        or not ordinal.isascii()
        or not ordinal.isdigit()
        or other.number != f"{prefix}.{int(ordinal) + 1}"
    ):
        return None
    reference = next(REFERENCE.finditer(unit["text"]))
    names = paired_entities(target, other, unit["text"][: reference.start()])
    if not names or not _leaf(other, targets):
        return None

    groups, sections = [], []
    material = dict(atoms)
    for node, vid in ((parent, original_version), (other, version)):
        nid = str(node.id)
        anchor, child = _section_children(repository, [node], vid)[nid]
        _read(repository, set(node.content_ids) | set(child["span_ids"]), material)
        members = list(node.content_ids)
        additional.update({eid: material[eid] for eid in members})
        groups.append((nid, anchor, child, members, {eid: material[eid] for eid in child["span_ids"]}))
        sections.append(dict(parent_id=nid, anchor_child_id=anchor, version_id=vid, evidence_ids=members))
    limits = dependency_envelope()
    more_atoms = len(material.keys() - atoms.keys())
    for code, observed, bound in (
        ("dependency_atom_limit", len(additional), limits["added_atom_limit"]),
        (
            "dependency_quote_character_limit",
            sum(len(a.text) for a in additional.values()),
            limits["added_quote_character_limit"],
        ),
        (
            "dependency_coordinated_read_limit",
            acquisition["aggregate_read_atom_count"] + more_atoms,
            limits["aggregate_atom_read_limit"],
        ),
    ):
        if observed > bound:
            raise DependencyBudgetRejected(code, observed, bound)
    acquisition["coordinated"] = dict(origin_unit_id=unit["unit_id"], entities=names, sections=sections)
    acquisition["read_atom_count"] += more_atoms
    acquisition["aggregate_read_atom_count"] += more_atoms
    acquisition["dependency_child_ids"] = list(
        dict.fromkeys(
            [
                *acquisition["dependency_child_ids"],
                *(s["anchor_child_id"] for s in sections),
            ]
        )
    )
    return refs, additional, acquisition, groups


def append_coordinated_reference(retriever, chunks, atoms):
    pack = retriever.pack
    tail = pack.decisions[-1]
    if tail.get("reason") != OMISSION_REVISION or tail["rejection"]["code"] != "dependency_atom_limit":
        return chunks
    base = _omission_base(pack)
    candidates = list(_origins(base, base.spans, retriever.selection))
    if not 1 <= len(candidates) <= 3:
        return chunks
    repository = retriever.repository
    try:
        nodes = _nodes(repository)
        plans = [
            plan
            for unit in candidates
            if (plan := _plan(repository, retriever.selection, unit, atoms, nodes))
        ]
        if len(plans) != 1:
            return chunks
        refs, additional, acquisition, groups = plans[0]
        trial = SimpleNamespace(pack=base, model=retriever.model, repository=repository)
        result = _install_dependency_pack(
            trial,
            chunks,
            refs,
            additional,
            acquisition,
            dict(dependency_envelope(), profile=COORDINATED_REFERENCE_PROFILE),
            extra_groups=groups,
        )
    except DependencyBudgetRejected as exc:
        retriever.source_dependency_acquisition["coordinated_rejection"] = exc.receipt()
        return chunks
    if trial.pack is not base:
        retriever.pack = trial.pack
        retriever.source_dependency_acquisition = trial.source_dependency_acquisition
        retriever.source_dependency_acquisition["original_rejection"] = tail["rejection"]
    return result


def verify_coordinated_reference(repository, selection, pack, atoms, receipt):
    """Reconstruct the original offered unit, literal edge, and two full read sections."""
    expected = receipt["acquisition"]
    n = receipt["base"]["span_count"]
    unit_id = expected["coordinated"]["origin_unit_id"]
    (unit,) = [u for u in _origins(pack, pack.spans[:n], selection) if u["unit_id"] == unit_id]
    anchor = unit["anchor_child_id"]
    children = repository.children([anchor])
    original = dict(atoms)
    _read(repository, children[anchor]["parent"].content_ids, original)
    used, _ = route_units(
        [anchor],
        children,
        original,
        conjunct_lists=True,
        source_expressions=True,
        coordinated_page_breaks=any(
            d.get("reason") == COORDINATED_PAGE_BREAK_REVISION for d in pack.decisions
        ),
        closed_governed_lists=any(d.get("reason") == CLOSED_GOVERNED_LIST_REVISION for d in pack.decisions),
        external_lists_only=any(d.get("reason") == EXTERNAL_LIST_REVISION for d in pack.decisions),
    )
    if not any(
        u["unit_id"] == unit_id and u["evidence_ids"] == unit["evidence_ids"] and u["text"] == unit["text"]
        for u in used
    ):
        raise ValueError("dependency_coordinated_origin_conflict")
    plan = _plan(repository, selection, unit, original, _nodes(repository))
    if not plan:
        raise ValueError("dependency_coordinated_source_conflict")
    refs, _, actual, groups = plan
    if refs != expected["references"] or any(
        actual[k] != expected[k] for k in ("coordinated", "dependency_child_ids")
    ):
        raise ValueError("dependency_coordinated_source_conflict")
    bases = {s.evidence_id for s in pack.spans[:n]}
    suffix = {s.evidence_id: s for s in pack.spans[n:]}
    anchor_rows = [
        (ref["node_ids"][0], *actual["anchors"][ref["node_ids"][0]], ref["evidence_ids"], None)
        for ref in refs
    ]
    for parent, anchor, _, ids, _ in [*anchor_rows, *groups]:
        if any(
            suffix[e].seed_child_id != anchor or suffix[e].parent_id != parent for e in ids if e not in bases
        ):
            raise ValueError("dependency_coordinated_span_conflict")
