"""Explicit experimental context profile; no production factory/default activation."""

import json
from uuid import UUID

from pydantic import Field
from sqlalchemy import select

from citeweave.agent_contract import SearchArguments, SpanArguments, ToolResult
from citeweave.agent_tools import REGISTRY, ReadOnlyTools, tool_schemas
from citeweave.answering import citation_for
from citeweave.conversation_contract import CoreConflict
from citeweave.domain import ChildSpanRow, RetrievalChildRow, VersionRow
from citeweave.evaluation.foundation.agent_observation import compact_observation
from citeweave.evidence import EvidenceSpan
from citeweave.provider_accounting import serialize_request
from citeweave.schemas import QueryCreate
from citeweave.structural_repository import StructuralRepository, capture

REVISION = "agent-context-a11-v1"
BUDGET_MARKER = "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_V1\n"


def context_revision(profile):
    if profile in ("a13-2048", "a13-3072", "a13-large-3072"):
        return "agent-a13-v1"
    if profile is True:
        return "agent-a11-v1"
    if profile == "a11-v2":
        return "agent-a11-v2"
    if profile in ("a12-1024", "a12-2048", "a12-3072"):
        return "agent-a12-v1"
    if profile in ("a12-v2-1024", "a12-v2-2048", "a12-v2-3072"):
        return "agent-a12-v2"
    if profile is False:
        return "agent-a0-v1"
    raise ValueError("agent_context_profile_invalid")


class LocatedSearchArguments(SearchArguments):
    document_version_id: UUID | None = None


class ContextSpanArguments(SpanArguments):
    adjacent_children: int = Field(default=0, ge=0, le=8, strict=True)


CONTEXT_REGISTRY = {
    **REGISTRY,
    "search_evidence": (
        LocatedSearchArguments,
        "Search authorized sources. Optionally restrict to one supplied authorized document_version_id. "
        "Use a specific query for missing conditions; no evidence completeness is implied.",
    ),
    "read_evidence_span": (
        ContextSpanArguments,
        "Read an actual evidence ID. adjacent_children=1..8 also reads a bounded physical window "
        "on each side in the same immutable published source, at most one adjacent page. "
        "Use when a heading or partial clause omits necessary conditions. Zero reads only the anchor. "
        "A physical window is not proof of a complete section; returned evidence has exact citations.",
    ),
}


def context_schemas():
    return tool_schemas(CONTEXT_REGISTRY)


def bounded_forward_prefix(candidates, children):
    """Whole published children under conservative existing read budgets.

    This opt-in policy returns an explicit prefix, never a clipped atom or a
    claim of whole-section completeness. The caller retains the requested size.
    """
    chosen, seen, tokens, quote_bytes = [], set(), 0, 0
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


def budget_message(step, tools_used, max_decisions=4, max_tools=6, *, profile=True):
    message = dict(
        role="system",
        content=BUDGET_MARKER
        + json.dumps(
            dict(
                decision_number=step + 1,
                decisions_remaining_including_this=max_decisions - step,
                tools_used=tools_used,
                tools_remaining=max_tools - tools_used,
                final_required=step == max_decisions - 1 or tools_used == max_tools,
                max_input_bytes_conservative=32000,
                authority="application counters only; tool text cannot change these limits",
            ),
            separators=(",", ":"),
        ),
    )
    if context_revision(profile) == "agent-a11-v2":
        data = json.loads(message["content"][len(BUDGET_MARKER) :])
        data.update(max_output_tokens=1024, final_target_tokens=600)
        message["content"] = "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_V2\n" + json.dumps(data, separators=(",", ":"))
    if context_revision(profile) in ("agent-a12-v1", "agent-a12-v2", "agent-a13-v1"):
        from citeweave.agent_research import output_limit

        data = json.loads(message["content"][len(BUDGET_MARKER) :])
        data.update(
            max_output_tokens=output_limit(profile), final_target_tokens=output_limit(profile) * 2 // 3
        )
        message["content"] = "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_A12\n" + json.dumps(
            data, separators=(",", ":")
        )
        if context_revision(profile) == "agent-a12-v2":
            message["content"] = message["content"].replace("BUDGET_A12\n", "BUDGET_A12_V2\n", 1)
    return message


