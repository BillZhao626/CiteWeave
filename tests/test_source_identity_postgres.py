"""Owned PG/authored HTTP controls, not actual model/source-ingestion quality."""

from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark
from test_conversation_runtime_postgres import runtime
from test_source_identity import QUESTION

from citeweave import conversations as core
from citeweave.answer_candidates import read_native_candidate, save_candidate_validation
from citeweave.candidate_validation import assess_candidate
from citeweave.conversation_contract import Admission, CoreConflict, Scope
from citeweave.db import transaction
from citeweave.domain import DocumentRow, VersionRow
from citeweave.evidence import Block
from citeweave.evidence import Scope as SourceScope
from citeweave.source_identity import CORRECTION
from citeweave.source_metadata import SourceMetadata


def authored_case():
    workspace, prior_scope = metadata()
    document, version = uuid4(), uuid4()
    registered = SourceMetadata(
        kind="MEETING_RECORD",
        version_label="DOC-800",
        catalogue_status="approved",
        source_manifest_sha256="b" * 64,
        registration="SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
    ).model_dump(mode="json")
    with transaction() as db:
        db.add(
            DocumentRow(
                id=document,
                kb_id=prior_scope.kb_id,
                title="Original authored report",
                active_version_id=version,
            )
        )
        db.flush()
        db.add(
            VersionRow(
                id=version,
                document_id=document,
                kb_id=prior_scope.kb_id,
                sequence=1,
                filename="synthetic.pdf",
                license="original",
                source_sha256="0" * 64,
                blob_key="0" * 64,
                status="READY",
                chunk_count=0,
                page_count=0,
                profile={},
                source_metadata=registered,
                key=uuid4().hex,
                fingerprint="0" * 64,
            )
        )
    scope = Scope(kb_id=prior_scope.kb_id, version_ids=(version,))
    block = Block(
        scope=SourceScope(workspace_id=workspace, kb_id=scope.kb_id, revision_id=version),
        source_sha256="0" * 64,
        block_id="word/document.xml:/document/body/p[4]",
        boxes=(),
        text="Title: Draft Report of Original Committee #42bis v2.7.1",
        normalizer_revision="native-ooxml-source-locators-authored-v1",
    )
    fixture = Fixture(workspace, scope, document, block=block)
    fixture.binding.source_metadata = registered
    fixture.persist()
    conversation = core.create(workspace, uuid4().hex)
    sample = workspace, conversation.id, Admission(question=QUESTION, scope=scope, expected_head=None)
    return (sample, fixture), registered


@pytest.mark.parametrize("enabled", [False, True])
def test_publisher_rechecks_literal_identity_and_preserves_native_and_legacy(monkeypatch, enabled):
    case, registered = authored_case()
    sample, fixture = case
    native = "会议#99，报告版本DOC-800。 [E1]"
    service, run, requests = runtime(case, monkeypatch, response=native)
    service.policy = service.policy.model_copy(
        update=dict(answer_validation="bounded-source-validation-v1", source_identity_resolution=enabled)
    )
    accepted = service.execute(sample[0], run)
    before = read_native_candidate(sample[0], "conversation", run.id)
    assert before.candidate.text == native and len(requests) == 1
    checked = before.candidate.validations[0]
    assert checked.semantic_support == "NOT_CERTIFIED"
    if enabled:
        assert "#42bis" in accepted.result.text and "v2.7.1" in accepted.result.text
        assert checked.corrections[0]["kind"] == CORRECTION
        assert '"source_identity_facts"' in requests[0]["messages"][1]["content"]
        forged = assess_candidate(
            QUESTION,
            native,
            fixture.material().citations,
            registered_sources={
                str(fixture.version): registered | dict(version_label="forged caller metadata")
            },
        )
        with pytest.raises(CoreConflict, match="not_reproducible"):
            save_candidate_validation(
                sample[0], "conversation", run.id, owner=run.owner, fence=run.fence, assessment=forged
            )
    else:
        assert accepted.result.text == native and not checked.corrections
        assert '"source_identity_facts"' not in requests[0]["messages"][1]["content"]
    assert read_native_candidate(sample[0], "conversation", run.id) == before
    assert core.read_run_id(*sample[:2], run.id).accepted.result.text == accepted.result.text
