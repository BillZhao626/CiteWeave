"""Real database, authored text, isolated synthetic scope."""

from uuid import uuid4

import pytest
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_native_candidates_postgres import normal

from citeweave import conversations as core
from citeweave.writer_inspection import verified_writer


def test_read_existing_writer_wire_after_acceptance(evidence_case, monkeypatch):
    sample, _ = evidence_case
    runtime, run, requests = normal(evidence_case, monkeypatch, '{"action":"KEEP"}')
    runtime.execute(sample[0], run)
    result = core.read_run_id(*sample[:2], run.id)
    value = verified_writer(sample[0], result.accepted)
    assert value.input_tokens == 73 and value.output_tokens == 20
    assert value.labels == ("E1",)
    assert len(requests) == 2
    assert verified_writer(uuid4(), result.accepted) is None
    assert verified_writer(sample[0], None) is None
    assert result == core.read_run_id(*sample[:2], run.id)
    with pytest.raises(ValueError, match="writer_durable_binding"):
        modified = result.accepted.result.trace.model_copy(
            update=dict(original_question="Unrelated question")
        )
        verified_writer(
            sample[0],
            result.accepted.model_copy(
                update=dict(result=result.accepted.result.model_copy(update=dict(trace=modified)))
            ),
        )
