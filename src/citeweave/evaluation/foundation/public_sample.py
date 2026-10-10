"""Small exposed real-document workflow sample, never population Benchmark Gold.

Uses the frozen public-standards source allowlist and current legacy parser.
Creates new diagnostic bindings; original Gold/ranges/receipts are untouched.
"""

from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from citeweave.document_profiles import canonical_blocks_hash
from citeweave.evaluation.dataset import load_dataset
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, Gold, Source, Task
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.telecom_dataset import Aspect, SourceRange, SupportGroup
from citeweave.evidence import Scope, bind_span, digest
from citeweave.parsing import parse_simple_pdf

SAMPLE_CASES = (
    "cw-public-001",
    "cw-public-006",
    "cw-public-015",
    "cw-public-021",
    "cw-public-037",
    "cw-public-029",
    "cw-public-035",
    "cw-public-046",
)
PARSER = "pdfplumber-display-glyph-v1"
WORKSPACE = UUID("af671a1c-7d20-4a88-a01f-a637b99ee932")
KB = UUID("c64a6e12-7429-4716-bf06-d6e8e41869b3")


def prepare_public_sample(corpus: Path):
    from citeweave.evaluation.foundation.contracts import digest as artifact_digest

    raw, legacy_sha = load_dataset("public-standards-v1")
    bindings, sources = [], []
    for record in raw["sources"]:
        path = Path(corpus) / record["filename"]
        if not path.is_file() or digest(path.read_bytes()) != record["sha256"]:
            raise ValueError("public_source_unavailable_or_hash_mismatch")
        source = Source(
            id=record["source_id"],
            family=record["source_id"],
            version=record["title"],
            sha256=record["sha256"],
            license=record["license_notes"] + "; see docs/DATA_NOTICES.md",
            domain="cloud_computing" if record["source_id"] == "nist800145" else "internet_protocols",
            structure="normative_text_pdf",
            provenance=record["canonical_url"],
        )
        version = uuid5(NAMESPACE_URL, "citeweave-e1a-diagnostic:" + source.sha256 + ":" + PARSER)
        scope = Scope(workspace_id=WORKSPACE, kb_id=KB, revision_id=version)
        blocks = tuple(parse_simple_pdf(path, scope))
        spans = tuple(bind_span(b, 0, len(b.text), b.text) for b in blocks if b.text)
        canonical_sha = canonical_blocks_hash(blocks)
        bindings.append(
            ProductEvidenceBinding(
                source=source,
                workspace_id=str(WORKSPACE),
                kb_id=str(KB),
                document_id=str(uuid5(NAMESPACE_URL, "e1a-public-source:" + source.id)),
                document_version_id=str(version),
                canonical_sha256=canonical_sha,
                parser_revision=PARSER,
                index_name="unpublished-diagnostic-" + source.id,
                index_identity_sha256=artifact_digest({"status": "NOT_INDEXED", "canonical": canonical_sha}),
                blocks=blocks,
                spans=spans,
            )
        )
        sources.append(source)
    resolver = EvidenceResolver(bindings, workspace_id=WORKSPACE, kb_id=KB, require_ready=False)
    tasks, golds, supports, aspects = [], [], {}, {}
    originals = {c["case_id"]: c for c in raw["cases"]}
    for identity in SAMPLE_CASES:
        record = originals[identity]
        source_ids = tuple(dict.fromkeys(g["source_id"] for g in record["gold"])) or ("nist800145",)
        task = Task(
            id="e1a-" + identity,
            family_id="e1a-family-" + identity,
            split="Diagnostic",
            question=record["question"],
            source_ids=source_ids,
            source_groups=tuple("source:" + s for s in source_ids),
            correlation_keys=("legacy-case:" + identity,),
            dimensions=(record["question_type"],),
        )
        groups = []
        for n, original in enumerate(record["gold"]):
            binding = resolver.by_source[original["source_id"]]
            block = next(b for b in binding.blocks if b.block_id == original["block_id"])
            quote = block.text[original["start_offset"] : original["end_offset"]]
            if quote != original["quote"]:
                raise ValueError("original_gold_quote_changed")
            r = SourceRange(
                source_id=binding.source.id,
                source_sha256=binding.source.sha256,
                source_version=binding.source.version,
                parser_revision=PARSER,
                canonical_sha256=binding.canonical_sha256,
                block_id=original["block_id"],
                start_offset=original["start_offset"],
                end_offset=original["end_offset"],
                quote_sha256=digest(quote),
                page_number=original["page_index"] + 1,
            )
            resolver.resolve(r)
            groups.append(SupportGroup(group_id=f"support-{n + 1}", alternatives=[[r]]))
        proposed_aspects = (
            (
                Aspect(
                    aspect_id="answer-requirements",
                    description="Verify all conditions, entities and necessary parts of the candidate reference answer.",
                    required_groups=[g.group_id for g in groups],
                ),
            )
            if groups
            else ()
        )
        golds.append(
            Gold(
                id=task.id + "-gold",
                version="1",
                task_id=task.id,
                status="PROVISIONAL",
                answerable=record["answerable"],
                required_aspects=tuple(a.aspect_id for a in proposed_aspects),
                reference=record["reference_answer"],
                evidence_refs=(legacy_sha,),
            )
        )
        tasks.append(task)
        supports[task.id], aspects[task.id] = tuple(groups), proposed_aspects
    dataset = Dataset(
        id="e1a-real-public-workflow",
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        license="Per-source rights and docs/DATA_NOTICES.md; no raw redistribution",
        provenance="Derived exposed workflow tasks; AI proposals, not Human-reviewed Gold",
        sources=tuple(sources),
        tasks=tuple(tasks),
        legacy=ArtifactRef(id=raw["dataset_id"], version="1", sha256=legacy_sha),
        limitations=(
            "Eight exposed workflow tasks from three correlated sources; no independent quality conclusion.",
            "UUIDs identify diagnostic snapshots; no durable DocumentVersion/READY index without explicit PG binding.",
            "Unanswerability needs full-scope Human review, not an empty support list.",
        ),
    )
    return dataset, tuple(golds), resolver, supports, aspects
