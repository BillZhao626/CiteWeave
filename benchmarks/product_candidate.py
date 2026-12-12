"""Explicit local product composition, arbitrary new questions, no implicit grant.

Uses the normal API, Interpreter, retrieval, Writer and Acceptance. Without a
new bound Owner authorization it rejects dispatch before admitting a turn. It
does not borrow any of the sealed experiment grants or manufacture answers.
"""

import argparse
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
from uuid import UUID, uuid4

import uvicorn
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, text
from starlette.responses import JSONResponse

from benchmarks import memory_study as base
from benchmarks import memory_transition as previous
from benchmarks import system_quality as quality
from citeweave import conversations as core
from citeweave.api import create_app
from citeweave.conversation_contract import Acceptance, CoreConflict, Scope
from citeweave.conversation_models import ConversationAcceptanceRow
from citeweave.costs import maximum_cost
from citeweave.db import migrate, transaction
from citeweave.domain import VersionRow
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, exposure
from citeweave.local_research import configure_research
from citeweave.settings import ROOT, settings
from citeweave.source_policy import require_external_model_versions

PHASE_INPUT, PHASE_OUTPUT = 78000, 6144
TURN_PEAK = maximum_cost(PHASE_INPUT, PHASE_OUTPUT)


class OwnerAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: str = Field(pattern="^APPROVED$")
    id: str = Field(min_length=1)
    owner_request_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    manifest_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    journal_directory: Path
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    max_calls: int = Field(gt=0, le=93, strict=True)
    max_yuan: Decimal = Field(gt=0, le=Decimal("7.124116"))

    @model_validator(mode="after")
    def finite(self):
        if not self.issued_at < self.expires_at <= self.issued_at + timedelta(hours=24):
            raise ValueError("candidate_authorization_window")
        return self


