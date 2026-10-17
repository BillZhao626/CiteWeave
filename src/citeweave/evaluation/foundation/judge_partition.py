"""Bounded review batches; disjoint unit membership preserves the full denominator."""

import copy

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.hybrid import ReviewPlan


def partition_plan(plan, *, max_labels=16):
    if type(max_labels) is not int or not 1 <= max_labels <= 24:
        raise ValueError("judge_partition_label_bound")
    plan = ReviewPlan.model_validate(plan.model_dump(mode="json"))
    batches = []
    claim_metrics = {
        m: ids
        for m, ids in plan.units.items()
        if m
        in {
            "claim_correctness",
            "context_support",
            "cited_span_support",
            "faithfulness",
            "source_attribution",
            "unsupported_claims",
        }
    }
    other = {m: ids for m, ids in plan.units.items() if m not in claim_metrics}
    groups = []
    # Task/aspect dimensions first; every claim metric shares the same subset.
    pending = {}
    for metric, ids in other.items():
        for start in range(0, len(ids), max_labels):
            chunk = ids[start : start + max_labels]
            if metric in pending or sum(map(len, pending.values())) + len(chunk) > max_labels:
                groups.append(pending)
                pending = {}
            pending[metric] = chunk
    if pending:
        groups.append(pending)
    if len(claim_metrics) > max_labels:
        raise ValueError("judge_partition_label_bound")
    width = max(1, max_labels // max(1, len(claim_metrics)))
    claims = tuple(plan.judge_input.planned_claims)
    for start in range(0, len(claims), width):
        groups.append({m: claims[start : start + width] for m in claim_metrics})
    for units in groups:
        chosen = {i for ids in units.values() for i in ids}
        ji = plan.judge_input.model_dump(mode="json")
        ji["planned_claims"] = {k: v for k, v in ji["planned_claims"].items() if k in chosen}
        ji["planned_aspects"] = {k: v for k, v in ji["planned_aspects"].items() if k in chosen}
        ji["segmentation"] = dict(
            id=plan.judge_input.segmentation.id + "-" + str(len(batches)),
            version="partition-1",
            sha256=digest(dict(claims=ji["planned_claims"], aspects=ji["planned_aspects"])),
        )
        raw = plan.model_dump(mode="json")
        raw.update(version="bounded-1-" + str(len(batches)), judge_input=ji, units=units)
        batches.append(ReviewPlan.model_validate(raw))
    observed = [(m, i) for batch in batches for m, ids in batch.units.items() for i in ids]
    expected = [(m, i) for m, ids in plan.units.items() for i in ids]
    if (
        set(observed) != set(expected)
        or len(observed) != len(expected)
        or len(observed) != len(set(observed))
    ):
        raise ValueError("judge_partition_denominator_mismatch")
    return batches


def bind_batch_output(plan, blind):
    """Constrain metric and unit identities, without supplying verdicts."""
    result = copy.deepcopy(blind)
    result["output_schema"]["properties"]["plan_sha256"]["const"] = digest(plan)
    schema = result["output_schema"]["properties"]["labels"]
    label = copy.deepcopy(result["output_schema"]["$defs"]["ReviewLabel"])
    schema.clear()
    schema.update(type="object", additionalProperties=False, required=list(plan.units), properties={})
    template = {}
    for metric, ids in plan.units.items():
        items = []
        for item_id in ids:
            bound = copy.deepcopy(label)
            bound["properties"]["item_id"] = dict(type="string", const=item_id)
            items.append(bound)
        schema["properties"][metric] = dict(
            type="array", prefixItems=items, items=False, minItems=len(ids), maxItems=len(ids)
        )
        template[metric] = [
            dict(item_id=item_id, verdict="<PASS|FAIL|PENDING|UNCERTAIN>", reference="<brief reason>")
            for item_id in ids
        ]
    result["output_template"] = dict(plan_sha256=digest(plan), labels=template)
    result["output_identity_rule"] = (
        "Return ONLY these metric keys and EXACT item_id values, in this order. "
        "Replace placeholders with your actual verdict/reason. Do not add other metrics, "
        "claim IDs or rubric dimensions. The full output/source remain visible but only this batch is scored."
    )
    return result
