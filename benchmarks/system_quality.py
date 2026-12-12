"""Finite system-quality campaign using normal authenticated product turns.

The parent process owns one disposable database. Commands are local experiment
controls, never API permissions or a substitute for the durable product ledger.
All arms are serial. Live scripts start empty and never call fixture_history.
"""

import argparse
import importlib
import json
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import uvicorn

from benchmarks import memory_study as base
from citeweave.api import create_app
from citeweave.db import migrate, transaction
from citeweave.evaluation.foundation.database_safety import owned_database
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.local_research import configure_research
from citeweave.settings import ROOT, settings

SPEC = ROOT / "benchmarks/system_quality_cases.json"
ARMS = {"A": "current-v1", "B": "lexical-v1", "C": "current-v1", "D": "lexical-v1"}
base.PROFILE.update(ARMS)
ACTIVE = threading.local()


def frozen_spec():
    value = base.read(SPEC)
    inherited = base.read(base.CASES)
    lookup = {c["id"]: c for g in ("development", "confirmation") for c in inherited[g]}
    lookup.update({c["id"]: c for c in base.read(base.SERIAL)["cases"]})
    value["sources"] = inherited["sources"]
    value["fillers"] = inherited["fillers"]
    value["historical"] = [dict(lookup[i], exposure="EXPOSED_HISTORICAL") for i in value["historical_ids"]]
    value["confirmation"] = [dict(c, exposure="FROZEN_NEW_QUESTION_CONFIRMATION") for c in value["new_cases"]]
    value["lifecycle_scenarios"].append(base.read(ROOT / "benchmarks/system_quality_followup.json")["case"])
    return value


class QualityStudy(base.Study):
    def execute(self, workspace, run):
        entry = self.by_conversation[run.conversation_id]
        arm = entry["arm"]
        self.config.interpretation_memory_lifecycle = arm in {"B", "D"}
        # This flag is read only by the explicit candidate selector, when installed.
        self.config.structural_scoped_clause_completion = arm in {"C", "D"}
        self.config.structural_ordinary_seed_profile = self.args.retrieval_profile
        ACTIVE.root = self.out / "runs" / str(run.id)
        try:
            return super().execute(workspace, run)
        finally:
            ACTIVE.root = None


def install_observer():
    """Save actual candidates/text/Pack; never use Gold to affect selection."""
    from citeweave import structural_retrieval as module

    original = module.StructuralRetriever.retrieve
    if getattr(original, "quality_observer", False):
        return

    def observed(self, question, version_ids):
        self.capture_selection = True
        try:
            return original(self, question, version_ids)
        finally:
            root = getattr(ACTIVE, "root", None)
            if root and self.selection_inputs:
                started = time.perf_counter()
                all_ids = {eid for c in self.candidates for eid in c.evidence_ids}
                atoms = self.repository.atoms(all_ids)
                value = dict(
                    query=question,
                    snapshot=self.snapshot.model_dump(mode="json"),
                    candidates=[c.model_dump(mode="json") for c in self.candidates],
                    ordered=self.selection_inputs["ordered"],
                    atoms={
                        eid: dict(text=a.text, version_id=a.version_id, evidence=a.evidence)
                        for eid, a in atoms.items()
                    },
                    pack=self.pack.model_dump(mode="json") if self.pack else None,
                    observation_ms=round((time.perf_counter() - started) * 1000, 3),
                )
                directory = root / "retrieval"
                directory.mkdir(parents=True, exist_ok=True)
                index = len(list(directory.glob("*.json"))) + 1
                base.save(directory / f"{index:02}.json", value)

    observed.quality_observer = True
    module.StructuralRetriever.retrieve = observed


def head_at(path):
    return base.read(path / "conversation.json")["body"].get("head_id")


def durable_turn(study, client, path, cid, question, family, head, key):
    outcome = base.run_turn(study, client, path, cid, question, family, head, key)
    if outcome.get("run_id"):
        from sqlalchemy import select

        from citeweave.conversation_models import ConversationAcceptanceRow

        with transaction() as db:
            base.require_owned_database(db.connection())
            acceptance = db.scalar(
                select(ConversationAcceptanceRow).where(
                    ConversationAcceptanceRow.run_id == UUID(outcome["run_id"])
                )
            )
            base.save(
                path / "published-state.json",
                None
                if acceptance is None
                else dict(
                    acceptance_id=str(acceptance.id),
                    run_id=str(acceptance.run_id),
                    conversation_id=str(acceptance.conversation_id),
                    state=acceptance.state,
                ),
            )
    return outcome


