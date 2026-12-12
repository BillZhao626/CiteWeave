"""Fixed-intent control using one actual COMPLETED byte-identical model request.

Not an autonomous baseline and not a source of fabricated/future state. Both
normal retrieval, fresh Writers, citation checks and Acceptance still execute.
"""

import json
from pathlib import Path

from benchmarks import memory_study as base
from citeweave import conversations as core
from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_history import HistoryQuery
from citeweave.conversation_history_pg import RuntimeHistoryRead, read_history
from citeweave.conversation_interpretation import InterpretationInput, interpret
from citeweave.conversation_runtime import RuntimeCalls
from citeweave.evaluation.foundation.settled_budget import response_proven
from citeweave.history_relevance import CandidateHistory, candidate_messages, resolve_response
from citeweave.navigation_catalogue import load_navigation_catalogue
from citeweave.provider_accounting import serialize_request


def bind(study, workspace, run, request, policy):
    target = getattr(study, "exact_interpreter_source", None)
    if target is None or study.by_conversation[run.conversation_id]["arm"] != "T":
        return policy
    path = Path(target)
    source_request = base.read(path / "request.json")["body"]
    if request.question != source_request["question"] or request.expected_head is not None:
        raise CoreConflict("exact_interpreter_control_request_scope")
    source_run = base.read(path / "outcome.json")["run_id"]
    ledger = study.budget.evidence()
    reservations = [r for r in ledger if r["kind"] == "RESERVED" and r["task_id"] == source_run]
    phases = base.read(path / "phase-ledger.json")
    hashes = {
        p["request_hash"] for p in phases if p["phase"] == "interpretation" and p["state"] == "COMPLETED"
    }
    sources = [r for r in reservations if r["request_sha256"] in hashes]
    if len(sources) != 1:
        raise CoreConflict("exact_interpreter_completed_source_required")
    reserved = sources[0]
    terminal = next(r for r in reversed(ledger) if r["call_id"] == reserved["call_id"])
    folder = study.out / "runs" / source_run / "provider" / reserved["call_id"]
    if terminal["kind"] != "COMPLETED" or not response_proven(
        folder / "output.txt", terminal["response_sha256"]
    ):
        raise CoreConflict("exact_interpreter_completed_response_identity")
    _, previous = core.execution_input(workspace, run)
    if previous is not None:
        raise CoreConflict("exact_interpreter_empty_conversations_only")
    query = HistoryQuery(scope=request.scope, expected_head=None)
    history = read_history(
        workspace,
        run.conversation_id,
        query,
        candidate_mode=True,
        lexical_recall=False,
        permit=RuntimeHistoryRead(
            run=run, scan_limit=policy.history_scan_limit, statement_ms=policy.history_statement_ms
        ),
    )
    if history.candidates or history.state_projection or history.failure or history.search_incomplete:
        raise CoreConflict("exact_interpreter_nonempty_history_forbidden")
    context = InterpretationInput(
        conversation_id=run.conversation_id, turn_id=run.turn_id, request=request, history=history
    )
    candidates = CandidateHistory(query=query, history=history)
    navigation = load_navigation_catalogue(workspace, request.scope)
    messages = candidate_messages(context, candidates, navigation=navigation, lexical_guidance=False)
    body, _ = RuntimeCalls(workspace, run, policy, study.accounting).request("interpretation", messages)
    wire = serialize_request(body)
    if wire != (folder / "request.json").read_bytes() or base.sha(wire) != reserved["request_sha256"]:
        raise CoreConflict("exact_interpreter_model_wire_mismatch")
    raw = (folder / "output.txt").read_text(encoding="utf8")
    decoded = json.loads(raw)
    if any(
        decoded.get(k)
        for k in ("relevant_sources", "put", "corrections", "state_actions", "references", "ambiguities")
    ):
        raise CoreConflict("exact_interpreter_no_context_or_state_injection")
    final, draft, _ = resolve_response(
        raw,
        context=context,
        candidates=candidates,
        run_id=run.id,
        navigation=navigation,
        clarification_profile=study.config.conversation_clarification_profile,
    )
    decision = interpret(final, draft=draft)
    if decision.selected_query != request.question or decision.delta.put:
        raise CoreConflict("exact_interpreter_independent_intent_required")
    control_path = study.out / "runs" / str(run.id)
    control_path.mkdir(parents=True, exist_ok=True)
    (control_path / "fixed-intent-request.json").write_bytes(wire)
    base.save(
        study.out / "runs" / str(run.id) / "exact-interpreter-control.json",
        dict(
            kind="FIXED_ACTUAL_INTERPRETER_CONTROL_NOT_AUTONOMOUS_BASELINE",
            source_run_id=source_run,
            source_call_id=reserved["call_id"],
            source_request_sha256=reserved["request_sha256"],
            source_response_sha256=terminal["response_sha256"],
            current_request_byte_identical=True,
            current_conversation_id=str(run.conversation_id),
            source_conversation_id=base.read(path / "outcome.json")["conversation_id"],
            empty_independent_conversations=True,
            future_state_injected=False,
            fresh_generation_required=True,
            effective_draft=draft.model_dump(mode="json"),
        ),
    )
    return policy.model_copy(update={"reviewed_interpretation": draft})
