"""No DOCX, layout or private settings are bundled. These are synthetic controls."""

import json
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_desk import sample

from citeweave.blobs import LocalBlobStore
from citeweave.briefing import sources
from citeweave.briefing import word_layout as layout
from citeweave.briefing.contract import CellAddress, ListMarker, NotationPart
from citeweave.evidence import Scope
from citeweave.settings import settings


def fixture():
    src = sample("VENDOR_CONTRIBUTION")
    b = sources.Binding(
        Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=src.version_id),
        src,
        {"document_profile": "docx-structure-v2"},
        uuid4(),
        "a" * 64,
        100,
    )
    marker = ListMarker(number_id=11, definition=8, template="Item %1.", sha256="c" * 64)
    units = [
        sources.Unit(0, "a", "internal heading", "正文 ¶1", 1, 0),
        sources.Unit(1, "b", "first recommendation", "正文 ¶2", section=0, numbering=(11, 0), marker=marker),
        sources.Unit(2, "c", "", "正文 ¶3", section=0, eligible=False, boundary=True),
        sources.Unit(
            3,
            "d",
            "original counter",
            "表 1 · 行 2 · 单元格 1",
            table=True,
            section=0,
            cell=CellAddress(frame="1" * 64, row=2, column=1),
            prose_cell=("x", "/tbl[1]", 2, 1),
        ),
    ]
    blocks = [
        dict(
            scope=b.scope.model_dump(mode="json"),
            source_sha256=src.source_sha256,
            text=u.text or "omitted clause",
            block_id=u.block_id,
        )
        for u in units
    ]
    doc = sources._document(b, units, 4)
    return b, doc, blocks


@pytest.mark.parametrize("prefix", ["notation-v1:", "notation-tables-v1:"])
def test_downgrading_research_equations_does_not_open_a_hole_or_move_the_budget(
    monkeypatch, tmp_path, prefix
):
    binding, _, blocks = fixture()
    store = LocalBlobStore(tmp_path)
    data = json.dumps(blocks).encode()
    original = store.put(b"local")
    source = binding.source.model_copy(
        update={"canonical_sha256": store.put(data), "source_sha256": original}
    )
    bound = replace(binding, source=source, size=len(data))
    monkeypatch.setattr(settings(), "blob_root", tmp_path)
    monkeypatch.setattr(settings(), "reading_docx_layouts", {})
    monkeypatch.setattr(sources, "_cache_key", lambda *_: "same")
    mask = sources.Unit(0, "c", "", "p3", eligible=False, boundary=True)
    item = replace(
        mask,
        text="canonical math",
        eligible=True,
        boundary=False,
        notation=(NotationPart(kind="symbol", value="x"),),
    )
    following = sources.Unit(1, "f", "after", "p4")
    plain = sources._document(bound, [mask, following], 0)
    rich = sources._document(bound, [item, following], 0)
    cache = sources.ProjectionCache()
    cache.put(prefix + "same", rich)
    charge = list(cache.cache.items())

    def miss(*a, **kw):
        raise AssertionError("called full parser")

    monkeypatch.setattr(sources, "_assemble", miss)
    assert sources.project(None, bound, cache) == plain
    assert list(cache.cache.items()) == charge and cache.get("same") is None
    assert sources.project(None, bound, cache, with_notation=True) == rich
    with pytest.raises(AssertionError, match="called full parser"):
        sources.project(None, bound, cache, with_markers=True)
    monkeypatch.setattr(sources, "_cache_key", lambda *_: "changed-nodes")
    with pytest.raises(AssertionError, match="called full parser"):
        sources.project(None, bound, cache)
    inverse = sources.ProjectionCache()
    inverse.put("changed-nodes", plain)
    with pytest.raises(AssertionError, match="called full parser"):
        sources.project(None, bound, inverse, with_notation=True)
    monkeypatch.setattr(sources, "_cache_key", lambda *_: "same")
    store.path(original).write_bytes(b"altered")
    with pytest.raises(ValueError):
        sources.project(None, bound, cache)


