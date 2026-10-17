"""Application-owned scoring identity; the model supplies semantic observations.

Each opaque key commits to the entire exact plan, metric and unit. No array
position matching, inferred identity repair, or historical output conversion.
The original strict StructuredGrade binder remains the final import boundary.
"""

from typing import Literal

from pydantic import Field, ValidationError

from citeweave.evaluation.foundation.contracts import Contract, digest
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.hybrid import (
    JudgeProviderAdapter,
    JudgeResult,
    ReviewPlan,
    StructuredGrade,
    bind_assessment,
    blind_judge_request,
    strict_review_json,
)


class SlotObservation(Contract):
    verdict: Literal["PASS", "FAIL", "PENDING", "UNCERTAIN"]
    reference: str = Field(min_length=1)


class SlotGrade(Contract):
    slots: dict[str, SlotObservation]


def scoring_slots(plan):
    plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
    identity = digest(plan)
    return {
        "s_" + digest(dict(plan=identity, metric=metric, unit=unit)): (metric, unit)
        for metric, units in plan.units.items()
        for unit in units
    }


def slot_judge_request(plan, rubric, *, prompt_text):
    blind = blind_judge_request(plan, rubric, prompt_text=prompt_text)
    slots = scoring_slots(plan)
    schema = SlotGrade.model_json_schema()
    schema["properties"]["slots"] = dict(
        type="object",
        additionalProperties=False,
        required=list(slots),
        properties={key: {"$ref": "#/$defs/SlotObservation"} for key in slots},
    )
    blind.update(
        output_schema=schema,
        scoring_slots={key: dict(metric=metric, unit=unit) for key, (metric, unit) in slots.items()},
        output_identity_rule=(
            'Return ONLY {"slots":{slot_key:{"verdict":...,"reference":...},...}}. '
            "Copy every opaque scoring_slots key exactly once. No plan hash, metric names, "
            "unit IDs, arrays, extra keys or Markdown in the output. The application binds identity. "
            "Judge every declared slot using its metric and unit; do not infer any Human approval."
        ),
    )
    return blind


class SlotJudgeProviderAdapter(JudgeProviderAdapter):
    def grade(self, plan, raw, *, accounting=None):
        plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
        if self.identity.rubric != plan.judge_input.rubric or self.identity.prompt != plan.judge_input.prompt:
            raise ValueError("judge_identity_mismatch")
        if self.identity.origin == "IMPORTED_AUTHORIZED_RESULT" and accounting is None:
            raise ValueError("judge_execution_accounting_required")
        assessment, reason = None, "invalid_slot_judge_output"
        if len(raw.encode()) > 65536:
            reason = "judge_output_limit"
        else:
            try:
                observations = SlotGrade.model_validate_json(strict_review_json(raw))
                slots = scoring_slots(plan)
                if set(observations.slots) != set(slots):
                    raise ValueError("judge_slot_membership_mismatch")
                labels = {metric: [] for metric in plan.units}
                for key, (metric, unit) in slots.items():
                    labels[metric].append(dict(item_id=unit, **observations.slots[key].model_dump()))
                grade = StructuredGrade(plan_sha256=digest(plan), labels=labels)
                assessment = bind_assessment(
                    plan, grade, method="JUDGE", reviewer_reference=artifact_ref(self.identity)
                )
                reason = None
            except (ValidationError, ValueError):
                pass
        return JudgeResult(
            id=plan.id + "-judge",
            version=self.identity.version,
            judge=self.identity,
            plan=artifact_ref(plan),
            status="SCORED" if assessment is not None else "INVALID",
            assessment=assessment,
            raw_sha256=digest(raw),
            reason=reason,
            accounting=accounting,
        )
