"""Finite R1 product campaign; reuse M1 accounting, never reopen its grant."""

import argparse
import importlib
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import uvicorn

from benchmarks import memory_study as base
from benchmarks import product_candidate as product
from benchmarks import system_quality as quality
from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.evaluation.foundation.database_safety import owned_database
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget
from citeweave.settings import ROOT, settings


def historical_proofs(prior):
    names = {
        "grant.json",
        "campaign-journal.jsonl",
        "owner-authorization.json",
        "closed-phase.json",
        "model-dispatch-sealed.json",
    }
    return {
        str(p.relative_to(prior)): base.sha(p.read_bytes())
        for p in (prior / ".runtime").rglob("*")
        if p.is_file() and p.name in names
    }


def issue_grant(root, database, manifest, request):
    if (root / "grant.json").exists() or (root / "campaign-journal.jsonl").exists():
        raise ValueError("r1_campaign_must_not_be_reissued")
    now = datetime.now(timezone.utc)
    grant = RecoveryCampaignGrant(
        id="r1-retrieval-20261213-independent-64",
        owner_request_sha256=base.sha(request.read_bytes()),
        manifest_sha256=manifest,
        journal_directory=root,
        owned_database=database,
        issued_at=now,
        expires_at=now + timedelta(hours=20),
        rag_calls=64,
        judge_calls=0,
        input_tokens=64000 * 64,
        output_tokens=4096 * 64,
        max_yuan=Decimal("2.50"),
        judge_yuan=Decimal(0),
        pilot_calls=1,
        pilot_yuan=Decimal("0.01"),
    )
    base.save(root / "grant.json", grant.model_dump(mode="json"))
    return grant


class RetrievalStudy(product.InteractiveCandidate):
    def activate_authority(self):
        if (self.out / "model-dispatch-sealed.json").exists():
            raise CoreConflict("r1_campaign_closed")
        if datetime.now(timezone.utc) >= self.authority.expires_at:
            raise CoreConflict("r1_campaign_expired")

    def bind_exact_interpreter_control(self, workspace, run, request, policy):
        from benchmarks.exact_interpreter_control import bind

        return bind(self, workspace, run, request, policy)

    def guard(self, workspace, cid, request):
        entry, binding = super().guard(workspace, cid, request)
        # Interactive product use is allowed; experiment registration serves
        # only fixed-intent provenance, never the production answer policy.
        self.by_conversation.setdefault(cid, dict(arm="T", questions={}, oracle=None))
        return entry, binding


def registered_cases():
    cases = {}

    def collect(value):
        if isinstance(value, dict):
            if {"id", "question", "family"} <= value.keys():
                cases[value["id"]] = value
            for nested in value.values():
                collect(nested)
        elif isinstance(value, list):
            for nested in value:
                collect(nested)

    for name in (
        "evidence_microstudy_cases.json",
        "evidence_neighborhood_cases.json",
        "product_crossdomain_cases.json",
        "system_quality_cases.json",
        "r1_retrieval_development.json",
        "r1_retrieval_reserve.json",
    ):
        value = base.read(ROOT / "benchmarks" / name)
        collect(value)
    freeze = ROOT / "benchmarks/r1_retrieval_confirmation.json"
    if freeze.exists():
        cases.update({c["id"]: c for c in base.read(freeze)["cases"]})
    return cases


