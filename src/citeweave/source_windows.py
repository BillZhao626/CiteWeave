"""Shared authorized source windows for Normal and Agent adapters.

No model calls or tool counters live here. Published membership, immutable source
identity and the existing physical bounds are rechecked in the caller's transaction.
"""

from types import SimpleNamespace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import load_only

from citeweave.conversation_contract import CoreConflict
from citeweave.document_profiles import native_office
from citeweave.domain import (
    ChildSpanRow,
    RetrievalChildRow,
    StructureArtifactRow,
    StructureNodeRow,
    VersionRow,
)
from citeweave.evidence import Block, EvidenceSpan, resolve_span
from citeweave.schemas import QueryCreate
from citeweave.structural_repository import StructuralRepository, capture


def first_closed_control_prefix(member_ids, atoms):
    """Physical if/for closure, not interpretation of its conditions or truth."""
    stack = []
    started = False
    for i, eid in enumerate(member_ids[:64]):
        text = " ".join(atoms[eid].text.split()).rstrip(";.")
        opening = (
            "if" if text == "if" or text.startswith("if ") else "for" if text.startswith("for ") else None
        )
        closing = {"end if": "if", "endif": "if", "end for": "for", "endfor": "for"}.get(text)
        if opening:
            started = True
            stack.append(opening)
            if len(stack) > 16:
                return []
        elif closing:
            if not stack or stack.pop() != closing:
                return []
            if started and not stack:
                return list(member_ids[: i + 1])
    return []


def first_source_units(member_ids, atoms):
    """At most three complete opening source units, never a clipped last unit."""
    groups: list[tuple[str, list[str]]] = []
    for eid in member_ids[:16]:
        key = atoms[eid].evidence["block_id"]
        if not groups or groups[-1][0] != key:
            groups.append((key, []))
        groups[-1][1].append(eid)
    if len(member_ids) > 16:
        groups = groups[:-1]  # A following atom may continue this unit.
    selected = [eid for _, ids in groups[:3] for eid in ids]
    if sum(len(atoms[e].text.encode("utf8")) for e in selected) > 600:
        return []
    return selected


def node_owned_members(node):
    """Bounded exact own membership; caller still verifies snapshot/ACL/locator."""
    if node.confidence != "VERIFIED_RULE":
        raise CoreConflict("source_location_structure_unavailable")
    ids = list(dict.fromkeys([*node.heading_ids, *node.content_ids]))
    if not ids or len(ids) > 64:
        raise CoreConflict("agent_context_atom_bound")
    return ids


def location_members(nodes, locator, *, read_scope="subtree"):
    """Exact published node or subtree membership; no body similarity filtering."""
    from citeweave.evaluation.foundation.contracts import digest
    from citeweave.navigation_crossrefs import _under

    by_id = {str(n.id): n for n in nodes}
    root = by_id.get(str(locator.node_id))
    if (
        root is None
        or root.kind != locator.kind
        or root.number != locator.number
        or root.title != locator.title
        or digest(root.content_ids) != locator.content_ids_sha256
    ):
        raise CoreConflict("source_location_identity_conflict")
    if read_scope not in {"node", "subtree"}:
        raise CoreConflict("source_location_read_scope_invalid")
    subtree = [root] if read_scope == "node" else [n for n in nodes if _under(n, str(root.id), by_id)]
    if any(n.confidence != "VERIFIED_RULE" for n in subtree):
        raise CoreConflict("source_location_structure_unavailable")
    ids = (
        node_owned_members(root)
        if read_scope == "node"
        else list(dict.fromkeys(e for n in subtree for e in [*n.heading_ids, *n.content_ids]))
    )
    if not ids or len(ids) > 64:
        raise CoreConflict("agent_context_atom_bound")
    return ids, [str(n.id) for n in subtree]