def case_run(study, case, arm):
    path = study.out / "positions" / case["id"] / arm
    path.mkdir(parents=True, exist_ok=False)
    with base.client_for(study) as client:
        cid = base.new_conversation(client, f"quality-{study.out.name}-{case['id']}-{arm}")
        if "prior" in case:
            head, history, gold = base.fixture_history(study, cid, case)
            base.save(
                path / "prefix-fixture.json",
                dict(
                    origin="AUTHORED_DURABLE_INTENT_FIXTURE",
                    turns=history,
                    gold=gold.model_dump(mode="json") if gold else None,
                ),
            )
        else:
            head, gold = None, None
        study.by_conversation[cid] = dict(arm=arm, questions={case["question"]: case["family"]}, oracle=gold)
        outcome = durable_turn(
            study, client, path, cid, case["question"], case["family"], head, f"quality-{case['id']}-{arm}"
        )
        print(case["id"], arm, outcome["status"], flush=True)
        return dict(
            case_id=case["id"], arm=arm, origin=case.get("exposure", "EXPOSED_DEVELOPMENT"), **outcome
        )


def trajectory_run(study, case, arm, *, lifecycle=False):
    parent = study.out / ("lifecycle" if lifecycle else "live") / case["id"] / arm
    parent.mkdir(parents=True, exist_ok=False)
    outcomes = []
    with base.client_for(study) as client:
        cid, head = None, None
        questions = [q if isinstance(q, str) else q["question"] for q in case["turns"]]
        for index, question in enumerate(questions, 1):
            if cid is None or case.get("new_session_at") == index:
                cid = base.new_conversation(client, f"quality-{case['id']}-{arm}-{index}")
                head = None
                study.by_conversation[cid] = dict(arm=arm, questions={q: case["family"] for q in questions})
            path = parent / f"turn-{index:02}"
            outcome = durable_turn(
                study,
                client,
                path,
                cid,
                question,
                case["family"],
                head,
                f"quality-{case['id']}-{arm}-{index}",
            )
            head = head_at(path) if (path / "conversation.json").exists() else head
            outcomes.append(dict(parent_id=case["id"], round=index, arm=arm, **outcome))
            base.save(parent / "trajectory.json", dict(origin="FULLY_LIVE_NO_SEEDED_STATE", turns=outcomes))
            print(case["id"], arm, index, outcome["status"], flush=True)
    return outcomes


def local_retrieval(study, command, destination):
    """Provider-free acquisition diagnostics; not an end-to-end answer score."""
    from citeweave import schemas
    from citeweave.model_client import ModelGateway
    from citeweave.structural_repository import capture
    from citeweave.structural_retrieval import StructuralRetriever

    family = command["family"]
    scope = study.source[family]["scope"]
    model = ModelGateway()
    body = schemas.QueryCreate(
        kb_id=scope.kb_id, question=command["question"], profile="telecom-structural-v1"
    )
    with transaction() as db:
        snapshot = capture(
            db, study.config.workspace_id, body, list(scope.version_ids), model.query_tokens(body.question)
        )
    study.config.structural_scoped_clause_completion = command.get("candidate", False)
    retriever = StructuralRetriever(snapshot, capture_selection=True)
    ACTIVE.root = destination
    try:
        retriever.retrieve(body.question, [str(i) for i in scope.version_ids])
    finally:
        ACTIVE.root = None
    return dict(kind="PROVIDER_FREE_COMPONENT_DIAGNOSTIC", query=body.question)


