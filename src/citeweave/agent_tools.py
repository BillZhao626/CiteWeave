"""Allowlisted read-only adapters over authorized immutable product evidence."""

import json
import time

from fastapi import HTTPException
from pydantic import ValidationError

from citeweave.agent_contract import MetadataArguments, SearchArguments, SpanArguments, ToolResult
from citeweave.answering import citation_for
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence import validate_evidence
from citeweave.conversations import _scope
from citeweave.db import transaction
from citeweave.domain import ChunkRow, DocumentRow, VersionRow
from citeweave.evidence import Block, EvidenceSpan, resolve_span
from citeweave.source_metadata import normalize_source_metadata
from citeweave.trace import bounded_stage

REGISTRY = {
    "search_evidence": (SearchArguments, "Search the authorized current source versions for evidence."),
    "get_document_metadata": (
        MetadataArguments,
        "Read metadata of an authorized immutable document version.",
    ),
    "read_evidence_span": (SpanArguments, "Read one exact evidence ID in its authorized immutable version."),
}
TOOL_REVISION = "agent-read-only-tools-v1"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_member")
        result[key] = value
    return result


def tool_schemas(registry=None):
    return [
        dict(
            type="function",
            function=dict(name=name, description=description, parameters=schema.model_json_schema()),
        )
        for name, (schema, description) in (REGISTRY if registry is None else registry).items()
    ]


def excerpt(citation):
    s = citation.span
    return dict(
        label=citation.label,
        evidence_id=str(s.id),
        document_version_id=str(s.scope.revision_id),
        filename=citation.filename,
        source_sha256=s.source_sha256,
        block_id=s.block_id,
        start_offset=s.start_offset,
        end_offset=s.end_offset,
        quote=s.quote,
        quote_sha256=s.quote_sha256,
        content_url=citation.content_url,
    )


