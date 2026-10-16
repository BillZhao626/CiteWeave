"""File-only native product parser/span rehearsal; no PG, index, models or requests."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from primary_domain_alignment import write

from citeweave.document_profiles import canonical_blocks_hash, document_profile
from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.dataset_preparation import load_preparation
from citeweave.evaluation.foundation.precision_mapping import project_clause
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evidence import Scope, bind_span
from citeweave.parsing import parse_structural_pdf
from citeweave.settings import ROOT
from citeweave.trace import ingestion_guard


def rehearse(data, checks, output):
    materials = {m.source.id: m for m in data.materials}
    wanted = {digest(r): r for c in data.cases for g in c.groups for a in g.alternatives for r in a}
    profile = document_profile("telecom-protocol-pdf-v1")
    workspace = uuid5(NAMESPACE_URL, "CiteWeave-OFFLINE-precision-workspace")
    kb = uuid5(workspace, "OFFLINE-NOT-A-BUSINESS-KB")
    rows, sources = [], []
    by_source = {r["source_id"]: r for r in checks}
    for identity in sorted(materials):
        material = materials[identity]
        if not any(r.source_id == identity for r in wanted.values()):
            continue
        path = ROOT / by_source[identity]["raw_path"]
        from citeweave.evidence import digest as byte_digest

        if byte_digest(path.read_bytes()) != material.source.sha256:
            raise ValueError("mapping_fixed_pdf_hash_changed")
        scope = Scope(workspace_id=workspace, kb_id=kb, revision_id=uuid5(kb, "OFFLINE-" + identity))
        started = time.monotonic()

        def guard():
            if time.monotonic() - started > 180:
                raise TimeoutError("offline_parser_rehearsal_deadline")

        token = ingestion_guard.set(guard)
        print("PARSING " + identity, flush=True)
        try:
            try:
                blocks, _, pages = parse_structural_pdf(path, scope, profile)
            except ValueError as exc:
                if str(exc) not in {
                    "unsupported_glyph_to_codepoint_mapping",
                    "unsupported_empty_glyph_geometry",
                    "unsupported_multiple_prose_columns",
                    "unsupported_page_geometry",
                }:
                    raise
                sources.append(
                    dict(
                        source_id=identity,
                        source_sha256=material.source.sha256,
                        source_version=material.source.version,
                        original_parser=material.parser_revision,
                        original_canonical_sha256=material.canonical_sha256,
                        native_parser=profile["parser_revision"],
                        status="BLOCKED_NATIVE_PARSER",
                        reason=str(exc),
                        authority="NONE",
                        ready_status="UNVERIFIED",
                    )
                )
                rows.extend(
                    dict(
                        original_range_sha256=key,
                        original=span.model_dump(mode="json"),
                        status="BLOCKED_NATIVE_PARSER",
                        reason=str(exc),
                        projected_ranges=[],
                    )
                    for key, span in wanted.items()
                    if span.source_id == identity
                )
                print("BLOCKED " + identity + " " + str(exc), flush=True)
                continue
        finally:
            ingestion_guard.reset(token)
        canonical = canonical_blocks_hash(blocks)
        needed_pages = {r.page_number for r in wanted.values() if r.source_id == identity}
        selected = [b for b in blocks if {x.page_index + 1 for x in b.boxes} <= needed_pages]
        # Same literal span primitive as product atom construction. These are
        # offline hypothetical chunks, not durable ChunkRows or Qdrant points.
        spans = tuple(
            bind_span(b, start, min(start + 160, len(b.text)), b.text[start : start + 160])
            for b in selected
            for start in range(0, len(b.text), 160)
        )
        binding = ProductEvidenceBinding(
            source=material.source,
            workspace_id=str(workspace),
            kb_id=str(kb),
            document_id=str(uuid5(kb, identity)),
            document_version_id=str(scope.revision_id),
            canonical_sha256=canonical,
            parser_revision=profile["parser_revision"],
            index_name="OFFLINE-NOT-CREATED-" + identity,
            index_identity_sha256=digest(dict(offline=True, canonical=canonical, profile=profile)),
            blocks=tuple(selected),
            spans=spans,
        )
        resolver = EvidenceResolver((binding,), workspace_id=workspace, kb_id=kb, require_ready=False)
        # Production mode must reject these snapshots even when every quote matches.
        strict = EvidenceResolver((binding,), workspace_id=workspace, kb_id=kb)
        per_source = []
        for key, original in wanted.items():
            if original.source_id != identity:
                continue
            source_block = next(b for b in material.blocks if b.id == original.block_id)
            try:
                projected = project_clause(
                    original,
                    source_block,
                    selected,
                    source=material.source,
                    parser_revision=profile["parser_revision"],
                    canonical_sha256=canonical,
                )
            except ValueError as exc:
                if str(exc) != "projection_exact_unique_glyph_sequence_unavailable":
                    raise
                rows.append(
                    dict(
                        original_range_sha256=key,
                        original=original.model_dump(mode="json"),
                        status="BLOCKED",
                        reason=str(exc),
                        projected_ranges=[],
                    )
                )
                continue
            resolved = [resolver.resolve(r) for r in projected]
            try:
                strict.resolve(projected[0])
            except ValueError as exc:
                if str(exc) != "durable_ready_binding_required":
                    raise
            else:
                raise ValueError("offline_snapshot_wrongly_accepted_as_ready")
            row = dict(
                original_range_sha256=key,
                original=original.model_dump(mode="json"),
                status="OFFLINE_NATIVE_PROJECTION_VERIFIED",
                projected_ranges=[r.model_dump(mode="json") for r in projected],
                witness_span_ids=sorted({w.span_id for r in resolved for w in r.witnesses}),
                durable_ready="NOT_VERIFIED",
            )
            rows.append(row)
            per_source.append(row)
        write(output / (identity + "-snapshot.json"), binding)
        sources.append(
            dict(
                source_id=identity,
                source_sha256=material.source.sha256,
                source_version=material.source.version,
                original_parser=material.parser_revision,
                original_canonical_sha256=material.canonical_sha256,
                native_parser=profile["parser_revision"],
                native_canonical_sha256=canonical,
                full_parsed_pages=pages,
                selected_pages=sorted(needed_pages),
                blocks=len(selected),
                hypothetical_spans=len(spans),
                authority="CALLER_SNAPSHOT",
                ready_status="UNVERIFIED",
                snapshot_filename=identity + "-snapshot.json",
                snapshot_sha256=digest(binding),
                status="OFFLINE_NATIVE_PROJECTION_VERIFIED",
            )
        )
        print("MAPPED " + identity + " " + str(len(per_source)), flush=True)
    report = dict(
        revision="primary-native-mapping-rehearsal-v1",
        input_dataset_sha256=digest(data),
        authority="CALLER_SNAPSHOT",
        method="Exact same raw PDF/version/page; explicit whitespace and seven pdfplumber typographic ligature expansions only; all other codepoints exact and unique; literal native offsets/hashes; original Gold immutable; projected pieces required AND",
        product_parser_sha256=digest((ROOT / "src/citeweave/parsing.py").read_text(encoding="utf8")),
        projection_revision="literal-glyph-projection-v2",
        rows=rows,
        sources=sources,
        counts=dict(Counter(r["status"] for r in rows)),
        product_resources_created=0,
        provider_calls=0,
        qdrant="NOT_CONTACTED_IDENTITY_AND_MEMBERSHIP_PENDING",
        postgres="NOT_CONTACTED_DOCUMENTVERSION_READY_AND_CHUNK_READBACK_PENDING",
        actual_retrieval_runs=0,
    )
    write(output / "mapping-report.json", report)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--sources", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    output = a.output.resolve()
    if output.exists() or not output.is_relative_to(
        (ROOT / ".runtime/evaluation/recovery-20261015").resolve()
    ):
        raise ValueError("fresh_owned_mapping_output_required")
    output.mkdir(parents=True)
    result = rehearse(
        load_preparation(a.dataset, purpose="development"), json.loads(a.sources.read_bytes()), output
    )
    print(json.dumps(dict(counts=result["counts"], sources=len(result["sources"])), ensure_ascii=False))


if __name__ == "__main__":
    main()
