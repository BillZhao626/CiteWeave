"""Captured-context authored-wire feasibility, not a model or product-quality run."""

import argparse
import json
import os
import subprocess
import sys
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import SecretStr

from benchmarks.memory_study import read, save, sha
from citeweave.settings import ROOT, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--captured", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to(ROOT / ".runtime"):
        raise ValueError("ignored_probe_output_required")
    private, checkpoint, prior = (
        read(args.configuration),
        read(args.checkpoint / "resume.private.json"),
        read(args.captured),
    )
    os.environ.update({k: v for k, v in private.items() if k not in {"CW_DATABASE_URL", "DEEPSEEK_API_KEY"}})
    os.environ["DEEPSEEK_API_KEY"] = ""
    from citeweave.conversation_contract import Acceptance, CoreConflict, SourceRef
    from citeweave.conversation_history import HistoryQuery, reduce_state
    from citeweave.conversation_interpretation import InterpretationInput, interpret
    from citeweave.conversation_models import ConversationAcceptanceRow
    from citeweave.db import transaction
    from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
    from citeweave.evaluation.foundation.settled_budget import response_proven
    from citeweave.history_relevance import CandidateHistory, candidate_messages, resolve_response
    from citeweave.local_research import configure_research
    from citeweave.navigation_catalogue import load_navigation_catalogue
    from citeweave.provider_accounting import serialize_request

    config = settings()
    configure_research(config)
    config.interpretation_memory_lifecycle = True
    config.deepseek_api_key = SecretStr("")  # No provider is constructed or called.
    config.blob_root = Path(checkpoint["blob_root"])
    import citeweave.conversation_runtime as runtime
    import citeweave.history_relevance as relevance

    runtime.ROOT = relevance.ROOT = args.out.resolve()
    context = InterpretationInput.model_validate(prior["context"])
    candidates = CandidateHistory(
        query=HistoryQuery(scope=context.request.scope, expected_head=context.request.expected_head),
        history=context.history,
    )
    original = json.loads(next(r["raw"] for r in prior["results"] if r["name"] == "actual_unchanged"))
    position = Path(prior["original_position"])
    run_id = read(position / "outcome.json")["run_id"]
    provider_root = position.parents[3] / "runs" / run_id / "provider"
    requests = list(provider_root.glob("*/request.json"))
    if len(requests) != 1 or sha(requests[0].read_bytes()) != prior["provider_request_sha256"]:
        raise ValueError("captured_request_identity")
    if not response_proven(requests[0].with_name("output.txt"), prior["provider_response_sha256"]):
        raise ValueError("captured_response_identity")
    if read(requests[0].with_name("output.txt")) != original:
        raise ValueError("captured_response_content_identity")
    wire = read(requests[0])
    dump = args.checkpoint / "database.private.dump"
    if sha(dump.read_bytes()) != checkpoint["dump_sha256"]:
        raise ValueError("checkpoint_byte_identity")
    sys.path.insert(0, str(ROOT / "scripts"))
    from ci_owned_services import check

    resource = read(args.configuration.parent / "resource-postgres.json")
    check(resource)
    with owned_database(private["CW_TEST_POSTGRES_ADMIN_URL"]) as db:
        with dump.open("rb") as source:
            result = subprocess.run(
                [
                    "docker",
                    "exec",
                    "-i",
                    resource["id"],
                    "pg_restore",
                    "-U",
                    "postgres",
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    "--exit-on-error",
                    "--dbname",
                    db.name,
                ],
                stdin=source,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=90,
            )
        if result.returncode:
            raise ValueError("owned_restore_failed_body_withheld")
        with transaction() as session:
            require_owned_database(session.connection())
            previous = Acceptance.model_validate(
                session.get(ConversationAcceptanceRow, context.request.expected_head)
            )
            if previous != context.previous:
                raise ValueError("actual_previous_acceptance_identity")
        navigation = load_navigation_catalogue(UUID(checkpoint["workspace_id"]), context.request.scope)
        if navigation.model_payload() != json.loads(wire["messages"][-1]["content"])["published_outline"]:
            raise ValueError("actual_navigation_identity")
        authored = deepcopy(original)
        authored.update(
            facts=[],
            put=[],
            corrections=[],
            state_actions=[
                dict(
                    item_id=original["state_actions"][0]["item_id"],
                    action="replace",
                    mention=original["state_actions"][0]["mention"],
                    replacement=original["corrections"][0]["mention"],
                )
            ],
        )
        observations = []
        for name, value, enabled in [
            ("actual_old_profile", original, False),
            ("actual_new_profile_passthrough", original, True),
            ("authored_new_operation", authored, True),
        ]:
            config.interpretation_state_replacements = enabled
            row = dict(
                name=name,
                wire=value,
                kind="PROVIDER_FREE_AUTHORED_FEASIBILITY_NOT_PRODUCT_OR_REAL_MODEL_GAIN",
            )
            try:
                final, draft, _ = resolve_response(
                    json.dumps(value),
                    context=context,
                    candidates=candidates,
                    run_id=uuid4(),
                    navigation=navigation,
                    clarification_profile="control-payload-v1",
                )
                decision = interpret(final, draft=draft)
                state = reduce_state(
                    previous,
                    SourceRef(acceptance_id=uuid4(), turn_id=context.turn_id),
                    context.request.scope,
                    decision.delta,
                )
                row.update(
                    status="LOCAL_VALIDATED",
                    delta=decision.delta.model_dump(mode="json"),
                    state=state.model_dump(mode="json"),
                )
            except CoreConflict as exc:
                row.update(status="REJECTED", earliest_error=str(exc))
            observations.append(row)
        # Message preparation reads only this project's original prompts. Keep
        # operation receipts under the ignored probe directory.
        relevance.ROOT = ROOT
        config.interpretation_state_replacements = False
        baseline_messages = candidate_messages(context, candidates, navigation=navigation)
        baseline_wire = dict(wire, messages=baseline_messages)
        if serialize_request(baseline_wire) != requests[0].read_bytes():
            raise ValueError("disabled_profile_must_match_actual_old_wire_exactly")
        config.interpretation_state_replacements = True
        messages = candidate_messages(context, candidates, navigation=navigation)
        fresh_wire = dict(wire, messages=messages)
        measured_bytes = len(serialize_request(fresh_wire))
        input_reservation = measured_bytes + 2048
        peak = Decimal(input_reservation) * Decimal("0.000002") + Decimal(2048) * Decimal("0.000008")
        save(
            args.out / "authored-feasibility.json",
            dict(
                kind="ZERO_PROVIDER_SENDS_NO_QUALITY_SCORE",
                captured_sha256=sha(args.captured.read_bytes()),
                old_request_sha256=prior["provider_request_sha256"],
                old_response_sha256=prior["provider_response_sha256"],
                actual_previous_acceptance_id=str(previous.id),
                observations=observations,
                proposed_interpreter_wire_bytes=measured_bytes,
                proposed_interpreter_input_reservation=input_reservation,
                disabled_profile_actual_wire_byte_identical=True,
                old_interpreter_wire_bytes=len(serialize_request(baseline_wire)),
                conservative_peak_full_output_yuan=str(peak),
                old_real_scores_unchanged=True,
            ),
        )
        for row in observations:
            print(row["name"], row["status"], row.get("earliest_error", ""))
        print(
            "PROPOSED_INTERPRETER_WIRE_BYTES",
            measured_bytes,
            "PEAK_FULL_OUTPUT_YUAN",
            str(peak),
            "MODEL_SENDS",
            0,
        )


if __name__ == "__main__":
    main()