def run_command(study, command):
    importlib.reload(importlib.import_module("citeweave.evaluation.foundation.terminal_rejection"))
    if command.get("operation") == "reload-publication-adapter":
        for name in (
            "citeweave.ranked_paragraph_context",
            "citeweave.source_corridors",
            "citeweave.conversation_evidence_pg",
        ):
            importlib.reload(importlib.import_module(name))
        base.save(study.out / "candidate-source-identity.json", product.source_identity())
        base.save(
            study.out / "publication-adapter-reload.json",
            dict(
                provider_requests=0, historical_runs_unchanged=True, source_identity=product.source_identity()
            ),
        )
        return
    if command["case"].startswith("RC"):
        frozen = base.read(study.out / "confirmation-freeze.json")
        if base.sha((ROOT / "benchmarks/r1_retrieval_confirmation.json").read_bytes()) != frozen["sha256"]:
            raise ValueError("r1_confirmation_must_remain_frozen")
    if command["case"].startswith("RR"):
        frozen = base.read(study.out / "reserve-freeze.json")
        if base.sha((ROOT / "benchmarks/r1_retrieval_reserve.json").read_bytes()) != frozen["sha256"]:
            raise ValueError("r1_reserve_must_remain_frozen")
    case = registered_cases()[command["case"]]
    arm = command["arm"]
    if arm not in {"baseline", "sentence", "mechanism-1", "mechanism-2"}:
        raise ValueError("r1_unregistered_arm")
    position = command.get("position", arm)
    if Path(position).name != position or position in {".", ".."}:
        raise ValueError("r1_position_must_be_single_path_component")
    path = study.out / "positions" / case["id"] / position
    path.mkdir(parents=True, exist_ok=False)
    # A version change is explicit and all arms still share the SAME grant.
    for name in (
        "citeweave.evidence_selection",
        "citeweave.source_corridor_sentence",
        "citeweave.source_corridors",
        "citeweave.ranked_paragraph_context",
        "citeweave.conversation_evidence_pg",
    ):
        importlib.reload(importlib.import_module(name))
    study.config.structural_source_corridor_sentence_completion = arm != "baseline"
    study.config.structural_ranked_paragraph_completion = arm in {"mechanism-1", "mechanism-2"}
    study.config.structural_ranked_paragraph_admissions = 3 if arm == "mechanism-2" else 2
    study.exact_interpreter_source = (
        study.out / "positions" / case["id"] / command["fixed_from"] if command.get("fixed_from") else None
    )
    base.save(study.out / "candidate-source-identity.json", product.source_identity())
    base.save(path / "frozen-case.json", case)
    base.save(path / "effective-source-identity.json", product.source_identity())
    base.save(
        path / "experiment-command.json",
        dict(
            command=command,
            runner_sha256=base.sha(Path(__file__).read_bytes()),
            interpretation_context=study.config.interpretation_context_profile,
            memory_lifecycle=study.config.interpretation_memory_lifecycle,
            state_use=study.config.interpretation_state_use_profile,
            sentence_completion=study.config.structural_source_corridor_sentence_completion,
            ranked_paragraph_completion=study.config.structural_ranked_paragraph_completion,
            ranked_paragraph_admissions=study.config.structural_ranked_paragraph_admissions,
        ),
    )
    with base.client_for(study) as client:
        cid = base.new_conversation(client, f"r1-{case['id']}-{position}")
        study.by_conversation[cid] = dict(arm="T", questions={case["question"]: case["family"]}, oracle=None)
        result = base.run_turn(
            study, client, path, cid, case["question"], case["family"], None, f"r1-{case['id']}-{position}"
        )
    study.exact_interpreter_source = None
    rows = study.budget.evidence()
    latest = {row["call_id"]: row for row in rows}
    for call_id, row in latest.items():
        if row["kind"] == "UNKNOWN":
            # Only the existing fully bound application-terminal proof can
            # reconcile this state. A true uncertain send still blocks all work.
            study.budget.reconcile_terminal_rejection(call_id)
    base.save(path / "finished.json", dict(outcome=result, accounting=study.budget.summary()))
    print("R1_ACTUAL", case["id"], arm, result["status"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out", "configuration", "prior-root", "tokenizer", "owner-request"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--port", type=int, default=18758)
    parser.add_argument("--resume-launcher", action="store_true")
    args = parser.parse_args()
    args.profile, args.authorization = "combined", None
    if not args.resume_launcher and (
        (args.out / "service.json").exists() or (args.out / "grant.json").exists()
    ):
        raise ValueError("r1_initial_campaign_only_no_silent_restart")
    if (args.out / "model-dispatch-sealed.json").exists():
        raise ValueError("r1_campaign_sealed_no_resume")
    private = base.read(args.configuration)
    os.environ.update({k: v for k, v in private.items() if k not in {"CW_DATABASE_URL", "DEEPSEEK_API_KEY"}})
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    settings.cache_clear()
    config = settings()
    checkpoint = args.prior_root / ".runtime/cw01-view-20261213"
    resume = base.read(checkpoint / "resume.private.json")
    config.workspace_id = UUID(resume["workspace_id"])
    config.blob_root = Path(resume["blob_root"])
    config.web_root = args.prior_root / "apps/web/dist"
    product.configure(config, "combined")
    config.interpretation_context_profile = "legacy-v1"
    config.structural_source_corridor_sentence_completion = False
    proofs = historical_proofs(args.prior_root)
    if args.resume_launcher:
        if proofs != base.read(args.out / "sealed-history.json")["proofs"]:
            raise ValueError("r1_historical_authority_changed")
    else:
        base.save(args.out / "sealed-history.json", dict(root=str(args.prior_root), proofs=proofs))
    manifest = dict(
        base_commit="bb90e6c",
        sentence_recovery="477277e",
        max_calls=64,
        max_safe_yuan="2.50",
        new_major_mechanisms_max=2,
        memory="M1_BASELINE_COMBINED_LEGACY_CONTEXT_FIXED",
        source_identity=product.source_identity(),
        old_campaigns_sealed=True,
    )
    if not args.resume_launcher:
        base.save(args.out / "manifest.json", manifest)
    manifest_hash = base.sha((args.out / "manifest.json").read_bytes())
    dump = checkpoint / "database.private.dump"
    if base.sha(dump.read_bytes()) != resume["dump_sha256"]:
        raise ValueError("r1_existing_checkpoint_hash_mismatch")
    resource = base.read(args.configuration.parent / "resource-postgres.json")
    quality.install_observer()
    base.instrument_history(args.out)
    from benchmarks import cw01_closure as closure

    closure.CAMPAIGN = args.out
    database_context = (
        closure.campaign_database(private["CW_TEST_POSTGRES_ADMIN_URL"], True)
        if args.resume_launcher
        else owned_database(private["CW_TEST_POSTGRES_ADMIN_URL"])
    )
    with database_context as database:
        if not args.resume_launcher:
            base.save(
                args.out / "database-owner.private.json",
                dict(name=database.name, oid=database.oid, marker=database.marker),
            )
        with dump.open("rb") as stream:
            result = (
                None
                if args.resume_launcher
                else subprocess.run(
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
                        database.name,
                    ],
                    stdin=stream,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=90,
                )
            )
        if result is not None and result.returncode:
            raise ValueError("r1_owned_restore_failed_body_withheld")
        study = RetrievalStudy(args, config, manifest_hash, {}, database.name)
        study.exact_interpreter_source = None
        bindings = base.read(checkpoint / "document-bindings.json")
        base.save(args.out / "document-bindings.json", bindings)
        study.bindings_hash = base.sha((args.out / "document-bindings.json").read_bytes())
        study.source = {k: {**v, "scope": Scope.model_validate(v["scope"])} for k, v in bindings.items()}
        grant = (
            RecoveryCampaignGrant.model_validate(base.read(args.out / "grant.json"))
            if args.resume_launcher
            else issue_grant(args.out, database.name, manifest_hash, args.owner_request)
        )
        if grant.manifest_sha256 != manifest_hash or grant.owner_request_sha256 != base.sha(
            args.owner_request.read_bytes()
        ):
            raise ValueError("r1_resumed_authority_identity_changed")
        study.authority = type(
            "Authority", (), dict(expires_at=grant.expires_at, max_calls=64, max_yuan=Decimal("2.50"))
        )()
        study.budget = SettledCampaignBudget(args.out, grant)
        study.prior = {"sealed_final_batch_parents": [dict(root=str(args.prior_root), proofs=proofs)]}
        base.save(args.out / "candidate-source-identity.json", product.source_identity())
        app = product.candidate_app(study)
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="critical", access_log=False)
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        if not server.started:
            raise ValueError("r1_service_not_started")
        base.save(
            args.out / "service.json",
            dict(
                url=f"http://localhost:{args.port}",
                database=database.name,
                pid=os.getpid(),
                ready=True,
                normal_product=True,
                max_calls=64,
                max_safe_yuan="2.50",
            ),
        )
        (args.out / "commands").mkdir(exist_ok=True)
        print("R1_REAL_SERVICE_READY", args.port, flush=True)
        while not (args.out / "stop-requested").exists():
            for command in sorted((args.out / "commands").glob("*.json")):
                if command.with_suffix(".done").exists():
                    continue
                try:
                    handler = importlib.reload(importlib.import_module("benchmarks.r1_retrieval"))
                    handler.run_command(study, base.read(command))
                except Exception as exc:
                    base.save(
                        command.with_suffix(".error"),
                        dict(
                            error_type=type(exc).__name__,
                            safe_code=str(exc)
                            if isinstance(exc, (ValueError, RuntimeError))
                            else "BODY_WITHHELD",
                        ),
                    )
                    print("R1_COMMAND_FAILED", command.name, type(exc).__name__, flush=True)
                finally:
                    command.with_suffix(".done").write_text("finished", encoding="utf8")
                    base.save(args.out / "accounting-summary.json", study.budget.summary())
            time.sleep(0.3)
        study.budget_fault.set()
        server.should_exit = True
        thread.join(10)


if __name__ == "__main__":
    main()