class ReadOnlyTools:
    registry = REGISTRY

    def __init__(self, workspace, scope, retriever, *, timeout=8):
        self.workspace, self.scope, self.retriever, self.timeout = workspace, scope, retriever, timeout
        self.citations = {}
        self.completed = {}

    def remember(self, citation):
        key = str(citation.evidence_id)
        if key not in self.citations:
            self.citations[key] = citation.model_copy(update={"label": "E" + str(len(self.citations) + 1)})
        elif self.citations[key].span != citation.span:
            raise ValueError("agent_evidence_identity_conflict")
        return excerpt(self.citations[key])

    def execute(self, call):
        identity, name = call["id"], call["function"]["name"]
        if name not in self.registry:
            return ToolResult(
                call_id=identity,
                tool=name,
                status="DENIED",
                validation="allowlist_rejected",
                error_code="tool_not_allowed",
            )
        try:
            raw = call["function"]["arguments"]
            if not isinstance(raw, str) or len(raw.encode("utf8")) > 4096:
                raise ValueError("argument_size")
            json.loads(raw, object_pairs_hook=unique_object)
            args = self.registry[name][0].model_validate_json(raw)
        except (ValidationError, ValueError, TypeError):
            return ToolResult(
                call_id=identity,
                tool=name,
                status="INVALID_ARGUMENT",
                validation="schema_rejected",
                error_code="tool_arguments_invalid",
            )
        key = (name, args.model_dump_json())
        if key in self.completed:
            return self.completed[key].model_copy(update={"call_id": identity, "status": "REPLAY"})
        started = time.monotonic()
        remembered_before = dict(self.citations)
        try:
            with bounded_stage(self.timeout):
                # No provider/model contact before source authorization.
                with transaction() as db:
                    _scope(db, self.workspace, self.scope, current=True)
                if isinstance(args, SearchArguments):
                    material = self.search(args)
                    validate_evidence(self.workspace, self.search_scope(args), material)
                    data = dict(
                        evidence=[self.remember(c) for c in material.citations],
                        evidence_pack=material.pack.model_dump(mode="json"),
                        snapshot=material.snapshot.model_dump(mode="json"),
                    )
                    sources = [
                        dict(
                            document_version_id=s["version"],
                            filename=s["title"],
                            source_metadata=s["source_metadata"],
                        )
                        for s in json.loads(material.pack.prompt_json)["sources"]
                        if "source_metadata" in s
                    ]
                    if sources:
                        data["sources"] = sources
                else:
                    if args.document_version_id not in self.scope.version_ids:
                        raise CoreConflict("agent_version_denied")
                    with transaction() as db:
                        _scope(db, self.workspace, self.scope, current=True)
                        v = db.get(VersionRow, args.document_version_id)
                        d = db.get(DocumentRow, v.document_id)
                        if isinstance(args, SpanArguments):
                            row = db.get(ChunkRow, args.evidence_id)
                            if not row or row.version_id != v.id:
                                raise CoreConflict("agent_span_denied")
                            s, b = EvidenceSpan.model_validate(row.evidence), Block.model_validate(row.block)
                            if (
                                s.id != args.evidence_id
                                or row.text != s.quote
                                or s.scope.workspace_id != self.workspace
                                or s.scope.kb_id != self.scope.kb_id
                                or s.scope.revision_id != v.id
                                or s.source_sha256 != v.source_sha256
                            ):
                                raise CoreConflict("agent_span_denied")
                            resolve_span(s, b, b.scope)
                            data = self.span_data(db, args, v, row)
                        else:
                            data = dict(
                                document_id=str(d.id),
                                document_version_id=str(v.id),
                                title=d.title,
                                filename=v.filename,
                                source_sha256=v.source_sha256,
                                status=v.status,
                                sequence=v.sequence,
                                license=v.license,
                                pages=v.page_count,
                                source_metadata=normalize_source_metadata(v.source_metadata),
                            )
            if time.monotonic() - started > self.timeout:
                raise TimeoutError()
            result = ToolResult(
                call_id=identity, tool=name, status="OK", validation="schema_and_scope_verified", data=data
            )
            self.completed[key] = result
            return result
        except CoreConflict as exc:
            self.citations = remembered_before
            # Internal projection limits are not authorization decisions. The
            # error code is an application constant, never a provider body.
            bounds = {
                "agent_context_token_bound",
                "agent_context_atom_bound",
                "agent_context_bytes_or_anchor_bound",
                "agent_context_serialization_bound",
            }
            if str(exc) in bounds:
                return ToolResult(
                    call_id=identity,
                    tool=name,
                    status="ERROR",
                    validation="context_budget_rejected",
                    error_code=str(exc),
                )
            if str(exc) in {"source_native_location_unavailable", "agent_context_page_unproven"}:
                return ToolResult(
                    call_id=identity,
                    tool=name,
                    status="ERROR",
                    validation="source_capability_unavailable",
                    error_code=str(exc),
                )
            return ToolResult(
                call_id=identity,
                tool=name,
                status="DENIED",
                validation="scope_rejected",
                error_code="tool_scope_denied",
            )
        except HTTPException:
            self.citations = remembered_before
            return ToolResult(
                call_id=identity,
                tool=name,
                status="DENIED",
                validation="scope_rejected",
                error_code="tool_scope_denied",
            )
        except TimeoutError:
            self.citations = remembered_before
            return ToolResult(
                call_id=identity,
                tool=name,
                status="TIMEOUT",
                validation="schema_verified",
                error_code="tool_timeout",
            )
        except Exception:
            self.citations = remembered_before
            return ToolResult(
                call_id=identity,
                tool=name,
                status="ERROR",
                validation="schema_verified",
                error_code="tool_execution_failed",
            )

    def search(self, args):
        return self.retriever.retrieve(self.workspace, self.scope, args.query)

    def search_scope(self, args):
        return self.scope

    def span_data(self, db, args, version, row):
        return dict(evidence=[self.remember(citation_for(row, "E1", session=db))])

    @staticmethod
    def observation(result):
        # Durable trace retains Pack/snapshot; model observes exact excerpts and
        # metadata without geometry/audit amplification. This projection is fixed.
        data = {k: v for k, v in result.data.items() if k not in {"evidence_pack", "snapshot"}}
        return json.dumps(
            dict(status=result.status, error_code=result.error_code, untrusted_data=data),
            ensure_ascii=False,
            separators=(",", ":"),
        )
