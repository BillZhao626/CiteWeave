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
