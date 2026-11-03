"""Owned PG/real runtime/public readback; authored HTTP, no model-quality score."""

import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from fastapi.testclient import TestClient
from test_conversation_evidence_postgres import prepare
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import runtime
from test_registered_source_projection import model_registration, registration

from citeweave import conversations as core
from citeweave.agent_tools import ReadOnlyTools
from citeweave.api import create_app
from citeweave.conversation_contract import Admission, CoreConflict, Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever, validate_durable_result
from citeweave.db import transaction
from citeweave.domain import DocumentRow, KnowledgeBaseRow, VersionRow
from citeweave.structural_repository import StructuralRepository


@pytest.fixture
def registered_case():
    workspace, kb, document, version = (uuid4() for _ in range(4))
    with transaction() as db:
        db.add(
            KnowledgeBaseRow(
                id=kb, workspace_id=workspace, name="Original", key=str(kb), fingerprint="0" * 64
            )
        )
        db.flush()
        db.add(DocumentRow(id=document, kb_id=kb, title="Original", active_version_id=version))
        db.flush()
        db.add(
            VersionRow(
                id=version,
                document_id=document,
                kb_id=kb,
                sequence=1,
                filename="synthetic.pdf",
                license="original",
                source_sha256="0" * 64,
                blob_key="0" * 64,
                status="READY",
                profile={},
                key=str(version),
                fingerprint="0" * 64,
                source_metadata=registration(),
            )
        )
    scope = Scope(kb_id=kb, version_ids=(version,))
    fixture = Fixture(workspace, scope, document)
    fixture.persist()
    conversation = core.create(workspace, uuid4().hex)
    return (
        workspace,
        conversation.id,
        Admission(
            question="Explain the receiver rule.",
            scope=scope,
            expected_head=None,
        ),
    ), fixture


def test_registration_traverses_production_runtime_acceptance_and_public_readback(
    registered_case, monkeypatch
):
    sample, _ = registered_case
    value, run, calls = runtime(registered_case, monkeypatch)
    accepted = value.execute(sample[0], run)
    assert accepted.result.snapshot.bindings[0].source_metadata == registration()
    sent = json.loads(calls[0]["messages"][-1]["content"].splitlines()[-1])
    assert sent["sources"][0]["source_metadata"] == model_registration()
    token = "original-authored-test-only"
    with TestClient(create_app(admin_token=token, workspace_id=sample[0])) as client:
        response = client.get(
            f"/v1/conversations/{sample[1]}/runs/{run.id}", headers={"Authorization": "Bearer " + token}
        )
    assert response.status_code == 200
    assert response.json()["accepted"]["result"]["text"] == accepted.result.answer.text
    assert (
        core.read_run_id(*sample[:2], run.id).accepted.result.snapshot.bindings[0].source_metadata
        == registration()
    )
    assert len(calls) == 1  # GET cannot dispatch another generation.


@pytest.mark.parametrize("fault", ["omit", "promote"])
def test_durable_validation_rejects_downgraded_or_changed_registration(registered_case, fault):
    sample, _ = registered_case
    run, context, result, decision = prepare(registered_case)
    StructuralRepository(result.snapshot).builds()
    forged = result.model_copy(deep=True)
    binding = forged.snapshot.bindings[0]
    binding.source_metadata = None if fault == "omit" else registration() | {"kind": "MEETING_CONCLUSION"}
    expected = "documentary_source_metadata_required" if fault == "omit" else "structural_snapshot_mismatch"
    with transaction() as db, pytest.raises((CoreConflict, ValueError), match=expected):
        validate_durable_result(db, sample[0], run.id, context, decision, forged)


def test_agent_actual_metadata_and_search_observations_deliver_registration(registered_case):
    from conversation_evidence_fixtures import FakeModel

    sample, fixture = registered_case
    tools = ReadOnlyTools(
        sample[0],
        sample[2].scope,
        StructuralEvidenceRetriever(model=FakeModel(), branch_query=fixture.branch),
    )
    for name, arguments in [
        ("get_document_metadata", {"document_version_id": str(fixture.version)}),
        ("search_evidence", {"query": "original receiver rule"}),
    ]:
        result = tools.execute(
            dict(id=uuid4().hex, function=dict(name=name, arguments=json.dumps(arguments)))
        )
        assert result.status == "OK"
        observed = json.loads(tools.observation(result))["untrusted_data"]
        if name == "get_document_metadata":
            assert observed["source_metadata"] == registration()
        else:
            assert observed["sources"][0]["source_metadata"] == model_registration()
            assert observed["sources"][0]["document_version_id"] == str(fixture.version)
            # A Pack's per-search S1 must not impersonate the Agent's stable S1.
            assert "source" not in observed["sources"][0]