def test_fidelity_without_text_or_implicit_list_activation():
    b, doc, blocks = fixture()
    raw = layout._encode(b, doc, "nodes")
    assert all(block["text"].encode() not in raw for block in blocks)
    assert doc.source.filename.encode() not in raw
    data = json.dumps(blocks).encode()
    assert layout._decode(b, data, raw, "nodes", with_markers=True) == doc
    view = layout._decode(b, data, raw, "nodes", with_markers=False)
    assert view.units[1] == replace(doc.units[1], marker=None)
    assert not view.units[2].text
    assert view.source.gaps == 4
    assert view.units[3].cell == doc.units[3].cell


def test_layout_ties_format_and_published_rows_to_one_version():
    b, doc, blocks = fixture()
    raw = layout._encode(b, doc, "nodes")
    blob = json.dumps(blocks).encode()
    for binding, nodes, metadata, data in [
        (replace(b, artifact_id=uuid4()), "nodes", raw, blob),
        (replace(b, scope=b.scope.model_copy(update={"kb_id": uuid4()})), "nodes", raw, blob),
        (b, "different", raw, blob),
        (b, "nodes", raw.replace(b"word-layout-v1", b"word-layout-v0"), blob),
        (b, "nodes", raw, json.dumps(blocks[1:]).encode()),
    ]:
        with pytest.raises(ValueError):
            layout._decode(binding, data, metadata, nodes, with_markers=True)
    for bad in ({"scope": {}}, {"block_id": "a"}, {"source_sha256": "0" * 64}):
        with pytest.raises(HTTPException):
            layout._decode(
                b, json.dumps([*blocks[:-1], blocks[-1] | bad]).encode(), raw, "nodes", with_markers=True
            )


def test_missing_over_limit_tampered_and_stale_layout_fall_back(tmp_path, monkeypatch, caplog):
    b, doc, blocks = fixture()
    monkeypatch.setattr(settings(), "blob_root", tmp_path)
    monkeypatch.setattr(settings(), "reading_docx_layouts", {})
    monkeypatch.setattr(layout, "_signature", lambda *_: "nodes")
    data = json.dumps(blocks).encode()
    store = layout._store()
    digest = store.put(layout._encode(b, doc, "nodes"))
    assert layout.prepared(None, b, data, with_markers=True) is None
    settings().reading_docx_layouts[b.stamp] = digest
    assert layout.prepared(None, b, data, with_markers=True) == doc
    path = store.path(digest)
    path.write_bytes(b"unknown source")
    assert layout.prepared(None, b, data, with_markers=True) is None
    path.unlink()
    assert layout.prepared(None, b, data, with_markers=True) is None
    for raw in (layout._encode(b, doc, "other"), b"{}", b" " * (layout._LIMIT + 1)):
        settings().reading_docx_layouts[b.stamp] = store.put(raw)
        assert layout.prepared(None, b, data, with_markers=True) is None
    assert str(tmp_path) not in caplog.text and digest not in caplog.text
    assert "reading_layout_unavailable" in caplog.text and "reading_layout_incompatible" in caplog.text


@pytest.mark.parametrize("corrupt", ["original", "canonical"])
def test_corrupt_original_or_canonical_still_fails_even_on_a_warm_hit(tmp_path, monkeypatch, corrupt):
    b, doc, blocks = fixture()
    store = LocalBlobStore(tmp_path)
    canonical = json.dumps(blocks).encode()
    orig = store.put(b"fixture")
    key = store.put(canonical)
    src = b.source.model_copy(update={"canonical_sha256": key, "source_sha256": orig})
    b = replace(b, source=src, size=len(canonical))
    cache = sources.ProjectionCache()
    cache.put("fake-hit", doc)
    monkeypatch.setattr(sources, "_cache_key", lambda *_: "fake-hit")
    monkeypatch.setattr(settings(), "blob_root", tmp_path)
    monkeypatch.setattr(settings(), "reading_docx_layouts", {b.stamp: "1" * 64})
    store.path(orig if corrupt == "original" else key).write_bytes(b"invalid")
    for c in (cache, sources.ProjectionCache()):
        with pytest.raises(ValueError, match="blob_integrity_mismatch"):
            sources.project(None, b, c)


def test_prepare_rejects_implicit_duplicate_and_over_limit():
    one = uuid4()
    for ids in [(), (one, one), tuple(uuid4() for _ in range(9))]:
        with pytest.raises(ValueError, match="selection"):
            layout.prepare(uuid4(), ids)