def read_published_location(db, workspace, scope, catalogue, alias, *, read_scope="subtree"):
    """Resolve an explicitly offered immutable unit in the same source authority.

    All source atoms or a typed rejection, never a clipped section advertised as
    complete. Existing read bounds apply. This is physical membership, not a
    claim that cross-references, parsing gaps or task semantics are complete.
    """
    from citeweave.conversations import _scope

    _scope(db, workspace, scope, current=True)
    if catalogue.workspace_id != workspace or catalogue.scope != scope:
        raise CoreConflict("source_location_scope_denied")
    locator = next((n for n in catalogue.nodes if n.alias == alias), None)
    if locator is None:
        raise CoreConflict("agent_source_alias_unobserved")
    snapshot = capture(
        db,
        workspace,
        QueryCreate(kb_id=scope.kb_id, question="published source unit", profile="telecom-structural-v1"),
        list(scope.version_ids),
        {"source_expansion": "NO_MODEL_QUERY"},
    )
    if tuple(snapshot.bindings) != catalogue.bindings:
        raise CoreConflict("source_location_snapshot_conflict")
    repo = StructuralRepository(snapshot, session=db)
    repo.builds()
    binding = snapshot.bindings[locator.source_index]
    nodes = list(
        db.scalars(
            select(StructureNodeRow)
            .options(
                load_only(
                    StructureNodeRow.id,
                    StructureNodeRow.artifact_id,
                    StructureNodeRow.parent_node_id,
                    StructureNodeRow.kind,
                    StructureNodeRow.number,
                    StructureNodeRow.title,
                    StructureNodeRow.content_ids,
                    StructureNodeRow.heading_ids,
                    StructureNodeRow.confidence,
                    StructureNodeRow.reading_order,
                )
            )
            .where(StructureNodeRow.artifact_id == UUID(binding.artifact_id))
            .order_by(StructureNodeRow.reading_order, StructureNodeRow.id)
            .limit(4097)
        )
    )
    if len(nodes) > 4096:
        raise CoreConflict("source_location_structure_unavailable")
    ids, node_ids = location_members(nodes, locator, read_scope=read_scope)
    candidates = list(
        db.scalars(
            select(RetrievalChildRow)
            .where(
                RetrievalChildRow.artifact_id == UUID(binding.artifact_id),
                RetrievalChildRow.version_id == UUID(binding.version_id),
                RetrievalChildRow.id.in_(
                    select(ChildSpanRow.child_id).where(
                        ChildSpanRow.version_id == UUID(binding.version_id),
                        ChildSpanRow.evidence_id.in_([UUID(e) for e in ids]),
                    )
                ),
            )
            .order_by(RetrievalChildRow.details["artifact_order"].as_integer())
            .limit(50)
        )
    )
    if len(candidates) > 49:
        raise CoreConflict("agent_context_token_bound")
    orders = [c.details.get("artifact_order") for c in candidates]
    if any(type(order) is not int for order in orders) or orders != sorted(set(orders)):
        raise CoreConflict("source_location_identity_conflict")
    children = repo.children([str(c.id) for c in candidates])
    # Count complete overlapping published children conservatively; no new
    # provider or tokenizer call is needed, and no count is silently estimated.
    if sum(c.token_counts["e5_input"] for c in candidates) > 2048:
        raise CoreConflict("agent_context_token_bound")
    ordered = list(dict.fromkeys(e for c in candidates for e in children[str(c.id)]["span_ids"] if e in ids))
    if set(ordered) != set(ids):
        raise CoreConflict("source_location_structure_unavailable")
    atoms = repo.atoms(ordered)
    if sum(len(atoms[e].text.encode("utf8")) for e in ordered) > 6000:
        raise CoreConflict("agent_context_bytes_or_anchor_bound")
    version = db.get(VersionRow, UUID(binding.version_id))
    if native_office(version.profile):
        selected, location = select_window_atoms(
            db, workspace, version, UUID(binding.artifact_id), atoms[ordered[0]], atoms, ordered
        )
        if selected != ordered:
            raise CoreConflict("source_location_structure_unavailable")
    else:
        pages = {b["page_index"] for e in ordered for b in atoms[e].evidence["boxes"]}
        if not pages or max(pages) - min(pages) > 2:
            raise CoreConflict("source_location_structure_unavailable")
        location = dict(page_radius=1, location_kind="pdf_bbox")
    return [atoms[e] for e in ordered], dict(
        revision="complete-published-node-v1" if read_scope == "node" else "complete-published-location-v1",
        location_ref=alias,
        document_version_id=binding.version_id,
        artifact_id=binding.artifact_id,
        node_ids=node_ids,
        child_ids=[str(c.id) for c in candidates],
        physical_membership="COMPLETE_PUBLISHED_NODE_EXCLUDES_DESCENDANTS"
        if read_scope == "node"
        else "COMPLETE_PUBLISHED_SUBTREE",
        max_atoms=64,
        max_quote_bytes=6000,
        max_e5_tokens=2048,
        window_limited=False,
        completeness="PHYSICAL_MEMBERSHIP_ONLY; parsing gaps, references and semantic support NOT_ASSESSED",
        **location,
    )


