"""Discriminating counterexamples for the new, independently versioned E0 metrics."""

import pytest
from pydantic import ValidationError

from citeweave.evaluation.foundation.attribution import (
    AttributionFinding,
    AttributionReport,
    Observation,
    attribute_stage_funnel,
)
from citeweave.evaluation.foundation.metrics import (
    CitationCheck,
    EvidenceKey,
    EvidenceMetricInput,
    EvidenceObservation,
    MetricRegistry,
    PhysicalCitationInput,
    RequiredAspect,
    ReviewLabel,
    ReviewMetricInput,
    SourceAttributionClaim,
    SourceAttributionInput,
    SourceBinding,
    StageComparisonInput,
    StageEdge,
    StageEvidence,
    StageFunnelInput,
    default_registry,
    evidence_pack_sufficiency,
    necessary_evidence_recall,
    physical_citation_validity,
    ranking_compatibility,
    reviewed_metric,
    source_attribution_error,
    stage_funnel,
)
from citeweave.evaluation.metrics import ranking_metrics


def key(span="s1", *, source="service-a", version="v1"):
    return EvidenceKey(source_id=source, document_version_id=version, span_id=span, start=0, end=10)


def atom(identity):
    return EvidenceObservation(identity=identity, physical_valid=True, authorized=True)


def evidence_input(materialized, *, alternatives=None, gold_status="VERIFIED"):
    return EvidenceMetricInput(
        required_aspects=(
            RequiredAspect(
                aspect_id="limits-and-exception", alternatives=alternatives or ((key(), key("s2")),)
            ),
        ),
        materialized=tuple(atom(i) for i in materialized),
        gold_status=gold_status,
        gold_ref="gold-reviewed-v1",
        trace_ref="trace-1",
    )


def review_input(*labels, method="HUMAN", calibration_ref=None):
    return ReviewMetricInput(
        planned_item_ids=("claim-1", "claim-2"),
        labels=tuple(ReviewLabel(item_id=i, verdict=v, reference=f"review-{i}") for i, v in labels),
        method=method,
        rubric_id="rubric-1",
        rubric_revision="1",
        calibration_ref=calibration_ref,
    )


def test_deleting_necessary_evidence_never_reports_complete_coverage():
    full = evidence_input((key(), key("s2")))
    deleted = evidence_input((key(),))
    assert necessary_evidence_recall(full).value == 1
    assert necessary_evidence_recall(deleted).value == 0
    assert evidence_pack_sufficiency(deleted).value == 0


def test_complete_alternative_group_required_not_a_union_hit():
    alternatives = ((key(), key("s2")), (key("s3"), key("s4")))
    mixed_partial = evidence_input((key(), key("s3")), alternatives=alternatives)
    complete_alternative = evidence_input((key("s3"), key("s4")), alternatives=alternatives)
    assert necessary_evidence_recall(mixed_partial).value == 0
    assert necessary_evidence_recall(complete_alternative).value == 1


@pytest.mark.parametrize("changed", [key(version="v2"), key(source="service-b"), key(span="s-other")])
def test_exact_source_version_span_identity_cannot_be_substituted(changed):
    result = necessary_evidence_recall(evidence_input((changed,), alternatives=((key(),),)))
    assert result.value == 0


def test_same_span_id_with_different_offsets_does_not_match():
    changed = key().model_copy(update={"end": 11})
    assert necessary_evidence_recall(evidence_input((changed,), alternatives=((key(),),))).value == 0


@pytest.mark.parametrize("flag", ["authorized", "physical_valid"])
def test_invalid_materialized_evidence_blocks_coverage_scoring(flag):
    payload = evidence_input((key(), key("s2")))
    bad = payload.materialized[0].model_copy(update={flag: False})
    result = necessary_evidence_recall(payload.model_copy(update={"materialized": (bad,)}))
    assert result.status == "INVALID"
    assert result.value is None


@pytest.mark.parametrize("gold_status, expected", [("PENDING", "MISSING"), ("UNCERTAIN", "UNCERTAIN")])
def test_unreviewed_gold_never_becomes_complete(gold_status, expected):
    result = evidence_pack_sufficiency(evidence_input((key(), key("s2")), gold_status=gold_status))
    assert result.status == expected
    assert result.value is None


