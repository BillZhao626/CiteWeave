"""Certification must bind actual structured inputs, not just user-supplied hashes."""

from pathlib import Path

import pytest

from citeweave.evaluation.foundation.compatibility import load_legacy
from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    Experiment,
    Hypothesis,
    PlannedExecution,
    Rubric,
    digest,
)
from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity
from citeweave.evaluation.foundation.metrics import default_registry
from citeweave.evaluation.foundation.preflight import metric_reference, preflight

ROOT = Path(__file__).resolve().parents[1]


def prepared():
    import subprocess

    bundle = load_legacy("public-standards-v1")
    configuration, fixture = {"profile": "offline_contract"}, {"source": "original-controlled"}
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    # Metric references bind module bytes; capture once before binding the rubric.
    binding = CertificationBinding(
        release_commit=head,
        fixture_sha256=digest(fixture),
        dataset_sha256=digest(bundle.dataset),
        rubric_sha256="0" * 64,
        configuration_sha256=digest(configuration),
    )
    identity = capture_identity(ROOT, binding)
    ref = metric_reference(default_registry(), "necessary_evidence_recall", "1", identity)
    rubric = Rubric(
        id="e0-rubric",
        version="1",
        metric_refs=(ref,),
        critical_errors=("wrong_scope",),
        review_policy="Provisional legacy Gold; no semantic certification",
    )
    identity = capture_identity(ROOT, binding.model_copy(update={"rubric_sha256": digest(rubric)}))
    task = bundle.dataset.tasks[0]
    experiment = Experiment(
        id="preflight-test",
        dataset=ArtifactRef(
            id=bundle.dataset.id, version=bundle.dataset.version, sha256=digest(bundle.dataset)
        ),
        gold=tuple(ArtifactRef(id=g.id, version=g.version, sha256=digest(g)) for g in bundle.gold),
        rubric=ArtifactRef(id=rubric.id, version=rubric.version, sha256=digest(rubric)),
        metric_plan=(ref,),
        certificate_sha256=identity.identity_sha256,
        hypothesis=Hypothesis(
            observation="Check source binding",
            observation_refs=("test",),
            prediction="Reject drift",
            falsifier="Admit drift",
            controls=("frozen source",),
            primary_metrics=(ref.id,),
            hard_constraints=("no provider",),
            acceptance="unchanged binding",
            failure="changed binding",
            stop="one validation",
        ),
        arms={"control": {"profile": "offline_contract"}},
        planned=(
            PlannedExecution(
                execution_id="test-1",
                task_id=task.id,
                family_id=task.family_id,
                arm_id="control",
                repeat=1,
                mode="single_turn",
            ),
        ),
        execution_kind="CONTROLLED_PRODUCT",
        uncertainty="No semantic result",
    )
    return experiment, bundle.dataset, bundle.gold, rubric, identity, configuration, fixture


def test_actual_inputs_bind_before_any_dispatch():
    values = prepared()
    assert preflight(ROOT, *values) == values[4].identity_sha256


@pytest.mark.parametrize("position", [1, 3, 5, 6])
def test_changed_actual_inputs_reject_even_with_existing_certificate(position):
    values = list(prepared())
    if position in (5, 6):
        values[position] = {"changed": "true"}
    else:
        values[position] = values[position].model_copy(update={"version": "mutated"})
    with pytest.raises(ValueError):
        preflight(ROOT, *values)
