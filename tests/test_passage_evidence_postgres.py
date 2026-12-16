"""A fake passage decision must never become a durable answer."""

import pytest
from test_conversation_evidence_postgres import accept, prepare
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark

from citeweave.conversation_contract import CoreConflict
from citeweave.passage_evidence import REVISION
from citeweave.settings import settings


@pytest.mark.parametrize("profile", ["off", "coverage-v1", "relevance-v1"])
def test_unproved_passage_cannot_publish(evidence_case, monkeypatch, profile):
    prepared = prepare(evidence_case)
    monkeypatch.setattr(settings(), "structural_passage_selection", profile)
    result = prepared[2].model_copy(deep=True)
    result.evidence_pack.decisions.append(dict(reason=REVISION, profile=profile))
    with pytest.raises(CoreConflict, match="documentary_passage_identity_conflict"):
        accept(evidence_case, prepared, result=result)
