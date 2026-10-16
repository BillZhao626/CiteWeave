"""Fixed-input real read-only tool probes; never autonomous Agent completions."""

import argparse
import json
import os
import time
from pathlib import Path
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import event, text
from sqlalchemy.engine import make_url

from citeweave.agent_tools import ReadOnlyTools, tool_schemas
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import engine, transaction
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.database_safety import test_admin_url
from citeweave.evaluation.foundation.live_observation import RecordingBranches, RecordingGateway
from citeweave.settings import ROOT, settings


def load(path):
    return json.loads(path.read_bytes())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--recovery", action="store_true")
    args = p.parse_args()
    run = args.run.resolve()
    if not run.is_relative_to((ROOT / ".runtime/evaluation/retrieval-20261016").resolve()):
        raise ValueError("owned_run_required")
    output = run / ("tool-probes-recovery-02" if args.recovery else "tool-probes")
    output.mkdir(exist_ok=False)
    owner = load(run / "database-owner.json")
    UUID(owner["name"].removeprefix("cw_conversation_test_"))
    assert owner["name"].startswith("cw_conversation_test_")
    url = test_admin_url(
        load(run.parent / "environment-01/test-admin.json")["CW_TEST_POSTGRES_ADMIN_URL"]
    ).set(database=owner["name"])
    config = settings()
    config.database_url = SecretStr(url.render_as_string(hide_password=False))
    config.blob_root = run / "blobs"
    config.qdrant_url = load(run.parent / "environment-01/qdrant-owned.json")["url"]
    assert not config.deepseek_api_key.get_secret_value()
    engine.cache_clear()

    @event.listens_for(engine(), "before_cursor_execute")
    def guard(connection, cursor, statement, parameters, context, many):
        if make_url(config.db_url()) != url:
            raise ValueError("owned_tool_database_config_changed")

    def verify():
        with transaction() as db:
            actual = db.execute(
                text(
                    "SELECT current_database(),oid,shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"
                )
            ).one()
            if tuple(actual) != (owner["name"], owner["oid"], owner["marker"]):
                raise ValueError("owned_tool_database_marker_changed")

    verify()
    scoped = load(run / "scope.json")
    workspace = UUID(scoped["workspace"])
    planned = [
        r
        for r in load(
            ROOT
            / ".runtime/evaluation/recovery-20261015/precision-20261016/v6-r2/retrieval-baseline-inputs.json"
        )
        if r["execution_class"] == "AGENT_TOOL_TASK"
    ]
    (output / "plan.json").write_bytes(
        canonical(
            dict(
                inputs=planned,
                schemas=tool_schemas(),
                selection="Fixed original task query to search_evidence; then metadata and exact first returned span, never Gold or a precomputed correct plan",
                complete_agent_status="NOT_RUN_MODEL_DECISION_NOT_AUTHORIZED",
                deadline_seconds=3600,
                performance="Concurrent ingestion; excluded from serial baseline latency",
            )
        )
    )
    pending = list(planned)
    retained_prior_results = 0
    if args.recovery:
        for row in list(pending):
            previous = run / "tool-probes" / (row["case_id"] + ".json")
            if previous.exists():
                original = load(previous)
                assert original["status"] == "COMPONENT_PROBE_ONLY"
                (output / previous.name).write_bytes(previous.read_bytes())
                pending.remove(row)
                retained_prior_results += 1
    deadline = time.monotonic() + 3600
    incomplete_receipt_reads = 0
    while pending and time.monotonic() < deadline:
        for row in list(pending):
            files = [run / "ingestion" / (s + ".json") for s in row["model_input"]["scope_source_ids"]]
            if not all(p.exists() for p in files):
                continue
            try:
                receipts = [load(p) for p in files]
            except json.JSONDecodeError:
                # The owner writes large receipts; existence precedes a complete JSON.
                # Retry only this read until the explicit finite deadline, no task retry.
                incomplete_receipt_reads += 1
                continue
            if any(r["status"] != "READY" for r in receipts):
                result = dict(input=row, status="BLOCKED", reason="source_not_ready")
            else:
                verify()
                scope = Scope(
                    kb_id=UUID(scoped["kb"]),
                    version_ids=tuple(UUID(r["binding"]["document_version_id"]) for r in receipts),
                )
                model, branches = RecordingGateway(), RecordingBranches()
                tools = ReadOnlyTools(
                    workspace, scope, StructuralEvidenceRetriever(model=model, branch_query=branches)
                )
                calls = []

                def call(name, args):
                    request = dict(
                        id="probe-" + str(len(calls) + 1),
                        function=dict(name=name, arguments=json.dumps(args, ensure_ascii=False)),
                    )
                    response = tools.execute(request)
                    calls.append(dict(request=request, response=response.model_dump(mode="json")))
                    return response

                started = time.perf_counter()
                search = call("search_evidence", dict(query=row["model_input"]["question"]))
                if search.status == "OK" and search.data["evidence"]:
                    first = search.data["evidence"][0]
                    call("get_document_metadata", dict(document_version_id=first["document_version_id"]))
                    call(
                        "read_evidence_span",
                        dict(
                            document_version_id=first["document_version_id"], evidence_id=first["evidence_id"]
                        ),
                    )
                result = dict(
                    input=row,
                    status="COMPONENT_PROBE_ONLY",
                    calls=calls,
                    model_calls=model.observations,
                    branches=branches.observations,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    agent_completion="NOT_RUN",
                    model_decisions=0,
                    actual_answer=None,
                    human=None,
                    judge=None,
                )
            (output / (row["case_id"] + ".json")).write_bytes(canonical(result))
            pending.remove(row)
            print(row["case_id"], result["status"], flush=True)
        if pending:
            time.sleep(2)
    for row in pending:
        (output / (row["case_id"] + ".json")).write_bytes(
            canonical(dict(input=row, status="NOT_RUN", reason="finite_probe_wait_expired"))
        )
    (output / "complete.json").write_bytes(
        canonical(
            dict(
                planned=4,
                unavailable=len(pending),
                provider=0,
                agent_completions=0,
                incomplete_receipt_reads=incomplete_receipt_reads,
                retained_prior_results=retained_prior_results,
            )
        )
    )
    engine().dispose()


if __name__ == "__main__":
    os.environ["DEEPSEEK_API_KEY"] = ""
    main()
