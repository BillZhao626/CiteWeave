"""One cumulative CW-01 grant, real API answers, exact accepted-prefix replay.

The old 277 requests remain sealed. This launcher cannot issue a second grant,
restart an uncertain position, borrow an old allowance or retry a model request.
"""

import argparse
import importlib
import json
import os
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import uvicorn
from sqlalchemy import text

from benchmarks import memory_study as base
from benchmarks import product_candidate as product
from benchmarks import system_quality as quality
from citeweave.conversation_contract import Scope
from citeweave.db import transaction
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, exposure
from citeweave.settings import ROOT, settings

CAMPAIGN = ROOT / ".runtime/cw01-closure-20261213"
FREEZE = ROOT / "benchmarks/cw01_confirmation.json"


@contextmanager
def campaign_database(admin_url, resume):
    if not resume:
        with owned_database(admin_url) as database:
            base.save(
                CAMPAIGN / "database-owner.private.json",
                dict(name=database.name, oid=database.oid, marker=database.marker),
            )
            yield database
        return
    from pydantic import SecretStr

    from citeweave import db as storage
    from citeweave.evaluation.foundation import database_safety as safety

    proof = base.read(CAMPAIGN / "database-owner.private.json")
    url = safety.test_admin_url(admin_url).set(database=proof["name"])
    database = safety.OwnedDatabase(proof["name"], proof["oid"], proof["marker"], url)
    grant = RecoveryCampaignGrant.model_validate(base.read(CAMPAIGN / "grant.json"))
    if grant.owned_database != database.name:
        raise ValueError("cw01_resume_grant_database_mismatch")
    budget = SettledCampaignBudget(CAMPAIGN, grant)
    budget.check_unresolved(budget.evidence())
    config, original = settings(), settings().database_url
    if safety._active is not None:
        raise ValueError("cw01_resume_ownership_already_active")
    safety._active = database
    config.database_url = SecretStr(url.render_as_string(hide_password=False))
    storage.engine.cache_clear()
    try:
        with transaction() as db:
            require_owned_database(db.connection())
        yield database
    finally:
        storage.engine().dispose()
        storage.engine.cache_clear()
        safety._active = None
        config.database_url = original


def source_identity():
    return {
        **product.source_identity(),
        "benchmarks/cw01_closure.py": base.sha(Path(__file__).read_bytes()),
        "benchmarks/cw01_confirmation.json": base.sha(FREEZE.read_bytes()),
    }


def sealed_history():
    ready = ROOT / ".runtime/product-candidate-ready-20261212"
    prior = product.prior_authority(ready, profile="combined", checkpoint=ready)
    calls, yuan = prior["prior_calls"], Decimal(prior["prior_safe_yuan"])
    proofs = {}
    for name in ("product-candidate-final-20261212", "product-reference-final-20261212"):
        root = ROOT / ".runtime" / name
        grant = RecoveryCampaignGrant.model_validate(base.read(root / "grant.json"))
        budget = SettledCampaignBudget(root, grant)
        rows = budget.evidence()
        budget.check_unresolved(rows)
        reserved = [r for r in rows if r["kind"] == "RESERVED"]
        calls += len(reserved)
        yuan += exposure(root, rows, reserved)
    for path in (ROOT / ".runtime").rglob("*"):
        if path.name in {
            "grant.json",
            "campaign-journal.jsonl",
            "owner-authorization.json",
            "closed-phase.json",
        } and not path.is_relative_to(CAMPAIGN):
            proofs[str(path.relative_to(ROOT))] = base.sha(path.read_bytes())
    if calls != 277 or yuan != Decimal("3.974916"):
        raise ValueError("cw01_sealed_history_accounting_identity")
    return dict(calls=calls, safe_yuan=str(yuan), proofs=proofs, unused_old_slots_sealed=True)


def independent_grant(root, database, manifest, request_hash, prior):
    if root.resolve() != CAMPAIGN.resolve() or prior["calls"] != 277:
        raise ValueError("cw01_single_independent_campaign_required")
    # A pre-existing grant is never replaced, extended or reinterpreted.
    if (root / "grant.json").exists() or (root / "campaign-journal.jsonl").exists():
        raise ValueError("cw01_existing_campaign_must_not_be_reissued")
    now = datetime.now(timezone.utc)
    grant = RecoveryCampaignGrant(
        id="cw01-independent-closure-20261213",
        owner_request_sha256=request_hash,
        manifest_sha256=manifest,
        journal_directory=root,
        owned_database=database,
        issued_at=now,
        expires_at=now + timedelta(hours=12),
        rag_calls=48,
        judge_calls=0,
        input_tokens=64000 * 48,
        output_tokens=4096 * 48,
        max_yuan=Decimal("1.50"),
        judge_yuan=Decimal(0),
        pilot_calls=1,
        pilot_yuan=Decimal("0.01"),
    )
    base.save(root / "grant.json", grant.model_dump(mode="json"))
    return grant


