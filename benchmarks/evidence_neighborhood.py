"""Second bounded Evidence iteration; shared tokenizer and original Memory."""

from decimal import Decimal
from pathlib import Path
from threading import Lock
from uuid import UUID

from benchmarks import memory_study as base
from benchmarks import system_quality as quality
from benchmarks.evidence_microstudy import spec as micro_spec
from benchmarks.evidence_microstudy import verified_history as prior_history
from citeweave.evaluation.foundation.settled_budget import exposure
from citeweave.settings import ROOT

ARMS = {"T": "current-v1", "U": "current-v1"}
base.PROFILE.update(ARMS)
CASES = ROOT / "benchmarks/evidence_neighborhood_cases.json"


def spec():
    value = micro_spec()
    value["neighborhood"] = base.read(CASES)
    value["micro_cases"].extend(value["neighborhood"]["cases"])
    return value


def source_identity():
    paths = [
        "src/citeweave/source_corridors.py",
        "src/citeweave/evidence_selection.py",
        "src/citeweave/conversation_evidence_pg.py",
        "src/citeweave/local_context_tokens.py",
    ]
    return {p: base.sha((ROOT / p).read_bytes()) for p in paths}


def verified_history(resume_from=None):
    old = prior_history()
    from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant

    root = ROOT / ".runtime/evidence-micro-20261212"
    grant = RecoveryCampaignGrant.model_validate(base.read(root / "grant.json"))
    rows = base.StudyBudget(root, grant).evidence()
    reserved = [r for r in rows if r["kind"] == "RESERVED"]
    held = exposure(root, rows, reserved)
    if (
        len(reserved) != 24
        or held != Decimal("0.318416")
        or any(s != "COMPLETED" for s in base.StudyBudget._states(rows).values())
    ):
        raise ValueError("neighborhood_prior_actual_identity")
    authority = dict(
        prior_calls=old["prior_calls"] + 24,
        prior_peak_usage_yuan=str(Decimal(old["prior_peak_usage_yuan"]) + held),
        maximum_new_calls=16,
        maximum_new_peak_exposure_yuan=str(Decimal("1.50") - held),
        shared_phase_call_limit=40,
        shared_phase_peak_exposure_yuan="1.50",
        lifetime_calls=300,
        lifetime_safe_yuan="10",
        old_journals_unchanged=True,
    )
    prior = ROOT / ".runtime/evidence-neighborhood-20261212"
    connection_prior = ROOT / ".runtime/evidence-neighborhood-resume-20261212"
    if resume_from is not None and Path(resume_from).resolve() in {prior, connection_prior}:
        from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget

        previous = SettledCampaignBudget(
            prior, RecoveryCampaignGrant.model_validate(base.read(prior / "grant.json"))
        )
        evidence = previous.evidence()
        old_reservations = [r for r in evidence if r["kind"] == "RESERVED"]
        held = exposure(prior, evidence, old_reservations)
        previous.check_unresolved(evidence)  # Reprove every known rejection; genuine UNKNOWN still blocks.
        failed = base.read(prior / "positions/ASY01/T/outcome.json")
        if (
            len(old_reservations) != 6
            or held != Decimal("0.096496")
            or not (prior / "closed-phase.json").is_file()
            or failed["status"] != "FAILED"
            or any(r["task_id"] == failed["run_id"] for r in old_reservations)
            or any(
                r["state"] in {"DISPATCHED", "UNKNOWN"}
                for r in base.read(prior / "positions/ASY01/T/phase-ledger.json")
            )
        ):
            raise ValueError("neighborhood_resume_known_outcomes_required")
        authority.update(
            prior_calls=authority["prior_calls"] + 6,
            prior_peak_usage_yuan=str(Decimal(authority["prior_peak_usage_yuan"]) + held),
            maximum_new_calls=10,
            maximum_new_peak_exposure_yuan=str(Decimal(authority["maximum_new_peak_exposure_yuan"]) - held),
            prior_partial_campaign=str(prior),
            recovery="Only the first actual dispatch for the baseline slot proven never sent; failed candidate is retained and never resent",
        )
        if Path(resume_from).resolve() == connection_prior:
            previous = SettledCampaignBudget(
                connection_prior,
                RecoveryCampaignGrant.model_validate(base.read(connection_prior / "grant.json")),
            )
            rows = previous.evidence()
            reservations = [r for r in rows if r["kind"] == "RESERVED"]
            held = exposure(connection_prior, rows, reservations)
            proof = base.read(connection_prior / "not-connected-proof.json")
            if (
                len(reservations) != 1
                or held != Decimal("0.066768")
                or previous._states(rows) != {proof["call_id"]: "KNOWN_NOT_SENT"}
                or proof["authoritative_phase_proof"]["phase"]["error_code"] != "llm_connection_failed"
                or not (connection_prior / "closed-phase.json").exists()
            ):
                raise ValueError("neighborhood_known_not_connected_resume_identity")
            authority.update(
                prior_calls=181,
                prior_peak_usage_yuan="2.501650",
                maximum_new_calls=9,
                maximum_new_peak_exposure_yuan="1.018320",
                prior_connection_campaign=str(connection_prior),
            )
    return authority


