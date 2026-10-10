"""Timing delegation at existing local-model/Qdrant seams; never alters responses."""

import threading
import time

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
        row = dict(route=route, request=body, request_sha256=digest(body), status="FAILED")
        try:
            result = super().call(route, body)
            row.update(status="COMPLETED", response_sha256=digest(result))
            return result
        except Exception as exc:
            row["error_class"] = type(exc).__name__
            raise
        finally:
            row["elapsed_ms"] = (time.perf_counter() - started) * 1000
            self.observations.append(row)


class RecordingBranches:
    def __init__(self):
        self.observations = []
        self.lock = threading.Lock()

    def __call__(self, binding, snapshot, branch, query, cancelled):
        started = time.perf_counter()
        row = dict(index=binding.index_name, branch=branch, status="FAILED")
        try:
            hits = qdrant_branch(binding, snapshot, branch, query, cancelled)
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
