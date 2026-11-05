"""Explicit experimental context profile; no production factory/default activation."""

import json
from uuid import UUID

from pydantic import Field

from citeweave.agent_contract import SearchArguments, SpanArguments, ToolResult
from citeweave.agent_tools import REGISTRY, ReadOnlyTools, tool_schemas
from citeweave.answering import citation_for
from citeweave.conversation_contract import CoreConflict
from citeweave.domain import VersionRow
from citeweave.evaluation.foundation.agent_observation import compact_observation
from citeweave.provider_accounting import serialize_request
from citeweave.source_windows import bounded_forward_prefix as bounded_forward_prefix

REVISION = "agent-context-a11-v1"
BUDGET_MARKER = "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_V1\n"


def context_revision(profile):
    if profile in ("a13-2048", "a13-3072", "a13-large-3072", "a13-4096", "a13-6144", "a13-8192"):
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
        from citeweave.source_windows import read_source_window

        reader = getattr(self.retriever, "read", read_source_window)
        atoms, receipt = reader(
            db,
            self.workspace,
            self.scope,
            version,
            row,
            adjacent_children=args.adjacent_children,
            forward_children=getattr(args, "forward_children", 0),
            bounded_forward=getattr(self, "bounded_forward_reads", False),
        )
        seen = set(self.citations)
        data = dict(
            evidence=[self.remember(citation_for(atom, "E1", session=db)) for atom in atoms],
            context_window={
                **receipt,
                "new_evidence_ids": [str(a.id) for a in atoms if str(a.id) not in seen],
                "repeated_evidence_ids": [str(a.id) for a in atoms if str(a.id) in seen],
            },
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
