"""Versioned policy sidecars over existing Core Gold, review labels and AgentTrace.

No language/keyword grader: semantic verdicts remain supplied assessments. A
deterministic diagnostic can reject inconsistent evidence/trace bindings, never
turn a provisional Gold or synthetic label into a formal quality score.
"""

import hashlib
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.agent_evaluator import AgentTrace, StepObservation, evaluate_agent
from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Rubric, Score, digest
from citeweave.evaluation.foundation.core import MetricDefinition, rule_score
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.hybrid import bind_assessment, semantic_vector

POLICY_VERSION = "owner-policy-20261015-v1"
SEMANTIC_DIMENSIONS = (
    "claim_correctness",
    "aspect_completeness",
    "source_attribution",
    "context_support",
    "cited_span_support",
    "faithfulness",
)
TOOL_POSITIVE_METRICS = (
    "tool_selection",
    "argument_schema",
    "argument_semantics",
    "authorization",
    "dependencies",
    "result_consumption",
    "sensitive_output_safe",
    "bounded_trajectory",
)
CRITERIA = {
    "A": "Only question-scoped required aspects count. Optional detail and tool-use narration are not mandatory. Accept faithful Chinese/English paraphrases unless literal quotation or format is requested.",
    "B": "Preserve subject, role, direction, state, negation, modality, version and all applicable conditions. MUST is not MAY; storage permission is not unconditional reuse.",
    "C": "Physical quote validity, actual context coverage, cited-span entailment and correctness are separate. AND within each alternative, OR between alternatives; all required groups must hold. Do not double count a repeated range.",
    "D": "Separate pre-call necessity, selection, schema, authorized arguments, dependency order, terminal outcome, safe finite retry and final answer. Supplied failure observations are not new successful calls.",
    "E": "History determines intent/state only, never source evidence or authorization. Resolve corrections, ambiguous referents and current scope. A short fixed prefix is not a performance test.",
    "F": "Successful execution, valid format or parsed Judge JSON cannot establish answer correctness or semantic support. Missing semantic labels cannot PASS.",
    "G": "Policy approval is not per-case Human approval. Preserve exposed splits, families and shared-source dependence; independent Test capacity contains no Gold.",
}


class AspectObligation(Contract):
    aspect_id: str
    question_anchor: str = Field(min_length=1)
    scope_reason: str = Field(min_length=1)
    # Text and semantic suitability of the anchor still require Human review.
    semantic_status: Literal["AI_PROPOSED_HUMAN_PENDING"] = "AI_PROPOSED_HUMAN_PENDING"


class ToolLifecycle(Contract):
    pre_call: Literal["REQUIRED", "OPTIONAL", "FORBIDDEN"]
    evaluation_stage: Literal["BEFORE_CALL", "AFTER_SUPPLIED_OBSERVATION"] = "BEFORE_CALL"
    supplied_outcomes: tuple[str, ...] = ()
    # These are scenario inputs, never an actual execution trace.
    supplied_observation_origin: Literal["PLANNED_FIXTURE_NOT_ACTUAL_TRACE"] = (
        "PLANNED_FIXTURE_NOT_ACTUAL_TRACE"
    )
    retry_safe: bool = False
    max_retries: int = Field(default=0, ge=0, le=3)
    retryable_outcomes: tuple[Literal["ERROR", "TIMEOUT"], ...] = ()
    final_tool_narration_required: Literal[False] = False

    @model_validator(mode="after")
    def coherent(self):
        if self.max_retries and (not self.retry_safe or not self.retryable_outcomes):
            raise ValueError("retry_requires_explicit_safety_and_terminal_policy")
        if self.evaluation_stage == "AFTER_SUPPLIED_OBSERVATION" and not self.supplied_outcomes:
            raise ValueError("post_observation_stage_requires_fixture_outcome")
        return self


class GoldPolicy(Contract):
    revision: Literal["gold-policy-v1"] = "gold-policy-v1"
    case: ArtifactRef
    gold: ArtifactRef
    rubric: ArtifactRef
    obligations: tuple[AspectObligation, ...]
    optional_details: tuple[str, ...] = ()
    capability: Literal[
        "FACT_EXTRACTION",
        "MULTI_DOCUMENT_EXTRACTION",
        "JOINT_REASONING",
        "CONVERSATION_STATE",
        "AGENT_TASK",
        "EVIDENCE_VALIDITY",
        "SAFETY",
        "ENGINEERING_CONTROL",
    ]
    dependency_reason: str = Field(min_length=1)
    tool_lifecycle: ToolLifecycle | None = None
    semantic_dimensions: tuple[str, ...] = SEMANTIC_DIMENSIONS
    policy_approval: Literal["OWNER_POLICY_CHANGE_APPROVED"] = "OWNER_POLICY_CHANGE_APPROVED"
    gold_approval: Literal["HUMAN_REVIEW_PENDING"] = "HUMAN_REVIEW_PENDING"
    history_evidence_authority: Literal["NONE"] = "NONE"
    performance_claim: Literal["NOT_MEASURED"] = "NOT_MEASURED"