def source_identity():
    paths = subprocess.run(
        ["git", "ls-files", "src/citeweave", "prompts"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    paths.extend(
        [
            "benchmarks/product_candidate.py",
            "benchmarks/memory_study.py",
            "benchmarks/system_quality.py",
            "benchmarks/memory_replacement.py",
            "benchmarks/memory_transition.py",
        ]
    )
    return {p: base.sha((ROOT / p).read_bytes()) for p in paths}


def prior_authority(continued_from=None, *, profile=None, checkpoint=None):
    inherited = previous.verified_history()
    root = ROOT / ".runtime/memory-state-use-live-20261212"
    grant = RecoveryCampaignGrant.model_validate(base.read(root / "grant.json"))
    budget = SettledCampaignBudget(root, grant)
    rows = budget.evidence()
    budget.check_unresolved(rows)
    reserved = [r for r in rows if r["kind"] == "RESERVED"]
    if (
        len(reserved) != 8
        or exposure(root, rows, reserved) != Decimal("0.128338")
        or set(budget._states(rows).values()) != {"COMPLETED"}
        or not (root / "closed-phase.json").is_file()
    ):
        raise ValueError("candidate_prior_settlement_identity")
    result = dict(
        prior_calls=inherited["prior_calls"] + 8,
        prior_safe_yuan=str(Decimal(inherited["prior_peak_usage_yuan"]) + Decimal("0.128338")),
        prior_shared_calls=57,
        prior_shared_safe_yuan="0.855914",
        original_total_calls=300,
        original_total_safe_yuan="10",
        sealed_unused_slot_not_reused=True,
    )
    if continued_from is None:
        return result
    expected = (
        ROOT
        / ".runtime"
        / (
            "product-reference-ready-20261212"
            if profile == "reference"
            else "product-candidate-ready-20261212"
        )
    )
    if continued_from.resolve() != expected or checkpoint.resolve() != expected:
        raise ValueError("candidate_final_continuation_identity")
    parents = []
    for name in ("product-reference-ready-20261212", "product-candidate-ready-20261212"):
        parent = ROOT / ".runtime" / name
        closed = base.read(parent / "closed-phase.json")
        if closed.get("model_grant_issued") is not True:
            raise ValueError("candidate_final_parent_not_sealed")
        old = RecoveryCampaignGrant.model_validate(base.read(parent / "grant.json"))
        journal = SettledCampaignBudget(parent, old)
        events = journal.evidence()
        journal.check_unresolved(events)
        reservations = [r for r in events if r["kind"] == "RESERVED"]
        parents.append(
            dict(
                root=str(parent),
                calls=len(reservations),
                safe_yuan=str(exposure(parent, events, reservations)),
                call_ceiling=old.rag_calls,
                fee_ceiling=str(old.max_yuan),
                proofs={
                    name: base.sha((parent / name).read_bytes())
                    for name in (
                        "grant.json",
                        "campaign-journal.jsonl",
                        "closed-phase.json",
                        "resume.private.json",
                    )
                },
            )
        )
    own = next(p for p in parents if Path(p["root"]) == expected)
    result.update(
        prior_calls=result["prior_calls"] + sum(p["calls"] for p in parents),
        prior_safe_yuan=str(
            Decimal(result["prior_safe_yuan"]) + sum((Decimal(p["safe_yuan"]) for p in parents), Decimal(0))
        ),
        continuation_calls_remaining=own["call_ceiling"] - own["calls"],
        continuation_safe_yuan_remaining=str(Decimal(own["fee_ceiling"]) - Decimal(own["safe_yuan"])),
        sealed_final_batch_parents=parents,
        continuation_is_remainder_not_additional_authority=True,
    )
    return result


def configure(config, profile):
    configure_research(config)
    memory = profile in {"memory-v1", "memory-return", "combined"}
    config.interpretation_memory_lifecycle = memory
    config.interpretation_state_replacements = memory
    config.interpretation_state_use_profile = (
        "exclusive-return-v2"
        if profile in {"memory-return", "combined"}
        else "exclusive-v1"
        if memory
        else "legacy-v1"
    )
    config.structural_source_corridor_completion = profile in {"evidence", "combined"}
    config.structural_scoped_clause_completion = False
    config.structural_ordinary_seed_profile = "ranked-five-v1"
    config.interpretation_source_balanced_routes = True
    config.refusal_protocol = "terminal-optional-v2"  # Common protocol protection, separately attributed.
    config.structural_context_tokenizer = "local-bge-v1"
    models = base.read(ROOT / ".runtime/models.json")
    config.structural_context_tokenizer_path = (
        Path(models["BAAI/bge-reranker-v2-m3"]["local_path"]) / "tokenizer.json"
    )
    config.model_attempts = 1
    config.model_read_timeout_seconds = config.structural_rerank_timeout_seconds = 60
    config.structural_retrieval_timeout_seconds = 90


class InteractiveCandidate(base.Study):
    def __init__(self, args, config, manifest, prior, database):
        super().__init__(args, {}, config)
        self.manifest, self.prior, self.database = manifest, prior, database
        self.authority_hash = None
        self.authority = self.budget = None
        self.activation_lock = threading.Lock()

    def capture_durable_run(self, run):
        with transaction() as db:
            require_owned_database(db.connection())
            accepted = db.scalar(
                select(ConversationAcceptanceRow).where(ConversationAcceptanceRow.run_id == run.id)
            )
            phases = [
                dict(p)
                for p in db.execute(
                    text(
                        "SELECT id,phase,state,request_hash,result_hash,input_tokens,output_tokens,usage,reserved_yuan,error_code,created_at FROM cw4_provider_phases WHERE conversation_run_id=:run ORDER BY created_at,id"
                    ),
                    {"run": run.id},
                ).mappings()
            ]
            base.save(
                self.out / "runs" / str(run.id) / "published-state.json",
                None if accepted is None else Acceptance.model_validate(accepted).model_dump(mode="json"),
            )
            base.save(self.out / "runs" / str(run.id) / "phase-ledger.json", phases)

    def activate_authority(self):
        with self.activation_lock:
            self._activate_authority()

    def _activate_authority(self):
        path = self.args.authorization
        if path is None or not path.is_file():
            raise CoreConflict("candidate_new_model_authorization_required")
        actual = base.sha(path.read_bytes())
        if self.authority_hash is not None:
            if actual != self.authority_hash:
                raise CoreConflict("candidate_authorization_changed")
            if self.authority.expires_at <= datetime.now(timezone.utc):
                raise CoreConflict("candidate_authorization_expired")
            return
        owner = OwnerAuthorization.model_validate(base.read(path))
        if owner.manifest_sha256 != self.manifest or owner.journal_directory.resolve() != self.out.resolve():
            raise CoreConflict("candidate_authorization_binding")
        if not owner.issued_at <= datetime.now(timezone.utc) < owner.expires_at:
            raise CoreConflict("candidate_authorization_expired")
        if (
            owner.max_calls + self.prior["prior_calls"] > 300
            or owner.max_yuan + Decimal(self.prior["prior_safe_yuan"]) > 10
        ):
            raise CoreConflict("candidate_original_total_ceiling")
        if "continuation_calls_remaining" in self.prior and (
            owner.max_calls > self.prior["continuation_calls_remaining"]
            or owner.max_yuan > Decimal(self.prior["continuation_safe_yuan_remaining"])
        ):
            raise CoreConflict("candidate_final_batch_remainder_exceeded")
        grant = RecoveryCampaignGrant(
            id=owner.id,
            owner_request_sha256=owner.owner_request_sha256,
            manifest_sha256=self.manifest,
            journal_directory=self.out,
            owned_database=self.database,
            issued_at=owner.issued_at,
            expires_at=owner.expires_at,
            rag_calls=owner.max_calls,
            judge_calls=0,
            input_tokens=64000 * owner.max_calls,
            output_tokens=4096 * owner.max_calls,
            max_yuan=owner.max_yuan,
            judge_yuan=Decimal(0),
            pilot_calls=1,
            pilot_yuan=Decimal("0.01"),
        )
        if (self.out / "grant.json").exists():
            raise CoreConflict("candidate_existing_grant_must_not_be_reissued")
        self.budget = SettledCampaignBudget(self.out, grant)
        base.save(self.out / "grant.json", grant.model_dump(mode="json"))
        self.authority, self.authority_hash = owner, actual

    def guard(self, workspace, cid, request):
        self.activate_authority()
        if self.budget_fault.is_set() or workspace != self.config.workspace_id:
            raise CoreConflict("candidate_not_dispatchable")
        if source_identity() != base.read(self.out / "candidate-source-identity.json"):
            raise CoreConflict("candidate_source_identity_changed")
        if base.sha((self.out / "document-bindings.json").read_bytes()) != self.bindings_hash:
            raise CoreConflict("candidate_source_bindings_changed")
        for parent in self.prior.get("sealed_final_batch_parents", []):
            if any(
                base.sha((Path(parent["root"]) / name).read_bytes()) != checksum
                for name, checksum in parent["proofs"].items()
            ):
                raise CoreConflict("candidate_sealed_parent_changed")
        rows = self.budget.evidence()
        self.budget.check_unresolved(rows)
        reserved = [r for r in rows if r["kind"] == "RESERVED"]
        if (
            len(reserved) + 2 > self.authority.max_calls
            or exposure(self.out, rows, reserved) + TURN_PEAK > self.authority.max_yuan
        ):
            raise CoreConflict("candidate_full_turn_budget_unavailable")
        bindings = {v: entry for entry in self.source.values() for v in entry["scope"].version_ids}
        if not request.scope.version_ids or any(
            v not in bindings or bindings[v]["scope"].kb_id != request.scope.kb_id
            for v in request.scope.version_ids
        ):
            raise CoreConflict("candidate_source_scope_not_registered")
        with transaction() as db:
            require_owned_database(db.connection())
            require_external_model_versions(db, workspace, request.scope.version_ids)
            for identity in request.scope.version_ids:
                version = db.get(VersionRow, identity)
                if (
                    version is None
                    or version.status != "READY"
                    or version.source_sha256 != bindings[identity]["sha256"]
                ):
                    raise CoreConflict("candidate_source_identity_conflict")
        notices = sorted({bindings[v]["attribution"] for v in request.scope.version_ids})
        return {"arm": "interactive"}, {"attribution": "\n\n".join(notices)}

    def configure_runtime_policy(self, policy):
        from citeweave.conversation_runtime import PhasePlan

        return policy.model_copy(
            update=dict(
                max_input_tokens=PHASE_INPUT,
                history_group_member_cap=16,  # Common to reference and candidate; full closure stays intact.
                phases=(
                    PhasePlan(
                        purpose="interpretation", input_tokens=64000, output_tokens=2048, timeout_seconds=45
                    ),
                    PhasePlan(
                        purpose="generation", input_tokens=14000, output_tokens=4096, timeout_seconds=75
                    ),
                ),
                history_recall="lexical-v1"
                if self.args.profile in {"memory-v1", "memory-return", "combined"}
                else "current-v1",
                max_yuan=TURN_PEAK,
                authorization_deadline=min(policy.authorization_deadline, self.authority.expires_at),
            )
        )

    def execute(self, workspace, run):
        self.guard(workspace, run.conversation_id, core.execution_input(workspace, run)[0])
        quality.ACTIVE.root = self.out / "runs" / str(run.id)
        base.save(
            quality.ACTIVE.root / "effective-profile.json",
            dict(
                profile=self.args.profile,
                no_frozen_question_whitelist=True,
                no_seeded_state=True,
                manifest_sha256=self.manifest,
            ),
        )
        try:
            return super().execute(workspace, run)
        finally:
            try:
                self.capture_durable_run(run)
            except Exception as exc:
                # The business commit stays authoritative. Record the diagnostic
                # failure and fence further spending rather than hiding it or
                # converting an accepted answer into a new external retry.
                self.budget_fault.set()
                logging.error("candidate_capture_failure class=%s", type(exc).__name__)
            quality.ACTIVE.root = None


def candidate_app(study, token=None, workspace=None):
    app = create_app(token, workspace, conversation_runtime=study)

    @app.middleware("http")
    async def registered_model_paths(request, call_next):
        # This composition funds the normal Conversation pipeline. Alternate
        # model entry points cannot bypass its new authorization and journal.
        # Original application defaults/read/upload/index/citation routes stay intact.
        if request.method == "POST" and request.url.path in {"/v1/queries", "/v1/agent-runs"}:
            identity, code = str(uuid4()), "candidate_model_path_not_authorized"
            return JSONResponse(
                {"error": {"code": code, "message": code, "retryable": False}, "request_id": identity},
                status_code=403,
                headers={
                    "X-Request-ID": identity,
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                    "X-Frame-Options": "DENY",
                },
            )
        return await call_next(request)

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out", "configuration", "checkpoint", "tokenizer"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--continued-from", type=Path)
    parser.add_argument(
        "--profile",
        choices=["reference", "memory-v1", "memory-return", "evidence", "combined"],
        default="combined",
    )
    parser.add_argument("--port", type=int, default=18754)
    args = parser.parse_args()
    if not args.out.resolve().is_relative_to(ROOT / ".runtime") or args.out.exists():
        raise ValueError("new_ignored_candidate_directory_required")
    if args.continued_from is not None and args.out.resolve() != ROOT / ".runtime" / (
        "product-reference-final-20261212"
        if args.profile == "reference"
        else "product-candidate-final-20261212"
    ):
        raise ValueError("candidate_single_final_remainder_root_required")
    args.out.mkdir(parents=True)
    private, checkpoint = base.read(args.configuration), base.read(args.checkpoint / "resume.private.json")
    os.environ.update({k: v for k, v in private.items() if k not in {"DEEPSEEK_API_KEY", "CW_DATABASE_URL"}})
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    broker = private["CW_BROKER_URL"].rsplit("/", 1)[0]
    os.environ["CW_BROKER_URL"] = f"{broker}/{args.port % 16}"
    config = settings()
    config.blob_root, config.web_root = Path(checkpoint["blob_root"]), ROOT / "apps/web/dist"
    config.workspace_id = UUID(checkpoint["workspace_id"])
    configure(config, args.profile)
    identity = source_identity()
    base.save(args.out / "candidate-source-identity.json", identity)
    manifest = dict(
        profile=args.profile,
        source_identity=identity,
        checkpoint_sha256=checkpoint["dump_sha256"],
        no_seeded_future_state=True,
        normal_product_api=True,
        common_publication_protocol="terminal-optional-v2",
        continued_from=str(args.continued_from.resolve()) if args.continued_from else None,
        document_bindings_sha256=base.sha((args.checkpoint / "document-bindings.json").read_bytes()),
    )
    base.save(args.out / "candidate-manifest.json", manifest)
    manifest_hash = base.sha((args.out / "candidate-manifest.json").read_bytes())
    prior = prior_authority(args.continued_from, profile=args.profile, checkpoint=args.checkpoint)
    base.save(args.out / "prior-authority.json", prior)
    sys.path.insert(0, str(ROOT / "scripts"))
    from ci_owned_services import check

    resource = base.read(args.configuration.parent / "resource-postgres.json")
    for name in ("postgres", "redis", "qdrant"):
        check(base.read(args.configuration.parent / f"resource-{name}.json"))
    base.instrument_history(args.out)
    quality.install_observer()
    with owned_database(private["CW_TEST_POSTGRES_ADMIN_URL"]) as db:
        dump = args.checkpoint / "database.private.dump"
        if base.sha(dump.read_bytes()) != checkpoint["dump_sha256"]:
            raise ValueError("candidate_checkpoint_hash")
        with dump.open("rb") as stream:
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
                stdin=stream,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=90,
            )
        if restored.returncode:
            raise ValueError("candidate_restore_failed_body_withheld")
        with transaction() as session:
            require_owned_database(session.connection())
            rows = [
                dict(r)
                for r in session.execute(
                    text("SELECT id,run_id,conversation_id,state,result FROM cw5_acceptances ORDER BY id")
                ).mappings()
            ]
        if (
            base.sha(json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode("utf8"))
            != checkpoint["acceptance_sha256"]
        ):
            raise ValueError("candidate_acceptance_identity")
        migrate()
        study = InteractiveCandidate(args, config, manifest_hash, prior, db.name)
        bindings = base.read(args.checkpoint / "document-bindings.json")
        study.source = {
            f: {**entry, "scope": Scope.model_validate(entry["scope"])} for f, entry in bindings.items()
        }
        (args.out / "document-bindings.json").write_bytes(
            (args.checkpoint / "document-bindings.json").read_bytes()
        )
        study.bindings_hash = base.sha((args.out / "document-bindings.json").read_bytes())
        if study.bindings_hash != manifest["document_bindings_sha256"]:
            raise ValueError("candidate_source_binding_copy_identity")
        app = candidate_app(study)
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
            raise RuntimeError("candidate_app_start_failure")
        worker_env = {
            **os.environ,
            "PYTHONPATH": str(ROOT / "src"),
            "CW_DATABASE_URL": db.url.render_as_string(hide_password=False),
            "CW_BLOB_ROOT": str(config.blob_root),
            "CW_WORKSPACE_ID": str(config.workspace_id),
            "DEEPSEEK_API_KEY": "",
        }
        with (args.out / "worker.log").open("xb") as log:
            worker = subprocess.Popen(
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
        base.save(
            args.out / "service.json",
            dict(
                url=f"http://127.0.0.1:{args.port}",
                pid=os.getpid(),
                ready=True,
                database=db.name,
                profile=args.profile,
                model_authorization="REQUIRED_NEW_EXPLICIT_GRANT",
                manifest_sha256=manifest_hash,
                restored_acceptances=len(rows),
            ),
        )
        print("INTERACTIVE_CANDIDATE_PREPARED", args.port, "MODEL_AUTHORIZATION_REQUIRED", flush=True)
        try:
            while not (args.out / "stop-requested").exists():
                time.sleep(0.3)
        finally:
            study.budget_fault.set()
            server.should_exit = True
            while thread.is_alive():
                thread.join(1)  # Drain already admitted work; never cut a live provider request.
            worker.terminate()
            worker.wait(15)
            dump = args.out / "database.private.dump"
            with dump.open("wb") as stream:
                saved = subprocess.run(
                    [
                        "docker",
                        "exec",
                        resource["id"],
                        "pg_dump",
                        "-U",
                        "postgres",
                        "-Fc",
                        "--dbname",
                        db.name,
                    ],
                    stdout=stream,
                    stderr=subprocess.PIPE,
                    timeout=90,
                )
            if saved.returncode:
                raise ValueError("candidate_checkpoint_failed_body_withheld")
            with transaction() as session:
                require_owned_database(session.connection())
                accepted = [
                    dict(r)
                    for r in session.execute(
                        text("SELECT id,run_id,conversation_id,state,result FROM cw5_acceptances ORDER BY id")
                    ).mappings()
                ]
            base.save(
                args.out / "resume.private.json",
                dict(
                    workspace_id=str(config.workspace_id),
                    blob_root=str(config.blob_root),
                    dump_sha256=base.sha(dump.read_bytes()),
                    acceptance_sha256=base.sha(
                        json.dumps(accepted, sort_keys=True, ensure_ascii=False, default=str).encode("utf8")
                    ),
                ),
            )
            base.save(
                args.out / "closed-phase.json",
                dict(
                    restored_acceptances=len(rows),
                    closed_acceptances=len(accepted),
                    model_grant_issued=study.budget is not None,
                ),
            )
            if study.budget is not None:
                base.save(args.out / "accounting-summary.json", study.budget.summary())


if __name__ == "__main__":
    main()