def bounded_forward_prefix(candidates, children):
    """Whole published children under conservative existing read budgets.

    This opt-in policy returns an explicit prefix, never a clipped atom or a
    claim of whole-section completeness. The caller retains the requested size.
    """
    seen: set[str] = set()
    chosen, tokens, quote_bytes = [], 0, 0
    reason = None
    for child in candidates:
        value = children[str(child.id)]
        proposed = seen | set(value["span_ids"])
        next_tokens = tokens + child.token_counts["e5_input"]
        next_bytes = quote_bytes + len(child.retrieval_text.encode("utf8"))
        if len(proposed) > 64:
            reason = "agent_context_atom_bound"
        elif next_tokens > 2048:
            reason = "agent_context_token_bound"
        elif next_bytes > 6000:
            reason = "agent_context_bytes_or_anchor_bound"
        if reason:
            break
        chosen.append(child)
        seen, tokens, quote_bytes = proposed, next_tokens, next_bytes
    if not chosen:
        raise CoreConflict(reason or "agent_context_anchor_bound")
    return chosen, reason


def select_window_atoms(db, workspace, version, artifact_id, row, atoms, ids):
    anchor_span = EvidenceSpan.model_validate(row.evidence)
    if not native_office(version.profile):
        pages = {b.page_index for b in anchor_span.boxes}
        if len(pages) != 1:
            raise CoreConflict("agent_context_page_unproven")
        page = next(iter(pages))
        selected = [
            eid
            for eid in ids
            if atoms[eid].evidence["boxes"]
            and all(abs(b["page_index"] - page) <= 1 for b in atoms[eid].evidence["boxes"])
        ]
        return selected, dict(page_radius=1)
    from citeweave.office_structure import native_evidence_payload

    artifact = db.get(StructureArtifactRow, artifact_id)
    root = db.scalar(
        select(StructureNodeRow).where(
            StructureNodeRow.artifact_id == artifact_id, StructureNodeRow.parent_node_id.is_(None)
        )
    )
    if root is None:
        raise CoreConflict("source_native_location_unavailable")
    anchor = native_evidence_payload(version, artifact, root.details, row, workspace)
    part = anchor["native_locator"]["part"]
    selected = []
    for eid in ids:
        atom = atoms[eid]
        payload = native_evidence_payload(version, artifact, root.details, atom, workspace)
        if payload["native_locator"]["part"] == part:
            selected.append(eid)
    return selected, dict(
        location_kind="native_source",
        native_part=part,
        part_filtered=len(selected) != len(ids),
        page_semantics="NOT_APPLICABLE",
    )


