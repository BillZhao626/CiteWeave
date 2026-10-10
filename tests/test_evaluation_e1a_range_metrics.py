"""AND/OR union coverage, denominator and external semantic label separation."""

from test_evaluation_e1a_evidence import material

from citeweave.evaluation.foundation.metrics import default_registry
from citeweave.evaluation.foundation.range_metrics import RangeMetricInput
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup
from citeweave.evidence import bind_span


def test_union_of_overlapping_spans_and_or_alternatives_not_exact_atom_equality():
    b, r = material()
    block = b.blocks[0]
    spans = tuple(bind_span(block, a, z, block.text[a:z]) for a, z in ((0, 10), (8, len(block.text))))
    b = b.model_copy(update={"spans": spans})
    groups = (SupportGroup(group_id="g", alternatives=[[r], [r]]),)
    payload = RangeMetricInput(
        bindings=(b,),
        workspace_id=b.workspace_id,
        kb_id=b.kb_id,
        groups=groups,
        aspects=(Aspect(aspect_id="a", description="Original", required_groups=["g"]),),
        materialized_span_ids=tuple(str(s.id) for s in spans),
        materialization_complete=True,
        gold_status="VERIFIED",
        gold_ref="synthetic-known-groups",
        trace_ref="original",
        require_ready=False,
    )
    registry = default_registry()
    metric = "source_range_aspect_completeness"
    assert registry.evaluate(metric, "1", payload).value == 1
    assert (
        registry.evaluate(
            metric, "1", payload.model_copy(update={"materialized_span_ids": (str(spans[0].id),)})
        ).value
        == 0
    )
    pending = registry.evaluate(metric, "1", payload.model_copy(update={"gold_status": "PENDING"}))
    assert pending.status == "MISSING" and pending.denominator == 1 and pending.value is None
    assert registry.lookup(metric, "1").__module__.endswith("range_metrics")
