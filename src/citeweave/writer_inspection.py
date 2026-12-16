"""Read the persisted generation request after authorization, never a regenerated draft."""

import json
import re
from typing import Literal

from sqlalchemy import select

from citeweave.answer_candidate_models import NativeCandidateRow
from citeweave.answer_candidates import _payload, _visible
from citeweave.conversation_contract import DocumentaryResult, DurableDTO
from citeweave.conversation_evidence import CurrentEvidence
from citeweave.db import transaction
from citeweave.domain import ProviderPhaseRow
from citeweave.physical_context import excerpt_text


class WriterObservation(DurableDTO):
    """Only labels and measured counts can leave the verified request."""

    layout: Literal["pack", "excerpts", "examples"]
    labels: tuple[str, ...]
    examples: tuple[tuple[str, str, str], ...]
    evidence_bytes: int
    input_tokens: int | None = None
    output_tokens: int | None = None


def project(evidence, content, usage):
    # Intent and evidence are separate JSON documents on the user message.
    # Check the entire evidence section, not a label hit or text substring.
    intent, separator, rest = content.partition("\n")
    if not separator or not isinstance(json.loads(intent), dict):
        raise ValueError("writer_framing")
    body, end = json.JSONDecoder().raw_decode(rest)
    if not isinstance(body, dict):
        raise ValueError("writer_object")
    if rest[end:]:
        extra = json.loads(rest[end:])
        if (
            not rest[end:].startswith("\n")
            or not isinstance(extra, dict)
            or set(extra) != {"source_identity_facts", "registered_source_metadata", "authority"}
        ):
            raise ValueError("writer_boundary")
    encoded = rest[:end]
    if encoded == evidence.pack.prompt_json:
        layout = "pack"
        lines = [(row["label"], row["text"]) for row in body["evidence"]]
        examples = ()
    else:
        examples = body.get("example_starts", ())
        layout = "examples" if examples else "excerpts"
        if encoded != excerpt_text(evidence, examples=bool(examples)):
            raise ValueError("writer_unverified_projection")
        lines = [pair for group in body["evidence"] for pair in group["lines"]]
    by_label = {c.label: c for c in evidence.citations}
    spans = {s.label: s for s in evidence.pack.spans}
    labels = tuple(k for k, _ in lines)
    if (
        any(not re.fullmatch(r"E[1-9][0-9]*", label) for label in labels)
        or len(by_label) != len(evidence.citations)
        or len(spans) != len(evidence.pack.spans)
        or len(set(labels)) != len(labels)
        or set(labels) != by_label.keys()
        or set(labels) != spans.keys()
    ):
        raise ValueError("writer_label_set")
    for k, value in lines:
        c = by_label[k]
        if (
            c.span.quote != value
            or str(c.evidence_id) != spans[k].evidence_id
            or str(c.document_version_id) != spans[k].version_id
        ):
            raise ValueError("writer_identity")

    def count(name):
        v = usage.get(name) if isinstance(usage, dict) else None
        return v if type(v) is int and v >= 0 else None

    return WriterObservation(
        layout=layout,
        labels=labels,
        examples=examples,
        evidence_bytes=len(encoded.encode()),
        input_tokens=count("prompt_tokens"),
        output_tokens=count("completion_tokens"),
    )


def verified_writer(workspace, accepted):
    if not accepted or not isinstance(accepted.result, DocumentaryResult):
        return None
    with transaction() as db:
        row = db.scalar(
            select(NativeCandidateRow).where(
                NativeCandidateRow.workspace_id == workspace,
                NativeCandidateRow.conversation_run_id == accepted.run_id,
            )
        )
        if row is None:
            return None
        phase = db.get(ProviderPhaseRow, row.provider_phase_id)
        payload = _payload(row)
        result = accepted.result
        if (
            phase is None
            or phase.phase != "generation"
            or phase.state != "COMPLETED"
            or phase.conversation_run_id != accepted.run_id
            or phase.request_hash != payload.request_sha256
            or phase.result_hash != payload.raw_output_sha256
            or payload.scope != result.trace.scope
            or payload.original_question != result.trace.original_question
        ):
            raise ValueError("writer_durable_binding")
        _visible(db, workspace, payload.scope, payload.visible_citations)
        evidence = CurrentEvidence(
            snapshot=result.snapshot, pack=result.evidence_pack, citations=payload.visible_citations
        )
        system, user = json.loads(row.request_wire)["messages"]
        if system["role"] != "system" or user["role"] != "user" or not isinstance(user["content"], str):
            raise ValueError("writer_message_shape")
        return project(evidence, user["content"], phase.usage)