def development_paths(study):
    prior = ROOT / ".runtime/evidence-neighborhood-20261212"
    resumed = study.args.resume_from.resolve() in {
        prior,
        ROOT / ".runtime/evidence-neighborhood-resume-20261212",
    }
    return {
        f"{cid}/{arm}": (study.out if not resumed or (cid, arm) == ("ASY01", "T") else prior)
        / "positions"
        / cid
        / arm
        / "result.json"
        for cid in study.spec["neighborhood"]["development"]
        for arm in ARMS
    }


class NeighborhoodStudy(base.Study):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.browser_case = None
        self.browser_lock = Lock()
        self.exact_interpreter_source = None

    def bind_exact_interpreter_control(self, workspace, run, request, policy):
        from benchmarks.exact_interpreter_control import bind

        return bind(self, workspace, run, request, policy)

    def guard(self, workspace, cid, request):
        # A single pre-authorized, frozen browser question may claim its own
        # normally-created empty conversation. No history or future state is
        # inserted; every ordinary scope/source/admission guard still runs.
        with self.browser_lock:
            permit = self.browser_case
            if cid not in self.by_conversation and permit is not None:
                if (
                    permit.get("conversation_id") is not None
                    or workspace != self.config.workspace_id
                    or self.budget_fault.is_set()
                    or request.question != permit["question"]
                    or request.scope != self.source[permit["family"]]["scope"]
                    or request.expected_head is not None
                ):
                    from citeweave.conversation_contract import CoreConflict

                    raise CoreConflict("browser_frozen_question_not_authorized")
                from sqlalchemy import func, select

                from citeweave.conversation_contract import CoreConflict
                from citeweave.conversation_models import ConversationRow, ConversationRunRow
                from citeweave.db import transaction

                with transaction() as db:
                    base.require_owned_database(db.connection())
                    conversation = db.get(ConversationRow, cid)
                    count = db.scalar(
                        select(func.count())
                        .select_from(ConversationRunRow)
                        .where(ConversationRunRow.conversation_id == cid)
                    )
                    if (
                        not conversation
                        or conversation.workspace_id != workspace
                        or conversation.head_id
                        or count
                    ):
                        raise CoreConflict("browser_conversation_must_be_empty")
                self.by_conversation[cid] = dict(
                    arm=permit["arm"], questions={permit["question"]: permit["family"]}, oracle=None
                )
                try:
                    allowed = super().guard(workspace, cid, request)
                except BaseException:
                    del self.by_conversation[cid]
                    raise
                permit["conversation_id"] = str(cid)
                base.save(Path(permit["path"]) / "browser-claim.json", permit)
                return allowed
        return super().guard(workspace, cid, request)

    def execute(self, workspace, run):
        arm = self.by_conversation[run.conversation_id]["arm"]
        if arm not in ARMS or source_identity() != base.read(self.out / "candidate-source-identity.json"):
            raise ValueError("neighborhood_frozen_profile_identity")
        self.config.interpretation_memory_lifecycle = False
        self.config.refusal_protocol = "terminal-optional-v2"
        self.config.structural_scoped_clause_completion = False
        self.config.structural_source_corridor_completion = arm == "U"
        self.config.structural_context_tokenizer = "local-bge-v1"
        models = base.read(ROOT / ".runtime/models.json")
        self.config.structural_context_tokenizer_path = (
            Path(models["BAAI/bge-reranker-v2-m3"]["local_path"]) / "tokenizer.json"
        )
        from citeweave.local_context_tokens import load

        load(str(self.config.structural_context_tokenizer_path.resolve()))
        self.observation_context.root = self.out / "runs" / str(run.id)
        base.save(
            self.observation_context.root / "effective-profile.json",
            dict(
                arm=arm,
                memory="current-v1",
                lifecycle=False,
                refusal_protocol="terminal-optional-v2",
                retrieval="bounded_ranked_source_corridor_v1" if arm == "U" else "original",
                original_seeds=True,
                original_pack_retained=True,
                context_tokenizer="local-bge-v1",
            ),
        )
        try:
            return super().execute(workspace, run)
        finally:
            self.observation_context.root = None


