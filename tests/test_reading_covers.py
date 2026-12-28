"""Authored file-chooser controls. These are not meeting decisions."""

from dataclasses import replace

import pytest
from pydantic import ValidationError
from test_reading_headers import plain

from citeweave.briefing.contract import HeaderCheck, ReadRequest
from citeweave.briefing.covers import inspect_cover
from citeweave.briefing.header_sources import inspect_header

SOURCE = "Source:\tElm House, North Yard"
TITLE = "Title: Draft Report of the Volunteer Council #14b"
FOR = "Document for:\tComment"
FIELDS = [SOURCE, TITLE, "Location: Park", FOR]


def test_original_lines_stay_with_the_version_and_do_not_confirm_a_group():
    one = plain(FIELDS)
    two = plain([TITLE, "Submitted by: North Yard", FOR])
    same_name = two.source.model_copy(update={"filename": one.source.filename, "sequence": 2})
    two = replace(two, source=same_name)
    a, b = inspect_cover(one), inspect_cover(two)
    assert a and b and a.version_id != b.version_id
    assert a.byline.text == SOURCE and b.byline.text == "Submitted by: North Yard"
    assert a.title.location == "para-1" and b.title.location == "para-0"
    assert a.purpose.text == FOR
    assert not inspect_header(one) and not inspect_header(two)
    assert one.source.kind == "UNCLASSIFIED" and not one.source.publisher
    with pytest.raises(ValidationError):
        HeaderCheck.model_validate(a.model_dump())
    with pytest.raises(ValidationError):
        ReadRequest.model_validate(
            {
                "question": "Who submitted this file?",
                "version_ids": [a.version_id],
                "covers": [a.model_dump()],
            }
        )


def test_a_Chinese_opening_after_a_document_number_with_tabs_and_blank_lines():
    rows = ["周会 #7", " ", "\t来源：南河工坊", "用途：交流", "标题：活动室的照明", "展览验收：待议"]
    card = inspect_cover(plain(rows))
    assert card and card.byline.text == rows[2] and card.purpose.location == "para-3"
    assert card.title.text == rows[4]


@pytest.mark.parametrize(
    "rows",
    [
        [SOURCE, TITLE],
        [SOURCE, FOR],
        [TITLE, FOR],
        [TITLE, SOURCE, FOR, "Source: second"],
        [*FIELDS, ("Annex", {"level": 1}), "来源：附带材料"],
        [*FIELDS, "more", *(["other"] * 15), "Submitted by: another"],
        [SOURCE, ("stop", {"boundary": True}), TITLE, FOR],
        [("x", {"eligible": False}), *FIELDS],
        [(SOURCE, {"table": True}), TITLE, FOR],
        [(SOURCE, {"verbatim_only": True}), TITLE, FOR],
        [TITLE, ("section", {"level": 2}), SOURCE, FOR],
        [SOURCE, "Title: hidden\u200b text", FOR],
        ["Source: <bad>", TITLE, FOR],
        ["Source: \u202eABC", TITLE, FOR],
        ["Source: Unknown", TITLE, FOR],
        [TITLE, SOURCE, "Purpose: https://example.org"],
        [TITLE, SOURCE, "Purpose: " + "A" * 280],
        ["Source: contact@example.org", TITLE, FOR],
        [*["No title"] * 12, *FIELDS],
    ],
)
def test_incomplete_unsafe_or_competing_fields_are_omitted(rows):
    assert not inspect_cover(plain(rows))


@pytest.mark.parametrize(
    "updates",
    [
        {"publisher": "Other"},
        {"kind": "MEETING_RECORD"},
        {"format": "PDF"},
        {"format": "XLSX"},
        {"catalogue_status": "APPROVED"},
        {"version_label": "v4"},
    ],
)
def test_never_relabel_catalogued_material_or_other_formats(updates):
    d = plain(FIELDS)
    assert not inspect_cover(replace(d, source=d.source.model_copy(update=updates)))


def covers_request(items, q, **extra):
    from uuid import uuid4

    from citeweave.briefing.guide import cover_list

    ids = tuple(d.source.version_id for d in items)
    return cover_list(items, ReadRequest(question=q, version_ids=ids, **extra), uuid4())


def collection(n):
    return tuple(plain(["Source: Library " + str(i), TITLE, FOR]) for i in range(n))


@pytest.mark.parametrize(
    "count,q",
    [
        (3, "这三份资料都是谁提交的？"),
        (3, "请核对所选文稿的题名和署名。"),
        (4, "这些文档是什么用途？"),
        (4, "这几份材料的署名和用途分别是什么？"),
        (4, "Who submitted these documents?"),
        (3, "List the authors and titles of all selected files."),
    ],
)
def test_inventory_preserves_input_order_and_distinct_locations(count, q):
    items = tuple(reversed(collection(count)))
    found = covers_request(items, q)
    assert found
    focus, plan = found
    assert focus.purpose == "find" and focus.origin == "none" and not focus.terms
    assert len(plan.wanted) == 3 * count
    assert list(plan.wanted) == [(d.source.version_id, i) for d in items for i in range(3)]


@pytest.mark.parametrize(
    "q",
    [
        "两份报告分别是谁写的？",
        "这四份文稿的用途是什么？",
        "这3份材料是不是正式版本？",
        "这三份材料都是草案吗？",
        "这些材料的署名是什么？用了什么实验方法？",
        "第一份的作者和用途是什么？",
        "不要说这些资料是谁提交的。",
        "只看上一份材料的署名",
        "这份报告的作者是谁？",
        "这些文件何时生效？",
        "这些文件的署名相同吗？",
        "Only list the authors of the first three documents",
        "List the titles of these papers and summarize them.",
        "Who submitted the revised files?",
        "What are these documents about?",
    ],
)
def test_do_not_turn_claims_qualifications_or_a_subset_into_an_inventory(q):
    assert covers_request(collection(3), q) is None


def test_never_substitute_another_cover_for_the_missing_one():
    from uuid import uuid4

    from citeweave.briefing.guide import cover_list

    group = collection(4)
    q = "这些资料是谁写的？"
    assert covers_request(group, q)
    assert not covers_request(group[:2], q)
    assert not covers_request((*group[:2], plain([TITLE, FOR])), q)
    assert not covers_request((*group[:2], plain([*FIELDS, "来源：乙"])), q)
    request = ReadRequest(question=q, version_ids=tuple(d.source.version_id for d in group))
    assert not cover_list(group[::-1], request, uuid4())
    assert not cover_list(group, request.model_copy(update={"reply_to": uuid4()}), uuid4())
