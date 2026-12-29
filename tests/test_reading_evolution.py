"""Original source fragments and controlled projections. No external service."""

from dataclasses import replace
from datetime import date
from hashlib import sha256
from uuid import uuid4
from xml.etree import ElementTree as ET

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_desk import sample
from test_reading_research import edit, example

from citeweave.briefing.guide_units import Paragraph
from citeweave.briefing.research_contract import Anchor, Follow, TopicState
from citeweave.briefing.research_dates import dated_rows
from citeweave.briefing.research_findings import quoted
from citeweave.briefing.research_notation import inline_views
from citeweave.briefing.research_sections import Run, rank, readable_rows, runs, scoped_rank, terms
from citeweave.briefing.sources import Document, Unit
from citeweave.office_parsing import xml_tree
from citeweave.omml_source import PARSER_REVISION, REPRESENTATION, M, W, canonical, encode_math_tree


def raw(text):
    return sha256(text.encode()).hexdigest()


def fragment(expression, wrap=""):
    root = ET.fromstring(
        f'<w:body xmlns:w="{W}" xmlns:m="{M}"><w:p><w:r>{wrap}<w:t>limit </w:t></w:r><m:oMath>{expression}</m:oMath><w:r><w:t> unresolved</w:t></w:r></w:p></w:body>'
    )
    tree = xml_tree(root[0][1])
    middle = encode_math_tree(tree)
    prefix = "limit \n" + REPRESENTATION + " "
    text = prefix + middle + "\n unresolved"
    path = "/document/body/p[1]"
    file = "word/document.xml"
    math = dict(
        tree=tree,
        part=file,
        source_unit_path=path,
        representation=REPRESENTATION,
        source_expression=middle,
        expression_start=len(prefix),
        expression_end=len(prefix) + len(middle),
        canonical_tree_sha256=raw(canonical(tree)),
        serialized_representation_sha256=raw(middle),
    )
    loc = dict(
        part=file,
        path=path,
        kind="paragraph",
        role="BODY",
        math_count=1,
        segmented=False,
        source_unit_segment_count=1,
        quote_offset_basis="canonical_segment_codepoints",
        paragraph_style=None,
        representation_start=0,
        source_unit_codepoint_length=len(text),
        representation_end=len(text),
        representation_sha256=raw(text),
    )
    block = {"text": text, "block_id": file + ":" + path}
    item = dict(
        source_format="DOCX",
        representation_complete=True,
        coverage_gap_indices=[],
        representation_scope="COMPLETE_SOURCE_UNIT",
        native_locator=loc,
    )
    info = dict(native_math=[math], native_locators={block["block_id"]: item})
    return root, info, [block], PARSER_REVISION


ATOM = "<m:r><m:t>r</m:t></m:r>"


@pytest.mark.parametrize(("node", "wrapper", "tag"), [("sSub", "sub", "sub"), ("sSup", "sup", "sup")])
def test_subscript_or_superscript_keeps_canonical_quote_and_hides_metadata_from_rank(node, wrapper, tag):
    args = fragment(
        f"<m:{node}><m:e>{ATOM}</m:e><m:{wrapper}><m:r><m:t>low</m:t></m:r></m:{wrapper}></m:{node}><m:r><m:t>≤24</m:t></m:r>"
    )
    block = args[2][0]
    old = block["text"]
    spans = inline_views(*args)[block["block_id"]]
    assert [(p.kind, p.value) for p in spans] == [
        ("text", "limit "),
        ("symbol", "r"),
        (tag, "low"),
        ("symbol", "≤24"),
        ("text", " unresolved"),
    ]
    doc = Document(sample(), (Unit(0, block["block_id"], old, "1", notation=spans),))
    rows = readable_rows(doc)
    assert rows[0].text == "limit rlow≤24 unresolved"
    assert not rank(runs(doc, rows), "expression OMML")
    assert doc.units[0].text == old == block["text"]


@pytest.mark.parametrize(
    "unsupported",
    [
        "<m:f><m:num>" + ATOM + "</m:num></m:f>",
        "<m:rad/>",
        "<m:phant/>",
        '<m:r><m:rPr><m:scr m:val="double-struck"/></m:rPr><m:t>R</m:t></m:r>',
        "<m:sSup><m:e>" + ATOM + "</m:e></m:sSup>",
        "<m:r><m:t>q\u202e</m:t></m:r>",
    ],
)
def test_no_partial_math_when_a_construct_has_no_representation(unsupported):
    assert not inline_views(*fragment(ATOM + unsupported))


@pytest.mark.parametrize(
    "wrap", ["<w:del/>", "<w:rPr><w:vanish/></w:rPr>", "<w:fldChar/>", "<w:rPr><w:strike/></w:rPr>"]
)
def test_visual_and_revision_controls_are_not_flattened(wrap):
    assert not inline_views(*fragment(ATOM, wrap))


