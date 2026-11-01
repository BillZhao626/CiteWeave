"""Bounded opt-in development using exact owned snapshots and one new grant.

This is not final release acceptance. No protected Test, Human import or publish.
Existing actual Interpreter, retrieval, Agent, accounting and API adapters run.
"""

import argparse
import asyncio
import json
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import psutil
from evaluation_development_judge import judge_one
from evaluation_e4bc_pilot import PRICE_URL, Table, price_identity
from qdrant_client import models as qm
from real_e2e_environment import RUN, docker, load, write
from real_e2e_execution import Store, campaign
from real_e2e_judge_geometry import geometry_projection
from real_e2e_scoring import review_plan
from real_e2e_wire import RecordingTransport
from real_retrieval_baseline import DATA, sha

from citeweave.blobs import LocalBlobStore
from citeweave.db import transaction
from citeweave.domain import IndexRow, IngestionJobRow, VersionRow
from citeweave.evaluation.foundation.binding_catalog import OwnedBindingCatalog
from citeweave.evaluation.foundation.contracts import ArtifactRef, Rubric, Source, digest
from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
from citeweave.evaluation.foundation.dataset_preparation import load_preparation
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
from citeweave.evaluation.foundation.hybrid import ReviewPlan
from citeweave.evaluation.foundation.judge_partition import partition_plan
from citeweave.evaluation.foundation.judge_slots import SlotJudgeProviderAdapter, slot_judge_request
from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding, verify_pg_binding
from citeweave.evaluation.foundation.release_authority import ReleaseQualityBudget, ReleaseQualityGrant
from citeweave.index import QdrantIndex
from citeweave.llm import DeepSeekProvider, completion_payload
from citeweave.operational_trace import safe_error_code
from citeweave.provider_accounting import ConservativeJsonAccounting, request_hash
from citeweave.settings import ROOT, settings
from citeweave.structural_ingestion import load_published

HISTORY = ROOT / ".runtime/evaluation/quality-repair-20261016"
CLOSURE = ROOT / ".runtime/evaluation/semantic-closure-20261017/final-01"
TARGETS = tuple(
    "cw-primary-" + c
    for c in (
        "quic-post-handshake-auth",
        "h3-0rtt-settings",
        "cache-qualified-no-cache",
        "tcp-zero-window",
        "tcp-simultaneous-open",
        "quic-stream-limit",
        "h3-connect-half-close",
        "quic-persistent-congestion",
        "mqtt-qos2-transaction-boundary",
        "quic-latency-guarantee",
        "quic-rtt-sample",
        "quic-key-discard-recovery",
        "h3-control-stream",
    )
)


def current_price_identity(raw):
    """Version the newly observed alias; retain historical parser semantics."""
    parser = Table()
    parser.feed(raw.decode("utf8"))
    versions = next((r[1:] for r in parser.rows if r[0] == "模型版本"), None)
    if versions != ["DeepSeek-V4.1-Flash-1017", "DeepSeek-V4-Pro-0813"]:
        raise ValueError("release_quality_served_alias_changed")
    record = price_identity(raw.replace(b"DeepSeek-V4.1-Flash-1017", b"DeepSeek-V4.1-Flash"))
    record.update(
        raw_sha256=sha_bytes(raw),
        served_alias=versions[0],
        comparison="MODEL_ALIAS_CHANGED_NOT_SINGLE_FACTOR_QUERY_COMPARISON",
        generation_accounting="conservative_wire_bytes_plus_2048_not_exact_updated_alias_tokenization",
    )
    return record


def sha_bytes(raw):
    import hashlib

    return hashlib.sha256(raw).hexdigest()


def authority(owner, source):
    path = RUN / "grant.json"
    if path.exists():
        grant = ReleaseQualityGrant.model_validate(load(path))
        if grant.owner_request_sha256 != sha(RUN / "owner-request.txt"):
            raise ValueError("new_owner_authority_identity_conflict")
    else:
        now = datetime.now(timezone.utc)
        grant = ReleaseQualityGrant(
            id="release-quality-" + uuid4().hex,
            manifest_sha256=digest(source),
            journal_directory=RUN / "budget",
            owned_database=owner.name,
            owner_request_sha256=sha(RUN / "owner-request.txt"),
            issued_at=now,
            expires_at=now + timedelta(days=7),
            rag_calls=1200,
            judge_calls=200,
            logical_tasks=500,
            requests_per_task=8,
            input_tokens=40_000_000,
            output_tokens=4_000_000,
            max_yuan=Decimal(200),
            judge_yuan=Decimal(20),
            pilot_calls=48,
            pilot_yuan=Decimal(10),
        )
        write(path, grant.model_dump(mode="json"))
    return ReleaseQualityBudget(RUN / "budget", grant)


