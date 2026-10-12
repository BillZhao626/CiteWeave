"""Fixed ten provider-free retrieval attempts. No adaptive repeats or tuning."""

import gc
import platform
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from uuid import UUID

import httpx
import psutil
from evaluation_e5_restore import run as restore
from evaluation_e5b import configure
from rc_finalization import OLD, RUN, Store, load, sha, source_identity

from citeweave.agent_closure import ClosureTools
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import engine
from citeweave.evaluation.foundation.live_observation import (
    LocalStageObservation,
    RecordingBranches,
    RecordingGateway,
)
from citeweave.evaluation.foundation.performance_observation import observe
from citeweave.settings import ROOT, settings
from citeweave.trace import current_trace, stage


def hardware():
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader,nounits"],
        capture_output=True,
        timeout=10,
    )
    manifest = load(ROOT / ".runtime/models.json")
    weights = {}
    for model in ("intfloat/multilingual-e5-small", "BAAI/bge-reranker-v2-m3"):
        path = ROOT / manifest[model]["local_path"]
        files = {
            p.relative_to(path).as_posix(): sha(p)
            for p in path.rglob("*")
            if p.is_file() and p.suffix in {".safetensors", ".json", ".txt"}
        }
        weights[model] = dict(revision=manifest[model]["revision"], files=files)
    return dict(
        os=platform.platform(),
        processor=platform.processor(),
        logical_cpus=psutil.cpu_count(),
        physical_cpus=psutil.cpu_count(False),
        ram_bytes=psutil.virtual_memory().total,
        gpu=gpu.stdout.decode("utf8", "replace").strip() if gpu.returncode == 0 else "UNAVAILABLE",
        model_files=weights,
        python=sys.version,
        health=httpx.get("http://127.0.0.1:18081/health", trust_env=False, timeout=2).json(),
    )


def run():
    proposals = [
        e["proposal"]
        for e in load(OLD / "actual-two-source/agent-two-source.json")["view"]["trace"]
        if e["kind"] == "tool_result"
    ]

    def work(dataset, bindings, store, owner, external):
        configure("group60")
        by = {b.source.id: b for b in bindings}
        workspace = UUID(bindings[0].workspace_id)
        scope = Scope(
            kb_id=UUID(bindings[0].kb_id),
            version_ids=tuple(UUID(by[s].document_version_id) for s in ("nist800145", "usgs-c1301")),
        )
        store.write(
            "manifest",
            dict(
                revision="m1-fixed-baseline-v1",
                source=source_identity(),
                hardware=hardware(),
                scope=scope.model_dump(mode="json"),
                queries=proposals,
                configuration=dict(
                    pool60=True,
                    batches=20,
                    gateway_concurrency=1,
                    branch_pool=4,
                    tool_deadline=8,
                    atom_binding_deadline=2,
                    db_pool_size=4,
                    db_overflow=2,
                    db_pool_timeout=5,
                ),
                warmups=2,
                measured_serial_attempts=4,
                measured_concurrency2_attempts=4,
                provider_calls=0,
                limits="Warmups retained but excluded from measured summaries. Closed workload only. No p95/p99/SLO claims from eight measurements; no cProfile overhead in baseline.",
            ),
        )
        samples, collections = [], []
        stop = threading.Event()

        def sample():
            process = psutil.Process()
            model_processes = [
                psutil.Process(r["pid"]) for r in load(RUN / "m1-services/model-owner.json")["processes"]
            ]
            counter = 0
            while not stop.wait(0.5):
                samples.append(
                    dict(
                        monotonic=time.perf_counter(),
                        rss=process.memory_info().rss,
                        process_cpu_times=list(process.cpu_times()),
                        system_memory=psutil.virtual_memory()._asdict(),
                        gc_count=gc.get_count(),
                        model_processes=[
                            dict(pid=p.pid, rss=p.memory_info().rss, cpu_times=list(p.cpu_times()))
                            for p in model_processes
                        ],
                    )
                )
                counter += 1
                if counter % 4 == 0:
                    health = httpx.get("http://127.0.0.1:18081/health", trust_env=False, timeout=2).json()
                    samples[-1]["model_queue_and_gpu_peaks"] = health

        def collection(phase, info):
            collections.append(dict(monotonic=time.perf_counter(), phase=phase, **info))

        sampler = threading.Thread(target=sample, daemon=True)
        sampler.start()
        gc.callbacks.append(collection)
        rows = []

        def probe(identity, index, mode):
            model, branches = RecordingGateway(), RecordingBranches()
            sink = LocalStageObservation()
            token = current_trace.set(sink)
            start, cpu = time.perf_counter(), time.thread_time()
            before = gc.get_stats()
            try:
                with stage("tool_total", deadline_seconds=8):
                    result = ClosureTools(
                        workspace,
                        scope,
                        StructuralEvidenceRetriever(model=model, branch_query=branches),
                        timeout=8,
                    ).execute(proposals[index])
            finally:
                current_trace.reset(token)
            row = dict(
                id=identity,
                mode=mode,
                proposal=proposals[index],
                result=result.model_dump(mode="json"),
                elapsed_ms=(time.perf_counter() - start) * 1000,
                thread_cpu_ms=(time.thread_time() - cpu) * 1000,
                gc_before=before,
                gc_after=gc.get_stats(),
                stages=sink.stages,
                sql_calls=sink.calls,
                local_models=model.observations,
                qdrant=branches.observations,
                provider_calls=0,
            )
            store.write(identity, row)
            return dict(
                id=identity,
                mode=mode,
                status=result.status,
                elapsed_ms=row["elapsed_ms"],
                thread_cpu_ms=row["thread_cpu_ms"],
                returned_pack=bool(result.data.get("evidence_pack")),
                atoms=sum(s.get("actual_atoms", 0) for s in sink.stages if s["name"] == "atom_binding_total"),
            )

        try:
            with observe(engine()):
                for i in range(2):
                    rows.append(probe("warmup-" + str(i), i, "WARMUP"))
                for i in range(4):
                    rows.append(probe("serial-" + str(i), i % 2, "SERIAL1"))
                with ThreadPoolExecutor(max_workers=2) as pool:
                    for batch in range(2):
                        futures = [
                            pool.submit(
                                copy_context().run, probe, f"concurrent-{batch}-{i}", i, "CONCURRENT2"
                            )
                            for i in range(2)
                        ]
                        rows.extend(f.result() for f in futures)
        finally:
            gc.callbacks.remove(collection)
            stop.set()
            sampler.join(timeout=5)
            assert not sampler.is_alive()
            store.write(
                "resource-samples",
                dict(
                    samples=samples,
                    gc_events=collections,
                    sampling_seconds=0.5,
                    limits="Process samples include all concurrent attempts; GC is process-global; GPU before/after only, not kernel tracing",
                ),
            )
        store.write(
            "baseline",
            dict(
                rows=rows,
                measured_attempts=8,
                total_attempts=10,
                provider_calls=0,
                parameters_changed=False,
                model_after=httpx.get(settings().model_url + "/health", trust_env=False, timeout=2).json(),
                gate="BASELINE_COMPLETE_WITH_ALL_FAILURES_RETAINED",
                causality="Original paid failure cause remains UNDETERMINED; no optimization tested",
            ),
        )
        print("M1_FIXED_BASELINE", rows, flush=True)

    config = load(RUN / "m1-services/configuration-private.json")
    import os

    os.environ.update(config)
    settings.cache_clear()
    restore(
        RUN / "m1-baseline",
        work=work,
        store_factory=Store,
        environment=RUN / "m1-services",
        restore_timeout=30,
    )


if __name__ == "__main__":
    run()
