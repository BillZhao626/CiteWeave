"""Opt-in bounded acquisition hints from observed anchors and published metadata."""

import json
import re
from uuid import UUID

from sqlalchemy import and_, or_, select

from citeweave.conversation_contract import CoreConflict
from citeweave.db import transaction
from citeweave.domain import ChildSpanRow, RetrievalChildRow
from citeweave.schemas import QueryCreate
from citeweave.structural_repository import StructuralRepository, capture
from citeweave.trace import bounded_stage

REVISION = "observed-continuation-opportunity-v1"


def continuation_hint(workspace, scope, candidates, visible_ids):
    """Metadata suggests a read; it proves neither answerability nor semantic support."""
    from citeweave.conversations import _scope

    if not candidates:
        return None
    versions = tuple(dict.fromkeys(c.document_version_id for c in candidates))
    if not set(versions) <= set(scope.version_ids):
        raise CoreConflict("agent_version_denied")
    with bounded_stage(8), transaction() as db:
        _scope(db, workspace, scope, current=True)
        snapshot = capture(
            db,
            workspace,
            QueryCreate(
                kb_id=scope.kb_id, question="observed source continuation", profile="telecom-structural-v1"
            ),
            list(versions),
            {"source_expansion": "NO_MODEL_QUERY"},
        )
        repository = StructuralRepository(snapshot, session=db)
        repository.builds()
        first = {}
        for evidence_id, child in db.execute(
            select(ChildSpanRow.evidence_id, RetrievalChildRow)
            .join(RetrievalChildRow, RetrievalChildRow.id == ChildSpanRow.child_id)
            .where(
                ChildSpanRow.evidence_id.in_([c.evidence_id for c in candidates]),
                or_(
                    *[
                        and_(
                            ChildSpanRow.version_id == UUID(b.version_id),
                            RetrievalChildRow.version_id == UUID(b.version_id),
                            RetrievalChildRow.artifact_id == UUID(b.artifact_id),
                        )
                        for b in snapshot.bindings
                    ]
                ),
            )
            .order_by(RetrievalChildRow.details["artifact_order"].as_integer(), RetrievalChildRow.id)
            .limit(128)
        ):
            first.setdefault(str(evidence_id), child)
        children = repository.children({str(c.id) for c in first.values()})
        for citation in candidates:
            anchor = first.get(str(citation.evidence_id))
            if anchor is None:
                raise CoreConflict("agent_context_anchor_unavailable")
            parent = children[str(anchor.id)]["parent"]
            if parent.kind != "clause" or parent.confidence != "VERIFIED_RULE":
                continue
            ids = parent.content_ids
            position = ids.index(str(citation.evidence_id))
            if position + 1 == len(ids) or ids[position + 1] in visible_ids:
                continue
            return dict(
                tool="read_evidence_span",
                arguments=dict(
                    document_version_id=str(citation.document_version_id),
                    evidence_id=str(citation.evidence_id),
                    adjacent_children=0,
                    forward_children=3,
                ),
                basis=dict(
                    revision=REVISION,
                    cited_label=citation.label,
                    parent_id=str(parent.id),
                    structural_confidence=parent.confidence,
                    unread_same_structure_member=True,
                    authority="AUTHORIZED_PUBLISHED_METADATA_NOT_ANSWER_EVIDENCE",
                    semantic_completeness="NOT_ASSESSED",
                ),
            )
    return None


class ContinuationOpportunity:
    """One extra acquisition opportunity inside the existing four-decision loop."""

    acquisition_revision = REVISION

    def acquisition_feedback(self, raw, *, step, decisions_remaining, tools_remaining):
        if decisions_remaining < 2 or tools_remaining < 1 or getattr(self, "guidance_offered", False):
            return None
        by_label = {c.label: c for c in self.citations.values() if c.label in self.visible_labels}
        labels = list(dict.fromkeys(re.findall(r"\[(E[1-9][0-9]*)\]", raw)))[:12]
        candidates = [
            by_label[label]
            for label in labels
            if label in by_label
            and by_label[label].span.quote.rstrip()
            and by_label[label].span.quote.rstrip()[-1] not in ".!?;。！？；"
        ]
        hint = continuation_hint(
            self.workspace, self.scope, candidates, {str(c.evidence_id) for c in by_label.values()}
        )
        if hint is None:
            return None
        self.guidance_offered = True
        self.pending_guidance = dict(
            revision=REVISION,
            origin_step=step,
            instruction="A cited line has an unread published continuation. If needed for a requested component, use this existing scoped read before stopping. This metadata is not evidence and does not imply complete answerability.",
            suggested_read=hint,
        )
        return self.pending_guidance

    def prepare(self, body, request, step, record, profile, finalize=False):
        guidance = getattr(self, "pending_guidance", None)
        if guidance and not finalize and step < 3:
            marker, text = body["messages"][2]["content"].split("\n", 1)
            budget = json.loads(text)
            budget["observed_continuation_guidance"] = guidance
            body["messages"][2]["content"] = marker + "\n" + json.dumps(budget, separators=(",", ":"))
        return super().prepare(body, request, step, record, profile, finalize)
