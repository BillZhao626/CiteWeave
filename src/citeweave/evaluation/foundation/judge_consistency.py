"""Derived necessary-predicate diagnostics; never edit or promote Judge scores."""


def diagnose(metrics, necessary_aspects):
    def label(metric, item):
        return next(
            (v["verdict"] for v in metrics.get(metric, {}).get("labels", []) if v["item_id"] == item),
            "MISSING",
        )

    findings = []
    for aspect, control in necessary_aspects.items():
        complete = label("aspect_completeness", aspect)
        predicates = control["predicates"]
        if complete == "PASS" and any(v == "FAIL" for v in predicates.values()):
            findings.append(
                dict(
                    aspect=aspect,
                    code="necessary_predicate_missing_but_aspect_pass",
                    missing=[k for k, v in predicates.items() if v == "FAIL"],
                )
            )
        if complete == "PASS" and any(v in {"UNCERTAIN", "MISSING"} for v in predicates.values()):
            findings.append(dict(aspect=aspect, code="necessary_predicate_unresolved_but_aspect_pass"))
        # An explicit aspect-to-claim mapping is required. An unrelated attribution
        # failure cannot be used to invalidate another aspect's completeness.
        for claim in control.get("required_attribution_claims", []):
            if complete == "PASS" and label("source_attribution", claim) == "FAIL":
                findings.append(
                    dict(aspect=aspect, claim=claim, code="required_attribution_fail_but_aspect_pass")
                )
    return dict(
        revision="judge-necessary-consistency-v1",
        findings=findings,
        diagnostic_status="INCONSISTENT" if findings else "NO_DECLARED_CONTRADICTION",
        original_metrics_unchanged=True,
        calibrated=False,
        human_labels=0,
    )
