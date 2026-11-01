"""Observed stage counts must neither infer semantic quality nor change scores."""

import hashlib
import json
from uuid import uuid4

from fastapi.testclient import TestClient
from test_quality_workspace import detail, write_projection

from citeweave.api import create_app
from citeweave.evaluation.foundation.quality_stage_facts import stage_facts
from citeweave.evaluation.foundation.quality_workspace import QualityTraceView


def trace(event):
    raw = json.dumps(event)
    return QualityTraceView(
        stage="actual-event", payload_json=raw, sha256=hashlib.sha256(raw.encode()).hexdigest()
    )


def test_actual_omission_counts_do_not_assert_relevance_or_semantic_failure():
    value = detail().model_copy(
        update=dict(
            trace=(
                trace(
                    dict(
                        kind="tool_result",
                        result=dict(
                            status="OK",
                            data=dict(
                                evidence=[
                                    dict(label="E1", evidence_id="one", document_version_id="v1"),
                                    dict(label="E2", evidence_id="two", document_version_id="v1"),
                                ]
                            ),
                        ),
                    )
                ),
                trace(dict(kind="evidence_working_set", visible_labels=["E1"])),
            )
        )
    )
    before = value.model_dump_json()
    facts = stage_facts(value)
    assert (facts.observed_atom_count, facts.final_visible_atom_count, facts.observed_not_retained_count) == (
        2,
        1,
        1,
    )
    assert facts.semantic_error_stage == "UNKNOWN_REQUIRES_CLAIM_AND_SOURCE_REVIEW"
    assert value.model_dump_json() == before
    conflict = trace(
        dict(
            kind="tool_result",
            result=dict(
                status="OK",
                data=dict(
                    evidence=[dict(label="E1", evidence_id="different-turn", document_version_id="v2")]
                ),
            ),
        )
    )
    assert (
        stage_facts(value.model_copy(update=dict(trace=(*value.trace, conflict)))).observed_atom_count is None
    )


def test_missing_trace_is_unknown_and_observation_endpoint_reuses_auth_and_hash_checks(tmp_path):
    workspace = uuid4()
    path = write_projection(tmp_path, workspace)
    client = TestClient(create_app("synthetic-observations-token", workspace, evaluation_root=tmp_path))
    route = "/v1/evaluation-workspace/quality-batches/quality-fixture/tasks/task-one/stage-observations"
    headers = {"Authorization": "Bearer synthetic-observations-token"}
    assert client.get(route).status_code == 401
    facts = client.get(route, headers=headers)
    assert facts.status_code == 200 and facts.json()["observed_atom_count"] is None
    before = path.read_bytes()
    path.write_bytes(before + b" ")
    assert client.get(route, headers=headers).status_code == 503
