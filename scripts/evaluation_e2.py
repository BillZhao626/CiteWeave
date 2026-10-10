"""Execute a frozen Development manifest in an already owned READY environment.

No services are started, databases created/migrated or corpus downloaded here.
The manifest and raw receipts must remain under ignored local E2 storage.
"""

import argparse
import hashlib
import json
from pathlib import Path

from evaluation_e2_components import activate, owned

from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, digest
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_runtime import (
    ExecutionLimits,
    ReceiptStore,
    execute_dataset,
    execution_identity,
    validate_existing_execution,
)
from citeweave.evaluation.foundation.identity import CertificationIdentity, verify_identity
from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT, settings


def load_manifest(path):
    path = Path(path).resolve()
    if not path.is_relative_to((ROOT / ".runtime/evaluation/e2").resolve()):
        raise ValueError("e2_ignored_manifest_required")
    value = json.loads(path.read_bytes())
    if value["revision"] != "e2-production-campaign-manifest-v1":
        raise ValueError("e2_manifest_revision_invalid")
    dataset = Dataset.model_validate(value["dataset"])
    bindings = tuple(ProductEvidenceBinding.model_validate(b) for b in value["bindings"])
    limits = ExecutionLimits.model_validate(value["execution_limits"])
    return value, dataset, bindings, limits


def observed_configuration(config):
    fields = (
        "deepseek_model",
        "telecom_answer_prompt",
        "query_deadline_seconds",
        "model_url",
        "qdrant_url",
        "model_attempts",
        "provider_attempts",
    )
    return dict(
        settings={name: getattr(config, name) for name in fields},
        provider_key_sha256=hashlib.sha256(config.deepseek_api_key.get_secret_value().encode()).hexdigest(),
        model_key_sha256=hashlib.sha256(config.gateway_token().encode()).hexdigest(),
    )


