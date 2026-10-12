"""Measurements may never bypass source validation or introduce a deadline."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from citeweave.evaluation.foundation.live_observation import LocalStageObservation
from citeweave.evaluation.foundation.performance_observation import enabled, measured
from citeweave.trace import current_trace


def test_default_observation_disabled_and_exact_error_preserved():
    assert not enabled.get()
    with pytest.raises(ValueError, match="unchanged"):
        with measured("validation"):
            raise ValueError("unchanged")
    assert current_trace.get() is None


def test_opt_in_records_failed_validation_and_resets_context():
    observer = LocalStageObservation()
    token, flag = current_trace.set(observer), enabled.set(True)
    try:
        with pytest.raises(ValueError, match="source_scope_mismatch"):
            with measured("validation", requested_atoms=2):
                raise ValueError("source_scope_mismatch")
        assert observer.stages[0]["status"] == "FAILED"
        assert observer.stages[0]["requested_atoms"] == 2
    finally:
        enabled.reset(flag)
        current_trace.reset(token)


def test_version_mismatch_still_rejected_with_observation(monkeypatch):
    from contextlib import contextmanager

    from citeweave.evidence import Block, Scope, bind_span
    from citeweave.structural_repository import StructuralRepository

    scope = Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4())
    block = Block(scope=scope, source_sha256="a" * 64, block_id="original", text="original")
    span = bind_span(block, 0, 8, "original")
    row = SimpleNamespace(
        id=span.id,
        version_id=scope.revision_id,
        text="original",
        evidence=span.model_dump(mode="json"),
        block=block.model_dump(mode="json"),
    )
    repository = StructuralRepository(
        SimpleNamespace(bindings=[], workspace_id=str(scope.workspace_id), kb_id=str(scope.kb_id))
    )

    @contextmanager
    def read():
        yield SimpleNamespace(scalars=lambda statement: [row])

    monkeypatch.setattr(repository, "_read", read)
    flag = enabled.set(True)
    try:
        with pytest.raises(ValueError, match="evidence_scope_mismatch"):
            repository.atoms([str(span.id)])
    finally:
        enabled.reset(flag)
