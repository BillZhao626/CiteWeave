"""Derived whole-atom physical units; original child/index identities stay separate."""

import ast
import math
import re
from types import SimpleNamespace

from citeweave.evaluation.foundation.contracts import digest
from citeweave.fallback_paragraph import connected

REVISION = "navigation-physical-units-v1"
CONJUNCT_REVISION = "navigation-conjunct-units-v1"
SOURCE_LIST_REVISION = "navigation-source-list-units-v1"
EXPRESSION_REVISION = "navigation-source-expression-units-v1"
COORDINATED_PAGE_BREAK_REVISION = "navigation-coordinated-page-break-v1"
CLOSED_GOVERNED_LIST_REVISION = "navigation-closed-governed-list-v1"
EXTERNAL_LIST_REVISION = "navigation-external-list-closure-v1"
_DANGLING_COORDINATOR = re.compile(r"\b(?:and|or)$", re.IGNORECASE)
_UPPERCASE_CONTINUATION = re.compile(r"^[A-Z]{2,}(?:[ \t]+[a-z])")


def complete_arithmetic_assignment(text):
    """Recognize a bounded expression boundary, never execute or certify a rule."""
    if not text or len(text) > 1600 or "#" in text:
        return False
    try:
        tree = ast.parse(" ".join(text.split()))
    except (SyntaxError, ValueError):
        return False
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Assign):
        return False
    assignment = tree.body[0]
    if len(assignment.targets) != 1 or not isinstance(assignment.targets[0], (ast.Name, ast.Attribute)):
        return False
    allowed = (
        ast.Module,
        ast.Assign,
        ast.Name,
        ast.Attribute,
        ast.Load,
        ast.Store,
        ast.BinOp,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.UnaryOp,
        ast.UAdd,
        ast.USub,
        ast.Call,
        ast.Constant,
    )
    nodes = list(ast.walk(tree))
    if len(nodes) > 256 or any(not isinstance(node, allowed) for node in nodes):
        return False
    if not any(isinstance(node, (ast.BinOp, ast.Call)) for node in ast.walk(assignment.value)):
        return False
    for node in nodes:
        if isinstance(node, ast.Call) and (
            not isinstance(node.func, ast.Name)
            or node.func.id not in {"min", "max"}
            or node.keywords
            or not 2 <= len(node.args) <= 8
        ):
            return False
        if isinstance(node, ast.Constant) and (
            type(node.value) not in {int, float}
            or isinstance(node.value, float)
            and not math.isfinite(node.value)
        ):
            return False
    return True


def _coordinated_page_break(left, right):
    return (
        _DANGLING_COORDINATOR.search(left.text.rstrip()) is not None
        and _UPPERCASE_CONTINUATION.match(right.text.lstrip()) is not None
        and min(b["top"] for b in left.evidence["boxes"]) >= 0.75
        and max(b["bottom"] for b in right.evidence["boxes"]) <= 0.20
    )


def physical_units(parent, row, atoms, *, hanging_lists=False, coordinated_page_breaks=False):
    """Paragraph geometry only, never a proof of semantic support/completeness.

    Read the complete bounded published parent membership. Font/page/list breaks
    end a group; an oversized group is unavailable, never silently clipped.
    """
    if type(hanging_lists) is not bool:
        raise ValueError("explicit_hanging_list_geometry")
    if parent.confidence not in {"VERIFIED_RULE", "FALLBACK_PAGE"}:
        return []
    # Native sources have canonical paragraph/cell positions, not PDF lines.
    # Reuse their sealed block membership; never enter the page-break heuristic.
    from citeweave.source_locations import NATIVE_REVISIONS, native_span_location

    native = [
        e
        for e in parent.content_ids
        if e in atoms and atoms[e].evidence.get("normalizer_revision") in NATIVE_REVISIONS
    ]
    if native:
        if len(native) != len(parent.content_ids):
            raise ValueError("navigation_native_membership_mixed")
        groups = []
        previous = None
        for eid in parent.content_ids:
            location = native_span_location(SimpleNamespace(**atoms[eid].evidence))
            key = (location["part"], location["block_id"])
            if key != previous:
                groups.append([])
            groups[-1].append(eid)
            previous = key
        return groups
    groups: list[list[str]] = []
    group: list[str] = []
    for ordinal, eid in enumerate(parent.content_ids):
        if eid not in atoms:
            raise ValueError("navigation_unit_atom_missing")
        if group:
            left_row = dict(
                parent=parent,
                span_ids=[group[-1]],
                row=SimpleNamespace(
                    version_id=row.version_id,
                    artifact_id=row.artifact_id,
                    parent_node_id=row.parent_node_id,
                    ordinal=ordinal - 1,
                ),
            )
            right_row = dict(
                parent=parent,
                span_ids=[eid],
                row=SimpleNamespace(
                    version_id=row.version_id,
                    artifact_id=row.artifact_id,
                    parent_node_id=row.parent_node_id,
                    ordinal=ordinal,
                ),
            )
            joined_line = (
                connected(left_row, right_row, atoms, hanging_lists=True)
                if hanging_lists
                else connected(left_row, right_row, atoms)
            )
            if not joined_line:
                groups.append(group)
                group = []
        group.append(eid)
    if group:
        groups.append(group)
    # Preserve every intervening atom across a physical page break. This only
    # joins visibly unfinished text to a continuation on the immediately next
    # page, with at most three intervening atoms. Published atoms remain intact.
    joined, index = [], 0
    while index < len(groups):
        left = groups[index]
        merged = None
        if atoms[left[-1]].text.rstrip()[-1:] not in ".!?;)]}。！？；":
            before_page = atoms[left[-1]].evidence["boxes"][-1]["page_index"]
            for following in range(index + 1, min(index + 4, len(groups))):
                right = groups[following]
                between = [e for g in groups[index + 1 : following] for e in g]
                after_page = atoms[right[0]].evidence["boxes"][0]["page_index"]
                if after_page != before_page + 1 or len(between) > 3:
                    continue
                start = atoms[right[0]]
                if not start.text.lstrip()[:1].islower() and not (
                    coordinated_page_breaks and _coordinated_page_break(atoms[left[-1]], start)
                ):
                    continue
                if any(b["page_index"] != before_page for e in between for b in atoms[e].evidence["boxes"]):
                    continue
                proposal = left + between + right
                if len(proposal) <= 24 and len("\n".join(atoms[e].text for e in proposal)) <= 1600:
                    merged = (proposal, following + 1)
                    break
        if merged:
            joined.append(merged[0])
            index = merged[1]
        else:
            joined.append(left)
            index += 1
    return joined