def test_outline_is_optional_bounded_metadata_bound_to_this_original():
    b, doc, blocks = fixture()
    blob = json.dumps(blocks).encode()
    v1 = layout._encode(b, doc, "nodes")
    assert b"word-layout-v1" in v1 and b'"outline"' not in v1
    shape = layout.WordOutline(
        source_sha256=b.source.source_sha256,
        styles_sha256="f" * 64,
        main_part="word/document.xml",
        levels="200|",
    )
    rich = replace(doc, word_outline=shape)
    raw = layout._encode(b, rich, "nodes")
    assert b"word-layout-v2" in raw and not any(k["text"].encode() in raw for k in blocks)
    assert layout._decode(b, blob, raw, "nodes", with_markers=True) == rich
    assert layout._decode(b, blob, raw, "nodes", with_markers=False).word_outline is None
    invalid = json.loads(raw)
    invalid["outline"]["source_sha256"] = "9" * 64
    for altered in (
        json.dumps(invalid).encode(),
        raw.replace(b"200|", b"299K"),
        raw.replace(b"word-layout-v2", b"word-layout-v1"),
        v1.replace(b"word-layout-v1", b"word-layout-v2"),
    ):
        with pytest.raises(ValueError):
            layout._decode(b, blob, altered, "nodes", with_markers=True)
    size = 60000
    cache = sources.ProjectionCache(capacity=size)
    cache.put("short", rich)
    cache.put("large", replace(rich, word_outline=shape.model_copy(update={"levels": "0" * size})))
    assert cache.get("short") == rich and cache.get("large") is None


def _segmented():
    b, ordinary, blocks = fixture()
    b = replace(b, source=b.source.model_copy(update={"kind": "UNCLASSIFIED"}))
    hidden = ordinary.units[2]
    units = [
        replace(hidden, pos=i, block_id=str(i), location=f"p{i // 2 + 1}", section=None) for i in range(4)
    ]
    texts = ("Only after ", "the review.", "Only after ", "the review.")
    plain = replace(sources._document(b, units, 0), runs=((0, texts[:2]), (2, texts[2:])))
    payload = [dict(blocks[2], block_id=u.block_id, text=t) for u, t in zip(units, texts, strict=True)]
    return b, plain, json.dumps(payload).encode()


def test_reopen_keeps_two_equal_paragraphs_and_their_separate_native_offsets():
    b, plain, blob = _segmented()
    raw = layout._encode(b, plain, "nodes")
    reopened = layout._decode(b, blob, raw, "nodes", with_markers=False)
    assert reopened == plain
    assert reopened.with_paragraphs() == plain.with_paragraphs()
    assert b"word-layout-v3" in raw and b"Only after" not in raw and b"review." not in raw
    assert all(not u.eligible and not u.text for u in reopened.units)


def _equation():
    from test_reading_evolution import ATOM, fragment

    from citeweave.briefing.research_notation import inline_views

    args = fragment(f"<m:sSub><m:e>{ATOM}</m:e><m:sub>{ATOM}</m:sub></m:sSub>")
    block = args[2][0]
    pieces = inline_views(*args)[block["block_id"]]
    assert any(part.kind == "sub" for part in pieces)
    binding, marked, blocks = fixture()
    blocks[2]["text"] = block["text"]
    blob = json.dumps(blocks).encode()
    data = [replace(u, marker=None) for u in marked.units]
    plain = sources._document(binding, data.copy(), marked.source.gaps)
    data[2] = replace(data[2], text=block["text"], notation=pieces, eligible=True, boundary=False)
    return binding, marked, plain, sources._document(binding, data, marked.source.gaps), blob


def test_word_layout_replays_only_verified_equations_without_lifting_the_plain_mask():
    b, marked, plain, rich, blob = _equation()
    raw = layout._encode(b, marked, "nodes", research=rich)
    assert b"word-layout-v3" in raw and b"oMath" not in raw
    assert layout._decode(b, blob, raw, "nodes", with_markers=True) == marked
    assert layout._decode(b, blob, raw, "nodes", with_markers=False) == plain
    assert layout._decode(b, blob, raw, "nodes", with_markers=False, with_notation=True) == rich
    with pytest.raises(ValueError):
        layout._decode(
            b, blob, layout._encode(b, marked, "nodes"), "nodes", with_markers=False, with_notation=True
        )