def collect_browser(study, command):
    permit = study.browser_case
    if permit is None or not permit.get("conversation_id"):
        raise ValueError("browser_frozen_turn_not_submitted")
    from sqlalchemy import select, text

    from citeweave.conversation_models import (
        ConversationAcceptanceRow,
        ConversationRunRow,
        ConversationTurnRow,
    )
    from citeweave.db import transaction

    cid, path = UUID(permit["conversation_id"]), Path(permit["path"])
    with transaction() as db:
        base.require_owned_database(db.connection())
        runs = list(db.scalars(select(ConversationRunRow).where(ConversationRunRow.conversation_id == cid)))
        if len(runs) != 1 or runs[0].status == "ADMITTED":
            raise ValueError("browser_actual_terminal_run_required_no_resend")
        run = runs[0]
        turn = db.get(ConversationTurnRow, run.turn_id)
        if turn.request["question"] != permit["question"] or turn.expected_head is not None:
            raise ValueError("browser_frozen_turn_identity")
        identity, status = str(run.id), run.status
        elapsed_ms = round((run.completed_at - run.created_at).total_seconds() * 1000, 3)
        base.save(
            path / "request.json",
            dict(
                origin="DURABLE_NORMAL_BROWSER_REQUEST_READBACK_NOT_RAW_HTTP",
                url=f"/v1/conversations/{cid}/turns",
                idempotency_key=run.key,
                body=turn.request,
            ),
        )
        phases = db.execute(
            text(
                "SELECT id,phase,state,request_hash,result_hash,input_tokens,output_tokens,usage,reserved_yuan,error_code,created_at FROM cw4_provider_phases WHERE conversation_run_id=:run ORDER BY created_at,id"
            ),
            {"run": run.id},
        ).mappings()
        base.save(path / "phase-ledger.json", [dict(p) for p in phases])
        acceptance = db.scalar(
            select(ConversationAcceptanceRow).where(ConversationAcceptanceRow.run_id == run.id)
        )
        base.save(
            path / "published-state.json",
            None
            if acceptance is None
            else dict(
                acceptance_id=str(acceptance.id),
                run_id=identity,
                conversation_id=str(cid),
                state=acceptance.state,
            ),
        )
    with base.client_for(study) as client:
        url = f"/v1/conversations/{cid}"
        for suffix in ("", "/result", "/trace", "/context"):
            response = client.get(f"{url}/runs/{identity}{suffix}")
            base.save(
                path / ((suffix[1:] or "run") + ".json"),
                dict(status=response.status_code, body=response.json()),
            )
        for name, endpoint in [
            ("conversation", url),
            ("native-candidate", f"/v1/native-candidates/conversation/{identity}"),
        ]:
            response = client.get(endpoint)
            base.save(path / (name + ".json"), dict(status=response.status_code, body=response.json()))
    result = dict(
        case_id=permit["id"],
        arm=permit["arm"],
        origin="FULLY_LIVE_NORMAL_BROWSER_EMPTY_CONVERSATION",
        conversation_id=str(cid),
        run_id=identity,
        status=status,
        http_status=command["browser_http_status"],
        elapsed_ms=elapsed_ms,
        timing_authority="Use durable admitted-to-completed duration for both arms",
    )
    base.save(path / "outcome.json", result)
    return result


