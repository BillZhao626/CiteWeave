"""Complete source validation, including atoms never selected for model context."""

import copy
import json
from contextlib import contextmanager
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from citeweave.evidence import Block, Box, Scope, bind_span
from citeweave.settings import Settings
from citeweave.structural_repository import StructuralRepository


def source_rows():
    scope = Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4())
    rows = []
    for n, text in enumerate(("Original 中文🙂 paragraph.", "Another complete source paragraph.")):
        boxes = tuple(
            Box(page_index=n, left=0.1 + i * 0.01, right=0.108 + i * 0.01, top=0.1, bottom=0.12)
            for i in range(len(text))
        )
        block = Block(
            scope=scope,
            source_sha256="a" * 64,
            block_id=f"original-{n}",
            text=text,
            locator_kind="pdf_bbox",
            boxes=(boxes[0],),
            char_boxes=boxes,
        )
        span = bind_span(block, 2, len(text) - 1, text[2:-1])
        rows.append(
            NS(
                id=span.id,
                version_id=scope.revision_id,
                text=span.quote,
                block=block.model_dump(mode="json"),
                evidence=span.model_dump(mode="json"),
            )
        )
    snapshot = NS(
        workspace_id=str(scope.workspace_id),
        kb_id=str(scope.kb_id),
        bindings=[NS(version_id=str(scope.revision_id), source_sha256="a" * 64)],
    )
    return snapshot, rows


def repository(snapshot, rows):
    class Database:
        def scalars(self, statement):
            return rows

        def execute(self, statement):
            return [(r.id, r.version_id, r.text, json.dumps(r.block), json.dumps(r.evidence)) for r in rows]

    return StructuralRepository(snapshot, session=Database())


def test_json_preserves_complete_raw_mappings_offsets_unicode_and_multibox_geometry():
    snapshot, rows = source_rows()
    # Omitted defaults must remain omitted in the actual row projection.
    rows[0].block.pop("table_cell")
    rows[0].evidence.pop("support_status")
    repo = repository(snapshot, rows)
    ids = [str(r.id) for r in rows]
    original, direct = repo.atoms(ids), repo.atoms(ids, direct_json=True)
    assert direct.keys() == original.keys()
    for eid, row in direct.items():
        # Complete validation has finished without Python-decoding either JSON
        # mapping. Even unselected atoms were validated before returning.
        assert "block" not in row.__dict__ and "evidence" not in row.__dict__
        assert row.id == original[eid].id and row.version_id == original[eid].version_id
        assert row.text == original[eid].text
        assert row.block == original[eid].block
        assert row.evidence == original[eid].evidence
        assert row.block is row.block and row.evidence is row.evidence


@pytest.mark.parametrize("direct", [False, True])
@pytest.mark.parametrize(
    "tamper",
    [
        "workspace",
        "kb",
        "version",
        "source",
        "row_version",
        "row_id",
        "row_text",
        "quote",
        "quote_hash",
        "offset",
        "canonical_hash",
        "block_scope",
        "block_source",
        "char_map",
        "char_geometry",
        "span_geometry",
        "extra_span",
        "extra_block",
    ],
)
def test_every_parent_atom_fails_closed_before_any_selection(direct, tamper):
    snapshot, rows = source_rows()
    requested = [str(r.id) for r in rows]
    # Tamper the second atom; it is still required even if only the first one
    # would supply a model-facing derived paragraph.
    row = rows[1]
    span, block = row.evidence, row.block
    if tamper in {"workspace", "kb", "version"}:
        span["scope"][{"workspace": "workspace_id", "kb": "kb_id", "version": "revision_id"}[tamper]] = str(
            uuid4()
        )
    elif tamper == "source":
        span["source_sha256"] = "b" * 64
    elif tamper == "row_version":
        row.version_id = uuid4()
    elif tamper == "row_id":
        row.id = uuid4()
    elif tamper == "row_text":
        row.text += "invented"
    elif tamper == "quote":
        row.text = span["quote"] = "Invented quote."
    elif tamper == "quote_hash":
        span["quote_sha256"] = "b" * 64
    elif tamper == "offset":
        span["end_offset"] -= 1
    elif tamper == "canonical_hash":
        span["canonical_text_sha256"] = "b" * 64
    elif tamper == "block_scope":
        block["scope"]["workspace_id"] = str(uuid4())
    elif tamper == "block_source":
        block["source_sha256"] = "b" * 64
    elif tamper == "char_map":
        block["char_boxes"].pop()
    elif tamper == "char_geometry":
        block["char_boxes"][3]["top"] = 0.11
    elif tamper == "span_geometry":
        span["boxes"][0]["top"] = 0.11
    elif tamper == "extra_span":
        span["untrusted"] = True
    else:
        block["untrusted"] = True
    with pytest.raises(ValueError):
        repository(snapshot, rows).atoms(requested, direct_json=direct)


@pytest.mark.parametrize("direct", [False, True])
def test_membership_missing_and_original_two_thousand_bound(direct):
    snapshot, rows = source_rows()
    repo = repository(snapshot, rows)
    with pytest.raises(ValueError, match="evidence_membership_missing"):
        repo.atoms([str(r.id) for r in rows] + [str(uuid4())], direct_json=direct)

    @contextmanager
    def forbidden():
        pytest.fail("Bound must reject before opening a database connection")
        yield

    repo._read = forbidden
    with pytest.raises(ValueError, match="evidence_read_limit"):
        repo.atoms([str(uuid4()) for _ in range(2001)], direct_json=direct)


def test_explicit_opt_in_default_and_mapping_is_request_local():
    assert Settings().structural_navigation_direct_atom_json is False
    snapshot, rows = source_rows()
    repo = repository(snapshot, rows)
    ids = [str(r.id) for r in rows]
    with pytest.raises(ValueError, match="explicit_atom_json_profile"):
        repo.atoms(ids, direct_json=1)
    first = repo.atoms(ids, direct_json=True)
    rows[0].text += " changed"
    assert first[ids[0]].text != rows[0].text
    with pytest.raises(ValueError, match="evidence_scope_mismatch"):
        repo.atoms(ids, direct_json=True)


def test_json_decoder_failure_is_not_a_fallback_to_unvalidated_rows():
    snapshot, rows = source_rows()
    db = repository(snapshot, rows).session
    original = db.execute

    def corrupt(statement):
        result = copy.deepcopy(original(statement))
        result[1] = (*result[1][:3], '{"unterminated":', result[1][4])
        return result

    db.execute = corrupt
    with pytest.raises(ValueError):
        StructuralRepository(snapshot, session=db).atoms([str(r.id) for r in rows], direct_json=True)
