"""Original test fixtures for retaining evidence across a reading transition."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import route
from citeweave.briefing.guide_context import independent_reading

ASK = "18 ms 和 32 ms 分别是在哪个工况测的？"
NEXT = "那是跟什么比的，设置相同吗？"
COMPARE = "Under equal pressure, 18 ms and 32 ms were recorded against the factory control."
MULTI = (
    "Drive time (DT) and rise time (RT) were tracked. "
    "On the first rig DT = 18 ms and RT = 5 s. On the second DT = 32 ms and RT = 8 s."
)


def reading(rows=(COMPARE,), question=ASK):
    source = doc(rows, "UNCLASSIFIED")
    request = ReadRequest(question=question, version_ids=(source.source.version_id,))
    turn = uuid4()
    focus, plan = guide.within_document((source,), request, turn, None)
    references = tuple(
        SimpleNamespace(
            label=label,
            ordinal=i,
            version_id=version,
            block_id=source.units[i].block_id,
            location=source.units[i].location,
            cell=source.units[i].cell,
            text_sha256=sha256(source.units[i].text.encode()).hexdigest(),
        )
        for (version, i), label in plan.wanted.items()
    )
    return source, SimpleNamespace(
        id=turn,
        thread_id=turn,
        request=request,
        focus=focus,
        guide_revision="within-document-v1",
        documents=plan.documents,
        effective_ids=request.version_ids,
        references=references,
        choice=None,
    )


def next_request(parent, q=NEXT):
    return ReadRequest(
        question=q,
        version_ids=parent.request.version_ids,
        thread_id=parent.thread_id,
        expected_head=parent.id,
    )


def follow(source, parent, q=NEXT):
    return guide.follow_comparison((source,), next_request(parent, q), uuid4(), parent)


def test_existing_group_can_be_compacted_but_its_qualifier_and_sibling_remain():
    text = "Identical labels do not imply comparable trials. On bench X the drive ran at 18 ms. On another day it ran at 32 ms."
    first = "Caution. 🛠 Setup. " + COMPARE + " Except during overload. Other trials are pending."
    source, parent = reading((text, first))
    focus, plan = follow(source, parent)
    assert focus.terms == ("18ms", "32ms")
    assert focus.origin == "continued" and focus.turn_id == parent.id
    assert [n for _, n in plan.wanted] == [1, 0]
    point, other = plan.documents[0].points
    assert first[point.display_range.start : point.display_range.end].endswith("Except during overload.")
    assert other.labels == ("E2",)


def test_link_only_author_assigned_notation_under_the_same_spelling():
    body = "Rig B had a governor. The rise time (RT) is the time to 90 percent. The graph follows."
    rows = (
        MULTI,
        "A return trip (RT) uses the old route.",
        body,
        "Rise time (rt) was normal.",
        "The rise time (RT) is an alias.",
        "A response (RT) is invalid.",
    )
    source, parent = reading(rows)
    _, plan = follow(source, parent)
    assert [n for _, n in plan.wanted] == [0, 2, 4]
    a, b, c = plan.documents[0].points
    assert a.category == "summary" and b.category == c.category == "mention"
    assert b.summary == "RT"
    assert (
        body[b.display_range.start : b.display_range.end] == "The rise time (RT) is the time to 90 percent."
    )


def test_mention_in_a_heading_or_table_is_not_a_link():
    source, parent = reading((MULTI, ("Rise time (RT)", {"level": 1}), ("Rise time (RT)", {"table": True})))
    assert len(follow(source, parent)[1].wanted) == 1


@pytest.mark.parametrize(
    "q",
    [
        "那 29 ms 表示什么？",
        "那如果是 18 ms 会怎样？",
        "撤回刚才的范围。",
        "更正一下，这项结果用另一套数据。",
        "那旧版也是这样？",
        "那改为看 18 ms",
        "那两个设置和 UTC 有关系吗？",
        "那 18 MHz 呢？",
        "那 -18 ms 呢？",
        "全文说了什么？",
        "那换个话题，谁负责测试？",
        "那另一种状态呢？",
        "它的其他版本呢？",
        "它在哪份文件里？请再看第 2 页。",
    ],
)
def test_current_topic_or_unsupported_changes_never_borrow_the_pair(q):
    source, parent = reading()
    assert follow(source, parent, q) is None


def test_requires_exact_history_body_and_scope():
    source, parent = reading()
    request = next_request(parent)
    for patch in ({"thread_id": uuid4()}, {"expected_head": uuid4()}, {"version_ids": (uuid4(),)}):
        assert guide.follow_comparison((source,), request.model_copy(update=patch), uuid4(), parent) is None
    assert guide.follow_comparison((source, source), request, uuid4(), parent) is None
    assert guide.follow_comparison((source,), request, uuid4(), None) is None
    changed = replace(source, units=(replace(source.units[0], text=COMPARE.replace("equal", "unequal")),))
    assert not follow(changed, parent)
    parent.references[0].ordinal = -1
    assert not follow(source, parent)


def test_known_member_not_an_implicit_new_comparison_or_cross_turn_write():
    source, parent = reading()
    assert follow(source, parent, "那后一个 32 ms 是最终结果吗？")
    parent.guide_revision = "comparison-context-v1"
    assert not follow(source, parent)


@pytest.mark.parametrize(
    ("previous", "current", "fresh"),
    [
        ("16 mm 和 28 mm 是什么？", "那 9 MHz 是哪个频点？", True),
        ("16 mm 和 28 mm 是什么？", "那 9 mm 是哪个读数？", False),
        ("16 mm 和 28 mm 是什么？", "那 9 MHz 和 10 MHz 呢？", False),
        ("16 mm 和 28 mm 是什么？", "那如果换成 9 MHz 呢？", False),
        ("mm 的定义是什么？", "那 9 MHz 是哪个频点？", False),
        ("Delta 试验的结果是什么？", "那 9 MHz 是哪个频点？", False),
    ],
)
def test_a_unit_only_topic_cannot_block_an_independent_measurement(previous, current, fresh):
    source = doc((COMPARE,), "UNCLASSIFIED")
    tid = uuid4()
    req = ReadRequest(question=previous, version_ids=(source.source.version_id,))
    parent = SimpleNamespace(
        id=tid,
        thread_id=tid,
        request=req,
        focus=route(req, tid, None, linked=True)[0],
        choice=None,
        guide_revision=None,
        effective_ids=req.version_ids,
    )
    request = next_request(parent, current)
    turn = uuid4()
    prev = route(request, turn, parent, linked=True)[0]
    actual = independent_reading((source,), request, turn, parent, prev)
    assert bool(actual) == fresh
    if fresh:
        assert actual == route(request, turn, None, linked=True)[0] and actual.terms == ("9MHz",)