def execute_command(study, command, destination):
    if getattr(study.args, "memory_transition_study", False):
        from benchmarks.memory_transition import execute_command as transition_command

        return transition_command(study, command, destination)
    if getattr(study.args, "memory_replacement_study", False):
        from benchmarks.memory_replacement import execute_command as replacement_command

        return replacement_command(study, command, destination)
    if study.args.evidence_neighborhood:
        from benchmarks.evidence_neighborhood import execute_command as neighborhood_command

        return neighborhood_command(study, command, destination)
    if study.args.evidence_microstudy:
        from benchmarks.evidence_microstudy import execute_command as micro_command

        return micro_command(study, command, destination)
    mode = command["mode"]
    if mode == "cases":
        cases = study.spec[command.get("suite", "historical")]
        if "ids" in command:
            cases = [c for c in cases if c["id"] in command["ids"]]
            if len(cases) != len(set(command["ids"])):
                raise ValueError("unknown_case_id")
        rows = []
        for index, case in enumerate(cases):
            arms = command.get("arms", ["A", "D"])
            for arm in arms if index % 2 == 0 else arms[::-1]:
                if arm not in ARMS:
                    raise ValueError("unknown_arm")
                rows.append(case_run(study, case, arm))
                base.save(destination / "matrix.json", rows)
        return rows
    if mode == "live":
        return trajectory_run(study, study.spec["long_conversation"], command["arm"])
    if mode == "lifecycle":
        return [
            trajectory_run(study, c, command.get("arm", "D"), lifecycle=True)
            for c in study.spec["lifecycle_scenarios"]
            if not command.get("ids") or c["id"] in command["ids"]
        ]
    if mode == "retrieval":
        return local_retrieval(study, command, destination)
    if mode == "reload":
        # Equivalent to a local dev-server source reload. Durable state, wires,
        # grant and source identities remain unchanged and the event is retained.
        for name in ("citeweave.evidence_selection", "citeweave.structural_retrieval"):
            importlib.reload(importlib.import_module(name))
        install_observer()
        return {"kind": "DEVELOPMENT_SOURCE_RELOAD", "modules": command["mode"]}
    raise ValueError("unknown_command_mode")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out", "configuration", "corpus", "rights", "tokenizer"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--max-calls", type=int, choices=range(1, 301), default=300)
    parser.add_argument("--max-yuan", type=Decimal, default=Decimal(10))
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--evidence-microstudy", action="store_true")
    parser.add_argument("--evidence-neighborhood", action="store_true")
    parser.add_argument("--memory-replacement-study", action="store_true")
    parser.add_argument("--memory-transition-study", action="store_true")
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="Restore real receipts; deny model dispatch and experiment commands",
    )
    parser.add_argument(
        "--retrieval-profile", choices=["ranked-five-v1", "adjacent-ranked-v1"], default="ranked-five-v1"
    )
    args = parser.parse_args()
    if args.memory_transition_study and (
        args.memory_replacement_study
        or args.evidence_microstudy
        or args.evidence_neighborhood
        or args.out.resolve() != ROOT / ".runtime/memory-state-use-live-20261212"
        or not args.resume_from
        or args.resume_from.resolve() != ROOT / ".runtime/memory-replacement-live-20261212"
        or args.max_calls > 8
        or args.max_yuan > Decimal("0.65")
    ):
        raise ValueError("state_use_single_owner_authorized_phase_required")
    if (
        args.memory_replacement_study
        and args.out.resolve() != ROOT / ".runtime/memory-replacement-live-20261212"
    ):
        # This explicit chat grant funds one named phase, not arbitrary new
        # journals with the same original allowance. Existing mkdir(exist_ok=False)
        # also prevents reopening its sealed/partially used journal.
        raise ValueError("memory_replacement_single_authorized_phase_required")
    if args.memory_replacement_study and (
        args.evidence_microstudy
        or args.evidence_neighborhood
        or not args.resume_from
        or args.max_calls > 10
        or args.max_yuan > Decimal("0.80")
    ):
        raise ValueError("memory_replacement_owner_grant_required")
    if args.evidence_neighborhood and (
        args.evidence_microstudy
        or not args.resume_from
        or args.max_calls > 16
        or args.max_yuan > Decimal("1.181584")
    ):
        raise ValueError("neighborhood_owner_grant_required")
    if args.evidence_microstudy and (
        not args.resume_from or args.max_calls > 24 or args.max_yuan > Decimal("1.50")
    ):
        raise ValueError("micro_owner_grant_required")
    if args.read_only and not args.resume_from:
        raise ValueError("read_only_requires_actual_checkpoint")
    if not 0 < args.max_yuan <= 10:
        raise ValueError("owner_fee_ceiling")
    args.out = args.out.resolve()
    if ".runtime" not in args.out.parts:
        raise ValueError("ignored_receipts_required")
    args.out.mkdir(parents=True, exist_ok=False)
    private = base.read(args.configuration)
    os.environ.update({k: v for k, v in private.items() if k not in {"DEEPSEEK_API_KEY", "CW_DATABASE_URL"}})
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    broker = private["CW_BROKER_URL"].rsplit("/", 1)[0]
    os.environ["CW_BROKER_URL"] = f"{broker}/{args.port % 16}"
    config = settings()
    if not args.read_only and not config.deepseek_api_key.get_secret_value():
        raise ValueError("deepseek_key_missing")
    checkpoint = base.read(args.resume_from / "resume.private.json") if args.resume_from else None
    config.blob_root = Path(checkpoint["blob_root"]) if checkpoint else args.out / "blobs"
    config.web_root = ROOT / "apps/web/dist"
    from uuid import uuid4

    config.workspace_id = UUID(checkpoint["workspace_id"]) if checkpoint else uuid4()
    configure_research(config)
    config.structural_ordinary_seed_profile = args.retrieval_profile
    config.interpretation_source_balanced_routes = True
    config.model_attempts = 1
    config.model_read_timeout_seconds = 60
    config.structural_rerank_timeout_seconds = 60
    config.structural_retrieval_timeout_seconds = 90
    spec = frozen_spec()
    StudyClass = QualityStudy
    if args.memory_transition_study:
        from benchmarks.memory_transition import TransitionStudy, source_identity, verified_history
        from benchmarks.memory_transition import spec as transition_spec

        spec = transition_spec()
        StudyClass = TransitionStudy
        base.save(args.out / "settlement-authority.json", verified_history())
        base.save(args.out / "candidate-source-identity.json", source_identity())
    if args.memory_replacement_study:
        from benchmarks.memory_replacement import ReplacementStudy, source_identity, verified_history
        from benchmarks.memory_replacement import spec as replacement_spec

        spec = replacement_spec()
        StudyClass = ReplacementStudy
        base.save(args.out / "settlement-authority.json", verified_history())
        base.save(args.out / "candidate-source-identity.json", source_identity())
    if args.evidence_microstudy:
        from benchmarks.evidence_microstudy import MicroStudy, verified_history
        from benchmarks.evidence_microstudy import spec as micro_spec

        spec = micro_spec()
        StudyClass = MicroStudy
        base.save(args.out / "settlement-authority.json", verified_history())
    if args.evidence_neighborhood:
        from benchmarks.evidence_neighborhood import NeighborhoodStudy, source_identity, verified_history
        from benchmarks.evidence_neighborhood import spec as neighborhood_spec

        spec = neighborhood_spec()
        if args.resume_from.resolve() == ROOT / ".runtime/evidence-neighborhood-resume-20261212":
            spec["execution_control"] = dict(
                reason="One proved pre-connect reservation still consumes the finite count and full hold",
                fully_autonomous_confirmation="ASY04 T/U",
                fixed_actual_interpreter_control="ASY05 U actual Interpreter reused for T only after full request-byte identity proof",
                classification="ASY05 is a fixed-intent pair; do not report both arms as autonomous",
                questions_and_required_aspects_unchanged=True,
            )
        StudyClass = NeighborhoodStudy
        authority = verified_history(args.resume_from)
        if args.max_calls > authority["maximum_new_calls"] or args.max_yuan > Decimal(
            authority["maximum_new_peak_exposure_yuan"]
        ):
            raise ValueError("neighborhood_cumulative_authorization_exhausted")
        base.save(args.out / "settlement-authority.json", authority)
        base.save(args.out / "candidate-source-identity.json", source_identity())
    base.save(args.out / "frozen-manifest.json", spec)
    manifest = (args.out / "frozen-manifest.json").read_bytes()
    study = StudyClass(args, spec, config)
    study.observation_context = ACTIVE
    base.instrument_history(args.out)
    install_observer()
    with owned_database(private["CW_TEST_POSTGRES_ADMIN_URL"]) as db:
        if checkpoint:
            from ci_owned_services import check

            resource = base.read(args.configuration.parent / "resource-postgres.json")
            check(resource)
            dump = args.resume_from / "database.private.dump"
            if base.sha(dump.read_bytes()) != checkpoint["dump_sha256"]:
                raise ValueError("owned_resume_dump_identity")
            with transaction() as session:
                base.require_owned_database(session.connection())
            with dump.open("rb") as source:
                restored = subprocess.run(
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
            if restored.returncode:
                raise ValueError("owned_resume_restore_failed_body_withheld")
            from sqlalchemy import text

            with transaction() as session:
                base.require_owned_database(session.connection())
                rows = [
                    dict(row)
                    for row in session.execute(
                        text("SELECT id,run_id,conversation_id,state,result FROM cw5_acceptances ORDER BY id")
                    ).mappings()
                ]
            actual = base.sha(
                json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode("utf8")
            )
            if actual != checkpoint["acceptance_sha256"]:
                raise ValueError("owned_resume_acceptance_identity")
            base.save(
                args.out / "resume-verification.json",
                dict(
                    dump_sha256=checkpoint["dump_sha256"],
                    acceptance_sha256=actual,
                    accepted_rows=len(rows),
                    identity="EXACT_RESTORED_ACTUAL_ACCEPTANCES_NOT_SEEDED_MEMORY",
                ),
            )
        migrate()
        now = datetime.now(timezone.utc)
        grant = RecoveryCampaignGrant(
            id="system-quality-" + db.name,
            manifest_sha256=base.sha(manifest),
            owner_request_sha256=base.sha(
                (
                    ROOT
                    / "docs"
                    / (
                        "ADR_GROUNDED_STATE_REPLACEMENT.md"
                        if args.memory_replacement_study or args.memory_transition_study
                        else "EVIDENCE_CONTINUATION_20261212.md"
                        if args.evidence_microstudy or args.evidence_neighborhood
                        else "MEMORY_RETRIEVAL_EXECPLAN.md"
                    )
                ).read_bytes()
            ),
            journal_directory=args.out,
            owned_database=db.name,
            issued_at=now,
            expires_at=now + timedelta(hours=8),
            rag_calls=args.max_calls,
            judge_calls=0,
            input_tokens=4_000_000,
            output_tokens=1_000_000,
            max_yuan=args.max_yuan,
            judge_yuan=Decimal(0),
            pilot_calls=1,
            pilot_yuan=Decimal("0.01"),
        )
        if (
            args.evidence_microstudy
            or args.evidence_neighborhood
            or args.memory_replacement_study
            or args.memory_transition_study
        ):
            from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget

            study.budget = SettledCampaignBudget(args.out, grant)
        else:
            study.budget = base.StudyBudget(args.out, grant)
        base.save(args.out / "grant.json", grant.model_dump(mode="json"))
        app = create_app(conversation_runtime=study)
        logging.getLogger("citeweave").setLevel(logging.WARNING)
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
            raise RuntimeError("owned_app_start_failure")
        worker_env = {
            **os.environ,
            "PYTHONPATH": str(ROOT / "src"),
            "CW_DATABASE_URL": db.url.render_as_string(hide_password=False),
            "CW_BLOB_ROOT": str(config.blob_root),
            "CW_WORKSPACE_ID": str(config.workspace_id),
            "DEEPSEEK_API_KEY": "",
        }
        with (args.out / "worker.log").open("xb") as log:
            study.worker = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "celery",
                    "-A",
                    "citeweave.celery_app:app",
                    "worker",
                    "--queues=cw-ingestion",
                    "--pool=solo",
                    "--concurrency=1",
                    "--loglevel=WARNING",
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                env=worker_env,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            try:
                if checkpoint:
                    from citeweave.conversation_contract import Scope

                    bindings = base.read(args.resume_from / "document-bindings.json")
                    study.source = {
                        f: {**entry, "scope": Scope.model_validate(entry["scope"])}
                        for f, entry in bindings.items()
                    }
                    base.save(args.out / "document-bindings.json", bindings)
                else:
                    with base.client_for(study) as client:
                        base.install_sources(study, client, base.read(args.rights))
                if args.read_only:
                    study.budget_fault.set()
                base.save(
                    args.out / "service.json",
                    dict(
                        url=f"http://127.0.0.1:{args.port}",
                        pid=os.getpid(),
                        ready=True,
                        database=db.name,
                        retrieval_profile=args.retrieval_profile,
                        read_only=args.read_only,
                    ),
                )
                print("QUALITY_PRODUCT_READY", args.port, flush=True)
                commands = args.out / "commands"
                commands.mkdir()
                while not (args.out / "stop-requested").exists():
                    if args.read_only:
                        time.sleep(0.3)
                        continue
                    for command in sorted(commands.glob("*.json")):
                        destination = args.out / "jobs" / command.stem
                        if destination.exists():
                            continue
                        destination.mkdir(parents=True)
                        base.save(destination / "command.json", base.read(command))
                        try:
                            result = execute_command(study, base.read(command), destination)
                            base.save(destination / "result.json", result)
                        except Exception as exc:
                            # Do not log provider bodies, private configuration or DSNs.
                            base.save(
                                destination / "failure.json",
                                dict(
                                    error_type=type(exc).__name__,
                                    reason=str(exc)
                                    if isinstance(exc, base.BudgetBlocked)
                                    else "execution_failed_see_durable_receipts",
                                ),
                            )
                            print("COMMAND_FAILED", command.stem, type(exc).__name__, flush=True)
                        base.save(args.out / "accounting-summary.json", study.budget.summary())
                    time.sleep(0.3)
            finally:
                server.should_exit = True
                thread.join(12)
                study.worker.terminate()
                study.worker.wait(15)
                base.save(args.out / "accounting-summary.json", study.budget.summary())


if __name__ == "__main__":
    main()
