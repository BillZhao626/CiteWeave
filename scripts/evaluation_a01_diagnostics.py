"""Replay exact SHOULD predecessors and retain raw uncalibrated organization Judge."""

import argparse
import json
from pathlib import Path
from uuid import UUID, uuid4

from evaluation_e4bc import load
from evaluation_e5b import RUN as OLD
from evaluation_e5b import Store

from citeweave.conversation_contract import Acceptance, Admission
from citeweave.conversation_history import (
    AcceptedHistory,
    HistoryQuery,
    HistorySource,
    project_state,
    select_history,
)
from citeweave.conversation_interpretation import InterpretationInput, interpret
from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.judge_consistency import diagnose
from citeweave.history_relevance import CandidateHistory, candidate_messages, resolve_response
from citeweave.settings import ROOT, settings

RUN = ROOT / ".runtime/evaluation/e5b/a01-20261011"


def should_diagnostics(store):
    settings().interpretation_contract = "relevance-v4"
    archived = load(OLD / "v4-provider-free-replay.json")
    for frozen in archived["rows"]:
        arm = frozen["arm"]
        old = load(OLD / "attempt-01" / arm / "execution-e2-normative-must.json")
        follow = load(OLD / "attempt-01" / arm / "execution-e2-normative-must-followup.json")
        previous = Acceptance.model_validate(old["readback"]["accepted"])
        source = HistorySource(
            acceptance=AcceptedHistory.from_acceptance(previous),
            request=Admission.model_validate(old["readback"]["turn"]["request"]),
            origins=("A",),
        )
        request = Admission.model_validate(follow["readback"]["turn"]["request"])
        query = HistoryQuery(scope=request.scope, expected_head=previous.id)
        history = select_history(
            (source,), query, project_state(previous.state, request.scope), candidate_mode=True
        )
        candidates = CandidateHistory(query=query, history=history)
        context = InterpretationInput(
            conversation_id=UUID(follow["conversation_id"]),
            turn_id=UUID(follow["readback"]["turn"]["id"]),
            request=request,
            history=history,
            previous=previous,
        )
        actual_input = json.loads(candidate_messages(context, candidates)[1]["content"])
        if actual_input["candidate_history"] != frozen["actual_candidate_history"]:
            raise ValueError("a01_actual_predecessor_projection_mismatch")
        before = digest(previous)
        raw = follow["provider"][0]["text"]
        original_error = None
        try:
            ctx, draft, _ = resolve_response(raw, context=context, candidates=candidates, run_id=uuid4())
            interpret(ctx, draft=draft)
        except ValueError as exc:
            original_error = str(exc)
        if original_error != "interpretation_incomplete_provenance":
            raise ValueError("a01_historical_unknown_guard_changed")
        ctx, draft, _ = resolve_response(
            json.dumps(frozen["provider_free_proposal"]),
            context=context,
            candidates=candidates,
            run_id=uuid4(),
        )
        result = interpret(ctx, draft=draft)
        if result.delta.signals.topic is not None or digest(previous) != before:
            raise ValueError("a01_historical_topic_or_acceptance_changed")
        # A separate AI-authored explicitly current-source instruction may be
        # answered within that current scope without pretending a history topic.
        explicit_question = (
            "In RFC2119, what does SHOULD or RECOMMENDED mean, and what consequences must be weighed?"
        )
        current_request = request.model_copy(update={"question": explicit_question})
        current_context = context.model_copy(update={"request": current_request})
        proposal = dict(
            topic_relation="shift",
            dependency="none",
            relevant_sources=[],
            turn_task=dict(kind="task", value=explicit_question, origin=dict(type="current", occurrence=0)),
            facts=[
                dict(kind="topic", value="RFC2119", origin=dict(type="current", occurrence=0)),
                dict(kind="entity", value="SHOULD", origin=dict(type="current", occurrence=0)),
            ],
        )
        explicit_ctx, explicit_draft, _ = resolve_response(
            json.dumps(proposal), context=current_context, candidates=candidates, run_id=uuid4()
        )
        explicit = interpret(explicit_ctx, draft=explicit_draft)
        store.write(
            "should-" + arm,
            dict(
                task_id="should-" + arm,
                kind="PROVIDER_FREE_DERIVED_DIAGNOSTIC",
                original_execution=follow,
                original_execution_sha256=digest(follow),
                actual_v4_input=actual_input,
                original_error=original_error,
                original_provider_output=raw,
                actual_original_interpretation_request=load(
                    OLD / "attempt-01" / arm / ("request-" + follow["provider"][0]["call_id"] + ".json")
                ),
                legal_proposal=frozen["provider_free_proposal"],
                legal_result=result.model_dump(mode="json"),
                explicit_current_question=explicit_question,
                explicit_current_proposal=proposal,
                explicit_current_result=explicit.model_dump(mode="json"),
                original_previous_acceptance=previous.model_dump(mode="json"),
                previous_unchanged=digest(previous) == before,
                paid_calls=0,
                actual_new_answer=None,
                actual_new_generation_context=None,
                limitation="Reconstructed exact actual candidate history; AI-authored legal proposals, no actual model continuation or answer.",
            ),
        )


def judge_diagnostic(store):
    root = OLD / "continuation-02"
    original = load(root / "judge-candidate-e2-source-ownership.json")
    review_plan = load(root / "plan-candidate-e2-source-ownership.json")
    control = dict(
        ietf=dict(
            predicates=dict(organization_IETF="FAIL", requirement_vocabulary="PASS"),
            required_attribution_claims=["c01"],
        )
    )
    diagnostic = diagnose(original["result"]["assessment"]["metrics"], control)
    provider = load(root / ("provider-result-" + original["call_id"] + ".json"))
    request = load(root / ("request-" + original["call_id"] + ".json"))
    store.write(
        "judge-consistency",
        dict(
            task_id="judge-consistency",
            kind="DERIVED_DIAGNOSTIC_NOT_RESCORED",
            original_judge=original,
            original_judge_sha256=digest(original),
            raw_judge_output=provider["text"],
            actual_original_judge_request=request,
            actual_answer_plan=review_plan,
            necessary_control=control,
            control_author="AI_PROVISIONAL_SOURCE_CHECKED; not Human Gold",
            diagnostic=diagnostic,
            original_metrics_unchanged=True,
            new_provider_calls=0,
            calibration="PENDING",
            accuracy_f1="NOT_MEASURED",
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=RUN / "diagnostics-02")
    target = p.parse_args().output
    if Path(target).exists():
        raise ValueError("a01_fresh_diagnostics_required")
    store = Store(target)
    should_diagnostics(store)
    judge_diagnostic(store)
    print("A01_SHOULD_AND_JUDGE_DIAGNOSTICS_COMPLETE")
