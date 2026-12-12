"""Reproduce the Memory study through the authenticated API and owned services.

The corpus is supplied locally with its registered byte hashes and notices.
The study prefixes are explicit controls; focal Interpreter/Writer calls are real.
"""

import argparse
import base64
import hashlib
import json
import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4, uuid5

import httpx
import uvicorn
from sqlalchemy import text

from citeweave import conversation_runtime
from citeweave import conversations as core
from citeweave.api import create_app
from citeweave.conversation_contract import (
    Admission,
    CoreConflict,
    Execution,
    HistoryRelation,
    ProducedResult,
    ResolvedConversationDelta,
    ResolvedSignals,
    Scope,
    SourceRef,
    StateSnapshot,
    StateValue,
)
from citeweave.conversation_history import HistoryQuery
from citeweave.conversation_runtime import PhasePlan, ProductionRuntime, RuntimePolicy
from citeweave.db import migrate, transaction
from citeweave.domain import VersionRow
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget, RecoveryCampaignGrant
from citeweave.generation_context import observe_context_budget
from citeweave.ingestion_state import reconcile
from citeweave.llm import DeepSeekProvider
from citeweave.local_research import configure_research
from citeweave.provider_accounting import ConservativeThinkingAccounting, serialize_request
from citeweave.settings import ROOT, settings
from citeweave.source_policy import require_external_model_versions

sys.path.insert(0, str(ROOT / "scripts"))
from real_e2e_wire import RecordingTransport  # noqa: E402

CASES = ROOT / "benchmarks/memory_study_cases.json"
RESERVE = ROOT / "benchmarks/memory_study_reserve.json"
SERIAL = ROOT / "benchmarks/memory_study_serial.json"
LOCK = threading.RLock()
PROFILE = {"current": "current-v1", "candidate": "lexical-v1", "guidance": "lexical-guidance-v2"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding="utf8")
    pending.replace(path)


class StudyBudget(CampaignBudget):
    def check_unresolved(self, rows, *, task_id=None, request_sha256=None):
        states = self._states(rows)
        if any(
            row["kind"] == "RESERVED"
            and states[row["call_id"]] in {"RESERVED", "DISPATCHED", "UNKNOWN"}
            and (row["task_id"] == task_id or row["request_sha256"] == request_sha256)
            for row in rows
        ):
            raise BudgetBlocked("known_or_uncertain_dispatch_identity")


class ObservedStore:
    def __init__(self, root):
        self.root = root

    def write(self, name, value):
        save(self.root / (name + ".json"), value)


class LicensedTransport(RecordingTransport):
    def __init__(self, store, attribution):
        super().__init__(store)
        self.attribution = attribution

    async def handle_async_request(self, request):
        if request.url.host != "api.deepseek.com":
            raise ValueError("unregistered_model_destination")
        notice = base64.b64encode(self.attribution.encode("utf8")).decode("ascii")
        for index, start in enumerate(range(0, len(notice), 1200), 1):
            request.headers[f"X-Source-Attribution-{index}"] = notice[start : start + 1200]
        request.headers["X-Source-Attribution-Encoding"] = "base64-utf8"
        self.store.write("attribution", {"notice_sha256": sha(self.attribution.encode("utf8"))})
        return await super().handle_async_request(request)