def route_units(
    ordered,
    children,
    atoms,
    *,
    conjunct_lists=False,
    source_lists=False,
    source_expressions=False,
    coordinated_page_breaks=False,
    closed_governed_lists=False,
    external_lists_only=False,
):
    """Expand only paragraphs intersecting actual recalled children, at most20.

    A derived unit has its own identity and an actual published child anchor.
    End punctuation is an eligibility heuristic, not semantic verification.
    Reject trailing fragments/oversized groups instead of presenting a partial
    physical group as the complete unit. No question/Gold text enters grouping.
    """
    if type(conjunct_lists) is not bool:
        raise ValueError("explicit_conjunct_list_profile")
    if type(source_lists) is not bool or (source_lists and not conjunct_lists):
        raise ValueError("source_lists_require_conjunct_units")
    if type(source_expressions) is not bool or (source_expressions and (not conjunct_lists or source_lists)):
        raise ValueError("source_expressions_require_conjunct_units_without_source_lists")
    if type(coordinated_page_breaks) is not bool:
        raise ValueError("explicit_coordinated_page_breaks")
    if type(closed_governed_lists) is not bool or (closed_governed_lists and not source_expressions):
        raise ValueError("closed_governed_lists_require_source_expressions")
    if type(external_lists_only) is not bool or external_lists_only and not closed_governed_lists:
        raise ValueError("external_list_scope_requires_list_closure")
    expression_boundaries = set()
    expression_proofs_by_group = {}
    list_boundaries = set()
    parents: dict[str, list[list[str]]] = {}
    offered: list[dict] = []
    seen: set[str] = set()
    decisions: list[dict] = []
    for identity in ordered:
        child = children[identity]
        parent_id = str(child["parent"].id)
        if parent_id not in parents:
            parents[parent_id] = physical_units(
                child["parent"],
                child["row"],
                atoms,
                hanging_lists=source_lists,
                coordinated_page_breaks=coordinated_page_breaks,
            )
            if conjunct_lists and parents[parent_id]:
                from citeweave.navigation_rule_groups import conjunct_groups

                parents[parent_id] = (
                    conjunct_groups(child["parent"], parents[parent_id], atoms, governed_lists=True)
                    if source_lists
                    else conjunct_groups(child["parent"], parents[parent_id], atoms)
                )
            if closed_governed_lists and parents[parent_id]:
                from citeweave.navigation_rule_groups import closed_unpunctuated_lists

                parents[parent_id], closures = closed_unpunctuated_lists(
                    parents[parent_id], atoms, external_only=external_lists_only
                )
                list_boundaries.update(closures)
            # Physical exclusion is not a corrupt expression membership. The
            # complete-membership guard still applies to every admitted parent.
            if source_expressions and parents[parent_id]:
                from citeweave.navigation_expressions import source_expression_groups

                grouped, proofs = source_expression_groups(child["parent"], parents[parent_id], atoms)
                parents[parent_id] = grouped
                for proof in proofs:
                    expression_boundaries.add(tuple(proof["equation_group"]))
                    for key in ("equation_group", "definition_group"):
                        expression_proofs_by_group[tuple(proof[key])] = proof
        for group in parents[parent_id]:
            if not set(group).intersection(child["span_ids"]):
                continue
            # Unchanged memberships retain their IDs, including stable BGE tie
            # breaks. A joined membership naturally receives a different ID.
            unit_id = "unit-" + digest(dict(parent=parent_id, evidence=group))
            if unit_id in seen:
                continue
            seen.add(unit_id)
            text = "\n".join(atoms[e].text for e in group)
            reason = None
            expression_boundary = False
            list_boundary = tuple(group) in list_boundaries
            if len(group) > 24 or len(text) > 1600:
                reason = "physical_unit_size_bound"
            elif not list_boundary and text.rstrip()[-1:] not in ".!?;)]}。！？；":
                expression_boundary = tuple(group) in expression_boundaries or complete_arithmetic_assignment(
                    text
                )
                position = list(child["parent"].content_ids).index(group[-1])
                following = child["parent"].content_ids[position + 1 : position + 2]
                if following and atoms[following[0]].text.lstrip().startswith(("+", "-", "*", "/", "=")):
                    expression_boundary = False
                if not expression_boundary:
                    reason = "physical_unit_unfinished_boundary"
            if reason:
                decisions.append(
                    dict(unit_id=unit_id, anchor_child_id=identity, evidence_ids=group, reason=reason)
                )
                continue
            if len(offered) == 20:
                decisions.append(
                    dict(
                        unit_id=unit_id,
                        anchor_child_id=identity,
                        evidence_ids=group,
                        reason="route_unit_pool_limit",
                    )
                )
                continue
            offered.append(
                dict(
                    unit_id=unit_id,
                    anchor_child_id=identity,
                    parent_id=parent_id,
                    evidence_ids=group,
                    text=text,
                    anchor_pages=sorted(
                        {b["page_index"] for e in child["span_ids"] for b in atoms[e].evidence["boxes"]}
                    ),
                    physical_pages_by_evidence={
                        e: sorted({b["page_index"] for b in atoms[e].evidence["boxes"]}) for e in group
                    },
                    role="DERIVED_PHYSICAL_GROUP_NOT_RETRIEVED_CHILD_OR_SEMANTIC_PROOF",
                )
            )
            if source_expressions:
                offered[-1]["unit_revision"] = EXPRESSION_REVISION
                if proof := expression_proofs_by_group.get(tuple(group)):
                    offered[-1]["source_expression_binding"] = proof
            elif source_lists:
                offered[-1]["unit_revision"] = SOURCE_LIST_REVISION
            elif conjunct_lists:
                offered[-1]["unit_revision"] = CONJUNCT_REVISION
            if expression_boundary:
                offered[-1]["boundary_validation"] = (
                    "literal-source-expression-introducer-v1-not-semantic-proof"
                    if tuple(group) in expression_boundaries
                    else "complete-arithmetic-assignment-v1-not-semantic-proof"
                )
            if list_boundary:
                offered[-1]["boundary_validation"] = CLOSED_GOVERNED_LIST_REVISION
    return offered, decisions