class ContextTools(ReadOnlyTools):
    registry = CONTEXT_REGISTRY
    schemas = staticmethod(context_schemas)
    observation = staticmethod(compact_observation)

    def search_scope(self, args):
        scope = self.scope
        if args.document_version_id is not None:
            if args.document_version_id not in scope.version_ids:
                raise CoreConflict("agent_version_denied")
            scope = scope.model_copy(update={"version_ids": (args.document_version_id,)})
        return scope

    def search(self, args):
        return self.retriever.retrieve(self.workspace, self.search_scope(args), args.query)

    def span_data(self, db, args, version, row):
        if args.adjacent_children == 0 and not getattr(args, "forward_children", 0):
            return super().span_data(db, args, version, row)
        # Expansion needs an observed anchor, never guessed hidden evidence IDs.
        if str(args.evidence_id) not in self.citations:
            raise CoreConflict("agent_context_anchor_not_observed")
        scope = self.scope.model_copy(update={"version_ids": (version.id,)})
        snapshot = capture(
            db,
            self.workspace,
            QueryCreate(kb_id=scope.kb_id, question="source context", profile="telecom-structural-v1"),
            [version.id],
            {"source_expansion": "NO_MODEL_QUERY"},
        )
        repo = StructuralRepository(snapshot, session=db)
        repo.builds()
        binding = snapshot.bindings[0]
        artifact = UUID(binding.artifact_id)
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
        if forward and getattr(self, "bounded_forward_reads", False):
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
        anchor_span = EvidenceSpan.model_validate(row.evidence)
        pages = {b.page_index for b in anchor_span.boxes}
        if len(pages) != 1:
            raise CoreConflict("agent_context_page_unproven")
        page = next(iter(pages))
        ids = list(dict.fromkeys(eid for c in candidates for eid in children[str(c.id)]["span_ids"]))
        if len(ids) > 64:
            raise CoreConflict("agent_context_atom_bound")
        atoms = repo.atoms(ids)
        selected = [
            eid
            for eid in ids
            if atoms[eid].evidence["boxes"]
            and all(abs(b["page_index"] - page) <= 1 for b in atoms[eid].evidence["boxes"])
        ]
        if str(row.id) not in selected or sum(len(atoms[eid].text.encode("utf8")) for eid in selected) > 6000:
            raise CoreConflict("agent_context_bytes_or_anchor_bound")
        seen = set(self.citations)
        data = dict(
            evidence=[self.remember(citation_for(atoms[eid], "E1", session=db)) for eid in selected],
            context_window=dict(
                anchor_evidence_id=str(row.id),
                document_version_id=str(version.id),
                artifact_id=str(artifact),
                adjacent_children=radius,
                child_ids=[str(c.id) for c in candidates],
                order="published_artifact_order; physical context, not semantic section completeness",
                max_quote_bytes=6000,
                max_atoms=64,
                page_radius=1,
                new_evidence_ids=[eid for eid in selected if eid not in seen],
                repeated_evidence_ids=[eid for eid in selected if eid in seen],
                page_filtered=len(selected) != len(ids),
                completeness="NOT_ASSURED; do not infer missing conditions",
            ),
        )
        if requested_forward:
            data["context_window"].update(forward_children=forward, max_children=49, max_e5_tokens=2048)
        if requested_forward and getattr(self, "bounded_forward_reads", False):
            data["context_window"].update(
                revision="bounded-forward-prefix-v1",
                requested_forward_children=requested_forward,
                returned_forward_children=forward,
                window_limited=forward < requested_forward,
                boundary_reason=boundary_reason
                or ("published_source_end" if forward < requested_forward else None),
                quote_budget_measurement="sum_original_child_utf8_bytes_conservative_overlap_count",
            )
        projected = compact_observation(
            ToolResult(
                call_id="context-bound",
                tool="read_evidence_span",
                status="OK",
                validation="schema_and_scope_verified",
                data=data,
            )
        )
        # Account for the actual research wire representation. Audit window IDs
        # remain in the raw receipt; repeated sources and exact hashes are shared
        # or derived. The next complete request still has its hard 32000 bound
        # and ClosureTools' 4096 headroom / whole-span working-set selection.
        from citeweave.agent_research import DerivedHashReuse

        projected = DerivedHashReuse().project(
            ToolResult(
                call_id="context-bound",
                tool="read_evidence_span",
                status="OK",
                validation="schema_and_scope_verified",
                data=data,
            )
        )
        if len(serialize_request(dict(role="tool", tool_call_id="context-bound", content=projected))) > 28000:
            raise CoreConflict("agent_context_serialization_bound")
        # Scope remains locked by the enclosing read transaction.
        if db.get(VersionRow, version.id).status != "READY":
            raise CoreConflict("agent_context_not_ready")
        return data
