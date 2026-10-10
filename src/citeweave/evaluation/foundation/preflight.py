"""Bind structured inputs to current source identity before a controlled execution."""

from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, Experiment, Gold, Rubric, digest
from citeweave.evaluation.foundation.governance import require_use
from citeweave.evaluation.foundation.identity import verify_identity
from citeweave.evaluation.foundation.metrics import default_registry


def metric_reference(registry, metric_id, revision, identity):
    try:
        evaluator = registry.lookup(metric_id, revision)
        module = "src/" + evaluator.__module__.replace(".", "/") + ".py"
        module_sha256 = identity.files[module]
    except KeyError:
        raise ValueError("metric_not_certified") from None
    return ArtifactRef(
        id=metric_id,
        version=revision,
        sha256=digest({"id": metric_id, "revision": revision, "module_sha256": module_sha256}),
    )


def _ref(value):
    return ArtifactRef(id=value.id, version=value.version, sha256=digest(value))


def preflight(root, experiment, dataset, gold, rubric, identity, configuration, fixture, *, registry=None):
    exp = Experiment.model_validate(experiment.model_dump(mode="json"))
    data = Dataset.model_validate(dataset.model_dump(mode="json"))
    labels = tuple(Gold.model_validate(g.model_dump(mode="json")) for g in gold)
    rule = Rubric.model_validate(rubric.model_dump(mode="json"))
    actual = verify_identity(root, identity)
    if exp.execution_kind != "CONTROLLED_PRODUCT" or exp.authorization != "PROVIDER_FREE_ONLY":
        raise ValueError("e0_execution_not_authorized")
    if (
        exp.dataset != _ref(data)
        or exp.rubric != _ref(rule)
        or exp.gold != tuple(_ref(g) for g in labels)
        or exp.certificate_sha256 != actual
        or exp.metric_plan != rule.metric_refs
    ):
        raise ValueError("experiment_input_binding_mismatch")
    binding = identity.binding
    if binding.profile != "CONTROLLED_PRODUCT_E0" or binding.adapter != "conversation-public-api-v1":
        raise ValueError("controlled_product_certificate_required")
    if (
        binding.dataset_sha256 != digest(data)
        or binding.rubric_sha256 != digest(rule)
        or binding.configuration_sha256 != digest(configuration)
        or binding.fixture_sha256 != digest(fixture)
    ):
        raise ValueError("certification_input_binding_mismatch")
    registry = registry or default_registry()
    for metric in exp.metric_plan:
        if metric != metric_reference(registry, metric.id, metric.version, identity):
            raise ValueError("metric_definition_binding_mismatch")
    tasks = {t.id: t for t in data.tasks}
    if len({g.id for g in labels}) != len(labels) or any(g.task_id not in tasks for g in labels):
        raise ValueError("gold_task_membership_mismatch")
    for execution in exp.planned:
        task = tasks.get(execution.task_id)
        if task is None or task.family_id != execution.family_id:
            raise ValueError("experiment_task_membership_mismatch")
        if task.split == "SealedConfirmation":
            raise ValueError("e0_sealed_execution_not_authorized")
        require_use(data, task.split, executable=True)
        if (
            execution.mode == "agent_task"
            or (task.history_turns == 0 and execution.mode != "single_turn")
            or (task.history_turns > 0 and execution.mode not in {"fixed_prefix", "closed_loop"})
        ):
            raise ValueError("experiment_task_mode_mismatch")
    return actual