def test_physically_valid_citation_does_not_credit_semantic_support():
    physical = physical_citation_validity(
        PhysicalCitationInput(
            citations=(
                CitationCheck(citation_id="c1", physical_valid=True, authorized=True, reference="resolve-1"),
            )
        )
    )
    semantic = reviewed_metric(
        "claim_semantic_support",
        review_input(("claim-1", "FAIL"), ("claim-2", "FAIL")),
    )
    assert physical.value == 1
    assert semantic.value == 0
    assert semantic.method == "HUMAN"


def test_swapped_source_entity_is_detected_despite_physically_valid_source():
    expected = SourceBinding(source_id="service-a", document_version_id="v1")
    swapped = SourceBinding(source_id="service-b", document_version_id="v1")
    payload = SourceAttributionInput(
        planned_claim_ids=("claim-1",),
        claims=(
            SourceAttributionClaim(
                claim_id="claim-1",
                expected_sources=(expected,),
                attributed_source=swapped,
                reference="gold-entity-1",
            ),
        ),
        gold_ref="source-gold-reviewed-v1",
        gold_status="VERIFIED",
    )
    physical = physical_citation_validity(
        PhysicalCitationInput(
            citations=(
                CitationCheck(
                    citation_id="source-b-citation",
                    physical_valid=True,
                    authorized=True,
                    reference="resolver-b",
                ),
            )
        )
    )
    assert physical.value == 1
    assert source_attribution_error(payload).value == 1
    repaired = payload.claims[0].model_copy(update={"attributed_source": expected})
    assert source_attribution_error(payload.model_copy(update={"claims": (repaired,)})).value == 0


def test_unknown_source_attribution_keeps_planned_claim_denominator():
    result = source_attribution_error(
        SourceAttributionInput(
            planned_claim_ids=("claim-1",), claims=(), gold_ref="gold", gold_status="VERIFIED"
        )
    )
    assert result.status == "MISSING"
    assert result.denominator == 1
    assert result.value is None


def test_incomplete_judge_labels_cannot_default_to_pass():
    result = reviewed_metric(
        "assertion_correctness",
        review_input(("claim-1", "PASS"), method="JUDGE", calibration_ref="calibration-1"),
    )
    assert result.status == "MISSING"
    assert result.denominator == 2
    assert result.numerator is None
    assert result.value is None


def test_missing_judge_field_is_rejected_before_scoring():
    with pytest.raises(ValidationError):
        ReviewLabel.model_validate({"item_id": "claim-1", "reference": "review-1"})


@pytest.mark.parametrize("verdict, expected", [("PENDING", "MISSING"), ("UNCERTAIN", "UNCERTAIN")])
def test_incomplete_or_uncertain_review_never_passes(verdict, expected):
    result = reviewed_metric("answer_completeness", review_input(("claim-1", "PASS"), ("claim-2", verdict)))
    assert result.status == expected
    assert result.denominator == 2
    assert result.value is None


def test_uncalibrated_judge_is_uncertain_even_with_full_labels():
    result = reviewed_metric(
        "claim_semantic_support", review_input(("claim-1", "PASS"), ("claim-2", "PASS"), method="JUDGE")
    )
    assert result.status == "UNCERTAIN"
    assert result.value is None


def test_applicability_exclusion_must_be_frozen_not_invented_by_review():
    with pytest.raises(ValidationError):
        review_input(("unknown-claim", "PASS"))
    result = reviewed_metric(
        "answer_completeness",
        ReviewMetricInput(
            planned_item_ids=("claim-1",),
            not_applicable_item_ids=("claim-1",),
            labels=(),
            method="HUMAN",
            rubric_id="rubric-1",
            rubric_revision="1",
        ),
    )
    assert result.status == "N/A"
    assert result.denominator == 0
    assert result.value is None