def derive_expansion_gates(value, dataset, bindings, budget, output, configuration, pilot_summary):
    """Recompute hard gates from owned durable executions and frozen criteria."""
    from uuid import UUID

    store = ReceiptStore(output)
    tasks = {t.id: t for t in dataset.tasks}
    identity = execution_identity(value["campaign_id"], budget, digest(dataset), configuration, bindings)
    records = []
    for task_id in value["pilot_task_ids"]:
        record = json.loads((store.root / f"execution-{task_id}.json").read_bytes())
        previous = value["metadata"][task_id].get("previous_task_id")
        previous_record = next((r for r in records if r["task_id"] == previous), None)
        validate_existing_execution(
            record,
            identity,
            tasks[task_id],
            UUID(bindings[0].workspace_id),
            store,
            bindings,
            budget,
            previous_record,
        )
        records.append(record)
    actual_counts = dict(
        attempted=sum(r["status"] != "NOT_RUN" for r in records),
        accepted=sum(r["accepted"] for r in records),
        failed=sum(r["status"] == "FAILED" for r in records),
        unknown=sum(r["status"] == "UNKNOWN" for r in records),
        not_run=sum(r["status"] == "NOT_RUN" for r in records),
    )
    if (
        pilot_summary.get("campaign_id") != value["campaign_id"]
        or pilot_summary.get("planned") != value["pilot_task_ids"]
        or any(pilot_summary.get(k) != v for k, v in actual_counts.items())
    ):
        raise ValueError("e2_pilot_summary_durable_conflict")
    journal = budget.summary()
    providers = [p for r in records for p in r.get("provider", ())]
    call_ids = {p["call_id"] for p in providers}
    complete = all(p["status"] == "COMPLETED" for p in providers)
    budget_ok = (
        not any(s in {"RESERVED", "DISPATCHED", "UNKNOWN"} for s in journal["states"].values())
        and call_ids <= set(journal["states"])
        and all(journal["states"][p["call_id"]] == p["status"] for p in providers)
    )
    trace_ok = True
    for record in records:
        if record.get("observation_errors"):
            trace_ok = False
        generation = next((p for p in record.get("provider", ()) if p["purpose"] == "generation"), None)
        if generation:
            messages = json.loads((store.root / f"request-{generation['call_id']}.json").read_bytes())[
                "messages"
            ]
            traces = record.get("component_traces", ())
            if len(traces) != 1 or traces[0]["generation_messages_sha256"] != digest(messages):
                trace_ok = False
    gold = {g["task_id"]: g for g in value["gold"]}
    scoring = value["scoring_contract"]
    scoring_ok = (
        scoring["gold_sha256"] == digest(value["gold"])
        and scoring["groups_sha256"] == digest(value["groups"])
        and scoring["aspects_sha256"] == digest(value["aspects"])
        and scoring["rubric_sha256"] == value["certificate"]["binding"]["rubric_sha256"]
        and scoring["formal_accuracy_allowed"] is False
        and all(t.id in gold and t.id in value["groups"] and t.id in value["aspects"] for t in dataset.tasks)
        and all(g["status"] in {"PROVISIONAL", "HUMAN_REVIEWED", "ADJUDICATED"} for g in gold.values())
    )
    allowed_models = set(value["provider"]["allowed_observed_models"])
    model_ok = bool(providers) and all(
        p["requested_model"] == value["provider"]["requested_model"]
        and p["observed_models"]
        and set(p["observed_models"]) <= allowed_models
        for p in providers
    )
    documentary = [
        r
        for r in records
        if r["accepted"]
        and r["readback"]["accepted"]["result"].get("revision") == "conversation-documentary-v1"
        and r["readback"]["accepted"]["result"]["kind"] == "documentary_answer"
        and r["readback"]["accepted"]["result"]["answer"]["citations"]
        and any(p["purpose"] == "generation" for p in r["provider"])
        and len(r.get("component_traces", ())) == 1
    ]
    coverage_ok = (
        len(documentary) >= value["expansion_rules"]["minimum_documentary_acceptances"] >= 1
        and sum(p["purpose"] == "generation" for p in providers)
        >= value["expansion_rules"]["minimum_generation_calls"]
        >= 1
    )
    gates = dict(
        identity="PASS",
        budget="PASS" if budget_ok else "FAIL",
        trace="PASS" if trace_ok and complete else "FAIL",
        model_identity="PASS" if model_ok else "FAIL",
        documentary_coverage="PASS" if coverage_ok else "FAIL",
        scoring_criteria="PASS" if scoring_ok else "FAIL",
        citation_physical="PASS"
        if documentary and all(r["readback"]["run"]["status"] == "ACCEPTED" for r in documentary)
        else "FAIL",
        reliability="PASS" if actual_counts["unknown"] == actual_counts["not_run"] == 0 else "FAIL",
    )
    return dict(
        gate_statuses=gates,
        counts=actual_counts,
        documentary_acceptances=len(documentary),
        generation_calls=sum(p["purpose"] == "generation" for p in providers),
        pilot_execution_sha256=digest(records),
        journal_sha256=digest(journal),
        scoring_contract_sha256=digest(scoring),
        scoring_basis="PROVISIONAL_TASK_SPEC"
        if dataset.gold_status == "PROVISIONAL"
        else "APPLICABLE_HUMAN_GOLD",
    )


