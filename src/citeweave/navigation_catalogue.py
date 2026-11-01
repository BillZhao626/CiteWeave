"""Read authorized published outline metadata; never read evaluation Gold."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import load_only

from citeweave.conversation_contract import CoreConflict
from citeweave.db import transaction
from citeweave.domain import StructureNodeRow
from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.navigation_contract import NavigationCatalogue, NavigationNode
from citeweave.schemas import QueryCreate
from citeweave.structural_repository import StructuralRepository, capture
from citeweave.trace import bounded_stage


def load_navigation_catalogue(workspace, scope):
    from citeweave.conversations import _scope

    with bounded_stage(8), transaction() as db:
        _scope(db, workspace, scope, current=True)
        snapshot = capture(
            db,
            workspace,
            QueryCreate(
                kb_id=scope.kb_id, question="published source outline", profile="telecom-structural-v1"
            ),
            list(scope.version_ids),
            {"metadata_navigation": "NO_MODEL_QUERY"},
        )
        StructuralRepository(snapshot, session=db).builds()
        queues: list[list[dict]] = []
        omitted = {}
        for source_index, binding in enumerate(snapshot.bindings):
            rows = list(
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
                            StructureNodeRow.confidence,
                            StructureNodeRow.reading_order,
                        )
                    )
                    .where(StructureNodeRow.artifact_id == UUID(binding.artifact_id))
                    .order_by(StructureNodeRow.reading_order, StructureNodeRow.id)
                    .limit(4097)
                )
            )
            if len(rows) > 4096:
                queues.append([])
                omitted[binding.version_id] = len(rows)
                continue
            by_id = {n.id: n for n in rows}
            eligible = []
            for node in rows:
                if (
                    node.kind
                    not in {"section", "clause", "annex", "native_section", "native_sheet", "native_part"}
                    or node.confidence != "VERIFIED_RULE"
                    or not node.content_ids
                ):
                    continue
                path = []
                seen = set()
                current = node
                for _ in range(24):
                    if current.id in seen or str(current.artifact_id) != binding.artifact_id:
                        raise CoreConflict("navigation_outline_lineage")
                    seen.add(current.id)
                    label = " ".join(p for p in (current.number, current.title) if p)
                    if label:
                        path.append(label)
                    if current.parent_node_id is None:
                        break
                    current = by_id.get(current.parent_node_id)
                    if current is None:
                        raise CoreConflict("navigation_outline_parent_missing")
                else:
                    raise CoreConflict("navigation_outline_depth")
                eligible.append(
                    dict(
                        source_index=source_index,
                        node_id=node.id,
                        kind=node.kind,
                        number=node.number,
                        title=node.title,
                        path=tuple(reversed(path)),
                        content_ids_sha256=digest(node.content_ids),
                    )
                )
            queues.append(eligible)
            omitted[binding.version_id] = 0
        nodes: list[NavigationNode] = []
        for depth in range(max(map(len, queues), default=0)):
            for source_index, queue in enumerate(queues):
                if depth >= len(queue):
                    continue
                if len(nodes) >= 512:
                    omitted[snapshot.bindings[source_index].version_id] += 1
                    continue
                candidate = NavigationNode(alias="N" + str(len(nodes) + 1), **queue[depth])
                proposed = NavigationCatalogue(
                    workspace_id=workspace,
                    scope=scope,
                    bindings=tuple(snapshot.bindings),
                    nodes=tuple(nodes + [candidate]),
                    omitted=omitted,
                )
                if len(canonical(proposed.model_payload())) > 64000:
                    omitted[snapshot.bindings[source_index].version_id] += 1
                else:
                    nodes.append(candidate)
        result = NavigationCatalogue(
            workspace_id=workspace,
            scope=scope,
            bindings=tuple(snapshot.bindings),
            nodes=tuple(nodes),
            omitted=omitted,
        )
        while len(canonical(result.model_payload())) > 64000 and nodes:
            removed = nodes.pop()
            omitted[snapshot.bindings[removed.source_index].version_id] += 1
            result = NavigationCatalogue(
                workspace_id=workspace,
                scope=scope,
                bindings=tuple(snapshot.bindings),
                nodes=tuple(nodes),
                omitted=omitted,
            )
        if len(canonical(result.model_payload())) > 64000:
            raise CoreConflict("navigation_catalogue_metadata_overflow")
        return result