class StudyProvider(DeepSeekProvider):
    def __init__(self, study, run_id, attribution):
        super().__init__(request_profile="thinking-text-pair-v1")
        self.study, self.run_id, self.attribution = study, run_id, attribution

    async def stream_request(self, body, *, before_send=None):
        wire = serialize_request(body)
        measured = self.study.accounting.measure(body)
        call_id = str(uuid5(self.run_id, sha(wire)))
        budget = self.study.budget
        with LOCK:
            budget.reserve(
                call_id=call_id,
                task_id=str(self.run_id),
                request_sha256=sha(wire),
                input_tokens=measured["input_tokens"],
                output_tokens=body["max_tokens"],
                pilot=False,
            )
        path = self.study.out / "runs" / str(self.run_id) / "provider" / call_id
        path.mkdir(parents=True, exist_ok=False)
        (path / "request.json").write_bytes(wire)
        save(path / "accounting.json", measured)
        self.transport = LicensedTransport(ObservedStore(path), self.attribution)
        dispatched, events, started = False, [], time.perf_counter()

        def transition(state, **details):
            with LOCK:
                budget.transition(call_id, state, **details)

        def sending():
            nonlocal dispatched
            if before_send is not None:
                before_send()
            transition("DISPATCHED")
            dispatched = True

        try:
            async for event in super().stream_request(body, before_send=sending):
                events.append(event)
                yield event
        except BaseException as exc:
            # The provider's existing connection classification is made before
            # any response/HTTP send can occur. Do not turn that proven local
            # failure into an external UNKNOWN merely because preflight ran.
            not_connected = (
                getattr(exc, "code", None) == "llm_connection_failed"
                and len(self.attempts) == 1
                and self.attempts[0].get("outcome") == "not_connected"
                and self.attempts[0].get("response_headers_received") is False
                and self.attempts[0].get("content_started") is False
                and not events
            )
            transition(
                "KNOWN_NOT_SENT" if not dispatched or not_connected else "UNKNOWN",
                error_code="llm_connection_failed" if not_connected else type(exc).__name__,
            )
            raise
        else:
            usage = next((event["usage"] for event in reversed(events) if event.get("usage")), None)
            if (
                not usage
                or not 0 < usage.get("prompt_tokens", 0) <= measured["input_tokens"]
                or not 0 < usage.get("completion_tokens", 0) <= body["max_tokens"]
            ):
                transition("UNKNOWN", error_code="terminal_usage_missing_or_outside_reservation")
                self.study.budget_fault.set()
                raise BudgetBlocked("terminal_usage_missing_or_outside_reservation")
            actual = "".join(event.get("text", "") for event in events)
            (path / "output.txt").write_text(actual, encoding="utf8", newline="\n")
            transition("COMPLETED", usage=usage, response_sha256=sha(actual.encode("utf8")))
        finally:
            save(path / "events.json", events)
            save(path / "transport-attempts.json", self.attempts)
            save(path / "latency.json", {"ms": round((time.perf_counter() - started) * 1000, 3)})


class Study:
    def __init__(self, args, spec, config):
        self.args, self.spec, self.config, self.out = args, spec, config, args.out
        self.accounting = ConservativeThinkingAccounting(args.tokenizer)
        self.by_conversation = {}
        self.source = {}
        self.budget_fault = threading.Event()
        self.ready = False

    def prepare(self):
        raise CoreConflict("study_request_context_required")

    def guard(self, workspace, cid, request):
        if self.budget_fault.is_set() or workspace != self.config.workspace_id:
            raise CoreConflict("study_not_dispatchable")
        entry = self.by_conversation.get(cid)
        if entry is None or request.question not in entry["questions"]:
            raise CoreConflict("study_question_not_registered")
        family = entry["questions"][request.question]
        binding = self.source[family]
        if request.scope != binding["scope"]:
            raise CoreConflict("study_scope_not_registered")
        with transaction() as db:
            require_owned_database(db.connection())
            require_external_model_versions(db, workspace, request.scope.version_ids)
            version = db.get(VersionRow, request.scope.version_ids[0])
            if version.status != "READY" or version.source_sha256 != binding["sha256"]:
                raise CoreConflict("study_source_identity_conflict")
        return entry, binding

    def prepare_for(self, workspace, cid, request):
        self.guard(workspace, cid, request)
        return Execution(owner=uuid4(), deadline=datetime.now(timezone.utc) + timedelta(seconds=240))

    def execute(self, workspace, run):
        request, _ = core.execution_input(workspace, run)
        entry, binding = self.guard(workspace, run.conversation_id, request)
        profile = entry["arm"]
        options = {"history_recall": PROFILE[profile]} if profile in PROFILE else {}
        query = None
        if profile == "oracle":
            ref = entry["oracle"]
            query = HistoryQuery(scope=request.scope, expected_head=request.expected_head, explicit=(ref,))
        policy = RuntimePolicy(
            workspace_id=workspace,
            conversation_id=run.conversation_id,
            request=request,
            execution_deadline=run.deadline,
            authorization_id=uuid5(run.id, "memory-study"),
            authorization_deadline=run.deadline,
            max_calls=2,
            max_input_tokens=140000,
            max_output_tokens=6144,
            max_yuan=Decimal("0.35"),
            phases=(
                PhasePlan(
                    purpose="interpretation", input_tokens=70000, output_tokens=2048, timeout_seconds=45
                ),
                PhasePlan(purpose="generation", input_tokens=70000, output_tokens=4096, timeout_seconds=75),
            ),
            history_scan_limit=100,
            history_statement_ms=3000,
            context_max_bytes=65536,
            answer_validation="bounded-source-validation-v1",
            generation_reasoning_effort="low",
            history_query=query,
            **options,
        )
        if configure_policy := getattr(self, "configure_runtime_policy", None):
            policy = configure_policy(policy)
        if bind_control := getattr(self, "bind_exact_interpreter_control", None):
            policy = bind_control(workspace, run, request, policy)
        runtime = ProductionRuntime(
            policy,
            self.accounting,
            provider_factory=lambda: StudyProvider(self, run.id, binding["attribution"]),
        )
        save(self.out / "runs" / str(run.id) / "runtime-policy.json", policy.model_dump(mode="json"))
        context = []
        with observe_context_budget(context):
            try:
                return runtime.execute(workspace, run)
            finally:
                save(self.out / "runs" / str(run.id) / "context-budget.json", context)