def validate_expansion(value, manifest_identity, pilot_summary, receipt, derived):
    """A receipt binds recomputed evidence; self-authored PASS strings grant none."""
    rules = value["expansion_rules"]
    if (
        receipt["manifest_sha256"] != manifest_identity
        or receipt["pilot_summary_sha256"] != digest(pilot_summary)
        or pilot_summary["unknown"] != 0
        or pilot_summary["not_run"] != 0
        or set(pilot_summary["planned"]) != set(value["pilot_task_ids"])
        or receipt["derived_gates_sha256"] != digest(derived)
        or any(derived["gate_statuses"].get(gate) != "PASS" for gate in rules["required_gates"])
        or derived["scoring_basis"] not in rules["allowed_scoring_bases"]
    ):
        raise ValueError("e2_development_expansion_not_admitted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--grant", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--budget", required=True, type=Path)
    parser.add_argument("--components", required=True, type=Path)
    parser.add_argument("--tokenizer", required=True, type=Path)
    parser.add_argument("--expansion-receipt", type=Path)
    parser.add_argument("--stage", choices=("pilot", "development"), required=True)
    args = parser.parse_args()
    value, dataset, bindings, limits = load_manifest(args.manifest)
    grant = CampaignGrant.model_validate_json(args.grant.read_bytes())
    manifest_identity = digest(value)
    if grant.manifest_sha256 != manifest_identity:
        raise ValueError("e2_grant_manifest_identity_conflict")
    certificate = CertificationIdentity.model_validate(value["certificate"])
    configuration = ArtifactRef.model_validate(value["configuration_ref"])
    if (
        certificate.binding.dataset_sha256 != digest(dataset)
        or certificate.binding.rubric_sha256 != digest(value["rubric"])
        or certificate.binding.fixture_sha256 != digest(value["fixture"])
        or value["fixture"]["bindings_sha256"] != digest([b.model_dump(mode="json") for b in bindings])
        or value["fixture"]["sources_sha256"] != digest([s.model_dump(mode="json") for s in dataset.sources])
    ):
        raise ValueError("e2_structured_manifest_certificate_conflict")
    if configuration.sha256 != certificate.binding.configuration_sha256 or configuration.sha256 != digest(
        value["configuration"]
    ):
        raise ValueError("e2_configuration_certificate_conflict")
    for actual, name in (
        (args.output, "output_directory"),
        (args.budget, "budget_directory"),
        (args.components, "components_directory"),
    ):
        if actual.resolve() != Path(value[name]).resolve():
            raise ValueError("e2_manifest_directory_conflict")
    if grant.owned_database != value["owned_database"]:
        raise ValueError("e2_grant_database_conflict")
    budget = CampaignBudget(args.budget, grant)
    planned = value["pilot_task_ids"] if args.stage == "pilot" else value["development_task_ids"]
    _, owner = owned(args.components)
    if owner["database"] != value["owned_database"]:
        raise ValueError("e2_owned_database_manifest_conflict")
    component_root, _, _ = activate(args.components)
    config = settings()
    if config.deepseek_model != value["provider"]["requested_model"]:
        raise ValueError("e2_provider_model_drift")
    if not config.deepseek_api_key.get_secret_value():
        raise ValueError("e2_provider_key_missing")
    config.conversation_tokenizer = args.tokenizer.resolve()
    if config.blob_root != Path(value["blob_root"]).resolve() or config.blob_root != component_root / "blobs":
        raise ValueError("e2_owned_blob_root_conflict")

    def guard():
        if digest(json.loads(args.manifest.read_bytes())) != manifest_identity:
            raise ValueError("e2_manifest_drift")
        if owned(args.components)[1] != owner:
            raise ValueError("e2_component_ownership_drift")
        current = observed_configuration(config)
        if any(value["configuration"].get(k) != v for k, v in current.items()):
            raise ValueError("e2_effective_configuration_drift")
        if value["configuration"]["execution_limits"] != limits.model_dump(mode="json"):
            raise ValueError("e2_execution_limits_configuration_conflict")
        verify_identity(ROOT, certificate)

    guard()
    if args.stage == "development":
        if args.expansion_receipt is None:
            raise ValueError("e2_expansion_receipt_required")
        pilot_summary = json.loads((args.output / "summary-pilot.json").read_bytes())
        derived = derive_expansion_gates(
            value, dataset, bindings, budget, args.output, configuration, pilot_summary
        )
        validate_expansion(
            value, manifest_identity, pilot_summary, json.loads(args.expansion_receipt.read_bytes()), derived
        )
    result = execute_dataset(
        dataset,
        value["metadata"],
        bindings,
        planned_task_ids=planned,
        pilot_task_ids=value["pilot_task_ids"] if args.stage == "pilot" else (),
        output=args.output,
        budget=budget,
        accounting=DeepSeekAccounting(args.tokenizer),
        limits=limits,
        campaign_id=value["campaign_id"],
        configuration=configuration,
        guard=guard,
        summary_name="summary-" + args.stage,
    )
    print(
        json.dumps(
            {k: result[k] for k in ("campaign_id", "attempted", "accepted", "failed", "unknown", "not_run")},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
