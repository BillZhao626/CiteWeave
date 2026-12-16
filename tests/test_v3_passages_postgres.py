"""Corrupt retention receipts cannot change the accepted conversation head."""

import pytest
from test_conversation_evidence_postgres import accept, prepare
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark

from citeweave.conversation_contract import CoreConflict
from citeweave.retained_passages import REVISION
from citeweave.settings import settings


@pytest.mark.parametrize(
    "profile",
    [
        "off",
        "retain-v3",
        "retain-structures-v3",
        "retain-related-v4",
        "retain-open-records-v4",
        "retain-linked-examples-v4",
        "retain-section-command-v4",
        "retain-named-entries-v4",
        "retain-ranked-entries-v4",
    ],
)
def test_fabricated_capacity_or_rank_is_not_authority(evidence_case, monkeypatch, profile):
    prepared = prepare(evidence_case)
    monkeypatch.setattr(settings(), "structural_passage_selection", profile)
    bad = prepared[2].model_copy(deep=True)
    bad.evidence_pack.decisions.append(dict(reason=REVISION, ranked=[], limit=4096, profile=profile))
    with pytest.raises(CoreConflict, match="documentary_passage"):
        accept(evidence_case, prepared, result=bad)
    if profile in {
        "retain-related-v4",
        "retain-open-records-v4",
        "retain-linked-examples-v4",
        "retain-section-command-v4",
        "retain-named-entries-v4",
        "retain-ranked-entries-v4",
    }:
        bad.evidence_pack.seed_child_ids = [str(i) for i in range(7)]
        with pytest.raises(CoreConflict, match="documentary_scope_or_pack_conflict"):
            accept(evidence_case, prepared, result=bad)
    accept(evidence_case, prepared)
