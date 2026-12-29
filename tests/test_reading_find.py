"""Independent unit controls for the read-only source finder."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_reading_desk import doc

from citeweave.briefing import find_text as lookup
from citeweave.briefing import sources
from citeweave.briefing.find_text import PAGE_SIZE, FindRequest, Literal


@pytest.mark.parametrize(
    ("q", "content", "spaces", "expected"),
    [
        ("|=", "abc |= 0 |=", False, "|="),
        (".*", "📚 .*++", False, ".*"),
        ("ａ", "A", False, None),
        ("ß", "ss", False, None),
        ("STRASSE", "Straße", False, None),
        ("0", "😀　0 2", False, "0"),
        ("FoO", "bar FOO", False, "FOO"),
        ("停 止", "👨‍👦 周三\n停　止登记。", True, "停　止"),
        ("v2 . 7", "🪷 　(v 2.\n7)　", True, "v 2.\n7"),
        ("限时", "限\u200b时", True, None),
        ("a b", "AB", False, None),
        ("🚆a", "🎫🚆\u00a0A", True, "🚆\u00a0A"),
    ],
)
def test_untouched_coordinates(q, content, spaces, expected):
    term = Literal.for_query(FindRequest(query=q, ignore_spaces=spaces))
    pos = term.first(content)
    if expected is None:
        assert pos == -1
        with pytest.raises(ValueError):
            term.original(content, pos)
    else:
        a, b = term.original(content, pos)
        assert content[a:b] == expected
        assert a == content.index(expected)


@pytest.mark.parametrize(
    "body",
    [
        {"query": "  "},
        {"query": "\nword"},
        {"query": "f\x00"},
        {"query": "a" * 97},
        {"query": "t", "offset": -1},
        {"query": "t", "offset": 400001},
        {"query": "t", "regex": True},
        {"query": "t", "thread_id": str(uuid4())},
    ],
)
def test_no_expression_or_history_input(body):
    with pytest.raises(ValidationError):
        FindRequest.model_validate(body)


def test_stable_paging_counts_blocks_and_never_promotes_a_synthetic_label(monkeypatch):
    gap = " " * 125
    docs = (
        doc(
            [("alpha", dict(eligible=False)), "al", "pha", "alpha alpha"]
            + [f"ALPHA {i}" for i in range(PAGE_SIZE - 2)]
        ),
        doc(["alpha", f"al{gap}pha", "alpha!"]),
    )
    ids = tuple(d.source.version_id for d in docs)
    turns = SimpleNamespace(
        request=SimpleNamespace(version_ids=ids),
        effective_ids=ids,
        claims=(),
        references=(),
        excluded=(),
        documents=(),
    )

    # Only the leaf PG lookups are simulated. The integration suite checks
    # real original blocks, grant boundaries and guards against substitution.
    def chunks(db, version, selected):
        assert 1 <= len(selected) <= PAGE_SIZE
        return {s.block_id: (uuid4(),) for s in selected}

    monkeypatch.setattr(sources, "_chunks", chunks)
    monkeypatch.setattr(
        lookup,
        "resolved_blocks",
        lambda db, bound, refs: tuple(docs[ids.index(r.version_id)].units[r.ordinal] for r in refs),
    )
    ask = FindRequest(query="alpha", ignore_spaces=True)
    page = lookup.find(None, turns, docs, docs, ask)
    assert page.excerpted == 0 and page.blocks == PAGE_SIZE + 4
    assert page.total == page.matched == PAGE_SIZE + 2
    assert page.next_offset == PAGE_SIZE and page.previous_offset is None
    assert len(page.hits) == PAGE_SIZE
    assert (page.hits[0].source.ordinal, page.hits[0].location.start) == (3, 0)
    assert page.hits[-1].source.label == "F2-1"
    end = lookup.find(None, turns, docs, docs, ask.model_copy(update={"offset": page.next_offset}))
    assert end.previous_offset == 0 and end.next_offset is None
    assert [x.source.label for x in end.hits] == ["F2-2", "F2-3"]
    assert len(end.hits[0].match) == 120 and end.hits[0].location.end == len(gap) + 5
    assert all(x.label is None and not x.excerpted for x in (*page.hits, *end.hits))


def test_long_paragraph_finder(monkeypatch):
    from dataclasses import replace

    from fastapi import HTTPException

    from citeweave.briefing.find_text import FindOpen, open_hit

    parts = ("day 📔x", "  y", "z! 21")
    raw = doc(["prefix", *(("", dict(eligible=False)) for _ in parts), "lastXYZ"])
    raw = replace(raw, runs=((1, parts),))
    version = raw.source.version_id
    actual = raw.with_paragraphs()
    selected = []
    turns = SimpleNamespace(
        request=SimpleNamespace(version_ids=(version,)),
        effective_ids=(version,),
        claims=(),
        references=(),
        excluded=(),
        documents=(),
    )

    def chunks(db, key, units):
        selected.append([u.pos for u in units])
        return {u.block_id: (uuid4(),) for u in units}

    monkeypatch.setattr(sources, "_chunks", chunks)
    monkeypatch.setattr(
        lookup,
        "resolved_blocks",
        lambda db, b, refs: tuple(
            SimpleNamespace(text=actual.units[r.ordinal].text, char_boxes=()) for r in refs
        ),
    )
    monkeypatch.setattr(lookup, "page_coordinates", lambda *args: ())

    def find(term):
        return lookup.find(None, turns, (raw,), (raw,), FindRequest(query=term, ignore_spaces=True))

    page = find("XYz")
    assert page.matched == page.total == 2 and page.blocks == 3
    assert selected[-1] == [1, 2, 3, 4]
    head, last = page.hits
    assert head.before == "day 📔" and head.match == "x  yz" and head.after == "! 21"
    assert [(p.ordinal, p.start, p.end) for p in [head.location, *head.continuation]] == [
        (1, 5, 6),
        (2, 0, 3),
        (3, 0, 1),
    ]
    assert last.match == "XYZ"
    arg = FindOpen(query="XYZ", ignore_spaces=True, location=head.location, continuation=head.continuation)
    view = open_hit(None, turns, raw, raw, arg)
    assert selected[-1] == [1, 2, 3]
    assert [x.text for x in view.blocks if x.ordinal in (1, 2, 3)] == list(parts)
    (paragraph,) = view.paragraphs
    from hashlib import sha256

    assert paragraph.count == 3 and paragraph.first == 1
    assert paragraph.text_sha256 == sha256("".join(parts).encode()).hexdigest()
    clipped = view.model_copy(update={"blocks": view.blocks[2:]})
    subset = lookup.whole_paragraphs(actual, clipped)
    assert subset.skipped == clipped.skipped + 2
    assert [x.ordinal for x in subset.blocks] == [4] and not subset.paragraphs
    for changed in (
        (),
        head.continuation[:1],
        tuple(reversed(head.continuation)),
        (*head.continuation[:-1], head.continuation[-1].model_copy(update={"end": 2})),
    ):
        with pytest.raises(HTTPException, match="reading_match_changed"):
            open_hit(None, turns, raw, raw, arg.model_copy(update={"continuation": changed}))
    (inner,) = find("21").hits
    assert inner.location.ordinal == 3 and selected[-1] == [1, 2, 3]
    assert not find("21 last").hits
    assert not find("fixday").hits

    # Removing the proof of completeness must not reveal any of its fragments.
    bad = replace(raw, runs=())
    with pytest.raises(HTTPException, match="reading_match_not_found"):
        open_hit(None, turns, bad, bad, arg)