def execute_command(study, command, destination):
    if command["mode"] == "collect-browser":
        return collect_browser(study, command)
    if command["mode"] != "cases":
        raise ValueError("neighborhood_command_not_authorized")
    frozen = study.spec["neighborhood"]
    by_id = {c["id"]: c for c in study.spec["micro_cases"]}
    rows = []
    for identity in command["ids"]:
        recovery = bool(command.get("recover_known_not_sent"))
        if recovery and not (
            study.args.resume_from.resolve()
            in {
                ROOT / ".runtime/evidence-neighborhood-20261212",
                ROOT / ".runtime/evidence-neighborhood-resume-20261212",
            }
            and identity == "ASY01"
            and command["arms"] == ["T"]
            and verified_history(study.args.resume_from)["maximum_new_calls"] in {9, 10}
        ):
            raise ValueError("neighborhood_recovery_not_known_unsent_slot")
        if identity not in frozen["schedule"] or (
            not recovery and command["arms"] != frozen["schedule"][identity]
        ):
            raise ValueError("neighborhood_schedule_not_frozen")
        if identity in frozen["confirmation"]:
            gate = base.read(study.out / "development-gate.json")
            if gate["decision"] != "CONTINUE_TO_FROZEN_CONFIRMATION":
                raise ValueError("neighborhood_development_benefit_not_established")
            expected = development_paths(study)
            if set(gate["actual_result_sha256"]) != set(expected) or any(
                base.sha(expected[key].read_bytes()) != sha
                for key, sha in gate["actual_result_sha256"].items()
            ):
                raise ValueError("neighborhood_development_gate_identity")
        for arm in command["arms"]:
            if command.get("share_exact_interpreter") and not (
                identity == "ASY05" and command["arms"] == ["U", "T"]
            ):
                raise ValueError("exact_shared_interpreter_frozen_pair_only")
            if command.get("browser_arm") == arm:
                if identity not in frozen["confirmation"] or arm != command["arms"][-1] or study.browser_case:
                    raise ValueError("browser_frozen_last_arm_only")
                case = by_id[identity]
                path = study.out / "positions" / identity / arm
                path.mkdir(parents=True, exist_ok=False)
                study.browser_case = dict(
                    id=identity,
                    arm=arm,
                    question=case["question"],
                    family=case["family"],
                    path=str(path),
                    conversation_id=None,
                )
                base.save(path / "browser-prepared.json", study.browser_case)
                rows.append(
                    dict(case_id=identity, arm=arm, status="AWAITING_NORMAL_BROWSER_TURN", no_model_call=True)
                )
            else:
                study.exact_interpreter_source = (
                    study.out / "positions" / identity / "U"
                    if command.get("share_exact_interpreter") and arm == "T"
                    else None
                )
                case = dict(by_id[identity])
                if study.exact_interpreter_source:
                    case["exposure"] = "FIXED_ACTUAL_INTERPRETER_CONTROL_NOT_AUTONOMOUS_BASELINE"
                try:
                    rows.append(quality.case_run(study, case, arm))
                finally:
                    study.exact_interpreter_source = None
            base.save(destination / "matrix.json", rows)
    return rows
