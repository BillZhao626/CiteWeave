"""Application binds exact request slots; no inferred repair of model identity."""

import copy
import json

import pytest
from test_evaluation_core_v1 import review_plan

from citeweave.evaluation.foundation.contracts import ArtifactRef, digest
from citeweave.evaluation.foundation.hybrid import JudgeIdentity
from citeweave.evaluation.foundation.judge_slots import SlotJudgeProviderAdapter, scoring_slots


def adapter(plan, origin="SYNTHETIC_PROVIDER_FREE"):
    return SlotJudgeProviderAdapter(
        JudgeIdentity(
            id="authored-slot-control",
            version="slots-1",
            provider="offline",
            model="authored",
            prompt=plan.judge_input.prompt,
            rubric=plan.judge_input.rubric,
            origin=origin,
        )
    )


def payload(plan):
    return dict(
        slots={
            key: dict(verdict="FAIL" if n % 2 else "PASS", reference=f"Authored observation {n}")
            for n, key in enumerate(scoring_slots(plan))
        }
    )


def test_reordered_object_preserves_every_metric_unit_verdict_and_raw_identity():
    plan = review_plan()
    before = digest(plan)
    value = payload(plan)
    value["slots"] = dict(reversed(list(value["slots"].items())))
    raw = json.dumps(value)
    result = adapter(plan).grade(plan, raw)
    assert result.status == "SCORED" and result.raw_sha256 == digest(raw)
    assert digest(plan) == before
    for key, (metric, unit) in scoring_slots(plan).items():
        labels = {label.item_id: label for label in result.assessment.metrics[metric].labels}
        assert labels[unit].verdict == value["slots"][key]["verdict"]
        assert labels[unit].reference == value["slots"][key]["reference"]


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "extra",
        "metric",
        "identity",
        "invalid_verdict",
        "empty_reason",
        "fence",
        "duplicate",
        "nonfinite",
    ],
)
def test_invalid_or_cross_batch_output_never_creates_assessment(mutation):
    plan = review_plan()
    value = payload(plan)
    key = next(iter(value["slots"]))
    if mutation == "missing":
        del value["slots"][key]
    elif mutation == "extra":
        value["slots"]["invented"] = value["slots"][key]
    elif mutation == "metric":
        value["labels"] = value.pop("slots")
    elif mutation == "identity":
        value["slots"]["s_" + "0" * 64] = value["slots"].pop(key)
    elif mutation == "invalid_verdict":
        value["slots"][key]["verdict"] = "APPROVED"
    elif mutation == "empty_reason":
        value["slots"][key]["reference"] = ""
    raw = json.dumps(value)
    if mutation == "fence":
        raw = "```json\n" + raw + "\n```"
    elif mutation == "duplicate":
        raw = raw.replace('"slots": {', '"slots": {}, "slots": {', 1)
    elif mutation == "nonfinite":
        raw = raw.replace('"PASS"', "NaN", 1)
    result = adapter(plan).grade(plan, raw)
    assert result.status == "INVALID" and result.assessment is None


def test_same_units_in_different_plan_cannot_cross_bind():
    plan = review_plan()
    other = plan.model_copy(update=dict(version="different-request"))
    assert plan.units == other.units
    assert set(scoring_slots(plan)).isdisjoint(scoring_slots(other))
    assert adapter(other).grade(other, json.dumps(payload(plan))).status == "INVALID"


def test_authorized_provider_still_needs_accounting():
    plan = review_plan()
    raw = json.dumps(payload(plan))
    with pytest.raises(ValueError, match="accounting_required"):
        adapter(plan, "IMPORTED_AUTHORIZED_RESULT").grade(plan, raw)
    result = adapter(plan, "IMPORTED_AUTHORIZED_RESULT").grade(
        plan, raw, accounting=ArtifactRef(id="actual-receipt", version="1", sha256="1" * 64)
    )
    assert result.status == "SCORED"
    assert not copy.deepcopy(result).assessment.metrics == {}
