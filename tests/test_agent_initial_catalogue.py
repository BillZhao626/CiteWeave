"""Starting locators are real authorized metadata, never hidden answer evidence."""

from uuid import uuid4

import pytest
from test_conversation_evidence import Fixture
from test_navigation_query import catalogue

from citeweave.agent_source_bootstrap import CataloguedClaimSourceTools
from citeweave.conversation_contract import CoreConflict, Scope


def test_initial_catalogue_observes_authoritative_aliases_without_tool_or_body_reads(monkeypatch):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    fixture = Fixture(uuid4(), scope)
    actual = catalogue(fixture)
    calls = []
    monkeypatch.setattr(
        "citeweave.agent_source_bootstrap.load_navigation_catalogue", lambda *a: calls.append(a) or actual
    )
    tools = CataloguedClaimSourceTools(fixture.workspace, scope, None)
    metadata = tools.bootstrap_catalogue("Explain the receiver rule.")
    assert len(calls) == 1 and metadata["locations"]
    assert tools.inventory.version("S1") == scope.version_ids[0]
    assert tools.offered_locations == {n["location_ref"] for n in metadata["locations"]}
    assert tools.source_catalogue == actual and not tools.receipts and not tools.citations
    assert metadata["authority"] == "AUTHORIZED_PUBLISHED_LOCATOR_METADATA_NOT_ANSWER_EVIDENCE"


def test_metadata_authorization_failure_does_not_create_aliases(monkeypatch):
    def deny(*args):
        raise CoreConflict("source_location_scope_denied")

    monkeypatch.setattr("citeweave.agent_source_bootstrap.load_navigation_catalogue", deny)
    tools = CataloguedClaimSourceTools(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)), None)
    with pytest.raises(CoreConflict, match="scope_denied"):
        tools.bootstrap_catalogue("Original request")
    assert not tools.inventory.sources and not tools.offered_locations and not tools.receipts
