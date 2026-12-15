"""Replay sealed state declarations through current guards; never publish or call a model."""

import argparse
import json
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import ValidationError

from benchmarks.research_diagnosis import Receipts, providers, require_checkout
from citeweave.conversation_contract import Acceptance, Admission, CoreConflict
from citeweave.conversation_history import HistoryQuery, HistorySelection
from citeweave.conversation_interpretation import InterpretationInput, interpret
from citeweave.history_relevance import CandidateHistory, resolve_response
from citeweave.local_research import configure_research
from citeweave.navigation_contract import NavigationCatalogue
from citeweave.query_evidence import StructuralSnapshot
from citeweave.settings import settings


def context_for(receipts, memory_root, campaign, position):
    outcome = receipts.json(position / "outcome.json")
    run = campaign / "runs" / outcome["run_id"]
    policy = receipts.json(run / "runtime-policy.json")
    history = HistorySelection.model_validate(receipts.json(run / "history.json")["selection"])
    previous = None
    if history.head:
        source = next(s for g in history.candidates for s in g.sources if s.acceptance.id == history.head)
        possible = [
            memory_root / name / "runs" / str(source.acceptance.run_id) / "published-state.json"
            for name in ("product-candidate-final-20261212", "cw01-closure-20261213")
        ]
        previous_path = next((p for p in possible if p.exists()), None)
        if previous_path is None:
            raise ValueError("sealed_previous_acceptance_not_found")
        previous = Acceptance.model_validate(receipts.json(previous_path))
        if previous.id != history.head:
            raise ValueError("sealed_previous_acceptance_identity")
    request = Admission.model_validate(policy["request"])
    calls = providers(receipts, run)
    call = next(p for p in calls if p["purpose"] == "interpretation")
    context = InterpretationInput(
        conversation_id=UUID(outcome["conversation_id"]),
        turn_id=UUID(receipts.json(position / "run.json")["body"]["turn_id"]),
        request=request,
        history=history,
        previous=previous,
    )
    query = (
        HistoryQuery.model_validate(policy["history_query"])
        if policy.get("history_query")
        else HistoryQuery(
            scope=request.scope,
            expected_head=request.expected_head,
            group_member_cap=policy["history_group_member_cap"],
        )
    )
    candidates = CandidateHistory(query=query, history=history)
    # All selected studies offer an empty locator table. Reconstruct its FULL
    # binding identity from the sealed old snapshot and verify the wire digest.
    anchor = (
        memory_root / "product-candidate-final-20261212/runs/610ff00f-4f48-4757-92d0-bb3209b6deaa/retrieval"
    )
    snapshot = StructuralSnapshot.model_validate(receipts.json(next(anchor.glob("*.json")))["snapshot"])
    outline = call["payloads"][0]["published_outline"]
    if outline["rows"]:
        raise ValueError("nonempty_navigation_needs_actual_catalogue_not_synthesized_nodes")
    navigation = NavigationCatalogue(
        workspace_id=policy["workspace_id"],
        scope=request.scope,
        bindings=snapshot.bindings,
        nodes=(),
        omitted=outline["omitted"],
    )
    if navigation.model_payload() != outline:
        raise ValueError("navigation_catalogue_not_exact")
    return context, candidates, navigation, call


def replay(raw, context, candidates, navigation):
    try:
        final, draft, _ = resolve_response(
            raw,
            context=context,
            candidates=candidates,
            navigation=navigation,
            run_id=uuid4(),
            clarification_profile="control-payload-v1",
        )
        decision = interpret(final, draft=draft)
        return dict(
            status="VALIDATED_DRAFT_ONLY",
            query=decision.selected_query,
            put=[v.model_dump(mode="json") for v in decision.delta.put],
            deactivate=[str(v) for v in decision.delta.deactivate],
            facts=[f.model_dump(mode="json") for f in decision.facts],
            relation=decision.topic_relation,
        )
    except (CoreConflict, ValidationError) as exc:
        codes = (
            [str(exc)]
            if isinstance(exc, CoreConflict)
            else [e["msg"] for e in exc.errors(include_input=False)]
        )
        return dict(status="REJECTED", codes=codes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    require_checkout()
    if ".runtime" not in args.out.resolve().parts or args.out.exists():
        raise ValueError("fresh_private_output_required")
    args.out.mkdir(parents=True)
    # Representation conversion writes its own proof. Direct it to this NEW
    # diagnostic receipt, using fresh run IDs, never to sealed original files.
    import citeweave.history_relevance as relevance
    import citeweave.interpretation_response as response

    relevance.ROOT = response.ROOT = args.out
    config = settings()
    configure_research(config)
    config.interpretation_memory_lifecycle = True
    config.interpretation_state_replacements = True
    config.interpretation_state_use_profile = "exclusive-return-v2"
    config.interpretation_source_balanced_routes = True
    receipts = Receipts()
    receipts.ref(Path(__file__))
    old = args.memory_root / "product-candidate-final-20261212"
    closure = args.memory_root / "cw01-closure-20261213"
    chosen = [(old, old / f"validation/L01/turn-{n}") for n in (16, 17)]
    chosen.extend(
        (closure, closure / f"positions/DEV-L01-16/{arm}/turn-01")
        for arm in ("baseline", "decision-first-v1", "repair-v1")
    )
    chosen.extend(
        (closure, p.parent)
        for p in sorted((closure / "positions/GUI-L01-continuation").rglob("outcome.json"))
    )
    rows = []
    original = correct = None
    for campaign, position in chosen:
        context, candidates, navigation, call = context_for(receipts, args.memory_root, campaign, position)
        result = replay(call["native"], context, candidates, navigation)
        rows.append(
            dict(
                position=str(position),
                native=call["output"],
                native_sha256=call["output_sha256"],
                actual_status=receipts.json(position / "outcome.json")["status"],
                replay=result,
            )
        )
        if campaign == old and position.name == "turn-16":
            original = context, candidates, navigation
        if "DEV-L01-16" in position.parts and "repair-v1" in position.parts:
            correct = call
    if original is None or correct is None:
        raise ValueError("sealed_oracle_pair_missing")
    oracle = replay(correct["native"], *original)
    result = dict(
        provider_requests=0,
        database_writes=0,
        original_runs_unmodified=True,
        semantic_quality="NOT_MEASURED_OFFLINE_DECLARATIONS_ONLY",
        rows=rows,
        oracle=dict(
            kind="SEALED_CORRECT_DECLARATION_ON_ORIGINAL_CONTEXT_NOT_NEW_MODEL",
            source=correct["output"],
            replay=oracle,
        ),
        inputs=receipts.inputs,
    )
    (args.out / "replay.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            dict(
                rows=len(rows),
                replay_statuses=[r["replay"]["status"] for r in rows],
                oracle=oracle["status"],
                provider_requests=0,
            )
        )
    )


if __name__ == "__main__":
    main()
