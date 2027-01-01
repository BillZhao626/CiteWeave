"""Authored PDFs for locator integrity. None of these tests grades an answer."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from reportlab.pdfgen import canvas
from structure_fixtures import SCOPE
from test_reading_desk import sample

from citeweave import parsing
from citeweave.blobs import LocalBlobStore
from citeweave.briefing import pdf_areas
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.research_api import _marker_ok
from citeweave.briefing.research_contract import Collected, Cursor, PageQuery, PdfArea
from citeweave.briefing.sources import Binding, project
from citeweave.document_profiles import (
    PAGE_REVIEW,
    canonical_block_bytes,
    document_profile,
    local_processing_only,
    validate_profile,
)
from citeweave.source_policy import external_model_allowed

PROFILE = document_profile(PAGE_REVIEW)
ORIGINAL = document_profile("local-review-pdf-v1")


def test_only_explicit_local_selection_and_unmodified_capacity():
    assert validate_profile(PROFILE) == PROFILE
    assert PROFILE["limits"] == ORIGINAL["limits"]
    assert local_processing_only(PROFILE)
    assert not external_model_allowed(PROFILE)
    assert not external_model_allowed({**PROFILE, "provider_outbound": True})
    with pytest.raises(ValueError):
        validate_profile({**PROFILE, "parser_revision": ORIGINAL["parser_revision"]})
    assert "review_pages" not in sample().model_dump()


def _file(tmp_path):
    p = tmp_path / "letter.pdf"
    c = canvas.Canvas(str(p))
    c.drawString(94, 660, "Telemetry")
    c.drawString(94, 629, "not below 8 ms")
    c.showPage()
    c.drawString(94, 660, "Telemetry under load")
    c.drawString(94, 610, "17 mS")
    c.showPage()
    c.save()
    return p


def test_bad_glyph_discards_whole_band_and_keeps_strict_path(tmp_path, monkeypatch):
    p = _file(tmp_path)
    before = parsing.glyph_mapping_supported
    monkeypatch.setattr(parsing, "glyph_mapping_supported", lambda c: c != "b" and before(c))
    with pytest.raises(ValueError, match="unsupported_glyph"):
        parsing.parse_structural_pdf(p, SCOPE, ORIGINAL)
    blocks, hints, n = parsing.parse_structural_pdf(p, SCOPE, PROFILE)
    assert n == 2 and [b.text for b in blocks] == ["Telemetry", "Telemetry under load", "17 mS"]
    assert [b.boxes[0].page_index for b in blocks] == [0, 1, 1]
    assert all(b.normalizer_revision == "pdfplumber-locator-only-v1" for b in blocks)
    assert all(not h["table_confidence"] for h in hints.values())


@pytest.mark.parametrize(
    "change",
    [{"text": "\ue001"}, {"text": "\n"}, {"x1": 23}, {"x0": -1}, {"bottom": 3}, {"top": float("nan")}],
)
def test_invalid_locator_is_not_a_partial_hit(change):
    c = {"text": "a", "x0": 1, "x1": 2, "top": 3, "bottom": 4}
    assert not parsing._locatable([c, c | change], 10, 10)


@pytest.fixture
def study(tmp_path, monkeypatch):
    p = _file(tmp_path)
    store = LocalBlobStore(tmp_path / "test")
    monkeypatch.setattr(pdf_areas, "settings", lambda: SimpleNamespace(blob_root=store.root))
    raw = store.put(p.read_bytes())
    blocks, _, n = parsing.parse_structural_pdf(p, SCOPE, PROFILE)
    data = b"".join(canonical_block_bytes(blocks))
    src = sample(kind="UNCLASSIFIED").model_copy(
        update={
            "format": "PDF",
            "source_sha256": raw,
            "canonical_sha256": store.put(data),
            "review_pages": n,
            "filename": p.name,
        }
    )
    binding = Binding(
        scope=SCOPE, source=src, profile=PROFILE, artifact_id=uuid4(), tree_hash="c" * 64, size=len(data)
    )
    request = ReadRequest(question="Under load?", version_ids=(src.version_id,))
    b = pdf_areas.begin(request, (binding,), SCOPE.kb_id, uuid4(), datetime.now(UTC))
    area = PdfArea(
        version_id=src.version_id, source_sha256=raw, page=2, left=1, top=0, right=5124, bottom=9000
    )
    return store, b, binding, area


def test_fast_locator_keeps_scope_and_cannot_supply_citation_offsets(study):
    from citeweave.briefing.pdf_leads import _bands, locate_lines, locations
    from citeweave.briefing.sources import _blocks

    store, b, doc, _ = study
    data = store.get(doc.source.canonical_sha256)
    question = b.request.question
    full = _blocks(doc, data)
    projected = _bands.validate_json(data, strict=True)
    assert all("char_boxes" in r for r in full)
    assert all(set(r) == {"scope", "source_sha256", "block_id", "text", "boxes"} for r in projected)
    assert locate_lines(doc, data, question) == locations(question, full, 2)
    row = full[0]
    cases = [
        [],
        full + [row],
        [row | {"scope": dict(row["scope"], extra="a")}],
        [row | {"source_sha256": "a" * 64}],
        [row | {"boxes": []}],
        [row | {"text": 123}],
        [row | {"boxes": [row["boxes"][0] | {"page_index": True}]}],
    ]
    for malformed in [b"not json", *(json.dumps(r).encode() for r in cases)]:
        with pytest.raises(HTTPException) as err:
            locate_lines(doc, malformed, question)
        assert err.value.status_code in (409, 413)


def test_page_leads_are_bounded_read_only_and_need_the_same_source(study):
    store, b, doc, area = study
    original = b.model_dump_json()
    leads = pdf_areas.leads(b, (doc,))
    assert leads.reading_id == b.id and leads.version_id == area.version_id
    assert [v.page for v in leads.locations] == [2]
    assert b.model_dump_json() == original
    with pytest.raises(HTTPException):
        pdf_areas.leads(b.model_copy(update={"guidance": "replaced"}), (doc,))
    store.path(doc.source.canonical_sha256).write_bytes(b"bad")
    with pytest.raises(HTTPException) as ex:
        pdf_areas.leads(b, (doc,))
    assert ex.value.status_code == 409


def test_search_only_distinct_physical_pages_and_no_cross_band_matches(study):
    store, b, doc, area = study
    assert not b.claims and not b.references and not b.documents[0].points
    for term, want in [
        ("teleMETRY", (1, 2)),
        ("TelemetryUnder", (2,)),
        ("load 17", ()),
        ("TelemetrynOT", ()),
        ("8ms", (1,)),
    ]:
        result = pdf_areas.locate(b, (doc,), PageQuery(version_id=area.version_id, term=term))
        assert result.model_dump() == {"version_id": area.version_id, "pages": want}
    with pytest.raises(HTTPException):
        pdf_areas.locate(b, (doc,), PageQuery(version_id=uuid4(), term="ms"))
    with pytest.raises(HTTPException):
        pdf_areas.locate(b, (doc,), PageQuery(version_id=area.version_id, term="  "))
    store.path(doc.source.canonical_sha256).write_bytes(b"invalid file")
    with pytest.raises(HTTPException) as ex:
        pdf_areas.locate(b, (doc,), PageQuery(version_id=area.version_id, term="ms"))
    assert ex.value.status_code == 409


def test_line_locations_keep_page_semantics_and_bind_term_turn_source(study):
    store, b, doc, area = study
    for term in ("teleMETRY", "MS", "e", "17 mS", "TelemetrynOT", "load 17", "s", "not below"):
        original = PageQuery(version_id=area.version_id, term=term)
        plain = pdf_areas.locate(b, (doc,), original)
        assert "positions" not in plain.model_dump()
        with_lines = pdf_areas.locate(b, (doc,), original.model_copy(update={"include_positions": True}))
        assert with_lines.pages == plain.pages
        places = with_lines.positions
        assert places and places.source_sha256 == area.source_sha256
        assert places.reading_id == b.id and places.term_sha256 == sha256(term.encode()).hexdigest()
        assert tuple(x.page for x in places.lines) == plain.pages
        for page in places.lines:
            assert tuple(sorted(set(page.centers))) == page.centers
            assert all(0 < x < 10000 for x in page.centers)
        if term == "e":
            assert [len(p.centers) for p in places.lines] == [2, 1]
        assert "Telemetry" not in with_lines.model_dump_json()
    q = PageQuery(version_id=area.version_id, term="ms", include_positions=True)
    with pytest.raises(HTTPException):
        pdf_areas.locate(b, (doc,), q.model_copy(update={"version_id": uuid4()}))
    with pytest.raises(HTTPException):
        pdf_areas.locate(b.model_copy(update={"guidance": "other"}), (doc,), q)
    store.path(doc.source.canonical_sha256).write_bytes(b"unusable")
    with pytest.raises(HTTPException):
        pdf_areas.locate(b, (doc,), q)


@pytest.mark.parametrize("bad", [False, 0.5, -1, 2])
def test_line_anchor_rejects_invalid_physical_page(study, bad):
    from citeweave.briefing.pdf_leads import line_position

    with pytest.raises(HTTPException):
        line_position({"boxes": [{"page_index": bad, "top": 0, "bottom": 1}]}, 2)


def test_cannot_reinterpret_as_machine_answer_or_change_profiles(study):
    _, b, doc, area = study
    with pytest.raises(HTTPException) as ex:
        project(None, doc)
    assert ex.value.detail == "pdf_area_original_only"
    for group in [(replace(doc, profile=ORIGINAL),), (doc, doc), (), (replace(doc, source=sample()),)]:
        with pytest.raises(HTTPException):
            pdf_areas.restore(b, group, area)
    with pytest.raises(HTTPException):
        pdf_areas.restore(b.model_copy(update={"guidance": "Injected text"}), (doc,), area)


@pytest.mark.parametrize(
    "change",
    [
        {"top": -1},
        {"left": True},
        {"left": 1.1},
        {"right": 10001},
        {"top": 9000},
        {"right": 1},
        {"page": 0},
        {"page": 601},
        {"text": "Injected"},
    ],
)
def test_area_is_not_an_untyped_payload(change):
    body = {
        "version_id": uuid4(),
        "source_sha256": "a" * 64,
        "page": 1,
        "left": 1,
        "top": 1,
        "right": 400,
        "bottom": 9000,
    }
    with pytest.raises(ValidationError):
        PdfArea.model_validate(body | change)


def test_review_is_a_position_and_never_a_transcription(study):
    store, b, doc, area = study
    m = pdf_areas.restore(b, (doc,), area)
    assert len(m.groups) == 1 and m.groups[0].area == area and m.originals == ()
    assert m.groups[0].labels == (m.groups[0].key,)
    e = Collected(id=uuid4(), roles=(), material=m, updates=())
    c = Cursor(pin_id=e.id, label=m.groups[0].key)
    assert _marker_ok(c, [e]) and not _marker_ok(c.model_copy(update={"pin_id": uuid4()}), [e])
    for change in [{"right": area.right + 1}, {"page": 1}]:
        other = pdf_areas.restore(b, (doc,), area.model_copy(update=change))
        assert other.evidence_digest != m.evidence_digest and other.groups[0].key != m.groups[0].key
    for change in [{"version_id": uuid4()}, {"page": 3}, {"source_sha256": "a" * 64}]:
        with pytest.raises(HTTPException):
            pdf_areas.restore(b, (doc,), area.model_copy(update=change))
    store.path(area.source_sha256).write_bytes(b"A new file at the old path")
    with pytest.raises(HTTPException) as err:
        pdf_areas.restore(b, (doc,), area)
    assert err.value.detail == "pdf_area_source_changed"


def test_batch_verifies_later_areas_and_reopens_the_original_each_time(study, monkeypatch):
    store, reading, doc, last = study
    first = last.model_copy(update={"page": 1})
    pieces = (first, last)
    expected = tuple(pdf_areas.restore(reading, (doc,), a) for a in pieces)
    calls = []
    read = pdf_areas._load_blob

    def observe(key):
        calls.append(key)
        return read(key)

    monkeypatch.setattr(pdf_areas, "_load_blob", observe)
    assert pdf_areas.restore_many(reading, (doc,), pieces) == expected
    assert calls == [last.source_sha256]
    for patch in [{"version_id": uuid4()}, {"source_sha256": "0" * 64}, {"page": 3}]:
        with pytest.raises(HTTPException) as bad:
            pdf_areas.restore_many(reading, (doc,), (first, last.model_copy(update=patch)))
        assert bad.value.detail == "pdf_area_source_changed"
    assert calls == [last.source_sha256]
    store.path(last.source_sha256).unlink()
    with pytest.raises(HTTPException) as gone:
        pdf_areas.restore_many(reading, (doc,), pieces)
    assert gone.value.detail == "pdf_area_source_changed"
    assert calls == [last.source_sha256] * 2
