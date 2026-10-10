"""E0 synthetic diagnostics; optional real PG product path, always mocked inference."""

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    Dataset,
    Experiment,
    Gold,
    Hypothesis,
    PlannedExecution,
    Rubric,
    Source,
    Task,
    digest,
)
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity
from citeweave.evaluation.foundation.metrics import (
    EvidenceKey,
    EvidenceMetricInput,
    EvidenceObservation,
    RequiredAspect,
    default_registry,
)
from citeweave.evaluation.foundation.preflight import metric_reference, preflight
from citeweave.evaluation.foundation.reporting import ArtifactStore, aggregate

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_FILES = (
    "scripts/evaluation_foundation.py",
    "tests/test_evaluation_foundation_postgres.py",
    "tests/conversation_evidence_fixtures.py",
    "tests/test_conversation_api.py",
    "tests/test_conversation_postgres.py",
    "tests/test_conversation_evidence_postgres.py",
    "tests/test_conversation_runtime_postgres.py",
    "tests/test_runtime_reliability_postgres.py",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Fresh directory inside .runtime/evaluation/")
    parser.add_argument(
        "--product-path", action="store_true", help="Opt in to isolated local PG tests with mocked model/HTTP"
    )
    args = parser.parse_args()
    output = Path(args.output).resolve()
    if not output.is_relative_to((ROOT / ".runtime/evaluation").resolve()):
        raise SystemExit("output_must_be_local_ignored_evaluation_directory")
    if output.exists() and any(output.iterdir()):
        raise SystemExit("fresh_output_directory_required")
    store = ArtifactStore(output)
    fixture = {
        "profile": "original_synthetic_fixture_only",
        "model": "FakeModel",
        "transport": "httpx.MockTransport",
        "files": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FIXTURE_FILES},
    }
    configuration = {
        "provider_authorization": "NONE",
        "paid_calls": 0,
        "product_path_tests": args.product_path,
        "readback_attempts": 2,
        "integration_timeout_seconds": 300,
    }
    source = Source(
        id="original-source",
        family="original-family",
        version="1",
        sha256=digest("A and B are required."),
        license="MIT",
        domain="synthetic",
        structure="plain_text",
        provenance="original E0 contract fixture",
    )
    task = Task(
        id="diagnostic-task",
        family_id="original-family",
        split="Diagnostic",
        question="Which facts are required?",
        source_ids=(source.id,),
        source_groups=(source.family,),
        correlation_keys=("original-family",),
    )
    dataset = Dataset(
        id="e0-original-diagnostics",
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        license="MIT",
        provenance="original synthetic diagnostic; no population claim",
        sources=(source,),
        tasks=(task,),
    )
    gold = (
        Gold(
            id="e0-provisional-gold",
            version="1",
            task_id=task.id,
            status="PROVISIONAL",
            answerable=True,
            required_aspects=("A", "B"),
            evidence_refs=(digest(fixture),),
        ),
    )
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    binding = CertificationBinding(
        release_commit=head,
        fixture_sha256=digest(fixture),
        dataset_sha256=digest(dataset),
        rubric_sha256="0" * 64,
        configuration_sha256=digest(configuration),
    )
    registry = default_registry()
    identity = capture_identity(ROOT, binding)
    metric = metric_reference(registry, "necessary_evidence_recall", "1", identity)
    rubric = Rubric(
        id="e0-diagnostic-rubric",
        version="1",
        metric_refs=(metric,),
        critical_errors=("wrong_scope", "wrong_version"),
        review_policy="Mechanical fixture diagnostics only; no semantic certification",
    )
    identity = capture_identity(ROOT, binding.model_copy(update={"rubric_sha256": digest(rubric)}))
    experiment = Experiment(
        id="e0-diagnostics",
        dataset=ArtifactRef(id=dataset.id, version=dataset.version, sha256=digest(dataset)),
        gold=tuple(ArtifactRef(id=g.id, version=g.version, sha256=digest(g)) for g in gold),
        rubric=ArtifactRef(id=rubric.id, version=rubric.version, sha256=digest(rubric)),
        metric_plan=(metric,),
        certificate_sha256=identity.identity_sha256,
        hypothesis=Hypothesis(
            observation="Missing executions must not disappear",
            observation_refs=("E0 counterexample tests",),
            prediction="Two planned executions remain missing",
            falsifier="Report shrinks denominator or reports success",
            controls=("same original fixture",),
            primary_metrics=(metric.id,),
            hard_constraints=("no real inference",),
            acceptance="planned2;accepted0",
            failure="inferred acceptance",
            stop="end of diagnostic",
        ),
        arms={"control": {"profile": "fixture_complete"}, "candidate": {"profile": "fixture_delete_B"}},
        planned=tuple(
            PlannedExecution(
                execution_id=arm + "-1",
                task_id=task.id,
                family_id=task.family_id,
                arm_id=arm,
                repeat=1,
                mode="single_turn",
            )
            for arm in ("control", "candidate")
        ),
        execution_kind="CONTROLLED_PRODUCT",
        uncertainty="No model results or independent sampling; contract diagnostics only",
    )
    preflight(ROOT, experiment, dataset, gold, rubric, identity, configuration, fixture)
    for kind, key, value in (
        ("dataset", dataset.id, dataset),
        ("gold", gold[0].id, gold[0]),
        ("rubric", rubric.id, rubric),
        ("certificate", experiment.id, identity),
        ("experiment", experiment.id, experiment),
        ("configuration", experiment.id, configuration),
        ("fixture", experiment.id, fixture),
        ("report", experiment.id, aggregate(experiment, (), ())),
    ):
        store.write(kind, key, value)
    a, b = (
        EvidenceKey(
            source_id=source.id, document_version_id="synthetic-version-1", span_id=letter, start=i, end=i + 1
        )
        for i, letter in enumerate(("A", "B"))
    )
    payload = EvidenceMetricInput(
        required_aspects=(RequiredAspect(aspect_id="A-and-B", alternatives=((a, b),)),),
        materialized=(EvidenceObservation(identity=a, physical_valid=True, authorized=True),),
        gold_status="VERIFIED",
        gold_ref="mechanical-fixture-stipulation",
        trace_ref="original-synthetic-deletion",
    )
    store.write(
        "component-diagnostic", "deleted-evidence", registry.evaluate(metric.id, metric.version, payload)
    )
    print(
        "E0 diagnostic: planned=2, accepted=0, missing=2; synthetic deletion coverage=0. No semantic certification."
    )
    if args.product_path:
        env = dict(
            os.environ,
            CW_RUN_INTEGRATION="1",
            CW_E0_RECEIPT_DIR=str(output / "product-readbacks"),
            DEEPSEEK_API_KEY="",
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            PYTHONIOENCODING="utf-8",
        )
        with (output / "product-verification.log").open("x", encoding="utf8") as log:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-ra", "tests/test_evaluation_foundation_postgres.py"],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=300,
            )
        if result.returncode:
            raise SystemExit("controlled_product_verification_failed; inspect local log")
        print("Controlled product-path tests passed. PG is real; model/HTTP/accounting are synthetic.")


if __name__ == "__main__":
    main()