def funnel(*, pack_evidence=(key(),), expansion=False):
    return StageFunnelInput(
        required_aspects=(RequiredAspect(aspect_id="aspect-1", alternatives=((key(),),)),),
        stages=(
            StageEvidence(stage="dense", materialized=(atom(key()),)),
            StageEvidence(stage="bm25", materialized=(atom(key("s2")),)),
            StageEvidence(stage="union", materialized=(atom(key()), atom(key("s2")))),
            StageEvidence(stage="rrf", materialized=(atom(key()),)),
            StageEvidence(stage="pack", materialized=tuple(atom(i) for i in pack_evidence)),
        ),
        edges=(
            StageEdge(upstream="dense", downstream="union", relationship="BRANCH_MERGE"),
            StageEdge(upstream="bm25", downstream="union", relationship="BRANCH_MERGE"),
            StageEdge(upstream="union", downstream="rrf", relationship="FILTER"),
            StageEdge(upstream="rrf", downstream="pack", relationship="EXPANSION" if expansion else "FILTER"),
        ),
        gold_ref="gold-1",
        gold_status="VERIFIED",
        trace_ref="trace-1",
    )


def test_dense_and_bm25_are_independent_branches_not_a_sequential_loss():
    report = stage_funnel(funnel())
    assert report.stages["dense"].value == 1
    assert report.stages["bm25"].value == 0
    assert all((e.upstream, e.downstream) != ("dense", "bm25") for e in report.edges)
    assert report.edges[0].retained.value == 1
    assert report.edges[0].added_count == 1


def test_undeclared_additions_in_filtered_stage_invalidate_retention():
    report = stage_funnel(funnel(pack_evidence=(key(), key("parent"))))
    pack_edge = report.edges[-1]
    assert pack_edge.retained.status == "INVALID"
    assert pack_edge.added_count == 1


def test_parent_expansion_is_reported_as_addition_separately():
    report = stage_funnel(funnel(pack_evidence=(key(), key("parent")), expansion=True))
    assert report.edges[-1].retained.value == 1
    assert report.edges[-1].added_count == 1
    assert report.edges[-1].lost_count == 0


def test_missing_stage_trace_stays_missing_not_zero_recall():
    payload = funnel()
    missing = payload.stages[-1].model_copy(update={"complete": False, "materialized": ()})
    report = stage_funnel(payload.model_copy(update={"stages": (*payload.stages[:-1], missing)}))
    assert report.stages["pack"].status == "MISSING"
    assert report.edges[-1].retained.value is None


def test_stage_loss_observation_does_not_prove_generation_root_cause():
    report = attribute_stage_funnel(stage_funnel(funnel(pack_evidence=())))
    assert report.findings
    assert any(f.category == "STAGE_LOSS" and f.status == "OBSERVED" for f in report.findings)
    assert all(not f.causal for f in report.findings)
    assert all(f.category != "GENERATION_ERROR" for f in report.findings)


def test_confirmed_causal_finding_requires_counterfactual_and_manual_review():
    with pytest.raises(ValidationError):
        AttributionFinding(
            finding_id="f1",
            stage="generation",
            category="GENERATION_ERROR",
            severity="MAJOR",
            status="CONFIRMED",
            causal=True,
            observation_ids=("o1",),
            rationale="answer wrong",
        )


def test_multiple_causes_and_unknown_are_preserved_with_linked_observations():
    observation = Observation(
        observation_id="o1", stage="pack", predicate="required_group_missing", evidence_refs=("trace-1",)
    )
    findings = (
        AttributionFinding(
            finding_id="f1",
            stage="pack",
            category="STAGE_LOSS",
            severity="MAJOR",
            status="OBSERVED",
            observation_ids=("o1",),
            rationale="stage dropped evidence",
        ),
        AttributionFinding(
            finding_id="f2",
            stage="generation",
            category="GENERATION_ERROR",
            severity="MAJOR",
            status="SUSPECTED",
            causal=True,
            observation_ids=("o1",),
            rationale="requires controlled counterfactual",
        ),
        AttributionFinding(
            finding_id="f3",
            stage="unknown",
            category="UNKNOWN",
            severity="UNKNOWN",
            status="UNKNOWN",
            rationale="no semantic review",
        ),
    )
    report = AttributionReport(observations=(observation,), findings=findings)
    assert len(report.findings) == 3
    assert {f.status for f in report.findings} == {"OBSERVED", "SUSPECTED", "UNKNOWN"}
    with pytest.raises(ValidationError):
        AttributionReport(observations=(), findings=(findings[0],))


