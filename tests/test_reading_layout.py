"""Independent layout, grounding and topic controls for ordinary reading."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_reading_desk import doc

from citeweave.briefing.compose import compose
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import route
from citeweave.briefing.layout import page_titles
from citeweave.briefing.passages import bind_question
from citeweave.briefing.sources import page_coordinates
from citeweave.document_profiles import content_hash
from citeweave.evidence import Box


def blocks():
    items = []
    for j, name in enumerate(("山谷大厅", "海岸大厅")):
        for s, y, h in [
            (name, 0.08, 0.035),
            ("本期修订登记要求。", 0.18, 0.016),
            ("凭入场券参观。", 0.2, 0.016),
        ]:
            items.append(
                {
                    "text": s,
                    "locator_kind": "pdf_bbox",
                    "boxes": [dict(page_index=j, top=y, left=0.01, right=0.8, bottom=y + h)],
                }
            )
    return items


def test_only_a_complete_prominent_page_pattern_yields_an_outline():
    assert page_titles(blocks()) == {0, 3}
    assert not page_titles(blocks()[:3])
    for index, prop, val in [
        (1, "top", 0.081),
        (5, "bottom", 0.235),
        (4, "page_index", 0),
        (3, "bottom", 0.111),
    ]:
        sample = blocks()
        sample[index]["boxes"][0][prop] = val
        assert not page_titles(sample)
    sample = blocks()
    sample[0]["text"] = "阅读指南 · 01"
    sample[3]["text"] = "阅读指南 · 02"
    assert not page_titles(sample)
    sample = blocks()
    sample[3]["boxes"].append(sample[4]["boxes"][0])
    assert not page_titles(sample)


def test_original_position_must_match_canonical_before_highlighting():
    box = Box(page_index=2, top=0.1, left=0.1, right=0.4, bottom=0.3)
    u = SimpleNamespace(position_hash=content_hash([box.model_dump(mode="json")]))
    d = SimpleNamespace(source=SimpleNamespace(format="PDF", source_sha256="a"), units=[u])
    ref = SimpleNamespace(block_id="1", ordinal=0)
    block = SimpleNamespace(
        locator_kind="pdf_bbox", block_id="1", source_sha256="a", char_boxes=(box,), boxes=()
    )
    assert page_coordinates(d, ref, block) == (box,)
    block.char_boxes = (box.model_copy(update={"page_index": 3}),)
    with pytest.raises(HTTPException):
        page_coordinates(d, ref, block)


def illustrated():
    return doc(
        [
            ("北岸大厅 / 借用安排", {"level": 1}),
            "北岸大厅的展架借用期为 12 天。",
            "海报最多可以保留 3 天。",
            "参观者访问须知以现场公告为准。",
            ("南岸大厅 / 借用安排", {"level": 1}),
            "南岸大厅的展架每次可以使用 2 天。",
            "海报可在现场保留 14 天。",
        ],
        kind="UNCLASSIFIED",
    )


def find(d, q, prior=None):
    req = ReadRequest(question=q, version_ids=(d.source.version_id,))
    key = uuid4()
    initial, issue = route(req, key, prior)
    f, msg = bind_question((d,), req, key, initial, issue, active=prior)
    value = SimpleNamespace(focus=f, request=req, id=key, effective_ids=req.version_ids)
    plan = compose((d,), f, msg, question=q)
    actual = [k[1] for k in plan.wanted]
    return value, actual, plan.guidance


def test_heading_and_requested_aspects_remain_independent_on_return():
    d = illustrated()
    prior, rows, _ = find(d, "北岸大厅的海报和展架分别能用多久？")
    assert rows == [0, 2, 1]
    assert prior.focus.aspects == ("海报", "展架")
    now, rows, _ = find(d, "那展架呢？", prior)
    assert now.focus.origin == "continued" and rows == [0, 1]
    current, rows, _ = find(d, "改看南岸大厅的展架和海报，各能用多久？", now)
    assert rows == [4, 5, 6]
    _, rows, _ = find(d, "回到北岸，海报能用多久？", current)
    assert rows == [0, 2]
    _, rows, msg = find(d, "北岸大厅的海报和投影仪分别能用多久？", prior)
    assert rows == [0, 2] and "投影仪" in msg
    _, rows, _ = find(d, "再与另一份资料比较，北岸大厅的政策有何区别？", prior)
    assert not rows


def test_an_ambiguous_or_unrelated_name_is_not_a_continuation():
    from citeweave.briefing.subjects import named_lookup

    d = illustrated()
    current, _, _ = find(d, "南岸大厅的海报能保留多久？")
    for q in ["大厅的展架和海报分别能用多久？", "北岸大厅和南岸大厅分别能用多久？", "换个话题，海报呢？"]:
        assert named_lookup(d, q, uuid4(), "duration", current) is None
    assert named_lookup(illustrated(), "那海报呢？", uuid4(), "duration", current) is None
    cleared, _, _ = find(d, "撤回主题，概括全文。", current)
    assert named_lookup(d, "那海报呢？", uuid4(), "duration", cleared) is None