def acceptance_hash(db, cid, fence):
    rows = db.execute(
        text(
            "SELECT a.id,a.run_id,a.turn_id,a.conversation_id,a.state,a.result,a.created_at FROM cw5_acceptances a JOIN cw5_runs r ON r.id=a.run_id WHERE a.conversation_id=:c AND r.fence<=:f ORDER BY a.id"
        ),
        dict(c=cid, f=fence),
    ).mappings()
    return base.sha(
        json.dumps([dict(r) for r in rows], sort_keys=True, ensure_ascii=False, default=str).encode()
    )


def actual_prefix(cid, head, destination):
    """Discard only the suffix of an owned replay clone, never author a state.

    History SQL considers the whole accepted corpus, so merely moving the head
    would leak later answers. Preserve every original prefix row byte-for-byte.
    """
    with transaction() as db:
        require_owned_database(db.connection())
        # Database restore preparation only: retained-row triggers correctly
        # reject suffix deletion during product execution. In the disposable
        # clone, use a transaction-local restore mode and restore normal
        # triggers before any API admission. Prefix rows remain byte-identical.
        db.execute(text("SET LOCAL session_replication_role = replica"))
        fence = db.scalar(
            text(
                "SELECT r.fence FROM cw5_acceptances a JOIN cw5_runs r ON r.id=a.run_id WHERE a.id=:h AND a.conversation_id=:c"
            ),
            dict(c=cid, h=head),
        )
        if fence is None:
            raise ValueError("cw01_actual_prefix_missing")
        before = acceptance_hash(db, cid, fence)
        params = dict(c=cid, h=head, f=fence)
        db.execute(text("UPDATE cw5_conversations SET head_id=:h,fence=:f WHERE id=:c"), params)
        run_ids = "SELECT id FROM cw5_runs WHERE conversation_id=:c AND fence>:f"
        phase_ids = "SELECT id FROM cw4_provider_phases WHERE conversation_run_id IN (" + run_ids + ")"
        # These rows exist only in this disposable replay clone. Original
        # provider receipts, dumps and source database are never changed.
        for table, clause in (
            ("cw5_run_events", "run_id IN (" + run_ids + ")"),
            ("cw7_native_candidates", "conversation_run_id IN (" + run_ids + ")"),
            ("cw7_run_validation_policies", "conversation_run_id IN (" + run_ids + ")"),
            ("cw4_provider_events", "phase_id IN (" + phase_ids + ")"),
            ("cw4_provider_phases", "conversation_run_id IN (" + run_ids + ")"),
        ):
            db.execute(text("DELETE FROM " + table + " WHERE " + clause), params)
        db.execute(
            text(
                "UPDATE cw5_turns SET expected_head=NULL WHERE id IN (SELECT turn_id FROM cw5_runs WHERE conversation_id=:c AND fence>:f)"
            ),
            params,
        )
        db.execute(text("DELETE FROM cw5_acceptances WHERE run_id IN (" + run_ids + ")"), params)
        turns = list(
            db.scalars(text("SELECT turn_id FROM cw5_runs WHERE conversation_id=:c AND fence>:f"), params)
        )
        db.execute(text("UPDATE cw5_runs SET retry_of=NULL WHERE conversation_id=:c AND fence>:f"), params)
        db.execute(text("DELETE FROM cw5_runs WHERE conversation_id=:c AND fence>:f"), params)
        for turn in turns:
            db.execute(text("DELETE FROM cw5_turns WHERE id=:t"), dict(t=turn))
        after = acceptance_hash(db, cid, fence)
        if before != after:
            raise ValueError("cw01_prefix_acceptance_identity_changed")
        db.execute(text("SET LOCAL session_replication_role = origin"))
    base.save(
        destination / "prefix-proof.json",
        dict(
            conversation_id=str(cid),
            head=str(head),
            fence=fence,
            original_acceptance_hash=before,
            replay_acceptance_hash=after,
            suffix_removed_from_owned_clone_only=True,
            authored_state=False,
        ),
    )