def test_registry_has_explicit_version_and_rejects_silent_replacement():
    registry = default_registry()
    result = registry.evaluate("necessary_evidence_recall", "1", evidence_input((key(),)))
    assert result.metric_id == "necessary_evidence_recall"
    assert result.revision == "1"
    with pytest.raises(KeyError):
        registry.evaluate("necessary_evidence_recall", "historical", evidence_input((key(),)))
    with pytest.raises(ValueError, match="already_registered"):
        registry.register("necessary_evidence_recall", "1", necessary_evidence_recall)
    assert isinstance(registry, MetricRegistry)
    assert registry.lookup("necessary_evidence_recall", "1") is necessary_evidence_recall
    edge_score = registry.evaluate(
        "stage_atom_retention", "1", StageComparisonInput(funnel=funnel(), upstream="union", downstream="rrf")
    )
    assert edge_score.value == 0.5


@pytest.mark.parametrize(
    "ranking,relevant,k", [(["b", "a", "a", "c"], {"a", "c"}, 3), ([], set(), 1), (["x"], {"a"}, 1)]
)
def test_old_ranking_metric_definition_preserved_exactly(ranking, relevant, k):
    assert ranking_compatibility(ranking, relevant, k) == ranking_metrics(ranking, relevant, k)


def test_no_empty_alternative_vacuously_covers_aspect():
    with pytest.raises(ValidationError):
        RequiredAspect(aspect_id="missing-gold", alternatives=((),))


def test_gold_verification_status_cannot_default_to_verified():
    with pytest.raises(ValidationError):
        EvidenceMetricInput.model_validate(
            {"required_aspects": [], "materialized": [], "gold_ref": "gold", "trace_ref": "trace"}
        )


def test_truthy_provider_strings_cannot_stand_in_for_validation():
    with pytest.raises(ValidationError):
        EvidenceObservation(identity=key(), physical_valid="false", authorized=True)


def test_complete_support_of_one_aspect_does_not_hide_another_missing_aspect():
    payload = evidence_input((key(),), alternatives=((key(),),))
    other = RequiredAspect(aspect_id="exception", alternatives=((key("exception"),),))
    partial = payload.model_copy(update={"required_aspects": (*payload.required_aspects, other)})
    assert necessary_evidence_recall(partial).value == 0.5
    assert evidence_pack_sufficiency(partial).value == 0


def test_incorrect_refusal_and_overanswer_are_error_rates_not_quality_pass_rates():
    decisions = review_input(("claim-1", "FAIL"), ("claim-2", "PASS"))
    assert reviewed_metric("incorrect_refusal", decisions).numerator == 1
    assert reviewed_metric("overanswer", decisions).value == 0.5


def test_uncited_output_does_not_vacuously_pass_physical_validation():
    score = physical_citation_validity(PhysicalCitationInput(citations=()))
    assert score.status == "N/A"
    assert score.value is None


def test_an_observation_cannot_be_promoted_to_a_cause_by_a_flag():
    with pytest.raises(ValidationError, match="direct_observation_is_not_causal_confirmation"):
        AttributionFinding(
            finding_id="f1",
            stage="generation",
            category="GENERATION_ERROR",
            severity="MAJOR",
            status="OBSERVED",
            causal=True,
            observation_ids=("o1",),
            rationale="bad final output",
        )


def test_confirmed_findings_preserve_review_and_counterfactual_identity():
    finding = AttributionFinding(
        finding_id="f1",
        stage="pack",
        category="STAGE_LOSS",
        severity="MAJOR",
        status="CONFIRMED",
        causal=True,
        observation_ids=("o1",),
        counterfactual_refs=("paired-counterfactual-1",),
        manual_review_refs=("blind-review-1",),
        rationale="Reviewed controlled causal evidence; scope is this experiment.",
    )
    assert finding.counterfactual_refs == ("paired-counterfactual-1",)
    assert finding.manual_review_refs == ("blind-review-1",)
