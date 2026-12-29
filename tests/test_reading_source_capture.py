"""Reader-directed collection must preserve exactly what a search could save."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_desk import sample

from citeweave.briefing import sources
from citeweave.briefing.research_contract import PreviewExcerpt
from citeweave.briefing.research_sections import capture, capture_starts, restore
from citeweave.briefing.sources import Document, Unit, references, whole_paragraphs, window


@pytest.fixture
def bench(monkeypatch):
    source = sample()
    body = "word/document.xml:/document/body/p"
    texts = ("Results", "The old receiver", "Only at low rate", "After", "Table cell", "Note", "x" * 5401)
    positions = (1, 2, 3, 5, 6, 7, 8)
    units = tuple(
        Unit(i, f"{body}[{n}]", t, f"paragraph {n}", level=int(not i), table=i == 4)
        for i, (n, t) in enumerate(zip(positions, texts, strict=True))
    )
    doc = Document(source, units)
    keys = {u.block_id: (uuid4(),) for u in units}
    monkeypatch.setattr(sources, "_chunks", lambda *_: keys)
    version = source.version_id
    (selected,) = references(None, (doc,), {(version, 1): "E1"})
    page = window(doc, selected, None)
    turn = SimpleNamespace(
        effective_ids=(version,),
        id=uuid4(),
        kb_id=uuid4(),
        title="Setup",
        request=SimpleNamespace(question="What limits this comparison?"),
    )
    choice = PreviewExcerpt(
        revision_id=uuid4(), version_id=version, ordinal=2, text_sha256=sha256(texts[2].encode()).hexdigest()
    )
    return doc, page, turn, choice


def test_capture_reuses_the_immutable_excerpt_across_a_physical_gap(bench):
    doc, page, turn, choice = bench
    assert capture_starts(doc, page)[:4] == (1, 2, 3, 5)
    result = capture(None, turn, doc, page, choice)
    assert (result.span.first, result.span.last) == (1, 2)
    assert [o.ref.ordinal for o in result.material.originals] == [1, 2]
    assert restore(None, turn, doc, result.span) == result.material
    assert not page.model_dump().get("capture_starts")


def test_capture_is_not_a_free_range_or_client_quote(bench):
    _, _, _, choice = bench
    for bogus in (
        dict(first=0),
        dict(kb_id=uuid4()),
        dict(text="override"),
        dict(ordinal=True),
        dict(center=-1),
        dict(ordinal=0.5),
        dict(text_sha256="short"),
    ):
        with pytest.raises(ValidationError):
            PreviewExcerpt.model_validate({**choice.model_dump(), **bogus})


def test_unseen_or_modified_source_is_not_recovered_by_text_similarity(bench):
    doc, page, turn, choice = bench
    changed = replace(
        doc, units=tuple(replace(u, text="changed") if i == 2 else u for i, u in enumerate(doc.units))
    )
    unseen = page.model_copy(update={"blocks": page.blocks[:2]})
    for version, current, expected in [
        (doc, unseen, choice),
        (changed, page, choice),
        (doc, page, choice.model_copy(update={"text_sha256": "0" * 64})),
        (doc, page, choice.model_copy(update={"version_id": uuid4()})),
        (doc, page, choice.model_copy(update={"ordinal": 75})),
    ]:
        with pytest.raises(HTTPException) as err:
            capture(None, turn, version, current, expected)
        assert err.value.status_code == 409
    turn.effective_ids = (uuid4(),)
    with pytest.raises(HTTPException):
        capture(None, turn, doc, page, choice)


@pytest.mark.parametrize("at", [0, 4, 6])
def test_cannot_promote_heading_cell_or_over_capacity_row(bench, at):
    doc, page, turn, choice = bench
    attempt = choice.model_copy(
        update={"ordinal": at, "text_sha256": sha256(doc.units[at].text.encode()).hexdigest()}
    )
    with pytest.raises(HTTPException) as e:
        capture(None, turn, doc, page, attempt)
    assert e.value.status_code == 409


def test_split_paragraph_requires_every_piece_not_only_visible_tail(bench, monkeypatch):
    doc, page, turn, choice = bench
    pair = doc.units[1:3]
    parts = tuple(
        replace(
            u, block_id=pair[0].block_id + f"#representation[{i}:{i + 1}]", text=t, location=pair[0].location
        )
        for i, (u, t) in enumerate(zip(pair, ("a", "b"), strict=True))
    )
    doc = replace(doc, units=(doc.units[0], *parts), runs=((1, ("a", "b")),))
    blocks = (
        page.blocks[0],
        *(
            page.blocks[i].model_copy(update={"location": u.location, "text": u.text})
            for i, u in enumerate(parts, 1)
        ),
    )
    complete = whole_paragraphs(doc, page.model_copy(update={"blocks": blocks}))
    assert capture_starts(doc, complete) == (1,)
    chunks = {p.block_id: (uuid4(),) for p in parts}
    monkeypatch.setattr(sources, "_chunks", lambda *_: chunks)
    both = choice.model_copy(update={"ordinal": 1, "text_sha256": sha256(b"ab").hexdigest()})
    result = capture(None, turn, doc, complete, both)
    assert [o.text for o in result.material.originals] == ["a", "b"]
    assert restore(None, turn, doc, result.span) == result.material
    with pytest.raises(HTTPException):
        capture(None, turn, doc, complete, choice)
    partial = whole_paragraphs(doc, page.model_copy(update={"blocks": blocks[:2]}))
    assert not capture_starts(doc, partial)
    with pytest.raises(HTTPException):
        capture(None, turn, doc, partial, both)
