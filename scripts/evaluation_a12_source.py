"""Provider-free stage/physical-source diagnostic on a proven owned exact restore."""

import argparse
import json
from uuid import UUID

from evaluation_a12_diagnostics import OLD, RUN
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure
from sqlalchemy import select

from citeweave.db import migrate, transaction
from citeweave.domain import ChildSpanRow, ChunkRow, RetrievalChildRow, StructureNodeRow
from citeweave.evaluation.foundation.database_safety import require_owned_database


def inspect(dataset, bindings, store, owner, external):
    migrate()
    configure("group60")
    records = []
    for identity in ("http-versions", "reverse-condition", "exact-source"):
        old = json.loads((OLD / "attempt-01" / ("agent-" + identity + ".json")).read_bytes())
        for event in old["view"]["trace"]:
            if event["kind"] != "tool_result" or event["result"]["tool"] != "read_evidence_span":
                continue
            args = json.loads(event["proposal"]["function"]["arguments"])
            with transaction() as db:
                require_owned_database(db.connection())
                anchor = db.get(ChunkRow, UUID(args["evidence_id"]))
                assert anchor and str(anchor.version_id) == args["document_version_id"]
                center = db.scalar(
                    select(RetrievalChildRow)
                    .join(ChildSpanRow, ChildSpanRow.child_id == RetrievalChildRow.id)
                    .where(ChildSpanRow.evidence_id == anchor.id)
                    .order_by(RetrievalChildRow.details["artifact_order"].as_integer())
                    .limit(1)
                )
                nodes = list(
                    db.scalars(
                        select(StructureNodeRow).where(StructureNodeRow.artifact_id == center.artifact_id)
                    )
                )
                children = list(
                    db.scalars(
                        select(RetrievalChildRow)
                        .where(
                            RetrievalChildRow.artifact_id == center.artifact_id,
                            RetrievalChildRow.details["artifact_order"]
                            .as_integer()
                            .between(
                                center.details["artifact_order"] - 2, center.details["artifact_order"] + 48
                            ),
                        )
                        .order_by(RetrievalChildRow.details["artifact_order"].as_integer())
                    )
                )
                members = list(
                    db.execute(
                        select(ChildSpanRow, ChunkRow)
                        .join(ChunkRow, ChildSpanRow.evidence_id == ChunkRow.id)
                        .where(ChildSpanRow.child_id.in_([c.id for c in children]))
                        .order_by(ChildSpanRow.child_id, ChildSpanRow.position)
                    )
                )
                by = {c.id: [] for c in children}
                for membership, atom in members:
                    by[membership.child_id].append(
                        dict(
                            evidence_id=str(atom.id),
                            quote=atom.text,
                            block_id=atom.block["block_id"],
                            parent_id=str(
                                next(c.parent_node_id for c in children if c.id == membership.child_id)
                            ),
                            page_indexes=[box["page_index"] for box in atom.evidence["boxes"]],
                        )
                    )
                records.append(
                    dict(
                        task_id=identity,
                        original_args=args,
                        center_order=center.details["artifact_order"],
                        nodes=[
                            dict(
                                id=str(n.id),
                                kind=n.kind,
                                title=n.title,
                                number=n.number,
                                confidence=n.confidence,
                                details=n.details,
                                heading_ids=n.heading_ids,
                                content_count=len(n.content_ids),
                            )
                            for n in nodes
                            if n.id == center.parent_node_id or str(anchor.id) in n.heading_ids
                        ],
                        physical_children=[
                            dict(order=c.details["artifact_order"], ordinal=c.ordinal, atoms=by[c.id])
                            for c in children
                        ],
                        previous_observed_window=event["result"]["data"].get("context_window"),
                    )
                )
    store.write("physical-source-diagnostic", dict(records=records, provider_calls=0, gold_in_product=False))
    print("A12_PHYSICAL_SOURCE_DIAGNOSTIC", len(records), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    restore(
        RUN / args.output,
        work=inspect,
        store_factory=Store,
        environment=RUN / "environment-01",
        restore_timeout=30,
    )