class ClosureStudy(product.InteractiveCandidate):
    def activate_authority(self):
        if self.authority.expires_at <= datetime.now(timezone.utc):
            raise ValueError("cw01_authorization_expired")

    def guard(self, workspace, cid, request):
        if self.active_identity != source_identity():
            raise ValueError("cw01_active_candidate_identity_changed")
        return super().guard(workspace, cid, request)


def run_command(study, command):
    case_id, arm = command["case"], command["arm"]
    manifest = base.read(study.out / "manifest.json")
    if base.sha(FREEZE.read_bytes()) != manifest["frozen_confirmation_sha256"]:
        raise ValueError("cw01_frozen_confirmation_changed")
    if arm not in {"baseline", "decision-first-v1", "repair-v1"}:
        raise ValueError("cw01_unregistered_arm")
    cases = {c["id"]: c for c in base.read(FREEZE)["cases"]}
    old = ROOT / ".runtime/product-candidate-final-20261212/validation"
    dev = base.read(ROOT / "benchmarks/product_candidate_validation.json")["long_conversation"]
    cases["DEV-L01-16"] = dict(
        id="DEV-L01-16", source="pytest", prefix="L01/15 actual acceptance", turns=[dev["turns"][15]]
    )
    if case_id not in cases:
        raise ValueError("cw01_unregistered_case")
    path = study.out / "positions" / case_id / arm
    path.mkdir(parents=True, exist_ok=False)
    case = cases[case_id]
    base.save(path / "frozen-case.json", case)
    # A single permitted repair may change this module. Every active code
    # version is recorded; all versions consume the SAME unchanged grant.
    if arm == "repair-v1" and not (study.out / "major-repair.json").is_file():
        raise ValueError("cw01_real_failure_and_single_repair_record_required")
    if (
        arm == "repair-v1"
        and base.sha((ROOT / "src/citeweave/decision_context.py").read_bytes())
        != base.read(study.out / "major-repair.json")["source_sha256"]
    ):
        raise ValueError("cw01_single_major_repair_identity_changed")
    import citeweave.decision_context as decision

    importlib.reload(decision)
    study.config.interpretation_context_profile = "legacy-v1" if arm == "baseline" else "decision-first-v1"
    study.active_identity = source_identity()
    base.save(study.out / "candidate-source-identity.json", product.source_identity())
    base.save(path / "source-identity.json", study.active_identity)
    with base.client_for(study) as client:
        if case["prefix"] == "EMPTY":
            cid = base.new_conversation(client, "cw01-" + case_id + "-" + arm)
            head = None
        else:
            prefix = old / ("L01/turn-16" if case_id.startswith("DEV-") else "GUI01/turn-02")
            recorded = base.read(prefix / "request.json")
            cid = UUID(recorded["url"].split("/")[3])
            head = UUID(recorded["body"]["expected_head"])
            actual_prefix(cid, head, path)
        for index, turn in enumerate(case["turns"], 1):
            dest = path / f"turn-{index:02}"
            dest.mkdir()
            outcome = base.run_turn(
                study,
                client,
                dest,
                cid,
                turn["question"],
                case["source"],
                head,
                f"cw01-{case_id}-{arm}-{index}",
            )
            print("CW01_ACTUAL", case_id, arm, index, outcome["status"], flush=True)
            if outcome["status"] != "ACCEPTED":
                break
            head = UUID(base.read(dest / "run.json")["body"]["accepted"]["acceptance_id"])
    base.save(path / "finished.json", dict(command=command, accounting=study.budget.summary()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, required=True)
    parser.add_argument("--owner-request", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18757)
    parser.add_argument("--resume-launcher", action="store_true")
    args = parser.parse_args()
    args.out, args.profile, args.authorization = CAMPAIGN, "combined", None
    if (CAMPAIGN / "model-dispatch-sealed.json").exists():
        raise ValueError("cw01_campaign_closed_no_paid_resume")
    if not args.resume_launcher and (
        (CAMPAIGN / "service.json").exists() or (CAMPAIGN / "grant.json").exists()
    ):
        raise ValueError("cw01_campaign_restart_forbidden")
    private = base.read(args.configuration)
    os.environ.update({k: v for k, v in private.items() if k not in {"CW_DATABASE_URL", "DEEPSEEK_API_KEY"}})
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    config = settings()
    checkpoint = ROOT / ".runtime/cw01-view-20261213"
    resume = base.read(checkpoint / "resume.private.json")
    config.workspace_id = UUID(resume["workspace_id"])
    config.blob_root, config.web_root = Path(resume["blob_root"]), ROOT / "apps/web/dist"
    product.configure(config, "combined")
    # Retain the latest sentence-completion code but keep the fa8949c factor
    # configuration fixed on both arms. No Retrieval experiment is run here.
    config.structural_source_corridor_sentence_completion = False
    prior = sealed_history()
    base.save(CAMPAIGN / "sealed-history.json", prior)
    identity = source_identity()
    manifest = dict(
        frozen_confirmation_sha256=base.sha(FREEZE.read_bytes()),
        initial_source_identity=identity,
        baseline="fa8949c combined",
        max_calls=48,
        max_safe_yuan="1.50",
        old_calls=277,
        old_allowance_sealed=True,
        major_repairs_max=1,
    )
    if not args.resume_launcher:
        base.save(CAMPAIGN / "manifest.json", manifest)
    manifest_hash = base.sha((CAMPAIGN / "manifest.json").read_bytes())
    resource = base.read(args.configuration.parent / "resource-postgres.json")
    dump = checkpoint / "database.private.dump"
    if base.sha(dump.read_bytes()) != resume["dump_sha256"]:
        raise ValueError("cw01_existing_checkpoint_hash")
    base.instrument_history(CAMPAIGN)
    quality.install_observer()
    with campaign_database(private["CW_TEST_POSTGRES_ADMIN_URL"], args.resume_launcher) as database:
        with dump.open("rb") as stream:
            restored = (
                subprocess.run(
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
                if not args.resume_launcher
                else None
            )
        if restored is not None and restored.returncode:
            raise ValueError("cw01_owned_restore_failed_body_withheld")
        study = ClosureStudy(args, config, manifest_hash, {}, database.name)
        study.active_identity = identity
        base.save(CAMPAIGN / "candidate-source-identity.json", product.source_identity())
        bindings = base.read(ROOT / ".runtime/cw01-product-20261213/document-bindings.json")
        base.save(CAMPAIGN / "document-bindings.json", bindings)
        study.bindings_hash = base.sha((CAMPAIGN / "document-bindings.json").read_bytes())
        study.source = {f: {**v, "scope": Scope.model_validate(v["scope"])} for f, v in bindings.items()}
        grant = (
            RecoveryCampaignGrant.model_validate(base.read(CAMPAIGN / "grant.json"))
            if args.resume_launcher
            else independent_grant(
                CAMPAIGN, database.name, manifest_hash, base.sha(args.owner_request.read_bytes()), prior
            )
        )
        if grant.manifest_sha256 != manifest_hash or grant.owner_request_sha256 != base.sha(
            args.owner_request.read_bytes()
        ):
            raise ValueError("cw01_resumed_authority_identity_changed")
        study.authority = type(
            "Authority", (), dict(expires_at=grant.expires_at, max_calls=48, max_yuan=Decimal("1.50"))
        )()
        study.budget = SettledCampaignBudget(CAMPAIGN, grant)
        study.prior = {"sealed_final_batch_parents": [dict(root=str(ROOT), proofs=prior["proofs"])]}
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
            raise ValueError("cw01_service_start_failure")
        base.save(
            CAMPAIGN / "service.json",
            dict(
                url=f"http://127.0.0.1:{args.port}",
                database=database.name,
                pid=os.getpid(),
                ready=True,
                normal_product=True,
                cumulative_calls_max=48,
                safe_yuan_max="1.50",
            ),
        )
        (CAMPAIGN / "commands").mkdir(exist_ok=True)
        print("CW01_REAL_SERVICE_READY", args.port, "INDEPENDENT_48_CNY1.50", flush=True)
        try:
            while not (CAMPAIGN / "stop-requested").exists():
                for command in sorted((CAMPAIGN / "commands").glob("*.json")):
                    if command.with_suffix(".done").exists():
                        continue
                    try:
                        run_command(study, base.read(command))
                        command.with_suffix(".done").write_text("finished", encoding="utf8")
                    except Exception as exc:
                        # Keep bodies private and do not retry an admitted position.
                        base.save(
                            command.with_suffix(".error"),
                            dict(
                                error_type=type(exc).__name__,
                                safe_code=str(exc)
                                if isinstance(exc, (ValueError, RuntimeError))
                                else "BODY_WITHHELD",
                            ),
                        )
                        command.with_suffix(".done").write_text("failed", encoding="utf8")
                        print("CW01_COMMAND_FAILED", command.name, type(exc).__name__, flush=True)
                time.sleep(0.3)
        finally:
            study.budget_fault.set()
            server.should_exit = True
            thread.join(300)
            base.save(CAMPAIGN / "accounting-summary.json", study.budget.summary())


if __name__ == "__main__":
    main()
