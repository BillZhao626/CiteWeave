"""Necessary-predicate consistency is a diagnostic, not a calibrated score."""

from copy import deepcopy

from citeweave.evaluation.foundation.judge_consistency import diagnose


def metrics(complete="PASS", attribution="PASS"):
    return dict(
        aspect_completeness=dict(labels=[dict(item_id="org", verdict=complete)]),
        source_attribution=dict(labels=[dict(item_id="c1", verdict=attribution)]),
    )


def test_required_organization_cannot_be_missing_in_a_complete_aspect():
    raw = metrics(attribution="FAIL")
    before = deepcopy(raw)
    control = {"org": dict(predicates={"organization": "FAIL"}, required_attribution_claims=["c1"])}
    result = diagnose(raw, control)
    assert len(result["findings"]) == 2 and raw == before
    assert result["original_metrics_unchanged"] and not result["calibrated"]


def test_positive_control_and_unrelated_attribution_failure():
    assert not diagnose(metrics(), {"org": dict(predicates={"organization": "PASS"})})["findings"]
    assert not diagnose(metrics(attribution="FAIL"), {"org": dict(predicates={"organization": "PASS"})})[
        "findings"
    ]


def test_uncertainty_cannot_establish_necessary_predicate_pass():
    result = diagnose(metrics(), {"org": dict(predicates={"organization": "UNCERTAIN"})})
    assert result["findings"][0]["code"] == "necessary_predicate_unresolved_but_aspect_pass"
    assert not diagnose(
        metrics(complete="UNCERTAIN"), {"org": dict(predicates={"organization": "UNCERTAIN"})}
    )["findings"]