@pytest.mark.parametrize("field, value", [(0, -1), (0, 1), (1, 1), (1, 7), (2, "wrong")])
def test_run_recovery_binds_order_length_and_payload(field, value):
    b, plain, blob = _segmented()
    state = json.loads(layout._encode(b, plain, "nodes"))
    state["pieces"]["runs"][1][field] = value
    with pytest.raises(ValueError, match="reading_layout_run"):
        layout._decode(b, blob, json.dumps(state).encode(), "nodes", with_markers=False)


@pytest.mark.parametrize("damage", ["duplicate", "bounds", "table", "digest", "mislabeled", "literal"])
def test_damaged_notation_mapping_fails_before_a_new_visible_claim(damage):
    b, marked, _, rich, blob = _equation()
    state = json.loads(layout._encode(b, marked, "nodes", research=rich))
    rows = state["pieces"]["equations"]
    if damage == "duplicate":
        rows.append(rows[0])
    if damage == "bounds":
        rows[0][0] = len(marked.units)
    if damage == "table":
        rows[0][0] = 3
    if damage == "digest":
        rows[0][1] = "0" * 64
    if damage == "mislabeled":
        state["revision"] = "word-layout-v1"
    if damage == "literal":
        blocks = json.loads(blob)
        blocks[2]["text"] = "symbol"
        blob = json.dumps(blocks).encode()
    with pytest.raises(ValueError):
        layout._decode(b, blob, json.dumps(state).encode(), "nodes", with_markers=False, with_notation=True)


def test_table_selection_and_unprepared_formulas_still_invoke_the_native_reader(tmp_path, monkeypatch):
    b, marked, plain, rich, blob = _equation()
    paths = LocalBlobStore(tmp_path)
    body = paths.put(b"synthetic-source")
    assert all(u.marker is None for u in rich.units)

    def binding_for(source):
        data = json.loads(blob)
        for row in data:
            row["source_sha256"] = source
        raw = json.dumps(data).encode()
        changed = b.source.model_copy(update={"source_sha256": source, "canonical_sha256": paths.put(raw)})
        return replace(b, source=changed, size=len(raw))

    bound = binding_for(body)
    monkeypatch.setattr(settings(), "blob_root", tmp_path)
    monkeypatch.setattr(layout, "_signature", lambda *_: "nodes")
    monkeypatch.setattr(sources, "_cache_key", lambda *_: "same-nodes")

    def native(*args, **kw):
        raise AssertionError("native")

    def configured(data):
        digest = layout._store().put(data)
        monkeypatch.setattr(settings(), "reading_docx_layouts", {bound.stamp: digest})

    monkeypatch.setattr(sources, "_assemble", native)
    configured(layout._encode(bound, marked, "nodes"))
    with pytest.raises(AssertionError, match="native"):
        sources.project(None, bound, sources.ProjectionCache(), with_notation=True)
    configured(layout._encode(bound, marked, "nodes", research=rich))
    cache = sources.ProjectionCache()
    assert sources.project(None, bound, cache, with_notation=True).units == rich.units
    assert sources.project(None, bound, cache).units == plain.units
    assert sources.project(None, bound, cache, with_markers=True).units == marked.units
    for discussion in (False, True):
        with pytest.raises(AssertionError, match="native"):
            sources.project(
                None, bound, cache, with_notation=True, with_tables=True, with_discussion=discussion
            )
    monkeypatch.setattr(sources, "_cache_key", lambda *_: "other-nodes")
    monkeypatch.setattr(layout, "_signature", lambda *_: "other-nodes")
    with pytest.raises(AssertionError, match="native"):
        sources.project(None, bound, cache, with_notation=True)
    paths.path(body).write_bytes(b"changed")
    with pytest.raises(ValueError):
        sources.project(None, bound, cache, with_notation=True)


@pytest.mark.parametrize("stop", [0, 1, 2, 3, 4, 20])
def test_opening_selection_limits_starts_not_complete_paragraphs(stop):
    from citeweave.briefing.guide_units import paragraphs

    _, plain, _ = _segmented()
    doc = plain.with_paragraphs()
    assert len(paragraphs(doc)) == 2
    assert paragraphs(doc, start_before=stop) == tuple(r for r in paragraphs(doc) if r.start < stop)
