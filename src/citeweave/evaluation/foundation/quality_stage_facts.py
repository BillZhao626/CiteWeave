"""Read-only stage observations over hash-bound actual Trace; never a scorer."""

import json
from collections import Counter
from typing import Literal

from citeweave.evaluation.foundation.contracts import Contract


class QualityStageFacts(Contract):
    revision: Literal["actual-stage-observations-v1"] = "actual-stage-observations-v1"
    batch_id: str
    task_id: str
    has_final_answer: bool
    tool_outcomes: dict[str, int]
    observed_atom_count: int | None
    final_visible_atom_count: int | None
    observed_not_retained_count: int | None
    review_draft_matches_actual_final: bool | None
    finite_checks: tuple[dict, ...]
    supporting_trace_hashes: tuple[str, ...]
    semantic_error_stage: Literal["UNKNOWN_REQUIRES_CLAIM_AND_SOURCE_REVIEW"] = (
        "UNKNOWN_REQUIRES_CLAIM_AND_SOURCE_REVIEW"
    )


def stage_facts(detail):
    """Only explicit native events confer observations; summaries are not traces.

    Repeated labels across separate executions/turns cannot be merged. Counts
    therefore stay UNKNOWN unless the detail contains one unambiguous Agent
    event sequence with exactly matched evidence identities and final selection.
    """
    events = []
    for trace in detail.trace:
        value = json.loads(trace.payload_json)
        if isinstance(value, dict) and isinstance(value.get("kind"), str):
            events.append((value, trace.sha256))
    outcomes: Counter[str] = Counter()
    observed: dict[str, tuple[str, str]] = {}
    working, checks, hashes, drafts = [], [], [], []
    ambiguous = sum(e.get("kind") == "model_request" and e.get("step") == 0 for e, _ in events) > 1
    for event, sha in events:
        kind = event["kind"]
        if kind == "tool_result" and isinstance(event.get("result"), dict):
            result = event["result"]
            outcomes[str(result.get("status", "UNKNOWN"))] += 1
            hashes.append(sha)
            if result.get("status") == "OK":
                for row in result.get("data", {}).get("evidence", []):
                    if (
                        not isinstance(row, dict)
                        or not {"label", "evidence_id", "document_version_id"} <= row.keys()
                    ):
                        ambiguous = True
                        continue
                    identity = (row["evidence_id"], row["document_version_id"])
                    if row["label"] in observed and observed[row["label"]] != identity:
                        ambiguous = True
                    observed[row["label"]] = identity
        elif kind == "evidence_working_set" and isinstance(event.get("visible_labels"), list):
            working.append(event["visible_labels"])
            hashes.append(sha)
        elif kind == "candidate_validation" and isinstance(event.get("assessment"), dict):
            assessment = event["assessment"]
            checks.append(
                dict(
                    revision=assessment.get("revision"),
                    eligible=assessment.get("eligible"),
                    checks=assessment.get("checks", []),
                    semantic_support="NOT_CERTIFIED",
                )
            )
            hashes.append(sha)
        elif kind == "answer_review_draft" and isinstance(event.get("draft"), str):
            drafts.append(event["draft"])
            hashes.append(sha)
    known = bool(observed) and not ambiguous
    selected = set(working[-1]) if working else None
    if selected is not None and not selected <= observed.keys():
        known = False
    return QualityStageFacts(
        batch_id=detail.batch_id,
        task_id=detail.id,
        has_final_answer=bool(detail.actual_answer),
        tool_outcomes=dict(outcomes),
        observed_atom_count=len(observed) if known else None,
        final_visible_atom_count=len(selected) if known and selected is not None else None,
        observed_not_retained_count=len(observed.keys() - selected)
        if known and selected is not None
        else None,
        review_draft_matches_actual_final=(drafts[0] == detail.actual_answer)
        if len(drafts) == 1 and detail.actual_answer is not None
        else None,
        finite_checks=tuple(checks),
        supporting_trace_hashes=tuple(dict.fromkeys(hashes)),
    )
