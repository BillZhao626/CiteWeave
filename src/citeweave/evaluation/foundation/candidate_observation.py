"""Replay the finite candidate check separately from the original native trace."""

import copy

from citeweave.agent_contract import AgentView
from citeweave.agent_tools import excerpt
from citeweave.answering import validate_citations
from citeweave.candidate_validation import CandidateAssessment, assess_candidate
from citeweave.schemas import Citation


def verify_candidate_trace(raw, native_verifier):
    view = AgentView.model_validate(raw)
    events = [e for e in view.trace if e["kind"] == "candidate_validation"]
    if len(events) != 1:
        raise ValueError("candidate_trace_membership")
    event = events[0]
    visible = tuple(Citation.model_validate(c) for c in event["visible_citations"])
    observed = {
        r["label"]: r
        for e in view.trace
        if e["kind"] == "tool_result"
        for r in e["result"].get("data", {}).get("evidence", [])
    }
    working = [e for e in view.trace if e["kind"] == "evidence_working_set"]
    labels = set(working[-1]["visible_labels"]) if working else set(observed)
    if {c.label for c in visible} != labels or any(observed.get(c.label) != excerpt(c) for c in visible):
        raise ValueError("candidate_trace_visible_identity")
    assessment = CandidateAssessment.model_validate(event["assessment"])
    if assessment != assess_candidate(view.request.goal, event["native_text"], visible):
        raise ValueError("candidate_trace_assessment_identity")
    native_citations = tuple(Citation.model_validate(c) for c in event["native_citations"])
    if native_citations != tuple(validate_citations(event["native_text"], visible)):
        raise ValueError("candidate_trace_native_citations")
    original = copy.deepcopy(raw)
    for e in original["trace"]:
        if e["kind"] == "candidate_validation":
            e["kind"] = "finite_check_replay"  # Native verifier does not recurse into this wrapper.
    original.update(
        status=event["native_status"], final_answer=event["native_text"], citations=event["native_citations"]
    )
    native_verifier(original)
    if view.status == "COMPLETED":
        if (
            not assessment.eligible
            or view.final_answer != assessment.text
            or view.citations != native_citations
        ):
            raise ValueError("candidate_trace_unverified_publication")
    elif view.final_answer is not None:
        raise ValueError("candidate_trace_draft_published")
    return view