def test_no_bridge_over_uncovered_or_segmented_math():
    root, info, blocks, revision = fragment(ATOM)
    hint = next(iter(info["native_locators"].values()))
    for changed in (
        {"coverage_gap_indices": [1]},
        {"representation_complete": False},
        {"excluded": "fragment"},
    ):
        assert not inline_views(
            root, dict(info, native_locators={blocks[0]["block_id"]: hint | changed}), blocks, revision
        )
    hint["native_locator"]["segmented"] = True
    assert not inline_views(root, info, blocks, revision)


def test_same_tree_at_another_offset_is_invalid():
    root, info, blocks, revision = fragment(ATOM)
    assert not inline_views(root, info, blocks, "legacy")
    info["native_math"][0]["expression_start"] += 1
    with pytest.raises(ValueError, match="mismatch"):
        inline_views(root, info, blocks, revision)


def test_a_new_word_tree_at_the_same_position_is_invalid():
    root, info, blocks, revision = fragment(ATOM)
    root[0][1][0][0].text = "s"
    with pytest.raises(ValueError, match="changed"):
        inline_views(root, info, blocks, revision)


def paper(*lines):
    return tuple(Paragraph((i,), s, False, None) for i, s in enumerate(lines))


def test_date_requires_unique_attributed_opening_or_explicit_label():
    lines = paper(
        "Title: A report", "Source: Red", "(Paris, France, Feb. 2nd – 4th, 2024)", "Document for: review"
    )
    assert dated_rows(lines) == ((date(2024, 2, 2), date(2024, 2, 4)), 2, (0, 1, 2, 3))
    assert dated_rows(paper("会议日期：2022年4月7日"))[0] == (date(2022, 4, 7),) * 2
    assert dated_rows(paper("**Meeting date:** 3 May 2021 12:00"))[0] == (date(2021, 5, 3),) * 2
    assert dated_rows(paper("Draft 2024-01-03", "operational")) is None
    assert dated_rows(paper("Meeting date: 2024-02-03", "Meeting date: 2024-02-04")) is None


@pytest.mark.parametrize(
    "bad",
    [
        "Paris, Feb 30, 2024",
        "London, May 25-3, 2023",
        "Deadline, October 4, 2022",
        "Revised, October 4, 2022",
        "Revised, Rome, October 4, 2022",
        "Meeting date: 2024年4-05",
        "Meeting date: 2022-03-14-18",
        "Meeting date: 2024-01-02日",
        "May 7, 2024",
        "2024/05/03",
        "(Rome, Dec. 30 - Jan 2, 2025)",
    ],
)
def test_date_declines_non_dates_and_deadlines(bad):
    assert not dated_rows(paper("Source: Green", "Title: A memo", bad, "Purpose: Discussion"))


def test_structural_search_respects_real_gaps_and_explicit_query():
    values = ("Sand", "limits are", "at most 4", "later", "Other", "quoted", "Sand held")
    items = [
        Unit(i, f"word/document.xml:/document/body/p[{n}]", values[i], str(n))
        for i, n in enumerate((1, 2, 3, 6, 7, 8, 9))
    ]
    items[4] = replace(items[4], level=1)
    items[5] = replace(items[5], eligible=False, boundary=True)
    d = Document(sample(), tuple(items))
    groups = runs(d, readable_rows(d))
    assert [g.positions for g in groups] == [(0, 1, 2), (3,), (4,), (6,)]
    assert rank(groups, "limits", "held later")[0].run == groups[0]
    assert not rank(groups, "absent")
    assert rank(groups, "absent", "held")[0].run == groups[-1]
    assert {"20", "35", "测试", "xy90", "2.5"} <= terms("20–35ms 测试 xy90 2.5")


def test_whole_paragraph_bound_never_joins_across_omitted_material():
    d = Document(
        sample(),
        tuple(
            Unit(i, f"word/document.xml:/document/body/p[{i + 1}]", t, "a")
            for i, t in enumerate(("word", "x" * 5401, "after"))
        ),
    )
    assert [p.positions for p in runs(d, readable_rows(d))] == [(0,), (2,)]


def test_focus_reorders_only_the_quoted_terms_in_query_ties():
    parts = tuple(
        Run((r,))
        for r in paper(
            "Tidal measurement protocol report details",
            "Creek 0 readings",
            "Creek 12 readings",
            "unrelated badge",
        )
    )
    clue = "Creek 0 measurement protocol report details"
    baseline, empty = scoped_rank(parts, "next?", clue, earlier=None, reading="Creek 0")
    assert baseline == rank(parts, "next?", clue) and empty is None
    assert baseline[0].run == parts[0]
    picked, why = scoped_rank(parts, "next?", clue, earlier="Creek badge", reading="0 unrelated")
    assert why.earlier == ("creek",) and why.reading == ("0",) and not why.missing
    assert picked[0].run == parts[1]
    assert set(picked[0].shared) == {"creek", "0"}
    assert {p.run.positions for p in picked} == {p.run.positions for p in baseline}
    changed, _ = scoped_rank(parts, "12 readings", clue, earlier="Creek 0", reading="0")
    assert changed[0].run == parts[2]
    assert not any("12" in v.shared for v in changed)


