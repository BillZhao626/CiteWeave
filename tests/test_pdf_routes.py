"""Navigation quality and source boundaries. No third-party text."""

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from citeweave.briefing.pdf_leads import locations
from citeweave.briefing.research_contract import PageLead, PdfArea


def _rows(*pages):
    return [
        dict(text=s, boxes=[dict(page_index=i, top=j / 10, bottom=j / 10 + 0.04)])
        for i, lines in enumerate(pages)
        for j, s in enumerate(lines)
    ]


def test_label_is_a_locator_with_immutable_digits_not_a_title():
    rows = _rows(["Table 10. Range"], ["Fig. 1 is missing"], ["Table 1.1 values"], ["Table 1. Current"])
    (lead,) = locations("表 1 里是什么？", rows, 4)
    assert lead.model_dump() == dict(page=4, y=200, terms=(), label="表1")
    assert [x.page for x in locations("图 1 是什么？", rows, 4)] == [2]
    assert [x.page for x in locations("表1.1的读数？", rows, 4)][0] == 3
    assert locations("图 8", _rows(["config8", "stable8"]), 1) == ()
    assert locations("表 8", _rows(["config8", "stable8"]), 1) == ()
    with pytest.raises(ValidationError):
        PdfArea.model_validate(lead.model_dump())


def test_rank_coverage_before_locality_then_frequency_and_page():
    rows = _rows(
        ["loss loss loss"],
        ["loss", "Table 7"],
        ["loss", "noise"],
        ["noise loss", "Fig. 7."],
        ["loss"],
        ["loss", "unrelated material", "Table 4."],
    )
    leads = locations("noise 和 loss 哪个变了？", rows, 6)
    assert [v.page for v in leads] == [4, 3, 2]
    assert leads[0].label == "图7"
    assert leads[0].terms == ("noise", "loss")
    # Both lines have one hit, but "noise" appears on only two pages.
    assert leads[1].terms == ("noise",) and leads[1].y == 1200
    assert [v.page for v in locations("loss", rows, 6)] == [2, 4, 1]
    assert [v.page for v in locations("表4里的 noise 和 loss", rows, 6)][0] == 6
    assert [v.page for v in locations("图 7 与表 7", rows, 6)] == [2, 4]


def test_no_inferred_query_no_merged_text_no_cross_page_credit():
    rows = _rows(["Table 3"], ["snap", "shot"], ["Shot in a note"])
    assert locations("看起来怎么样？", rows, 3) == ()
    assert not locations("snapshot", rows, 3)
    assert not locations("看图1", rows, 3)
    assert not locations("看图10", rows, 3)
    hits = locations("shot", rows, 3)
    assert [x.page for x in hits] == [2, 3]
    assert all(v.label is None and v.terms == ("shot",) for v in hits)
    assert hits[0].y == 1200
    assert not locations("redo", rows, 3)


def test_scroll_target_uses_only_a_matched_line_and_visible_query_fragments():
    rows = _rows(["Table 6", "voltage at rest 302 mV", "under stress 188 mV", "value"])
    (v,) = locations("voltage 和 mV", rows, 1)
    assert v.y == 1200 and v.terms == ("voltage", "mV") and v.label == "表6"
    assert "302" not in v.model_dump_json()
    assert [z.terms for z in locations("voltage Voltage VOLTAGE", rows, 1)] == [("voltage",)]
    assert not locations("aa bb cc dd ee voltage", rows, 1)
    assert not locations("too" + "x" * 40, _rows(["too" + "x" * 40]), 1)


@pytest.mark.parametrize("coords", [{"page_index": 1}, {"bottom": 1.1}, {"top": 0.1}, {"top": -1}])
def test_unknown_page_and_invalid_ordinate_fail_closed(coords):
    rows = _rows(["gain"])
    rows[0]["boxes"][0].update(coords)
    with pytest.raises(HTTPException):
        locations("gain", rows, 1)


@pytest.mark.parametrize(
    "field,value", [("page", 0), ("y", 10001), ("label", "Table 7"), ("terms", ("private reply",))]
)
def test_no_unbounded_or_narrative_payload(field, value):
    body = dict(page=1, y=200, terms=(), label="表7")
    with pytest.raises(ValidationError):
        PageLead(**{**body, field: value})
