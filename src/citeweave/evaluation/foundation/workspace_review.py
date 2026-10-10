"""Publish a fresh read projection from actual bound imports; never alter the base."""

from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.evaluation.foundation.core import EvaluationInput, regrade, save_revision
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.hybrid import (
    human_agreement,
    import_human,
    paired_calibration,
    semantic_vector,
)
from citeweave.evaluation.foundation.platform_run import current_scores, definitions
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot


def refresh_review(
    snapshot,
    observation,
    previous,
    plan,
    review,
    output,
    *,
    judge=None,
    family=None,
    cluster=None,
    second_review=None,
    adjudication=None,
):
    snapshot = WorkspaceSnapshot.model_validate(snapshot.model_dump(mode="json"))
    if plan.execution != observation.execution or plan.judge_input.task != previous.task:
        raise ValueError("workspace_review_execution_mismatch")
    if digest(observation) != previous.input.sha256 or any(
        observation.materials.get("review_" + name) != getattr(plan.judge_input, name)
        for name in ("output", "evidence", "segmentation")
    ):
        raise ValueError("workspace_review_frozen_material_mismatch")
    targets = tuple(
        t
        for t in snapshot.tasks
        if (t.task == task_ref(observation.task) or t.task is None and t.id == observation.task.id)
        and t.execution == observation.execution
        and t.score_revision == artifact_ref(previous)
    )
    if len(targets) != 1:
        raise ValueError("workspace_review_previous_score_mismatch")
    target = targets[0]
    agreement = (
        human_agreement(plan, review, second_review, adjudication=adjudication) if second_review else None
    )
    if adjudication and second_review is None:
        raise ValueError("adjudication_requires_two_reviews")
    selected = adjudication or review
    assessment = import_human(plan, selected)
    semantic = semantic_vector(plan, assessment, human_import=selected)
    if plan.origin == "REAL_E4BC":
        revisions = {s.metric_id: s.revision for s in previous.scores}
        semantic = tuple(s.model_copy(update={"revision": revisions[s.metric_id]}) for s in semantic)
    elif plan.judge_input.rubric.version == "2":
        semantic = current_scores(semantic)
    if agreement and agreement["status"] == "DISAGREEMENT_PENDING":
        semantic = tuple(
            s.model_copy(
                update={
                    "status": "UNCERTAIN",
                    "numerator": None,
                    "value": None,
                    "reason": "independent_human_disagreement_or_missing_labels",
                }
            )
            for s in semantic
        )
    rules = tuple(s for s in previous.scores if s.method == "RULE")
    scores = (*rules, *semantic)
    observation = EvaluationInput.model_validate(
        {
            **observation.model_dump(mode="json"),
            "gold": plan.judge_input.gold.model_dump(mode="json"),
            "gold_status": plan.gold_status,
            "materials": {
                **observation.materials,
                "review_plan": artifact_ref(plan),
                "human_review": artifact_ref(selected),
            },
        }
    )
    frozen = {artifact_ref(d): d for d in snapshot.metrics}
    previous_defs = {r.id: frozen[r] for r in previous.metrics if r in frozen}
    selected_defs = []
    for score, generated in zip(scores, definitions(scores), strict=True):
        retained = previous_defs.get(score.metric_id)
        if score.method == "RULE" or plan.origin == "REAL_E4BC":
            if retained and retained.version == score.revision:
                selected_defs.append(retained)
                continue
            if plan.origin == "REAL_E4BC":
                raise ValueError("workspace_review_frozen_metric_definition_missing")
        selected_defs.append(generated)
    current = regrade(
        observation,
        rubric=plan.judge_input.rubric,
        definitions=tuple(selected_defs),
        evaluator=lambda _: scores,
        identity=previous.id,
        version=str(int(previous.version) + 1),
        reason="Bound actual Human import; no generation",
        previous=previous,
        review_plan=plan,
        human_review=selected,
    )
    store = ArtifactStore(output)
    save_revision(store, current)
    store.write("input", "current", observation)
    store.write("review-plan", "current", plan)
    imported = tuple(r for r in (review, second_review, adjudication) if r is not None)
    for imported_review in imported:
        store.write("review-import", imported_review.id, imported_review)
    if agreement:
        store.write("human-agreement", "current", agreement)
    imports = tuple(dict.fromkeys((*target.review_imports, *(artifact_ref(r) for r in imported))))
    updated = target.model_copy(
        update={
            "scores": current.scores,
            "gold": plan.judge_input.gold,
            "score_gold": current.gold,
            "score_revision": artifact_ref(current),
            "rubric": current.rubric,
            "gold_status": plan.gold_status,
            "review_status": "ADJUDICATED"
            if adjudication
            else "DISAGREEMENT_PENDING"
            if agreement and agreement["status"] == "DISAGREEMENT_PENDING"
            else "IMPORTED_HUMAN",
            "review_imports": imports,
        }
    )
    tasks = tuple(updated if t.id == target.id else t for t in snapshot.tasks)
    calibration = snapshot.calibration.model_copy(
        update={
            "human_gold": sum(
                t.kind == "RAG"
                and t.evidence_level in {"REAL_E2", "REAL_E4BC", "GOLD_ONLY"}
                and t.gold_status in {"HUMAN_REVIEWED", "ADJUDICATED"}
                for t in tasks
            ),
            "human_assessments": sum(
                len(t.review_imports)
                for t in tasks
                if t.evidence_level in {"REAL_E2", "REAL_E4BC", "GOLD_ONLY"}
            ),
            "human_agreement": agreement["agreement"] if agreement else snapshot.calibration.human_agreement,
        }
    )
    if judge:
        if not family or not cluster:
            raise ValueError("calibration_family_cluster_required")
        report = paired_calibration(
            plan,
            selected,
            judge,
            family=family,
            cluster=cluster,
            critical_categories=("context_support", "source_attribution"),
        )
        store.write("calibration", "imported-pair", report)
        calibration = calibration.model_copy(update={"status": report["status"]})
        if judge.judge.origin == "IMPORTED_AUTHORIZED_RESULT":
            calibration = calibration.model_copy(
                update={
                    "judge_calls": None,
                    "judge_results": tuple(dict.fromkeys((*calibration.judge_results, artifact_ref(judge)))),
                }
            )
    result = snapshot.model_copy(
        update={"version": str(int(snapshot.version) + 1), "tasks": tasks, "calibration": calibration}
    )
    with (store.root / "workspace.json").open("xb") as stream:
        stream.write(canonical(result))
    store.write(
        "projection-parent",
        "identity",
        dict(
            previous_workspace_sha256=digest(snapshot),
            current_workspace_sha256=digest(result),
            review_import=artifact_ref(review).model_dump(mode="json"),
            provider_calls=0,
        ),
    )
    return result