def instrument_history(output):
    original = conversation_runtime.read_history

    def observed(*args, **kwargs):
        start = time.perf_counter()
        history = original(*args, **kwargs)
        permit = kwargs["permit"]
        save(
            output / "runs" / str(permit.run.id) / "history.json",
            {
                "elapsed_ms": round((time.perf_counter() - start) * 1000, 3),
                "selection": history.model_dump(mode="json"),
            },
        )
        return history

    conversation_runtime.read_history = observed


def install_sources(study, client, registry):
    path = study.args.corpus
    response = client.post(
        "/v1/knowledge-bases",
        json={"name": "Memory Study Reference Manuals"},
        headers={"Idempotency-Key": "memory-source-catalog"},
    )
    response.raise_for_status()
    kb = UUID(response.json()["id"])
    pending = {}
    for family, spec in study.spec["sources"].items():
        source = (path / spec["file"]).read_bytes()
        entry = registry[spec["sha256"]]
        if (
            sha(source) != spec["sha256"]
            or entry["family"] != family
            or sha(entry["attribution"].encode("utf8")) != entry["notice_sha256"]
        ):
            raise ValueError("source_rights_or_bytes_mismatch")
        response = client.post(
            f"/v1/knowledge-bases/{kb}/documents",
            params={
                "filename": spec["file"],
                "license": "permission-held",
                "ingestion_profile": "general-text-pdf-v1",
            },
            headers={"Content-Type": "application/pdf", "Idempotency-Key": "memory-upload-" + family},
            content=source,
        )
        response.raise_for_status()
        published = response.json()
        save(study.out / ("upload-" + family + ".json"), published)
        pending[family] = published["job"]["id"]
        study.source[family] = dict(
            entry,
            sha256=spec["sha256"],
            scope=Scope(kb_id=kb, version_ids=(UUID(published["version"]["id"]),)),
        )
    end = time.monotonic() + 600
    while pending and time.monotonic() < end:
        if study.worker.poll() is not None:
            raise RuntimeError("owned_ingestion_worker_unavailable")
        from citeweave.celery_app import ingest

        reconcile(lambda job: ingest.apply_async(args=[job], retry=False))
        for family, job_id in tuple(pending.items()):
            response = client.get(f"/v1/jobs/{job_id}")
            response.raise_for_status()
            job = response.json()
            if job["status"] in {"CANCELLED", "FAILED", "READY"}:
                save(study.out / ("job-" + family + ".json"), job)
                if job["status"] != "READY":
                    raise RuntimeError("owned_ingestion_" + job["status"])
                del pending[family]
        if pending:
            time.sleep(1)
    if pending:
        raise TimeoutError("owned_ingestion_not_ready")
    save(
        study.out / "document-bindings.json",
        {f: dict(v, scope=v["scope"].model_dump(mode="json")) for f, v in study.source.items()},
    )