def unit_children(units, children):
    return {u["unit_id"]: dict(children[u["anchor_child_id"]], span_ids=u["evidence_ids"]) for u in units}


def bind_unit_pack(pack, units, children):
    """Bind public/durable anchors back to real children, retaining all unit choices."""
    by_id = {u["unit_id"]: u for u in units}
    selected = list(pack.seed_child_ids)
    revisions = {by_id[i].get("unit_revision", REVISION) for i in selected}
    if len(revisions) > 1 or not revisions <= {
        REVISION,
        CONJUNCT_REVISION,
        SOURCE_LIST_REVISION,
        EXPRESSION_REVISION,
    }:
        raise ValueError("navigation_unit_revision_conflict")
    for span in pack.spans:
        unit = by_id[span.seed_child_id]
        anchor = unit["anchor_child_id"]
        if span.evidence_id not in unit["evidence_ids"] or span.parent_id != unit["parent_id"]:
            raise ValueError("navigation_unit_pack_identity")
        span.seed_child_id = anchor
        span.cross_page = not set(unit["physical_pages_by_evidence"][span.evidence_id]) <= set(
            unit["anchor_pages"]
        )
        if span.evidence_id not in children[anchor]["span_ids"]:
            span.origin = "sibling"
    pack.seed_child_ids = list(dict.fromkeys(by_id[i]["anchor_child_id"] for i in selected))
    pack.decisions.append(
        dict(
            reason=next(iter(revisions), REVISION),
            selected_unit_ids=selected,
            units=[by_id[i] for i in selected],
            boundary="Unit Evidence IDs/text are derived selection input; anchors are actual published children",
        )
    )
    return pack