def refresh_gold(snapshot, packet, receipt, output):
    """Gold-only review can progress without inventing an answer or score."""
    from citeweave.evaluation.foundation.e2_scoring import task_ref
    from citeweave.evaluation.foundation.gold_workflow import (
        HumanReviewer,
        ReviewDecision,
        ReviewPacket,
        approve_gold,
    )

    snapshot = WorkspaceSnapshot.model_validate(snapshot.model_dump(mode="json"))
    packet = ReviewPacket.model_validate(packet.model_dump(mode="json"))
    approved, actual = approve_gold(
        packet,
        tuple(ReviewDecision.model_validate(v) for v in receipt["decisions"]),
        tuple(HumanReviewer.model_validate(v) for v in receipt["reviewers"]),
        independent_required=receipt["independent_required"],
        adjudication=ReviewDecision.model_validate(receipt["adjudication"])
        if receipt["adjudication"]
        else None,
    )
    candidates = tuple(
        t
        for t in snapshot.tasks
        if t.task == task_ref(packet.task) and t.gold == artifact_ref(packet.proposed_gold)
    )
    targets = tuple(t for t in candidates if t.dataset == packet.dataset)
    if not targets:
        targets = tuple(t for t in candidates if t.dataset is None and t.id == packet.task.id)
    target = targets[0] if len(targets) == 1 else None
    if (
        actual != receipt
        or target is None
        or target.task != task_ref(packet.task)
        or target.gold != artifact_ref(packet.proposed_gold)
    ):
        raise ValueError("workspace_gold_approval_binding_mismatch")
    updated = target.model_copy(
        update={
            "gold": artifact_ref(approved),
            "gold_status": approved.status,
            "review_status": "ADJUDICATED" if approved.status == "ADJUDICATED" else "IMPORTED_HUMAN",
        }
    )
    tasks = tuple(updated if t.id == target.id else t for t in snapshot.tasks)
    calibration = snapshot.calibration.model_copy(
        update={
            "human_gold": sum(
                t.kind == "RAG"
                and t.evidence_level in {"REAL_E2", "REAL_E4BC", "GOLD_ONLY"}
                and t.gold_status in {"HUMAN_REVIEWED", "ADJUDICATED"}
                for t in tasks
            )
        }
    )
    result = snapshot.model_copy(
        update={"version": str(int(snapshot.version) + 1), "tasks": tasks, "calibration": calibration}
    )
    store = ArtifactStore(output)
    store.write("gold", approved.id, approved)
    store.write("approval", packet.id, receipt)
    with (store.root / "workspace.json").open("xb") as stream:
        stream.write(canonical(result))
    store.write(
        "projection-parent",
        "identity",
        dict(
            previous_workspace_sha256=digest(snapshot),
            current_workspace_sha256=digest(result),
            score_change="NONE; original score_gold retained; same-version regrade required",
            provider_calls=0,
        ),
    )
    return result
