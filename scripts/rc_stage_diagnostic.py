"""Six finite local probes: model restart, warm, actual order and concurrency two."""

import hashlib
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import ExitStack
from unittest.mock import patch
from uuid import UUID

import httpx
import psutil
from evaluation_e4bc import load
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure
from rc_readiness import RUN
from sqlalchemy import text

from citeweave import structural_retrieval
from citeweave.agent_closure import ClosureTools
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import engine, transaction
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.live_observation import (
    LocalStageObservation,
    RecordingBranches,
    RecordingGateway,
)
from citeweave.retrieval import BM25Encoder
from citeweave.settings import ROOT
from citeweave.structural_repository import StructuralRepository
from citeweave.trace import current_trace, stage


def restart_model(store):
    original = load(RUN / "model-owner.json")
    owned = []
    for row in original["processes"]:
        process = psutil.Process(row["pid"])
        assert abs(process.create_time() - row["create_time"]) < 0.001
        assert hashlib.sha256(" ".join(process.cmdline()).encode()).hexdigest() == row["command_sha256"]
        owned.append(process)
    for process in reversed(owned):
        process.terminate()
    _, alive = psutil.wait_procs(owned, timeout=15)
    assert not alive
    store.write("model-restart-before", dict(original=original, exact_owned_pids_stopped=True))
    with (
        (store.root / "model.stdout.log").open("wb") as out,
        (store.root / "model.stderr.log").open("wb") as err,
    ):
        child = subprocess.Popen(
            [str(ROOT / ".runtime/ml/Scripts/python.exe"), str(ROOT / "scripts/model_gateway.py")],
            cwd=ROOT,
            stdout=out,
            stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    time.sleep(2)
    processes = [psutil.Process(child.pid), *psutil.Process(child.pid).children(recursive=True)]
    store.write(
        "model-owner",
        dict(
            processes=[
                dict(
                    pid=p.pid,
                    create_time=p.create_time(),
                    command_sha256=hashlib.sha256(" ".join(p.cmdline()).encode()).hexdigest(),
                )
                for p in processes
            ]
        ),
    )
    for _ in range(120):
        try:
            health = httpx.get("http://127.0.0.1:18081/health", timeout=2).json()
            if health["status"] == "ready":
                assert health["queue"]["accepted"] == 0
                store.write("model-restart-ready", health)
                return
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(0.5)
    raise RuntimeError("rc_owned_cold_model_not_ready")


def environment():
    with transaction() as db:
        require_owned_database(db.connection())
        waits = [
            dict(row._mapping)
            for row in db.execute(
                text(
                    "SELECT state,wait_event_type,wait_event,count(*) AS count FROM pg_stat_activity "
                    "WHERE datname=current_database() GROUP BY 1,2,3"
                )
            )
        ]
    gpu = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        timeout=5,
    )
    return dict(
        model_health=httpx.get("http://127.0.0.1:18081/health", timeout=2).json(),
        db_pool=engine().pool.status(),
        own_db_wait_samples=waits,
        gpu_sample=gpu.stdout.decode("utf8", "replace").strip() if gpu.returncode == 0 else "UNAVAILABLE",
        host_cpu_times=list(psutil.cpu_times()),
        limits="Point samples; no continuous GPU/host/PG wait attribution for original failure",
    )


class QueueObservation:
    def __init__(self, pool):
        self.pool, self.futures, self.lock = pool, [], threading.Lock()

    def submit(self, function, *args, **kwargs):
        observer, queued = current_trace.get(), time.perf_counter()

        def dispatched():
            if observer:
                with observer.lock:
                    observer.stages.append(
                        dict(
                            name="qdrant_executor_queue",
                            status="COMPLETED",
                            elapsed_ms=(time.perf_counter() - queued) * 1000,
                        )
                    )
            return function(*args, **kwargs)

        future = self.pool.submit(dispatched)
        with self.lock:
            self.futures.append(future)
        return future


