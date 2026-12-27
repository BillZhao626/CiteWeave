"""Whole recommendation discovery, with only the storage boundary stubbed."""

from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_submissions import ask, numbered, paper

from citeweave.briefing import proposals, sources
from citeweave.briefing.proposals import ProposalList


@pytest.fixture
def example(monkeypatch):
    lead = "For AB9 evaluation measure the following:"
    doc = paper(
        numbered(lead),
        numbered("Include the zero-input trial.", level=1),
        numbered("AB9 evaluation should also include dry weather."),
        "Proposal: Evaluate AB9 under reduced pressure.",
        "Observation: AB9 evaluation requires more data.",
        "Proposal: AB9 should ship immediately.",
        "Proposal: Evaluate the other samples first.",
        "Proposal: Evaluate AB9 in the shade.",
        "Proposal: Evaluate AB9 in the morning.",
        "Proposal: Evaluate AB9 on a weekday.",
        ("Recap", dict(level=1)),
        numbered(lead),
        numbered("Include the zero-input trial.", level=1),
        numbered(lead),
        numbered("Exclude the zero-input trial.", level=1),
        author="Amber Institute",
    )
    empty = paper("Observation: Evaluate AB9 under reduced pressure.", author="Soil Fund")
    pair = ask((empty, doc), "各方对 AB9 评估分别有什么建议？")
    assert pair and pair.focus.target == "submissions"
    evidence = {(d.source.version_id, u.pos): uuid4() for d in (doc, empty) for u in d.units}
    monkeypatch.setattr(
        sources, "_chunks", lambda db, v, selected: {u.block_id: (evidence[v, u.pos],) for u in selected}
    )
    monkeypatch.setattr(
        proposals, "resolved_blocks", lambda db, bound, refs: tuple(bound[0].units[r.ordinal] for r in refs)
    )
    pair.documents = pair.plan.documents
    pair.references = sources.references(None, (empty, doc), pair.plan.wanted)
    return pair, doc, empty


def test_list_preserves_supplements_qualifications_and_repeat_locations(example):
    turn, doc, empty = example
    assert not ProposalList.check(None, turn, empty, empty).page(None, 0).groups
    view = ProposalList.check(None, turn, doc, doc)
    a = view.page(None, 0)
    assert a.total == 8 and len(a.groups) == 6 and a.next_offset == 6 and a.previous_offset is None
    assert [g.lines[0].source.ordinal for g in a.groups] == [2, 4, 5, 9, 10, 11]
    assert [x.source.label for x in a.groups[0].lines] == ["F2-3", "F2-4"]
    assert a.groups[0].marker == doc.units[2].marker
    assert len([g for g in a.groups if g.lines[0].label]) == 3
    b = view.page(None, a.next_offset)
    assert b.next_offset is None and b.previous_offset == 0
    assert b.groups[0].repeated_from == "para-2" and b.groups[1].repeated_from is None
    opened = view.open(None, 14, None)
    assert opened.reference == b.groups[0].lines[1].source
    assert not b.groups[0].lines[1].label
    assert [x.text for x in opened.blocks if x.selected] == [doc.units[14].text]
    assert view.page(None, 0) == a
    for ordinal in (-1, 0, 1, 6, 7, 8, 12, 1000):
        with pytest.raises(HTTPException) as ex:
            view.open(None, ordinal, None)
        assert ex.value.status_code == 404
    with pytest.raises(HTTPException):
        view.page(None, 8)


def test_changed_list_source_identity_or_prior_selection_is_rejected(example):
    t, d, empty = example
    refs = t.references
    for pos in (0, 3):
        t.references = tuple(
            r.model_copy(update={"text_sha256": "0" * 64})
            if r.version_id == d.source.version_id and r.ordinal == pos
            else r
            for r in refs
        )
        with pytest.raises(HTTPException):
            ProposalList.check(None, t, d, d).page(None, 0)
    t.references = refs
    for altered in (
        replace(d, units=d.units[:12]),
        replace(d, units=tuple(replace(u, marker=None) if u.pos == 2 else u for u in d.units)),
        empty,
    ):
        with pytest.raises(HTTPException):
            ProposalList.check(None, t, d, altered)
    t.effective_ids = (empty.source.version_id,)
    with pytest.raises(HTTPException):
        ProposalList.check(None, t, d, d)


def test_lookup_translations_are_bound_to_the_whole_group_including_its_heading(example, monkeypatch):
    from types import SimpleNamespace

    from citeweave.briefing import notes
    from citeweave.briefing.contract import ReadNote
    from citeweave.document_profiles import content_hash

    turn, doc, _ = example
    version = doc.source.version_id
    ws, turn.kb_id = uuid4(), uuid4()
    bound = SimpleNamespace(
        source=doc.source,
        units=doc.units,
        scope=SimpleNamespace(workspace_id=ws, kb_id=turn.kb_id, revision_id=version),
    )
    view = ProposalList.check(None, turn, bound, doc)
    config = SimpleNamespace(reading_notes_enabled=True)
    monkeypatch.setattr(notes, "settings", lambda: config)
    # This existing digest originated from E labels. It must survive F
    # relabeling but cannot be borrowed by the recap of the same sentence.
    point = turn.documents[1].points[0]
    key = notes.source_key(ws, turn, point)
    translation = "评估 AB9 时应纳入零输入试验。"
    payload = ReadNote(
        text=translation,
        model="offline-test",
        model_sha256="a" * 64,
        request_sha256="b" * 64,
        response_sha256="c" * 64,
        source_key=key,
        pipeline="reading-clauses-v2",
    ).model_dump(mode="json")
    approved = SimpleNamespace(binding=key, version_id=version, payload=payload, digest=content_hash(payload))

    def lookup(db, workspace, kb, keys):
        assert workspace == ws and kb == turn.kb_id
        return {key: approved} if key in keys else {}

    monkeypatch.setattr(notes, "_read_notes", lookup)
    first = view.page(None, 0)
    assert first.groups[0].aid.text == translation
    assert first.groups[0].aid.ordinals == (2, 3)
    assert first.groups[0].aid.version_id == version
    assert all(g.aid is None for g in first.groups[1:])
    assert not view.page(None, 6).groups[0].aid
    approved.digest = "0" * 64
    with pytest.raises(HTTPException):
        view.page(None, 0)
    config.reading_notes_enabled = False
    assert not view.page(None, 0).groups[0].aid
    config.reading_notes_enabled = True
    approved.payload = {**payload, "text": "建议进行 850 次评估。"}
    approved.digest = content_hash(approved.payload)
    with pytest.raises(HTTPException):
        view.page(None, 0)