def fixture_history(study, cid, case):
    """Deterministic authored user intent with labelled, non-generated control results."""
    workspace = study.config.workspace_id
    head, rows, provenance, item = None, [], None, None

    def append(question, entity, family, role, seed_result=None, correction=False):
        nonlocal head, provenance, item
        body = Admission(question=question, scope=study.source[family]["scope"], expected_head=head)
        receipt = core.admit(
            workspace,
            cid,
            f"memory-seed-{len(rows) + 1}",
            body,
            Execution(owner=uuid4(), deadline=datetime.now(timezone.utc) + timedelta(minutes=2)),
        )
        put, relations = (), ()
        if role == "anchor" and case.get("correction"):
            item = uuid5(cid, "setting-1")
            put = (StateValue(id=item, kind="constraint", key="setting", value=entity),)
        if correction:
            relations = (HistoryRelation(target=provenance, kind="correction", state_item_ids=(item,)),)
            put = (
                StateValue(
                    id=uuid5(cid, "setting-2"),
                    kind="constraint",
                    key="setting",
                    value=entity,
                    replaces=(item,),
                ),
            )
        delta = ResolvedConversationDelta(
            source_turn_id=receipt.turn_id,
            previous_snapshot_id=head,
            signals=ResolvedSignals(entities=(entity,)),
            put=put,
            relations=relations,
        )
        outcome = core.accept(
            workspace,
            cid,
            receipt.turn_id,
            receipt.id,
            receipt.owner,
            receipt.fence,
            ProducedResult(
                kind="clarification", text=seed_result or "Evaluation history fixture · no generated answer."
            ),
            StateSnapshot(source_turn_id=receipt.turn_id, previous_snapshot_id=head),
            delta=delta,
        )
        head = outcome.id
        ref = SourceRef(acceptance_id=head, turn_id=outcome.turn_id)
        if role == "anchor":
            provenance = ref
        rows.append(
            {
                "role": role,
                "request": body.model_dump(mode="json"),
                "accepted": outcome.model_dump(mode="json"),
            }
        )
        return ref

    prior_family = case.get("prior_family", case["family"])
    gold = append(case["prior"], case["entity"], prior_family, "anchor", seed_result=case.get("seed_result"))
    if case.get("correction"):
        gold = append(
            case["correction"], case["corrected_entity"], prior_family, "correction", correction=True
        )
    fillers = study.spec["fillers"][case["family"]]
    for i in range(case["gap"]):
        question, entity = fillers[i % len(fillers)]
        if i >= len(fillers):
            question = f"For the second environment, revisit this separately: {question}"
        append(question, entity, case["family"], "filler")
    if case["gold"] in {"none", "optional"}:
        gold = None
    return head, rows, gold


def run_turn(study, client, path, cid, question, family, head, key):
    body = {
        "question": question,
        "scope": study.source[family]["scope"].model_dump(mode="json"),
        "expected_head": str(head) if head else None,
    }
    url = f"/v1/conversations/{cid}"
    save(path / "request.json", {"url": url + "/turns", "idempotency_key": key, "body": body})
    started = time.perf_counter()
    try:
        response = client.post(url + "/turns", json=body, headers={"Idempotency-Key": key})
        status, submitted = response.status_code, response.json()
    except httpx.HTTPError as exc:
        status, submitted = None, {"error_type": type(exc).__name__}
    elapsed = round((time.perf_counter() - started) * 1000, 3)
    save(path / "submission.json", {"status": status, "body": submitted, "elapsed_ms": elapsed})
    identity = submitted.get("id")
    if not identity:
        with transaction() as db:
            identity = db.scalar(
                text("SELECT id FROM cw5_runs WHERE conversation_id=:c AND key=:k"), {"c": cid, "k": key}
            )
    info = {
        "conversation_id": str(cid),
        "http_status": status,
        "elapsed_ms": elapsed,
        "run_id": str(identity) if identity else None,
        "status": "NO_DURABLE_RUN",
    }
    if not identity:
        save(path / "outcome.json", info)
        return info
    for suffix in ("", "/result", "/trace", "/context"):
        response = client.get(f"{url}/runs/{identity}{suffix}")
        save(
            path / ((suffix[1:] or "run") + ".json"),
            {"status": response.status_code, "body": response.json()},
        )
    response = client.get(url)
    save(path / "conversation.json", {"status": response.status_code, "body": response.json()})
    native = client.get(f"/v1/native-candidates/conversation/{identity}")
    save(path / "native-candidate.json", {"status": native.status_code, "body": native.json()})
    with transaction() as db:
        require_owned_database(db.connection())
        phases = db.execute(
            text("""SELECT id, phase, state, request_hash, result_hash, input_tokens,
                output_tokens, usage, reserved_yuan, error_code, created_at
                FROM cw4_provider_phases WHERE conversation_run_id=:run ORDER BY created_at,id"""),
            {"run": identity},
        ).mappings()
        save(path / "phase-ledger.json", [dict(phase) for phase in phases])
    durable = read(path / "run.json")["body"]
    info.update(status=durable.get("status", "READBACK_UNAVAILABLE"))
    save(path / "outcome.json", info)
    return info


