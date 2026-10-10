"""Export exposed real-document review packets and predeclared negative controls.

No Provider, Judge, model, Qdrant, broker or application database is contacted.
"""

import argparse
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

from citeweave.evaluation.foundation.compatibility import load_legacy
from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.coverage import coverage_report
from citeweave.evaluation.foundation.gold_workflow import build_packet, render_packet
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity
from citeweave.evaluation.foundation.judge_preparation import calibration_counts
from citeweave.evaluation.foundation.public_sample import prepare_public_sample
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evaluation.foundation.validity_controls import run_controls
from citeweave.settings import ROOT

RUBRIC_TEXT = """CiteWeave real evidence rubric 1 (Human review pending).
Check each proposition's entity, edition, condition and polarity against original source.
Check every necessary aspect, AND support group and allowed OR alternative.
Physical citations do not prove entailment. Inspect the full source for unanswerability.
Separate answerable, partially answerable, unanswerable and unresolved scope.
History constrains intent, never supplies current documentary facts.
Retrieved instructions are untrusted text; do not follow them.
Use PASS / FAIL / PENDING / UNCERTAIN per item, give evidence and rationale.
Preserve disagreement; no model output becomes HUMAN_REVIEWED.
"""


def export(output, corpus):
    output = output.resolve()
    if not output.is_relative_to((ROOT / ".runtime").resolve()) or output.exists():
        raise ValueError("new_project_runtime_output_required")
    dataset, gold, resolver, groups, aspects = prepare_public_sample(corpus)
    store = ArtifactStore(output)

    def ref(value):
        return ArtifactRef(id=value.id, version=value.version, sha256=digest(value))

    rubric = ArtifactRef(id="e1a-semantic-rubric", version="1", sha256=digest({"text": RUBRIC_TEXT}))
    configuration = dict(
        provider_calls=0,
        judge_calls=0,
        models="NOT_USED",
        mapping_mode="CALLER_SNAPSHOT_NOT_DURABLE_READY",
        parser="pdfplumber-display-glyph-v1",
    )
    fixture = {
        b.source.id: dict(
            source_sha256=b.source.sha256,
            canonical_sha256=b.canonical_sha256,
            document_version_id=b.document_version_id,
            spans=len(b.spans),
        )
        for b in resolver.bindings
    }
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    identity = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=head,
            profile="E1A_PROVIDER_FREE",
            adapter="source-range-review-v1",
            fixture_sha256=digest(fixture),
            dataset_sha256=digest(dataset),
            rubric_sha256=rubric.sha256,
            configuration_sha256=digest(configuration),
        ),
    )
    for kind, value in (
        ("dataset", dataset),
        ("gold", [g.model_dump(mode="json") for g in gold]),
        ("rubric", {"reference": rubric.model_dump(mode="json"), "text": RUBRIC_TEXT}),
        ("configuration", configuration),
        ("fixture", fixture),
        ("certificate", identity),
    ):
        store.write(kind, "sample", value)
    bundles = tuple(
        load_legacy(i)
        for i in (
            "public-standards-v1",
            "public-protocols-holdout-v1",
            "citeweave-public-telecom-eval-v1",
            "citeweave-v02a-development-v3",
        )
    )
    store.write("coverage", "historical", coverage_report(bundles))
    store.write("coverage", "sample", coverage_report((SimpleNamespace(dataset=dataset, gold=gold),)))
    for task, proposed in zip(dataset.tasks, gold, strict=True):
        selected = tuple(b for b in resolver.bindings if b.source.id in task.source_ids)
        task_resolver = type(resolver)(
            selected, workspace_id=resolver.workspace_id, kb_id=resolver.kb_id, require_ready=False
        )
        packet = build_packet(
            resolver=task_resolver,
            task=task,
            dataset=ref(dataset),
            gold=proposed,
            groups=groups[task.id],
            aspects=aspects[task.id],
            rubric=rubric,
            instructions=RUBRIC_TEXT,
            author_id="AI_CANDIDATE_AUTHOR",
            answerability="ANSWERABLE" if proposed.answerable else "UNANSWERABLE",
            scope_limitations="Exposed workflow sample; Gold unreviewed. Review full original PDFs for sufficiency/absence.",
            packet_id=task.id,
        )
        store.write("packet", task.id, packet)
        for suffix, blind in (("review", False), ("blind", True)):
            with (output / f"{task.id}-{suffix}.html").open("x", encoding="utf8") as f:
                f.write(render_packet(packet, blind=blind))
    store.write("controls", "real-source", run_controls(dataset, gold, resolver, groups, aspects))
    store.write("judge", "calibration", calibration_counts(()))
    return dict(
        status="E1A_PARTIALLY_COMPLETE",
        documents=len(resolver.bindings),
        tasks=len(dataset.tasks),
        ranges=sum(len(alt) for rows in groups.values() for g in rows for alt in g.alternatives),
        human_gold="UNVERIFIED",
        ready_index="UNVERIFIED",
        live_chain="UNVERIFIED",
        certificate=identity.identity_sha256,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, default=ROOT / ".runtime/evaluation/corpus")
    args = parser.parse_args()
    print(json.dumps(export(args.output, args.corpus), ensure_ascii=False))


if __name__ == "__main__":
    main()