def test_retains_whole_order_when_the_question_already_has_a_match():
    parts = tuple(Run((r,)) for r in paper("Panel phase 4 budget review", "Panel phase 4 table", "table"))
    previous = "Panel table budget review"
    prior, why = scoped_rank(parts, "Panel phase 4", previous, earlier="table", reading="phase 4")
    assert prior == rank(parts, "Panel phase 4", previous)
    assert prior[0].run == parts[0] and why.direct and not any(m.shared for m in prior)
    short, why = scoped_rank(parts, "after", previous, earlier="table", reading="phase 4")
    assert short[0].run == parts[1] and not why.direct
    assert why.earlier == ("table",) and not why.reading
    old, hint = scoped_rank(parts, "absent", previous, earlier="panel review budget", reading="budget review")
    assert hint.earlier == ("panel", "review", "budget")
    assert hint.reading == ("budget", "review")
    assert old[0].run == parts[0]


def test_focus_is_scoped_and_reproducible_across_unanswered_conditions():
    parts = tuple(Run((r,)) for r in paper("phase 12", "phase 12"))
    found, why = scoped_rank(parts, "after", "Phase 2.0", earlier="2.0", reading="00 absent")
    assert why.earlier == why.missing == ("2.0",)
    assert not why.reading and not found[0].shared and found[0].run == parts[0]
    assert found == rank(parts, "after", "Phase 2.0")
    result, detail = scoped_rank(parts, "new", "west", earlier="phase", reading="phase 12")
    assert result == [] and not detail.earlier and not detail.reading
    fresh = dict(topic_id=uuid4(), revision_id=uuid4(), source=dict(pin_id=uuid4(), slot="entry"))
    assert Follow(**fresh).model_dump() == fresh
    with pytest.raises(ValidationError):
        Follow(**fresh, focus="user paraphrase", terms=["secret"])


def album():
    snap, view = example()
    pins = list(snap.pins)
    entries = list(view.entries)
    for _ in range(2):
        pid = uuid4()
        pins.append(pins[0].model_copy(update={"id": pid}))
        entries.append(entries[0].model_copy(update={"id": pid}))
    return (
        snap.model_copy(update={"pins": tuple(pins)}),
        view.model_copy(update={"entries": tuple(entries), "pins": 3}),
        [Anchor(pin_id=p.id, slot="sheet") for p in pins],
    )


def put(s, v, a, msg, links=()):
    return edit(s, v, kind="finding", origin=a, role="observation", text=msg, checked=True, relates=links)


def test_only_affected_judgments_require_review_without_reconfirming_on_removal():
    s, v, (a, b, c) = album()
    assert "findings" not in s.model_dump(mode="json")
    assert all("span" not in p for p in s.model_dump(mode="json")["pins"])
    for origin in (a, c):
        s = put(s, v, origin, "unchanged")
    old = quoted(v, a)
    s = put(s, v, b, "different condition", [a])
    first = next(f for f in s.findings if f.origin == a)
    assert first.review and not first.checked
    s = put(s, v, a, "unchanged")
    assert all(f.checked and not f.review for f in s.findings)
    s = put(s, v, b, "correction", [a])
    s = edit(s, v, kind="withdraw", origin=b)
    assert len(s.findings) == 2 and next(f for f in s.findings if f.origin == a).review
    assert next(f for f in s.findings if f.origin == c).checked
    assert quoted(v, a) == old and "unchanged" not in old
    assert TopicState.model_validate(s.model_dump(mode="json")) == s


def test_protect_linked_pin_and_reject_cross_topic_or_ambiguous_updates():
    s, v, (a, b, c) = album()
    with pytest.raises(ValidationError):
        put(s, v, a, "text", [a])
    with pytest.raises(ValidationError):
        put(s, v, a, "text", [c, c])
    with pytest.raises(HTTPException):
        put(s, v, a, "text", [Anchor(pin_id=uuid4(), slot=b.slot)])
    s = put(s, v, a, "new", [b])
    for pin in (a, b):
        with pytest.raises(HTTPException) as err:
            edit(s, v, kind="remove", pin_id=pin.pin_id)
        assert err.value.detail == "research_anchor_in_use"
    assert edit(s, v, kind="remove", pin_id=c.pin_id).findings == s.findings
    with pytest.raises(ValidationError):
        TopicState.model_validate({**s.model_dump(mode="json"), "pins": [s.pins[0]]})
