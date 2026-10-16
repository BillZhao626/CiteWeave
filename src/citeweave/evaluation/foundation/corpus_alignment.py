"""Bound scope sidecars and review ordering over the existing Evaluation Core.

These are exposed development assets, never unseen Test or model measurements.
"""

import hashlib
from collections import Counter
from typing import Literal

from pydantic import Field

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, digest
from citeweave.evaluation.foundation.dataset_preparation import core_inputs, validate_preparation
from citeweave.evaluation.foundation.reporting import aggregate

Scope = Literal[
    "PRIMARY_DOMAIN_QUALITY", "SOURCE_VERSION_GOVERNANCE", "MECHANISM_REGRESSION", "EXPOSED_REGRESSION"
]
SCOPES = ("PRIMARY_DOMAIN_QUALITY", "SOURCE_VERSION_GOVERNANCE", "MECHANISM_REGRESSION", "EXPOSED_REGRESSION")


class ScopeBinding(Contract):
    case: ArtifactRef
    scope: Scope
    reason: str = Field(min_length=1)
    provenance: Literal["OFFICIAL_TECHNICAL_DOCUMENT", "ORIGINAL_SYNTHETIC_MECHANISM"]
    human_gold: Literal["PENDING"] = "PENDING"
    execution: Literal["NOT_RUN"] = "NOT_RUN"


class ScopeManifest(Contract):
    revision: Literal["evaluation-scope-manifest-v1", "evaluation-scope-manifest-v2"] = (
        "evaluation-scope-manifest-v1"
    )
    dataset_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    bindings: tuple[ScopeBinding, ...]
    independent_test_content: Literal[0] = 0
    independent_test_status: Literal["UNOPENED_INDEPENDENT_CUSTODY_REQUIRED"] = (
        "UNOPENED_INDEPENDENT_CUSTODY_REQUIRED"
    )
    overall_accuracy: None = None


def validate_scopes(data, manifest):
    data, _ = validate_preparation(data)
    manifest = ScopeManifest.model_validate(manifest)
    if manifest.dataset_sha256 != digest(data):
        raise ValueError("scope_dataset_binding_mismatch")
    cases = {c.task.id: c for c in data.cases}
    if len(manifest.bindings) != len(cases) or {b.case.id for b in manifest.bindings} != set(cases):
        raise ValueError("scope_full_unique_membership_required")
    materials = {m.source.id: m for m in data.materials}
    for binding in manifest.bindings:
        if (
            binding.scope == "SOURCE_VERSION_GOVERNANCE"
            and manifest.revision != "evaluation-scope-manifest-v2"
        ):
            raise ValueError("governance_requires_scope_manifest_v2")
        case = cases[binding.case.id]
        if binding.case.version != case.version or binding.case.sha256 != digest(case):
            raise ValueError("scope_case_binding_mismatch")
        synthetic = (
            any(materials[s].source.domain == "synthetic_mechanism" for s in case.task.source_ids)
            or case.case_kind == "ENGINEERING"
        )
        if synthetic != (binding.provenance == "ORIGINAL_SYNTHETIC_MECHANISM"):
            raise ValueError("scope_source_provenance_mismatch")
        if synthetic != (binding.scope == "MECHANISM_REGRESSION"):
            raise ValueError("synthetic_cannot_enter_domain_quality")
        if binding.scope in ("PRIMARY_DOMAIN_QUALITY", "SOURCE_VERSION_GOVERNANCE") and (
            case.reused or case.split != "Development"
        ):
            raise ValueError("primary_requires_new_exposed_development_candidate")
    return manifest


def scope_inventory(data, manifest):
    manifest = validate_scopes(data, manifest)
    cases = {c.task.id: c for c in data.cases}
    result = {}
    for scope in SCOPES:
        rows = [cases[b.case.id] for b in manifest.bindings if b.scope == scope]
        result[scope] = dict(
            planned_views=len(rows),
            families=len({c.task.family_id for c in rows}),
            source_ids=sorted({s for c in rows for s in c.task.source_ids}),
            splits=dict(Counter(c.split for c in rows)),
            kinds=dict(Counter(c.case_kind for c in rows)),
            human_gold_imported=0,
            real_executions=0,
            states={"NOT_RUN": len(rows)},
            semantic_metrics="MISSING_HUMAN_GOLD_AND_ACTUAL_EXECUTION",
        )
    return dict(
        dataset_sha256=digest(data),
        scopes=result,
        overall_accuracy=None,
        independent_test=dict(content=0, opened=False, capacity_only=data.independent_test_capacity),
        comparability="Separate denominators; no pooled quality score; shared-source/family dependence retained",
    )


def scoped_reports(data, manifest, experiment, receipts, scored):
    """Reuse Core aggregation with original manifests and full validation intact."""
    manifest = validate_scopes(data, manifest)
    admitted_hashes = {digest(data)}
    for purpose in ("development", "regression", "safety", "engineering"):
        if any(
            c.split
            == {
                "development": "Development",
                "regression": "Regression",
                "safety": "Safety",
                "engineering": "Safety",
            }[purpose]
            and (c.case_kind == "ENGINEERING") == (purpose == "engineering")
            for c in data.cases
        ):
            admitted_hashes.add(digest(core_inputs(data, purpose=purpose)[0]))
    if experiment.dataset.sha256 not in admitted_hashes:
        raise ValueError("scope_experiment_dataset_mismatch")
    tasks = {p.task_id for p in experiment.planned}
    known = {b.case.id for b in manifest.bindings}
    if not tasks <= known:
        raise ValueError("scope_experiment_unknown_task")
    families = {c.task.id: c.task.family_id for c in data.cases}
    if any(p.family_id != families[p.task_id] for p in experiment.planned):
        raise ValueError("scope_experiment_family_mismatch")
    result = {}
    for scope in SCOPES:
        selected = {b.case.id for b in manifest.bindings if b.scope == scope} & tasks
        result[scope] = (
            dict(
                case_ids=sorted(selected),
                report=aggregate(experiment, receipts, scored, task_ids=selected).model_dump(mode="json"),
            )
            if selected
            else {"status": "NOT_PLANNED", "planned": 0}
        )
    return dict(
        source_manifest_sha256=digest(experiment),
        scope_manifest_sha256=digest(manifest),
        scopes=result,
        overall_accuracy=None,
    )


def validate_review_plan(data, plan):
    if plan["dataset_sha256"] != digest(data):
        raise ValueError("review_plan_dataset_mismatch")
    proof = plan["owner_request_source"]
    if (
        proof["filename"] != "owner-request-original.txt"
        or hashlib.sha256(proof["text"].encode("utf8")).hexdigest() != proof["sha256"]
    ):
        raise ValueError("review_owner_source_identity_mismatch")
    if set(plan["case_notes"]) != {c.task.id for c in data.cases}:
        raise ValueError("review_plan_case_notes_membership_mismatch")
    ids = [c.task.id for c in data.cases]
    order = [identity for group in plan["priority_groups"] for identity in group["case_ids"]]
    if len(order) != len(ids) or set(order) != set(ids):
        raise ValueError("review_plan_full_unique_membership_required")
    # A family may not be split across priority groups.
    membership = {identity: n for n, g in enumerate(plan["priority_groups"]) for identity in g["case_ids"]}
    families: dict[str, set[int]] = {}
    for case in data.cases:
        groups = families.setdefault(case.task.family_id, set())
        groups.add(membership[case.task.id])
        if len(groups) > 1:
            raise ValueError("review_plan_family_split")
    return order