def judge_reliability(data, rubric, store, budget, count, *, output_source=None):
    prompt = (ROOT / "prompts/evaluation-judge-slots-v1.txt").read_text("utf8")
    source_binding = dict(
        kind="HISTORICAL_ACTUAL_OUTPUT", matrix=str(HISTORY / "execution-03/task-matrix.json")
    )
    bound_outputs = {}
    if output_source is not None:
        output_source = output_source.resolve()
        if not output_source.is_relative_to(RUN.resolve()) or output_source.name != "task-matrix.json":
            raise ValueError("judge_final_output_source_required")
        manifest_path = output_source.parent / "manifest.json"
        manifest = load(manifest_path)
        if manifest.get("validation_lane", {}).get("kind") != "FINAL_VALIDATION":
            raise ValueError("judge_output_not_final_validation")
        if manifest["dataset_canonical_sha256"] != digest(data) or manifest["rubric_sha256"] != digest(
            rubric
        ):
            raise ValueError("judge_final_scoring_identity_mismatch")
        bound_outputs = {str(p): sha(p) for p in (output_source, manifest_path)}
        source_binding = dict(
            kind="CURRENT_FROZEN_FINAL_ACTUAL_OUTPUT",
            matrix=str(output_source),
            matrix_sha256=sha(output_source),
            manifest_sha256=sha(manifest_path),
            validation_lane=manifest["validation_lane"],
        )
    rows = load(output_source or HISTORY / "execution-03/task-matrix.json")
    cases = {c.task.id: c for c in data.cases}
    if output_source is None:
        selected = [
            r for r in rows if r.get("accepted") and not r["case_id"].endswith("quic-reset-directions")
        ]
        assert len(selected) == 30
    else:
        from citeweave.evaluation.foundation.release_validation import select_final_judge_rows

        selected = select_final_judge_rows(rows, manifest, count)
    account = ConservativeJsonAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    source = {
        str(p.relative_to(ROOT)): sha(p)
        for base in ("src", "scripts", "prompts")
        for p in (ROOT / base).rglob("*")
        if p.is_file() and p.suffix in {".py", ".txt"}
    }
    planned = []
    for row in selected[:count]:
        plan = review_plan(data, cases[row["case_id"]], row, rubric, prompt)
        raw = plan.model_dump(mode="json")
        if output_source is not None and "view" not in row:
            actual_context = list(plan.judge_input.authorized_excerpts)
            for turn in row.get("turns", []):
                if turn["task_id"] != row["case_id"]:
                    continue  # Prior model context is not automatically final-model context.
                for provider in turn.get("provider", []):
                    if provider["purpose"] != "generation" or provider["status"] != "COMPLETED":
                        continue
                    request_path = (
                        output_source.parent
                        / row["arm"]
                        / row["case_id"]
                        / ("request-" + provider["call_id"] + ".json")
                    )
                    body = load(request_path)
                    if request_hash(body) != provider["request_sha256"]:
                        raise ValueError("judge_actual_generator_request_identity")
                    bound_outputs[str(request_path)] = sha(request_path)
                    actual_context.append(
                        dict(
                            role="ACTUAL_GENERATOR_REQUEST",
                            task_id=turn["task_id"],
                            request_sha256=provider["request_sha256"],
                            request=body,
                        )
                    )
            actual_context.append(
                dict(
                    role="ACTUAL_EXECUTED_TURNS_NOT_IMPLIED_CURRENT_MODEL_CONTEXT",
                    turns=[
                        dict(
                            task_id=t["task_id"],
                            status=t["status"],
                            question=t["readback"]["turn"]["request"]["question"],
                            actual_accepted_text=(t["readback"].get("accepted") or {})
                            .get("result", {})
                            .get("text"),
                        )
                        for t in row.get("turns", [])
                    ],
                )
            )
            raw["judge_input"]["authorized_excerpts"] = actual_context
        else:
            actual_context = list(plan.judge_input.authorized_excerpts)
        actual, removed = geometry_projection(actual_context)
        raw["judge_input"]["authorized_excerpts"] = actual
        raw["judge_input"]["evidence"].update(version="geometry-elided-1", sha256=digest(actual))
        raw["judge_input"]["prompt"].update(id="slot-semantic-judge", version="1")
        plan = ReviewPlan.model_validate(raw)
        partitions = partition_plan(plan)
        batch = partitions[0]
        blind = slot_judge_request(batch, rubric, prompt_text=prompt)
        # Bound reference pages only. Never substitute these for actual context.
        blind["source_reference"] = {
            s: "\n".join(
                b.id + ": " + b.text
                for m in data.materials
                if m.source.id == s
                for b in m.blocks
                if b.page in {e.page_number for e in plan.gold_packet.evidence if e.source_id == s}
            )
            for s in cases[row["case_id"]].task.source_ids
        }
        tid = "slots-" + row["case_id"]
        store.write("plan-" + tid, batch)
        store.write("blind-" + tid, blind)
        store.write(
            "reference-" + tid,
            dict(original_row=row, geometry_removed=removed, whole_plan=plan.model_dump(mode="json")),
        )
        planned.append(
            dict(
                id=tid,
                case_id=row["case_id"],
                status="NOT_RUN",
                plan_sha256=digest(batch),
                source_ids=cases[row["case_id"]].task.source_ids,
                actual_output_row_sha256=digest(row),
                partition_count=len(partitions),
                scope="FIRST_PARTITION_STRUCTURAL_RELIABILITY_NOT_WHOLE_TASK_CERTIFICATION",
            )
        )
    store.write(
        "judge-manifest",
        dict(
            planned=planned,
            source_files=source,
            protocol="slots-v1",
            historical_outputs=output_source is None,
            source_output_binding=source_binding,
            source_statuses=[
                dict(case_id=r["case_id"], status=r["status"], accepted=r.get("accepted", False))
                for r in rows
            ],
            excluded_scoring_boundaries=[
                dict(
                    case_id=r["case_id"],
                    reason="D3_GOLD_QUESTION_DIRECTION_MISMATCH_NO_SENDER_GOLD_ON_ORIGINAL",
                )
                for r in rows
                if r["case_id"].endswith("quic-reset-directions")
            ],
            calibration_pairs=0,
        ),
    )
    preflights = []
    for item in planned:
        tid = item["id"]
        blind = load(store.root / ("blind-" + tid + ".json"))
        body = completion_payload(
            [
                dict(role="system", content=prompt),
                dict(role="user", content=json.dumps(blind, ensure_ascii=False, separators=(",", ":"))),
            ],
            "deepseek-flash",
            4096,
        )
        body["response_format"] = {"type": "json_object"}
        try:
            measured = account.measure(body)
            if measured["input_tokens"] > 160000:
                raise ValueError("slot_judge_input_reservation_limit")
            preflights.append(dict(id=tid, passed=True, measurement=measured))
        except ValueError as exc:
            preflights.append(dict(id=tid, passed=False, reason=safe_error_code(exc)))
    store.write("judge-preflight", preflights)
    if not all(p["passed"] for p in preflights):
        store.write(
            "judge-summary",
            dict(
                planned=planned,
                scored=0,
                denominator=len(planned),
                stop="presend_preflight_failed_zero_dispatch",
                calibration_pairs=0,
            ),
        )
        return
    bound_files = {
        p.name: sha(p)
        for p in store.root.glob("*.json")
        if p.name.startswith(("plan-", "blind-", "reference-"))
    }

    def guard():
        if any(sha(Path(name)) != value for name, value in bound_outputs.items()):
            raise ValueError("judge_actual_output_identity_drift")
        if any(sha(ROOT / name) != value for name, value in source.items()):
            raise ValueError("judge_source_identity_drift")
        if any(sha(store.root / name) != value for name, value in bound_files.items()):
            raise ValueError("judge_frozen_input_drift")
        with transaction() as db:
            require_owned_database(db.connection())
        if psutil.virtual_memory().available < 384 * 2**20:
            raise ValueError("local_memory_reserve_required")

    stop = None
    for item in planned:
        if stop:
            item["reason"] = stop
            continue
        tid = item["id"]
        try:
            result = asyncio.run(
                judge_one(
                    ReviewPlan.model_validate(load(store.root / ("plan-" + tid + ".json"))),
                    load(store.root / ("blind-" + tid + ".json")),
                    budget,
                    account,
                    store,
                    tid,
                    prompt=prompt,
                    output_limit=4096,
                    input_limit=160000,
                    guard=guard,
                    provider_factory=lambda **kw: DeepSeekProvider(
                        transport=RecordingTransport(store), request_profile="native-json-object-v1", **kw
                    ),
                    adapter_factory=SlotJudgeProviderAdapter,
                    judge_identity_id="deepseek-slot-semantic-development",
                    judge_identity_version="1",
                    json_mode=True,
                )
            )
            item.update(
                status=result["result"]["status"]
                if result["transport"] == "COMPLETED"
                else result["transport"],
                result=result,
            )
            if result["transport"] == "KNOWN_NOT_SENT":
                stop = "known_not_sent_requires_local_diagnosis_no_retry"
        except Exception as exc:
            item.update(status="BLOCKED", error_class=type(exc).__name__, safe_reason=safe_error_code(exc))
        try:
            budget.require_dispatchable()
        except BudgetBlocked:
            stop = "unresolved_transport_no_redispatch"
        store.write("outcome-" + tid, item)
        print("SLOT_JUDGE", item["case_id"], item["status"], flush=True)
    store.write(
        "judge-summary",
        dict(
            planned=planned,
            scored=sum(r["status"] == "SCORED" for r in planned),
            denominator=len(planned),
            stop=stop,
            calibration_pairs=0,
            semantic_certification="NOT_CERTIFIED",
            source_output_binding=source_binding,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True)
    parser.add_argument("--judge-count", type=int, choices=(0, 30), default=0)
    parser.add_argument("--generation", choices=("none", "targeted", "full33"), default="targeted")
    parser.add_argument(
        "--profile",
        choices=(
            "semantic-v1",
            "lexical-v1",
            "navigation-v1",
            "navigation-v2",
            "navigation-v3",
            "navigation-v4",
            "navigation-v5",
            "navigation-v6",
            "navigation-v7",
            "navigation-v8",
        ),
        default="semantic-v1",
    )
    parser.add_argument(
        "--agent-profile",
        choices=(
            "semantic-v1",
            "bounded-v1",
            "bounded-v2",
            "bounded-v3",
            "bounded-v4",
            "required-evidence-v1",
            "shared-source-v1",
        ),
        default="semantic-v1",
    )
    parser.add_argument(
        "--case",
        action="append",
        choices=(
            *TARGETS,
            "cw-primary-cache-must-understand",
            "cw-primary-quic-path-validation",
            "cw-primary-h3-goaway-retry",
            "cw-primary-mqtt-receive-quota",
            "cw-primary-h3-content-length-exception",
            "cw-primary-quic-migration-confirmation",
            "cw-primary-mqtt-expiry-separation",
            "cw-primary-h3-settings-unknown-reserved",
            "cw-primary-cache-auth-stale",
            "cw-primary-quic-stream-order",
            "cw-primary-quic-final-size",
            "cw-primary-quic-probe-window",
            "cw-primary-tcp-effective-mss",
            "cw-primary-quic-pto-calculation",
        ),
    )
    parser.add_argument(
        "--interpretation-contract",
        choices=("relevance-v10", "relevance-v12", "relevance-mode-v1"),
        help="Explicit Interpreter contract control on the unchanged navigation-v7 profile.",
    )
    parser.add_argument(
        "--answer-prompt",
        choices=(
            "answer-semantic-closure-v1",
            "answer-semantic-closure-v2",
            "answer-claim-binding-v1",
            "answer-evidence-first-v1",
        ),
    )
    parser.add_argument(
        "--history-input",
        choices=("audit-and-signals-v1", "typed-signals-v1"),
        default="audit-and-signals-v1",
        help="Explicit v10 candidate history input; authoritative history remains unchanged.",
    )
    parser.add_argument(
        "--source-lists",
        choices=("off", "source-layout-v1"),
        default="off",
        help="Explicit native list-boundary control; same queries, source scope and limits.",
    )
    parser.add_argument("--binding-ms", type=int, choices=(2000, 5000), default=2000)
    parser.add_argument("--anchor-limit", type=int, choices=(6, 8, 12), default=6)
    parser.add_argument(
        "--pack-capacity", choices=("legacy-v1", "whole-rules-v1", "rule-extension-v1"), default="legacy-v1"
    )
    parser.add_argument("--fact-selection", action="store_true")
    parser.add_argument("--route-fallback", action="store_true")
    parser.add_argument("--active-choice", action="store_true")
    parser.add_argument("--state-actions", action="store_true")
    parser.add_argument("--arithmetic-witnesses", action="store_true")
    parser.add_argument("--route-coverage", action="store_true")
    parser.add_argument("--source-dependencies", action="store_true")
    parser.add_argument("--source-expressions", action="store_true")
    parser.add_argument(
        "--answer-validation",
        choices=("legacy", "bounded-source-validation-v1"),
        default="legacy",
        help="Explicit finite checks/correction/publication policy; grants no Provider authority.",
    )
    parser.add_argument("--state-writes", choices=("legacy-v1", "declared-facts-v1"), default="legacy-v1")
    parser.add_argument(
        "--clarification-profile",
        choices=("strict-v1", "control-payload-v1", "provenance-and-payload-v2", "validated-provenance-v3"),
        default="strict-v1",
    )
    parser.add_argument(
        "--citation-presentation",
        choices=("observed-groups-v1", "observed-groups-and-ranges-v2", "observed-expressions-v3"),
        default="observed-groups-v1",
    )
    parser.add_argument("--final-validation", action="store_true")
    parser.add_argument("--judge-source", type=Path)
    parser.add_argument("--binding-metadata", type=Path)
    parser.add_argument("--binding-corpus-sha256")
    args = parser.parse_args()
    if args.agent_profile == "shared-source-v1" and args.profile != "navigation-v7":
        raise ValueError("shared_source_agent_requires_same_authorized_navigation_profile")
    if args.interpretation_contract is not None and args.profile != "navigation-v7":
        raise ValueError("interpretation_override_requires_navigation_v7")
    if args.source_lists != "off" and args.profile != "navigation-v7":
        raise ValueError("source_list_override_requires_navigation_v7")
    if args.route_coverage and args.profile != "navigation-v7":
        raise ValueError("route_coverage_requires_navigation_v7")
    if args.source_dependencies and args.profile != "navigation-v7":
        raise ValueError("source_dependencies_requires_navigation_v7")
    if args.source_dependencies and args.pack_capacity != "whole-rules-v1":
        raise ValueError("source_dependencies_requires_whole_rules_blended_units")
    if args.source_expressions and (
        args.profile != "navigation-v7"
        or args.pack_capacity != "whole-rules-v1"
        or args.source_lists != "off"
    ):
        raise ValueError("source_expressions_requires_explicit_whole_rules_without_source_lists")
    if (args.binding_ms != 2000 or args.anchor_limit != 6) and args.profile != "navigation-v7":
        raise ValueError("bounded_capacity_override_requires_navigation_v7")
    expected_anchors = {"whole-rules-v1": 8, "rule-extension-v1": 12}
    if args.pack_capacity != "legacy-v1" and (
        args.profile != "navigation-v7" or args.anchor_limit != expected_anchors[args.pack_capacity]
    ):
        raise ValueError("whole_rule_capacity_requires_navigation_v7_anchor8")
    if args.fact_selection and (
        args.profile != "navigation-v7" or args.interpretation_contract not in {None, "relevance-v10"}
    ):
        raise ValueError("fact_selection_requires_navigation_v7_v10")
    if args.route_fallback and (
        args.profile != "navigation-v7" or args.interpretation_contract not in {None, "relevance-v10"}
    ):
        raise ValueError("route_fallback_requires_navigation_v7_v10")
    if args.active_choice and (
        args.profile != "navigation-v7" or args.interpretation_contract not in {None, "relevance-v10"}
    ):
        raise ValueError("active_choice_requires_navigation_v7_v10")
    if args.state_actions and (
        args.profile != "navigation-v7" or args.interpretation_contract not in {None, "relevance-v10"}
    ):
        raise ValueError("state_actions_requires_navigation_v7_v10")
    if args.state_writes != "legacy-v1" and (
        args.profile != "navigation-v7" or args.interpretation_contract not in {None, "relevance-v10"}
    ):
        raise ValueError("state_writes_requires_navigation_v7_v10")
    if args.history_input != "audit-and-signals-v1" and (
        args.profile != "navigation-v7" or args.interpretation_contract not in {None, "relevance-v10"}
    ):
        raise ValueError("history_input_override_requires_navigation_v7_v10")
    if args.case and (args.generation != "targeted" or len(set(args.case)) != len(args.case)):
        raise ValueError("unique_targeted_case_subset_required")
    if args.final_validation and (args.generation != "full33" or args.case):
        raise ValueError("final_validation_requires_fresh_full33")
    if args.generation == "full33" and not args.final_validation:
        # A whole cohort must register its exact four Agent tasks before any
        # work. Falling through to the targeted pilot lane wastes the RAG run
        # and cannot legally dispatch after the pilot allowance is exhausted.
        raise ValueError("full33_requires_explicit_final_validation")
    if args.judge_source and (args.generation != "none" or not args.judge_count):
        raise ValueError("explicit_frozen_output_judge_only_phase_required")
    if args.binding_metadata and (
        args.generation == "none" or not args.binding_metadata.resolve().is_relative_to(RUN.resolve())
    ):
        raise ValueError("owned_release_root_binding_metadata_required")
    if bool(args.binding_metadata) != bool(args.binding_corpus_sha256):
        raise ValueError("binding_metadata_and_exact_corpus_identity_required_together")
    if RUN.name != "release-quality-20261017" or not args.phase.replace("-", "").isalnum():
        raise ValueError("explicit_release_quality_root_required")
    out = RUN / args.phase
    out.mkdir()
    store = Store(out)
    env_root = RUN / "environment-01"
    if (RUN / "resource-resume-01.json").exists():
        resume = load(RUN / "resource-resume-01.json")
        if resume["active_environment"] != "environment-resume-01":
            raise ValueError("owned_environment_identity_conflict")
        env_root = RUN / resume["active_environment"]
    env = load(env_root / "verified.json")["resources"]
    for row in env:
        actual = json.loads(docker("inspect", row["id"]))[0]
        if (
            actual["Config"]["Labels"].get(row["label"]) != row["owner"]
            or actual["Config"]["Image"] != row["image"]
        ):
            raise ValueError("owned_container_identity_conflict")
    with httpx.Client(trust_env=False, timeout=30) as client:
        # Public read-only price discovery may hit a transient TLS reset. This
        # bounded GET retry never sends a paid completion or changes its ledger.
        price_attempts = 0
        for price_attempts in (1, 2):
            try:
                response = client.get(PRICE_URL)
                break
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if price_attempts == 2:
                    raise
                time.sleep(0.2)
        store.write("price-observation", dict(read_only_get_attempts=price_attempts, provider_calls=0))
        response.raise_for_status()
        store.bytes("official-price.html", response.content)
        verified_price = current_price_identity(response.content)
        store.write("price-verification", verified_price)
        assert client.get(settings().model_url + "/health").json()["status"] == "ready"
    config = settings()
    config.qdrant_url = load(env_root / "qdrant-owned.json")["url"]
    config.blob_root = HISTORY / "run-01/blobs"
    admin = load(env_root / "test-admin.json")["CW_TEST_POSTGRES_ADMIN_URL"]
    if args.generation == "none":
        data = load_preparation(RUN / "candidate/dataset.json")
        rubric = Rubric.model_validate(load(CLOSURE / "rubric.json"))
        with owned_database(admin) as owner:
            store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
            store.write(
                "business-restore-not-run",
                dict(reason="read_only_historical_output_scoring", new_owned_empty_database=True),
            )
            budget = authority(owner, dict(request_sha256=sha(RUN / "owner-request.txt")))
            try:
                if args.judge_count:
                    judge_reliability(
                        data, rubric, store, budget, args.judge_count, output_source=args.judge_source
                    )
            finally:
                store.write("budget-final", dict(summary=budget.summary(), journal=budget.evidence()))
        store.write("database-cleanup", dict(owned_database_removed=True, collections_created=0))
        return
    dump = HISTORY / "restore-04/database.pgdump"
    snapshots = load(HISTORY / "owned-index-snapshot-01/manifest.json")
    assert len(snapshots) == 8 and sum(r["count"] for r in snapshots) == 7546
    bindings = (
        None
        if args.binding_metadata
        else [
            ProductEvidenceBinding.model_validate(load(p)["binding"])
            for p in sorted((HISTORY / "run-01/ingestion").glob("*.json"))
        ]
    )
    external = QdrantIndex()
    assert external.client.get_collections().collections == []
    restored, budget = [], None
    with owned_database(admin) as owner:
        store.write("owner", dict(name=owner.name, oid=owner.oid, marker=owner.marker))
        try:
            with dump.open("rb") as stream:
                result = subprocess.run(
                    [
                        "docker",
                        "exec",
                        "-i",
                        env[0]["id"],
                        "pg_restore",
                        "-U",
                        "postgres",
                        "-d",
                        owner.name,
                        "--no-owner",
                        "--no-privileges",
                        "--exit-on-error",
                        "--single-transaction",
                        "--role=" + owner.url.username,
                    ],
                    stdin=stream,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=180,
                )
            store.write(
                "pg-restore",
                dict(returncode=result.returncode, dump_sha256=sha(dump), target_owner=owner.marker),
            )
            if result.returncode:
                raise ValueError("owned_snapshot_restore_failed")
            if args.binding_metadata:
                metadata = [
                    SimpleNamespace(**{**row, "source": Source.model_validate(row["source"])})
                    for row in load(args.binding_metadata)["bindings"]
                ]
                if len(metadata) != 8 or {m.source.id for m in metadata} != {
                    item["source"] for item in snapshots
                }:
                    raise ValueError("exact_original_eight_source_metadata_required")
                bindings = OwnedBindingCatalog.capture(metadata, LocalBlobStore(config.blob_root))
                bindings.require_identity(args.binding_corpus_sha256)
                store.write(
                    "binding-catalog",
                    dict(
                        **bindings.receipt(),
                        metadata_input_sha256=sha(args.binding_metadata),
                        metadata_is_evidence=False,
                    ),
                )
            drafts = {}
            for binding in bindings:
                with transaction() as db:
                    require_owned_database(db.connection())
                    if not isinstance(bindings, OwnedBindingCatalog):
                        verify_pg_binding(db, LocalBlobStore(config.blob_root), binding)
                    index = db.get(IndexRow, binding.index_name)
                    job, version = db.get(IngestionJobRow, index.job_id), db.get(VersionRow, index.version_id)
                    assert job.status == version.status == "READY"
                    draft = load_published(db, index.artifact_id)
                    fields = dict(
                        unit_kind=index.unit_kind,
                        artifact_id=str(index.artifact_id),
                        index_profile_hash=index.index_profile_hash,
                        embedding_identity=index.embedding_identity,
                        bm25_hash=index.bm25_hash,
                    )
                saved = next(r for r in snapshots if r["source"] == binding.source.id)
                path = HISTORY / "owned-index-snapshot-01" / (binding.source.id + "-points.json")
                assert sha(path) == saved["sha256"]
                points = load(path)
                assert points["index_name"] == binding.index_name and len(points["points"]) == saved["count"]
                external.create(binding.index_name)
                restored.append(binding.index_name)
                for start in range(0, len(points["points"]), 128):
                    external.client.upsert(
                        binding.index_name,
                        [
                            qm.PointStruct(id=r["id"], vector=r["vector"], payload=r["payload"])
                            for r in points["points"][start : start + 128]
                        ],
                        wait=True,
                    )
                external.verify_children(
                    binding.index_name,
                    draft["children"],
                    fields,
                    dict(
                        workspace_id=binding.workspace_id,
                        kb_id=binding.kb_id,
                        version_id=binding.document_version_id,
                    ),
                )
                drafts[binding.source.id] = draft
                print("OWNED_READY_RESTORE", binding.source.id, saved["count"], flush=True)
            store.write(
                "restore-verified",
                dict(ready=8, children=7546, exact_original_version_ids=True, provider_calls=0),
            )
            candidate = RUN / "candidate/dataset.json"
            if not candidate.exists():
                candidate.parent.mkdir()
                shutil.copyfile(CLOSURE / "final-fixed33-dataset.json", candidate)
                write(
                    candidate.with_suffix(".admission.json"),
                    dict(
                        custody="DEVELOPMENT_EXPOSED",
                        dataset_filename=candidate.name,
                        sha256=sha(candidate),
                        source=str(CLOSURE / "final-fixed33-dataset.json"),
                        source_sha256=sha(CLOSURE / "final-fixed33-dataset.json"),
                        independent_test=False,
                    ),
                )
            data = load_preparation(candidate)
            rubric = Rubric.model_validate(load(CLOSURE / "rubric.json"))
            source = dict(
                head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                request_sha256=sha(RUN / "owner-request.txt"),
                dataset_sha256=digest(data),
                rubric_sha256=digest(rubric),
            )
            budget = authority(owner, source)
            if args.generation != "none":
                scope = load(HISTORY / "run-01/scope.json")
                options = dict(
                    execution=args.phase + "-generation",
                    primary_only=True,
                    primary_arm=args.phase,
                    interpretation_contract=args.interpretation_contract
                    or (
                        "relevance-v11"
                        if args.profile == "navigation-v8"
                        else "relevance-v10"
                        if args.profile
                        in {
                            "navigation-v3",
                            "navigation-v4",
                            "navigation-v5",
                            "navigation-v6",
                            "navigation-v7",
                            "navigation-v8",
                        }
                        else "relevance-v9"
                        if args.profile == "navigation-v2"
                        else "relevance-v8"
                        if args.profile == "navigation-v1"
                        else "relevance-v7"
                        if args.profile == "lexical-v1"
                        else "relevance-v6"
                    ),
                    lexical_query=args.profile
                    in {
                        "lexical-v1",
                        "navigation-v1",
                        "navigation-v2",
                        "navigation-v3",
                        "navigation-v4",
                        "navigation-v5",
                        "navigation-v6",
                        "navigation-v7",
                        "navigation-v8",
                    },
                    navigation_query=args.profile
                    in {
                        "navigation-v1",
                        "navigation-v2",
                        "navigation-v3",
                        "navigation-v4",
                        "navigation-v5",
                        "navigation-v6",
                        "navigation-v7",
                        "navigation-v8",
                    },
                    navigation_units=args.profile
                    in {
                        "navigation-v2",
                        "navigation-v3",
                        "navigation-v4",
                        "navigation-v5",
                        "navigation-v6",
                        "navigation-v7",
                        "navigation-v8",
                    },
                    navigation_conjunct_lists=args.profile
                    in {
                        "navigation-v3",
                        "navigation-v4",
                        "navigation-v5",
                        "navigation-v6",
                        "navigation-v7",
                        "navigation-v8",
                    },
                    navigation_unique_anchor_units=args.profile
                    in {"navigation-v4", "navigation-v5", "navigation-v6", "navigation-v7", "navigation-v8"},
                    navigation_version_blend=args.profile
                    in {"navigation-v5", "navigation-v6", "navigation-v7", "navigation-v8"},
                    navigation_batch_seed_counts=args.profile
                    in {"navigation-v6", "navigation-v7", "navigation-v8"},
                    navigation_direct_atom_json=args.profile in {"navigation-v7", "navigation-v8"},
                    navigation_source_lists=args.source_lists == "source-layout-v1",
                    navigation_route_coverage=args.route_coverage,
                    navigation_source_dependencies=args.source_dependencies,
                    navigation_source_expressions=args.source_expressions,
                    navigation_binding_ms=args.binding_ms,
                    navigation_anchor_limit=args.anchor_limit,
                    navigation_capacity=args.pack_capacity,
                    fact_selection=args.fact_selection,
                    route_fallback=args.route_fallback,
                    active_choice=args.active_choice,
                    state_actions=args.state_actions,
                    state_writes=args.state_writes == "declared-facts-v1",
                    clarification_profile=args.clarification_profile,
                    history_input=args.history_input,
                    answer_prompt=args.answer_prompt
                    or (
                        "answer-semantic-closure-v2"
                        if args.profile == "navigation-v8"
                        else "answer-semantic-closure-v1"
                    ),
                    citation_presentation=args.citation_presentation,
                    arithmetic_witnesses=args.arithmetic_witnesses,
                    skip_judge=True,
                    rubric_sha256=digest(rubric),
                    dataset_file_sha256=sha(candidate),
                    conservative_alias_accounting=True,
                    served_alias=verified_price["served_alias"],
                    input_reservation_per_phase=100000,
                    bounded_agent_reads=args.agent_profile == "bounded-v1",
                    agent_profile=args.agent_profile,
                    answer_validation=args.answer_validation,
                    final_validation=args.final_validation,
                )
                if args.generation == "targeted":
                    options["case_ids"] = args.case or list(TARGETS)
                campaign(
                    data,
                    load(DATA / "retrieval-baseline-inputs.json"),
                    bindings,
                    drafts,
                    UUID(scope["workspace"]),
                    UUID(scope["kb"]),
                    owner,
                    load(HISTORY / "run-01/gold-mapping.json"),
                    ArtifactRef(id="release-quality-owned-exact-restore", version="1", sha256=digest(source)),
                    recovery=True,
                    iteration=options,
                    release_budget=budget,
                )
            if args.judge_count:
                judge_reliability(data, rubric, store, budget, args.judge_count)
        finally:
            if budget:
                store.write("budget-final", dict(summary=budget.summary(), journal=budget.evidence()))
            with (out / "database.pgdump").open("xb") as stream:
                subprocess.run(
                    ["docker", "exec", env[0]["id"], "pg_dump", "-U", "postgres", "-Fc", owner.name],
                    stdout=stream,
                    stderr=subprocess.PIPE,
                    check=True,
                    timeout=180,
                )
            with transaction() as db:
                require_owned_database(db.connection())
                for name in restored:
                    index = db.get(IndexRow, name)
                    assert index is not None and str(index.workspace_id) == bindings[0].workspace_id
                    if external.client.collection_exists(name):
                        external.client.delete_collection(name)
            assert external.client.get_collections().collections == []
            store.write("index-cleanup", dict(removed=restored, restored_original_empty=True))
    external.client.close()
    store.write("database-cleanup", dict(owned_database_removed=True, historical_snapshot_unchanged=True))


if __name__ == "__main__":
    main()