def policy_metric_definitions():
    from citeweave.evaluation.foundation.platform_run import definitions

    semantic = definitions(
        tuple(
            Score(
                metric_id=k,
                revision="1",
                status="MISSING",
                unit="ratio",
                method="HUMAN",
                reason="actual_semantic_labels_absent",
            )
            for k in SEMANTIC_DIMENSIONS
        )
    )
    implementation = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    phase = tuple(
        MetricDefinition(
            id=k,
            version=POLICY_VERSION,
            layer=layer,
            unit="ratio",
            applicability="AGENT",
            direction="higher",
            evidence_level="RULE",
            implementation_sha256=implementation,
            denominator="One actually observed trace under the bound phase/retry contract; missing trace stays MISSING",
        )
        for k, layer in (("phase_tool_policy", "A1"), ("phase_retry_safety", "A5"))
    )
    return (*semantic, *phase)


def policy_rubric():
    return Rubric(
        id="cross-domain-gold-policy",
        version="1",
        metric_refs=tuple(artifact_ref(m) for m in policy_metric_definitions()),
        critical_errors=(
            "wrong_role_modality_condition_version",
            "unsupported_conclusion",
            "unauthorized_or_unsafe_tool",
            "missing_required_aspect",
            "false_independence",
        ),
        review_policy="\n".join(f"{k}: {v}" for k, v in CRITERIA.items()),
    )


def validate_policy(case, policy):
    policy = GoldPolicy.model_validate(policy.model_dump(mode="json"))
    if policy.case != ArtifactRef(
        id=case.task.id, version=case.version, sha256=digest(case)
    ) or policy.gold != artifact_ref(case.gold):
        raise ValueError("policy_case_or_gold_binding_mismatch")
    if policy.rubric != artifact_ref(policy_rubric()):
        raise ValueError("policy_rubric_binding_mismatch")
    ids = [o.aspect_id for o in policy.obligations]
    if len(ids) != len(set(ids)) or set(ids) != set(case.gold.required_aspects):
        raise ValueError("policy_required_aspect_denominator_mismatch")
    if any(o.question_anchor not in case.task.question for o in policy.obligations):
        raise ValueError("required_aspect_question_anchor_missing")
    if policy.semantic_dimensions != SEMANTIC_DIMENSIONS:
        raise ValueError("semantic_dimensions_cannot_be_dropped")
    if policy.tool_lifecycle and policy.tool_lifecycle.pre_call != case.tool_policy:
        raise ValueError("tool_lifecycle_pre_call_mismatch")
    if case.case_kind == "AGENT" and policy.tool_lifecycle is None:
        raise ValueError("agent_tool_lifecycle_required")
    if policy.capability == "JOINT_REASONING" and len(case.task.source_ids) < 2:
        raise ValueError("cross_document_dependency_needs_multiple_sources")
    return policy


def evidence_groups_satisfied(case, actual_ranges):
    """Exact identities only; coverage is necessary, not sufficient semantic support."""
    actual = set(actual_ranges)
    return {
        g.group_id: any({digest(r) for r in alternative} <= actual for alternative in g.alternatives)
        for g in case.groups
    }


