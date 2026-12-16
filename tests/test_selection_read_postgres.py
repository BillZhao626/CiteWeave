import pytest
from sqlalchemy import event, select
from test_conversation_evidence_postgres import accept, prepare
from test_conversation_evidence_postgres import evidence_case as evidence_case
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import pytestmark as pytestmark

from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence_pg import current_citations
from citeweave.db import engine, transaction
from citeweave.domain import ChunkRow
from citeweave.settings import settings
from citeweave.structural_repository import SelectionRead, StructuralRepository


def test_citations_bound_once_and_accepted_from_current_pg(evidence_case, monkeypatch):
    prepared = prepare(evidence_case)
    result = prepared[2]
    repo = StructuralRepository(result.snapshot)
    ids = [s.evidence_id for s in result.evidence_pack.spans]
    current = SelectionRead(repo).atoms(set(ids))
    rows = [current[i] for i in ids]
    monkeypatch.setattr(settings(), "structural_bound_reads", False)
    expected = current_citations(rows)
    monkeypatch.setattr(settings(), "structural_bound_reads", True)
    statements = []

    def record(*args):
        statements.append(1)

    event.listen(engine(), "before_cursor_execute", record)
    try:
        assert current_citations(rows) == expected
    finally:
        event.remove(engine(), "before_cursor_execute", record)
    assert len(statements) == 1 and expected
    accept(evidence_case, prepared)


def test_publication_reloads_instead_of_trusting_prior_verified_quote(evidence_case, monkeypatch):
    monkeypatch.setattr(settings(), "structural_bound_reads", True)
    prepared = prepare(evidence_case)
    result = prepared[2]
    ids = {s.evidence_id for s in result.evidence_pack.spans}
    read = SelectionRead(StructuralRepository(result.snapshot))
    assert read.atoms(ids)
    from sqlalchemy.exc import DBAPIError

    with pytest.raises(DBAPIError, match="published_structure_span_immutable"), transaction() as db:
        c = db.scalar(select(ChunkRow).where(ChunkRow.id == next(iter(ids))))
        c.text += "!"

    def source_unavailable(repo, requested, **kw):
        assert repo.session is not None
        assert set(requested) == ids
        raise CoreConflict("require_fresh_immutable_spans")

    monkeypatch.setattr(StructuralRepository, "atoms", source_unavailable)
    with pytest.raises(CoreConflict, match="require_fresh_immutable_spans"):
        accept(evidence_case, prepared)