def read_source_window(
    db, workspace, scope, version, row, *, adjacent_children=0, forward_children=0, bounded_forward=False
):
    from citeweave.conversations import _scope

    _scope(db, workspace, scope, current=True)
    if version.id not in scope.version_ids or row.version_id != version.id:
        raise CoreConflict("agent_version_denied")
    span, block = EvidenceSpan.model_validate(row.evidence), Block.model_validate(row.block)
    if (
        span.id != row.id
        or span.scope.revision_id != version.id
        or span.source_sha256 != version.source_sha256
    ):
        raise CoreConflict("agent_span_denied")
    resolve_span(span, block, span.scope.model_copy(update={"workspace_id": workspace, "kb_id": scope.kb_id}))
    if (
        type(adjacent_children) is not int
        or not 0 <= adjacent_children <= 8
        or type(forward_children) is not int
        or not 0 <= forward_children <= 48
        or adjacent_children
        and forward_children
    ):
        raise CoreConflict("agent_context_window_ambiguous")
    args = SimpleNamespace(
        evidence_id=row.id, adjacent_children=adjacent_children, forward_children=forward_children
    )
    scope = scope.model_copy(update={"version_ids": (version.id,)})
    snapshot = capture(
        db,
        workspace,
        QueryCreate(kb_id=scope.kb_id, question="source context", profile="telecom-structural-v1"),
        [version.id],
        {"source_expansion": "NO_MODEL_QUERY"},
    )
    repo = StructuralRepository(snapshot, session=db)
    repo.builds()
    binding = snapshot.bindings[0]
    artifact = UUID(binding.artifact_id)
    if not adjacent_children and not forward_children:
        return [row], dict(
            anchor_evidence_id=str(row.id),
            document_version_id=str(version.id),
            artifact_id=str(artifact),
            adjacent_children=0,
            completeness="EXACT_ANCHOR_ONLY_NOT_SOURCE_COMPLETENESS",
        )
    anchors = list(
        db.scalars(
            select(RetrievalChildRow)
            .join(ChildSpanRow, ChildSpanRow.child_id == RetrievalChildRow.id)
            .where(
                ChildSpanRow.evidence_id == args.evidence_id,
                ChildSpanRow.version_id == version.id,
                RetrievalChildRow.version_id == version.id,
                RetrievalChildRow.artifact_id == artifact,
            )
            .order_by(RetrievalChildRow.details["artifact_order"].as_integer())
            .limit(1)
        )
    )
    # Overlapping children may share an atom. Earliest containing published
    # child is the deterministic physical anchor, not an ambiguous source.
    if len(anchors) != 1 or type(anchors[0].details.get("artifact_order")) is not int:
        raise CoreConflict("agent_context_order_unproven")
    center = anchors[0].details["artifact_order"]
    radius = args.adjacent_children
    forward = getattr(args, "forward_children", 0)
    if forward and radius:
        raise CoreConflict("agent_context_window_ambiguous")
    lower, upper = (center, center + forward) if forward else (max(0, center - radius), center + radius)
    member_bound = 49 if forward else 17
    candidates = list(
        db.scalars(
            select(RetrievalChildRow)
            .where(
                RetrievalChildRow.version_id == version.id,
                RetrievalChildRow.artifact_id == artifact,
                RetrievalChildRow.details["artifact_order"].as_integer().between(lower, upper),
            )
            .order_by(RetrievalChildRow.details["artifact_order"].as_integer())
            .limit(member_bound + 1)
        )
    )
    orders = [c.details.get("artifact_order") for c in candidates]
    if (
        not orders
        or len(candidates) > member_bound
        or orders != list(range(orders[0], orders[-1] + 1))
        or center not in orders
    ):
        raise CoreConflict("agent_context_order_unproven")
    children = repo.children([str(c.id) for c in candidates])
    requested_forward, boundary_reason = forward, None
    if forward and bounded_forward:
        candidates, boundary_reason = bounded_forward_prefix(candidates, children)
        forward = len(candidates) - 1
    if forward and sum(c.token_counts["e5_input"] for c in candidates) > 2048:
        raise CoreConflict("agent_context_token_bound")
    physical = [
        (
            children[str(c.id)]["parent"].reading_order,
            children[str(c.id)]["parent"].details.get("partition_ordinal", 0),
            c.ordinal,
        )
        for c in candidates
    ]
    if physical != sorted(set(physical)):
        raise CoreConflict("agent_context_physical_order_unproven")
    ids = list(dict.fromkeys(eid for c in candidates for eid in children[str(c.id)]["span_ids"]))
    if len(ids) > 64:
        raise CoreConflict("agent_context_atom_bound")
    atoms = repo.atoms(ids)
    selected, location = select_window_atoms(db, workspace, version, artifact, row, atoms, ids)
    if str(row.id) not in selected or sum(len(atoms[eid].text.encode("utf8")) for eid in selected) > 6000:
        raise CoreConflict("agent_context_bytes_or_anchor_bound")
    if db.get(VersionRow, version.id).status != "READY":
        raise CoreConflict("agent_context_not_ready")
    receipt = dict(
        anchor_evidence_id=str(row.id),
        document_version_id=str(version.id),
        artifact_id=str(artifact),
        adjacent_children=radius,
        child_ids=[str(c.id) for c in candidates],
        order="published_artifact_order; physical context, not semantic section completeness",
        max_quote_bytes=6000,
        max_atoms=64,
        page_filtered=len(selected) != len(ids),
        completeness="NOT_ASSURED; do not infer missing conditions",
        **location,
    )
    if requested_forward:
        receipt.update(forward_children=forward, max_children=49, max_e5_tokens=2048)
    if requested_forward and bounded_forward:
        receipt.update(
            revision="bounded-forward-prefix-v1",
            requested_forward_children=requested_forward,
            returned_forward_children=forward,
            window_limited=forward < requested_forward,
            boundary_reason=boundary_reason
            or ("published_source_end" if forward < requested_forward else None),
            quote_budget_measurement="sum_original_child_utf8_bytes_conservative_overlap_count",
        )
    return [atoms[eid] for eid in selected], receipt
