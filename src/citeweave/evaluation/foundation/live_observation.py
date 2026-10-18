"""Timing delegation at existing local-model/Qdrant seams; never alters responses."""

import threading
import time
from contextlib import contextmanager

from citeweave.evaluation.foundation.contracts import digest
from citeweave.model_client import ModelGateway
from citeweave.structural_retrieval import qdrant_branch


class RecordingGateway(ModelGateway):
    def __init__(self):
        super().__init__()
        self.observations = []

    def call(self, route, body):
        if route not in {"/embed", "/rerank", "/context-tokenize", "/query-tokenize", "/tokenize"}:
            raise ValueError("local_model_observation_route_not_allowed")
        started = time.perf_counter()
        cpu_started = time.thread_time()
        row = dict(route=route, request=body, request_sha256=digest(body), status="FAILED")
        try:
            result = super().call(route, body)
            row.update(status="COMPLETED", response_sha256=digest(result))
            row["timing"] = {k: result[k] for k in ("queue_ms", "inference_ms") if k in result}
            return result
        except Exception as exc:
            row["error_class"] = type(exc).__name__
            raise
        finally:
            row["elapsed_ms"] = (time.perf_counter() - started) * 1000
            row["thread_cpu_ms"] = (time.thread_time() - cpu_started) * 1000
            self.observations.append(row)


class RecordingBranches:
    def __init__(self):
        self.observations = []
        self.lock = threading.Lock()

    def __call__(self, binding, snapshot, branch, query, cancelled, *, member_ids=None):
        started = time.perf_counter()
        row = dict(index=binding.index_name, branch=branch, status="FAILED")
        try:
            if member_ids is None:
                hits = qdrant_branch(binding, snapshot, branch, query, cancelled)
            else:
                row["member_ids"] = list(member_ids)
                hits = qdrant_branch(binding, snapshot, branch, query, cancelled, member_ids=member_ids)
            row.update(
                status="COMPLETED",
                hits=[
                    dict(id=str(h.id), rank=n, score=h.score, payload_sha256=digest(h.payload))
                    for n, h in enumerate(hits, 1)
                ],
            )
            return hits
        except Exception as exc:
            row["error_class"] = type(exc).__name__
            raise
        finally:
            row["elapsed_ms"] = (time.perf_counter() - started) * 1000
            with self.lock:
                self.observations.append(row)


class LocalStageObservation:
    """In-memory evaluation sink; existing bounded_stage still owns deadlines.

    Does not persist a QueryRun or add an execution/Provider ledger. Attach only
    where no product RunTrace is active, and always reset the ContextVar.
    """

    def __init__(self):
        self.cancelled = threading.Event()
        self.stages, self.calls = [], []
        self.lock = threading.Lock()

    def remaining(self):
        return 3600  # Observer adds no deadline; network_timeout checks the outer one.

    @contextmanager
    def stage(self, name, **fields):
        started = time.perf_counter()
        cpu_started = time.thread_time()
        row = dict(name=name, start_monotonic=started, status="RUNNING", **fields)
        with self.lock:
            self.stages.append(row)
        try:
            yield row
            row["status"] = "COMPLETED"
        except BaseException as exc:
            row.update(status="FAILED", error_class=type(exc).__name__)
            raise
        finally:
            row["elapsed_ms"] = (time.perf_counter() - started) * 1000
            row["thread_cpu_ms"] = (time.thread_time() - cpu_started) * 1000

    def call(self, row):
        with self.lock:
            self.calls.append(row)