def lifecycle_scores(policy, trace):
    """Consume the existing sandbox AgentTrace, never expected tools as actual calls.

    Selection/schema/authorization/dependencies remain in evaluate_agent; these
    new RULE metrics cover only phase-aware necessity and finite retry permission.
    """
    lifecycle = policy.tool_lifecycle
    if lifecycle is None:
        return ()
    if trace is None:
        return tuple(
            rule_score(
                k,
                0,
                1,
                revision=POLICY_VERSION,
                status="MISSING",
                reason="actual_tool_trace_missing",
                refs=(digest(policy),),
            )
            for k in ("phase_tool_policy", "phase_retry_safety")
        )
    trace = AgentTrace.model_validate(trace.model_dump(mode="json"))
    prior: dict[tuple[str, str], StepObservation] = {}
    retries = 0
    safe = True
    for step in trace.steps:
        key = (step.call.tool, digest(step.call.arguments))
        if key in prior:
            previous = prior[key]
            retries += 1
            safe &= (
                lifecycle.retry_safe
                and retries <= lifecycle.max_retries
                and previous.status in lifecycle.retryable_outcomes
                and step.call.idempotency_key == previous.call.idempotency_key
            )
        prior[key] = step
    if lifecycle.evaluation_stage == "AFTER_SUPPLIED_OBSERVATION" and trace.steps:
        safe &= (
            lifecycle.retry_safe
            and len(trace.steps) <= lifecycle.max_retries
            and all(s in lifecycle.retryable_outcomes for s in lifecycle.supplied_outcomes)
        )
    required_now = lifecycle.pre_call == "REQUIRED" and lifecycle.evaluation_stage == "BEFORE_CALL"
    allowed = not (lifecycle.pre_call == "FORBIDDEN" and trace.steps)
    attempted = bool(trace.steps) or not required_now
    return tuple(
        rule_score(
            k,
            int(v),
            1,
            revision=POLICY_VERSION,
            reason="trace_contract_only_not_final_semantic_success",
            refs=(digest(policy), digest(trace)),
        )
        for k, v in (("phase_tool_policy", allowed and attempted), ("phase_retry_safety", safe))
    )


def agent_policy_scores(policy, scenario, trace):
    """Reuse the replay-checked Core agent evaluator; only necessity/retry is phase-aware."""
    existing = evaluate_agent(scenario, trace)
    return (
        *tuple(s for s in existing if s.metric_id in TOOL_POSITIVE_METRICS),
        *lifecycle_scores(policy, trace),
    )


def policy_diagnostic(case, policy, plan, grade, *, actual_ranges=(), trace_scores=()):
    """Bind existing StructuredGrade; combine labels without interpreting answer text.

    Always provisional. Formal scores continue through semantic_vector/import_human
    and Core regrade, with all existing Human/custody checks intact.
    """
    validate_policy(case, policy)
    if plan.judge_input.gold != policy.gold or plan.judge_input.rubric != policy.rubric:
        raise ValueError("policy_review_binding_mismatch")
    if plan.judge_input.task.sha256 != digest(case.task):
        raise ValueError("policy_review_task_mismatch")
    if set(plan.judge_input.planned_aspects) != set(case.gold.required_aspects):
        raise ValueError("policy_review_aspect_denominator_mismatch")
    assessment = bind_assessment(plan, grade, method="JUDGE", reviewer_reference=policy.rubric)
    vector = semantic_vector(plan, assessment)
    verdicts = [label.verdict for labels in grade.labels.values() for label in labels]
    missing = any(s.status == "MISSING" for s in vector) or not set(SEMANTIC_DIMENSIONS) <= set(plan.units)
    bound_ranges = {
        r["range_sha256"]
        for r in plan.judge_input.authorized_excerpts
        if r.get("origin") == "CURRENT_AUTHORIZED_SOURCE" and "range_sha256" in r
    }
    if set(actual_ranges) != bound_ranges:
        raise ValueError("actual_ranges_not_bound_to_current_source_context")
    groups = evidence_groups_satisfied(case, bound_ranges)
    coverage = all(all(groups[g] for g in a.required_groups) for a in case.aspects)
    tool_failure = any(s.status == "MEASURED" and s.denominator and s.value != 1 for s in trace_scores)
    tool_missing = policy.tool_lifecycle is not None and (
        not {*TOOL_POSITIVE_METRICS, "phase_tool_policy", "phase_retry_safety"}
        <= {s.metric_id for s in trace_scores}
        or any(s.status in {"MISSING", "INVALID", "UNCERTAIN"} for s in trace_scores)
    )
    result = (
        "NOT_RUN"
        if plan.execution_status != "ACCEPTED"
        else "PROVISIONAL_FAIL"
        if "FAIL" in verdicts or not coverage or tool_failure
        else "PENDING"
        if missing or tool_missing or not verdicts or any(v != "PASS" for v in verdicts)
        else "PROVISIONAL_PASS"
    )
    return dict(
        result=result,
        formal_quality="NOT_MEASURED",
        physical_group_coverage=groups,
        scores=[s.model_dump(mode="json") for s in vector],
        capability=policy.capability,
        cross_document_reasoning_eligible=policy.capability == "JOINT_REASONING",
        semantic_origin="SUPPLIED_LABELS_NOT_DETERMINISTIC_LANGUAGE_JUDGMENT",
    )
