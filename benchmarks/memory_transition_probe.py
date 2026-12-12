"""Exact real failures/successes plus labelled authored contract controls.

No provider, retrieval or generation runs. Production outputs are never edited
or republished; counterfactual inputs receive no product score.
"""

import argparse
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import SecretStr

from benchmarks.memory_study import read, save, sha
from citeweave.settings import ROOT, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to(ROOT / ".runtime"):
        raise ValueError("ignored_probe_directory_required")
    private = read(args.configuration)
    os.environ.update({k: v for k, v in private.items() if k not in {"DEEPSEEK_API_KEY", "CW_DATABASE_URL"}})
    os.environ["DEEPSEEK_API_KEY"] = ""
    from citeweave.conversation_contract import Acceptance, Admission, CoreConflict
    from citeweave.conversation_history import HistoryQuery, HistorySelection
    from citeweave.conversation_interpretation import InterpretationInput, interpret
    from citeweave.conversation_models import ConversationAcceptanceRow
    from citeweave.db import transaction
    from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
    from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
    from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, response_proven
    from citeweave.history_relevance import CandidateHistory, candidate_messages, resolve_response
    from citeweave.local_research import configure_research
    from citeweave.navigation_catalogue import load_navigation_catalogue
    from citeweave.provider_accounting import serialize_request

    cfg = settings()
    configure_research(cfg)
    cfg.deepseek_api_key = SecretStr("")
    cfg.interpretation_memory_lifecycle = cfg.interpretation_state_replacements = True
    cfg.interpretation_source_balanced_routes = True
    snapshot = read(args.campaign / "resume.private.json")
    cfg.blob_root = Path(snapshot["blob_root"])
    journal = SettledCampaignBudget(
        args.campaign, RecoveryCampaignGrant.model_validate(read(args.campaign / "grant.json"))
    ).evidence()
    dump = args.campaign / "database.private.dump"
    if sha(dump.read_bytes()) != snapshot["dump_sha256"]:
        raise ValueError("actual_snapshot_identity")
    sys.path.insert(0, str(ROOT / "scripts"))
    from ci_owned_services import check

    resource = read(args.configuration.parent / "resource-postgres.json")
    check(resource)
    import citeweave.conversation_runtime as runtime
    import citeweave.history_relevance as relevance

    runtime.ROOT = args.out.resolve()
    controls = []
    successes = []
    with owned_database(private["CW_TEST_POSTGRES_ADMIN_URL"]) as owned:
        with dump.open("rb") as stream:
            restore = subprocess.run(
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
                    owned.name,
                ],
                stdin=stream,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=90,
            )
        if restore.returncode:
            raise ValueError("owned_restore_failed_body_withheld")
        for identity, number in [("MR01", 1), ("MR01", 2), ("MR01", 3), ("MR02", 2)]:
            path = args.campaign / "lifecycle" / identity / "M" / f"turn-{number:02}"
            outcome = read(path / "outcome.json")
            request = Admission.model_validate(read(path / "request.json")["body"])
            reservation = next(
                r
                for r in journal
                if r["kind"] == "RESERVED"
                and r["task_id"] == outcome["run_id"]
                and read(
                    args.campaign / "runs" / outcome["run_id"] / "provider" / r["call_id"] / "request.json"
                )["max_tokens"]
                == 2048
            )
            folder = args.campaign / "runs" / outcome["run_id"] / "provider" / reservation["call_id"]
            terminal = next(r for r in reversed(journal) if r["call_id"] == reservation["call_id"])
            if (
                terminal["kind"] != "COMPLETED"
                or sha((folder / "request.json").read_bytes()) != reservation["request_sha256"]
                or not response_proven(folder / "output.txt", terminal["response_sha256"])
            ):
                raise ValueError("actual_wire_identity")
            original = read(folder / "output.txt")
            with transaction() as db:
                require_owned_database(db.connection())
                previous = (
                    Acceptance.model_validate(db.get(ConversationAcceptanceRow, request.expected_head))
                    if request.expected_head
                    else None
                )
            context = InterpretationInput(
                conversation_id=UUID(outcome["conversation_id"]),
                turn_id=UUID(read(path / "run.json")["body"]["turn_id"]),
                request=request,
                previous=previous,
                history=HistorySelection.model_validate(
                    read(args.campaign / "runs" / outcome["run_id"] / "history.json")["selection"]
                ),
            )
            candidates = CandidateHistory(
                query=HistoryQuery(scope=request.scope, expected_head=request.expected_head),
                history=context.history,
            )
            navigation = load_navigation_catalogue(UUID(snapshot["workspace_id"]), request.scope)
            cfg.interpretation_state_use_profile = "legacy-v1"
            relevance.ROOT = ROOT
            messages = candidate_messages(context, candidates, navigation=navigation)
            wire = read(folder / "request.json")
            if serialize_request(dict(wire, messages=messages)) != (folder / "request.json").read_bytes():
                raise ValueError("legacy_success_prompt_byte_regression")

            def evaluate(label, value, profile):
                cfg.interpretation_state_use_profile = profile
                relevance.ROOT = args.out.resolve()
                row = dict(
                    case=identity,
                    round=number,
                    label=label,
                    profile=profile,
                    input=value,
                    original_response_sha256=terminal["response_sha256"],
                    kind="EXACT_ACTUAL_REPLAY"
                    if label == "actual_unchanged"
                    else "AUTHORED_COUNTERFACTUAL_NO_PRODUCT_ANSWER_OR_STATE_PUBLICATION",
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
                    row.update(
                        status="LOCAL_VALIDATED",
                        query=decision.selected_query,
                        delta=decision.delta.model_dump(mode="json"),
                    )
                except CoreConflict as exc:
                    row.update(status="REJECTED", earliest_error=str(exc))
                return row

            actual = evaluate("actual_unchanged", original, "legacy-v1")
            if identity == "MR01":
                state = read(path / "published-state.json")["state"]
                if actual.get("delta") != state["delta"]:
                    raise ValueError("actual_success_delta_regression")
                successes.append(
                    dict(
                        round=number,
                        prompt_byte_identical=True,
                        actual_response_sha256=terminal["response_sha256"],
                        proposed_delta_matches_actual_acceptance=True,
                    )
                )
                continue
            controls.append(actual)
            # Factor controls are deliberately authored; no production output
            # is changed, and none of these becomes a product score.
            dependency_only = deepcopy(original)
            dependency_only["dependency"] = "none"
            controls.append(evaluate("oracle_dependency_only", dependency_only, "legacy-v1"))
            no_old_fact = deepcopy(original)
            no_old_fact["facts"] = []
            controls.append(evaluate("oracle_remove_old_inherited_fact_only", no_old_fact, "legacy-v1"))
            authored = deepcopy(original)
            authored["facts"] = []
            authored["dependency"] = "none"
            declared = authored.pop("state_actions")[0]
            declared.pop("action")
            authored["state_uses"] = [dict(declared, use="replace_target")]
            controls.append(evaluate("authored_identity_role_only", authored, "exclusive-v1"))
            conflicting = deepcopy(authored)
            conflicting["facts"] = original["facts"]
            controls.append(
                evaluate("authored_role_with_real_old_fact_conflict", conflicting, "exclusive-v1")
            )
            conflicting = deepcopy(authored)
            conflicting["state_uses"].append(
                dict(item_id=declared["item_id"], use="inherit_value", mention=declared["mention"])
            )
            controls.append(evaluate("authored_conflicting_explicit_roles", conflicting, "exclusive-v1"))
            relevance.ROOT = ROOT
            cfg.interpretation_state_use_profile = "exclusive-v1"
            new_wire = dict(wire, messages=candidate_messages(context, candidates, navigation=navigation))
            measured = len(serialize_request(new_wire)) + 2048
        save(
            args.out / "root-cause-controls.json",
            dict(
                status="LOCAL_CONTRACT_VALIDATION_NOT_MODEL_QUALITY",
                unchanged_real_S05_successes=successes,
                MR02_controls=controls,
                proposed_interpreter_input_byte_bound=measured,
                model_requests=0,
                actual_failures_and_scores_unchanged=True,
            ),
        )
        print(
            "S05_ACTUAL_SUCCESS_CONTROLS",
            len(successes),
            "MODEL_REQUESTS",
            0,
            "NEXT_INTERPRETER_BYTE_BOUND",
            measured,
        )
        for row in controls:
            print(row["label"], row["status"], row.get("earliest_error", ""))


if __name__ == "__main__":
    main()
