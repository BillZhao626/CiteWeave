"""Diagnostic collection must preserve the tool's deadline and failed evidence."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from citeweave.evaluation.foundation.live_observation import LocalStageObservation
from citeweave.trace import bounded_stage, current_trace, network_timeout, stage


def test_local_observer_preserves_outer_deadline_and_failure(monkeypatch):
    ticks = iter((100, 100.01, 100.02, 100.03))
    monkeypatch.setattr("citeweave.trace.time.monotonic", lambda: next(ticks))
    observer = LocalStageObservation()
    token = current_trace.set(observer)
    try:
        with bounded_stage(0.1):
            assert network_timeout(15) == pytest.approx(0.08)
            with pytest.raises(ValueError, match="synthetic"):
                with stage("test_failure"):
                    raise ValueError("synthetic")
        assert observer.stages[0]["status"] == "FAILED"
        assert observer.stages[0]["error_class"] == "ValueError"
        assert observer.stages[0]["elapsed_ms"] >= 0
    finally:
        current_trace.reset(token)
    assert current_trace.get() is None


def test_failed_retrieval_saves_partial_observations_and_rethrows(monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from evaluation_a11 import TracedRetriever

    from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever

    written = {}
    retriever = TracedRetriever(
        SimpleNamespace(write=lambda name, value: written.update({name: value})), "fault"
    )

    def failed(*args):
        retriever.gateway.observations.append(dict(route="/embed", status="COMPLETED"))
        with stage("synthetic_timeout"):
            raise TimeoutError("synthetic")

    monkeypatch.setattr(StructuralEvidenceRetriever, "retrieve", failed)
    with pytest.raises(TimeoutError, match="synthetic"):
        retriever.retrieve(None, SimpleNamespace(model_dump=lambda **kwargs: {}), "original query")
    saved = written["retrieval-fault-0"]
    assert saved["error_class"] == "TimeoutError"
    assert saved["local_model_observations"] == [dict(route="/embed", status="COMPLETED")]
    assert saved["stages"][0]["status"] == "FAILED"
    assert saved["selection_changed"] is False
    assert retriever.gateway.observations == []
    assert current_trace.get() is None