def run():
    proposals = [
        e["proposal"]
        for e in load(RUN / "actual-two-source/agent-two-source.json")["view"]["trace"]
        if e["kind"] == "tool_result"
    ]

    def work(dataset, bindings, store, owner, external):
        configure("group60")
        restart_model(store)
        by = {b.source.id: b for b in bindings}
        workspace = UUID(bindings[0].workspace_id)
        scope = Scope(
            kb_id=UUID(bindings[0].kb_id),
            version_ids=tuple(UUID(by[s].document_version_id) for s in ("nist800145", "usgs-c1301")),
        )
        queue = QueueObservation(structural_retrieval.BRANCH_POOL)

        def measured(function, name):
            def wrapped(*args, **kwargs):
                with stage(name):
                    return function(*args, **kwargs)

            return wrapped

        def probe(name, proposal):
            observer, model, branches = LocalStageObservation(), RecordingGateway(), RecordingBranches()
            retriever = StructuralEvidenceRetriever(model=model, branch_query=branches)
            tools = ClosureTools(workspace, scope, retriever, timeout=8)
            token = current_trace.set(observer)
            started = time.perf_counter()
            try:
                with stage("tool_request_start_to_completion", timeout_seconds=8):
                    result = tools.execute(proposal)
                elapsed = (time.perf_counter() - started) * 1000
            finally:
                current_trace.reset(token)
            row = dict(
                name=name,
                proposal=proposal,
                result=result.model_dump(mode="json"),
                elapsed_ms=elapsed,
                stages=observer.stages,
                calls=observer.calls,
                model_observations=model.observations,
                branch_observations=branches.observations,
                provider_calls=0,
                tool_timeout_seconds=8,
                cancellation="Existing branch Event/future cancellation and propagated network deadline unchanged",
            )
            return row

        before = environment()
        rows = []
        with ExitStack() as stack:
            stack.enter_context(patch.object(structural_retrieval, "BRANCH_POOL", queue))
            for cls, method, name in (
                (StructuralRepository, "builds", "db_build_binding"),
                (StructuralRepository, "children", "db_child_binding"),
                (StructuralRepository, "atoms", "db_atom_binding"),
                (BM25Encoder, "query_vector", "bm25_query_vector"),
            ):
                stack.enter_context(patch.object(cls, method, measured(getattr(cls, method), name)))
            rows.append(probe("cold-model-first-usgs", proposals[1]))
            rows.append(probe("warm-usgs", proposals[1]))
            rows.append(probe("actual-order-nist", proposals[0]))
            rows.append(probe("actual-order-usgs", proposals[1]))
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(probe, f"concurrent2-usgs-{i}", proposals[1]) for i in range(2)]
                rows.extend(f.result() for f in futures)
            _, pending = wait(queue.futures, timeout=15)
            assert not pending
        after = environment()
        for row in rows:
            store.write("probe-" + row["name"], row)
        store.write(
            "diagnostic",
            dict(
                rows=[
                    {k: row[k] for k in ("name", "elapsed_ms", "tool_timeout_seconds")}
                    | dict(status=row["result"]["status"])
                    for row in rows
                ],
                environment_before=before,
                environment_after=after,
                provider_calls=0,
                parameter_changes=0,
                diagnosis="INTERMITTENT_NOT_REPRODUCED"
                if all(row["result"]["status"] == "OK" for row in rows)
                else "LOCAL_FAILURE_REPRODUCED_REQUIRES_STAGE_COMPARISON",
                comparability="Same source versions/snapshot/queries/scope/group60/8s; new owned PG/Qdrant restoration. "
                "Original per-stage, host contention and model queue/warm telemetry MISSING. "
                "Cold means restarted model process and first inference, not cold OS/disk cache. "
                "Concurrent2 is an additional controlled condition, not original serial execution.",
                missing_timings="Scope/auth and Circuit DB checkout not separated from wall time; "
                "GPU sample is not kernel latency; no Provider queue in local probes",
            ),
        )
        print("RC_STAGE_DIAGNOSTIC", [row["result"]["status"] for row in rows], flush=True)

    restore(
        RUN / "tool-stage-diagnostic",
        work=work,
        store_factory=Store,
        environment=RUN / "environment-01",
        restore_timeout=30,
    )


if __name__ == "__main__":
    run()