def client_for(study):
    return httpx.Client(
        base_url=f"http://127.0.0.1:{study.args.port}",
        headers={"Authorization": "Bearer " + study.config.admin_token.get_secret_value()},
        timeout=255,
        trust_env=False,
    )


def new_conversation(client, key):
    response = client.post("/v1/conversations", headers={"Idempotency-Key": key})
    response.raise_for_status()
    return UUID(response.json()["id"])


def run_case(study, case, arm):
    path = study.out / "positions" / case["id"] / arm
    path.mkdir(parents=True, exist_ok=False)
    with client_for(study) as client:
        cid = new_conversation(client, "memory-conversation-" + case["id"] + "-" + arm)
        head, history, gold = fixture_history(study, cid, case)
        save(
            path / "prefix-fixture.json",
            {
                "source": "AUTHORED_DURABLE_INTENT_FIXTURE",
                "turns": history,
                "gold": gold.model_dump(mode="json") if gold else None,
            },
        )
        study.by_conversation[cid] = {
            "arm": arm,
            "questions": {case["question"]: case["family"]},
            "oracle": gold,
        }
        outcome = run_turn(study, client, path, cid, case["question"], case["family"], head, "memory-focal")
        print(case["id"], arm, outcome["status"], flush=True)
        return {"case_id": case["id"], "arm": arm, **outcome}


def run_matrix(study):
    planned = study.spec[study.args.group]
    if study.args.only:
        planned = [case for case in planned if case["id"] in study.args.only]
        if len(planned) != len(set(study.args.only)):
            raise ValueError("unknown_memory_case")

    def execute(indexed):
        index, case = indexed
        arms = study.args.arms if index % 2 == 0 else reversed(study.args.arms)
        # Different questions may proceed concurrently. Paired Writer bodies can
        # be identical, so a single case finishes an arm before starting the next.
        return [
            run_case(study, case, arm)
            for arm in arms
            if arm != "oracle" or case["gold"] not in {"none", "optional"}
        ]

    with ThreadPoolExecutor(max_workers=study.args.workers) as pool:
        outcomes = [position for group in pool.map(execute, enumerate(planned)) for position in group]
    save(study.out / "matrix.json", outcomes)


def follow_live(study):
    # Actual fresh prefixes through exactly the normal product path. Same statements
    # were frozen as a probe, but these answers and their signals are entirely live.
    case = study.spec["development"][0]
    arm = "candidate" if "candidate" in study.args.arms else "current"
    questions = [case["prior"], *(row[0] for row in study.spec["fillers"]["pytest"][:3])]
    focal_question = case["question"]
    if study.args.group == "serial":
        questions = [
            "Remember for this conversation that the nightly release gate uses pytest xfail(strict=True). What outcome does this setting give a test that unexpectedly passes?",
            "What does pytest mark an ordinary expected failure as under our nightly release gate?",
        ]
        focal_question = "For our nightly release gate, does an unexpected pass mean I can ship?"
    with client_for(study) as client:
        cid = new_conversation(client, "memory-live-demo")
        study.by_conversation[cid] = {
            "arm": arm,
            "questions": {q: "pytest" for q in [*questions, focal_question]},
            "oracle": None,
        }
        head = None
        for index, question in enumerate(questions):
            path = study.out / "live" / f"turn-{index + 1}"
            outcome = run_turn(study, client, path, cid, question, "pytest", head, f"memory-live-{index + 1}")
            durable = read(path / "run.json")["body"] if outcome["run_id"] else {}
            acceptance = durable.get("accepted")
            if acceptance is None:
                save(
                    study.out / "live" / "focal-not-dispatched.json", {"failed_prefix": index + 1, **outcome}
                )
                return
            head = acceptance["acceptance_id"]
        focal = run_turn(
            study,
            client,
            study.out / "live" / "focal",
            cid,
            focal_question,
            "pytest",
            head,
            "memory-live-focal",
        )
        save(study.out / "live" / "browser.json", focal)
        print("LIVE", focal["status"], flush=True)


