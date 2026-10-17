"""Derived diagnostics over explicit review observations, never a prose classifier.

Observations require separate semantic assessment. This module neither assigns
Human labels nor changes execution state; absence of observations cannot pass.
"""

from typing import Literal

from citeweave.evaluation.foundation.contracts import Contract

Verdict = Literal["PASS", "FAIL", "PENDING", "UNCERTAIN"]


class AnswerQualityObservations(Contract):
    necessary_aspects: dict[str, Verdict]
    conclusion_consistency: Verdict = "PENDING"
    supported_subset_retained: Verdict = "PENDING"
    party_direction: Verdict = "PENDING"
    premise_rule_example_separation: Verdict = "PENDING"
    # An attribution defect is recorded separately; severity needs review.
    supplemental_claims: dict[str, Verdict] = {}
    supplemental_materially_misleading: Verdict = "PENDING"


def diagnose_answer(observations):
    observed = AnswerQualityObservations.model_validate(observations)
    critical = {
        name: getattr(observed, name)
        for name in (
            "conclusion_consistency",
            "supported_subset_retained",
            "party_direction",
            "premise_rule_example_separation",
        )
    }
    failures = [k for k, v in critical.items() if v == "FAIL"]
    aspects = observed.necessary_aspects
    if failures or observed.supplemental_materially_misleading == "FAIL":
        status = "FAIL"
    elif not aspects or any(v in {"PENDING", "UNCERTAIN"} for v in (*aspects.values(), *critical.values())):
        status = "PENDING"
    elif any(v == "FAIL" for v in aspects.values()):
        status = "PARTIAL" if "PASS" in aspects.values() else "FAIL"
    elif observed.supplemental_claims and observed.supplemental_materially_misleading in {
        "PENDING",
        "UNCERTAIN",
    }:
        status = "PENDING"
    else:
        status = "PASS"
    return dict(
        revision="answer-quality-diagnostic-1",
        task_diagnostic=status,
        critical_failures=failures,
        observations=observed.model_dump(mode="json"),
        execution_state_changed=False,
        semantic_inference_performed=False,
        formal_human_approval=False,
    )