def main():
    import subprocess

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out", "configuration", "corpus", "rights", "tokenizer"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument(
        "--group", choices=("development", "confirmation", "reserve", "serial"), default="development"
    )
    parser.add_argument("--arms", nargs="+", choices=(*PROFILE, "oracle"), default=["current"])
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument("--max-calls", type=int, choices=range(1, 97), default=None, metavar="1..96")
    parser.add_argument("--max-yuan", type=Decimal, default=None)
    parser.add_argument("--live-demo", action="store_true")
    parser.add_argument("--keep-open", action="store_true")
    args = parser.parse_args()
    args.out = args.out.resolve()
    if ".runtime" not in args.out.parts:
        raise ValueError("runtime_receipts_directory_required")
    args.out.mkdir(parents=True, exist_ok=False)
    private = read(args.configuration)
    os.environ.update(
        {key: value for key, value in private.items() if key not in {"DEEPSEEK_API_KEY", "CW_DATABASE_URL"}}
    )
    os.environ["CW_INTERPRETATION_CONTEXT_RECEIPTS"] = "1"
    broker = private["CW_BROKER_URL"].rsplit("/", 1)[0]
    os.environ["CW_BROKER_URL"] = f"{broker}/{args.port % 16}"
    config = settings()
    if not config.deepseek_api_key.get_secret_value():
        raise ValueError("deepseek_key_missing")
    config.blob_root = args.out / "blobs"
    config.web_root = ROOT / "apps/web/dist"
    config.workspace_id = uuid4()
    configure_research(config)
    config.interpretation_source_balanced_routes = True
    config.model_attempts = 1
    config.model_read_timeout_seconds = 60
    config.structural_rerank_timeout_seconds = 60
    config.structural_retrieval_timeout_seconds = 90
    config.conversation_runtime_policy = None
    config.local_research_manifest = None
    config.evaluation_workspace_root = None
    spec = read(CASES)
    manifest = CASES.read_bytes()
    if additional := {"reserve": RESERVE, "serial": SERIAL}.get(args.group):
        spec[args.group] = read(additional)["cases"]
        manifest += additional.read_bytes()
    study = Study(args, spec, config)
    instrument_history(args.out)
    with owned_database(private["CW_TEST_POSTGRES_ADMIN_URL"]) as db:
        migrate()
        now = datetime.now(timezone.utc)
        grant = RecoveryCampaignGrant(
            id="memory-study-" + db.name,
            manifest_sha256=sha(manifest),
            owner_request_sha256=sha(CASES.read_bytes()),
            journal_directory=args.out,
            owned_database=db.name,
            issued_at=now,
            expires_at=now + timedelta(hours=4),
            rag_calls=args.max_calls or (32 if args.group == "development" else 84),
            judge_calls=0,
            input_tokens=4_000_000,
            output_tokens=500_000,
            max_yuan=args.max_yuan or (Decimal("3.50") if args.group == "development" else Decimal("7.80")),
            judge_yuan=Decimal(0),
            pilot_calls=1,
            pilot_yuan=Decimal("0.01"),
        )
        study.budget = StudyBudget(args.out, grant)
        save(args.out / "grant.json", grant.model_dump(mode="json"))
        app = create_app(conversation_runtime=study)
        logging.getLogger("citeweave").setLevel(logging.WARNING)
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="critical", access_log=False)
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(150):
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
            )
            try:
                with client_for(study) as client:
                    install_sources(study, client, read(args.rights))
                save(
                    args.out / "service.json",
                    {
                        "url": f"http://127.0.0.1:{args.port}",
                        "pid": os.getpid(),
                        "ready": True,
                        "database": db.name,
                    },
                )
                print("PRODUCT_READY", args.port, flush=True)
                run_matrix(study)
                if args.live_demo:
                    follow_live(study)
                save(args.out / "accounting-summary.json", study.budget.summary())
                if args.keep_open:
                    study.budget_fault.set()
                    print("EVALUATION_FINISHED_BROWSER_READY", flush=True)
                    while thread.is_alive() and not (args.out / "stop-requested").exists():
                        time.sleep(0.5)
            finally:
                server.should_exit = True
                thread.join(12)
                study.worker.terminate()
                study.worker.wait(15)
                save(args.out / "accounting-summary.json", study.budget.summary())


if __name__ == "__main__":
    main()
