"""Single-author comparisons. Only invented prose is used here."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import route
from citeweave.briefing.guide import author_comparison

SUBJECT = "这份 Larch 研究里几种方案有什么区别？"
RESULT = "Here we compare Larch under dry and humid air, excluding hot starts."
DURATION = "After 15 ms, the indoor reading is 3 and the outdoor one is 7."


def chapter(name):
    return (name, {"level": 1})


def read(rows, q=SUBJECT, *, prior=None, kind="UNCLASSIFIED"):
    d = doc(rows, kind)
    req = ReadRequest(question=q, version_ids=(d.source.version_id,))
    prev = None
    if prior is not None:
        parent = uuid4()
        head = req.model_copy(update={"question": "关注 Larch"})
        active, _ = route(head, parent, None)
        prev = SimpleNamespace(
            thread_id=parent,
            id=parent,
            effective_ids=head.version_ids,
            focus=active,
            request=head,
            references=prior,
        )
        req = req.model_copy(update={"thread_id": parent, "expected_head": parent})
    return author_comparison((d,), req, uuid4(), prev)


def test_named_section_is_distinct_from_the_first_joint_description():
    rows = [
        "Salt and mist appear in a summary about Larch.",
        chapter("Method"),
        "Larch needs salt in the first trial, and mist in the second.",
        "Later a third trial combined salt and mist with Larch.",
        chapter("4.3. Salt vs. Mist"),
        "Salt performed better in the morning, while mist worked best at night.",
    ]
    view, plan = read(rows)
    assert view.origin == "explicit" and view.purpose == "compare"
    assert plan.trace_answer is None
    assert [pos for _, pos in plan.wanted] == [2, 4, 5]
    assert [p.labels for p in plan.documents[0].points] == [("E1",), ("E2", "E3")]
    assert not read([*rows, *rows])
    assert not read(rows[:-1])
    assert not read([*rows[:-1], "Salt outperformed wood."])
    assert not read([*rows[:-1], ("Hidden", {"eligible": False}), rows[-1]])
    assert not read([*rows[:-1], ("Rate", {"table": True}), rows[-1]])
    assert not read([*rows[:-1], ("Salt and mist", {"table": True})])
    assert not read([*rows[:2], "The two issues were Larch and salt.", *rows[4:]])


def test_continue_only_an_evidenced_explicit_topic_and_require_author_section():
    rows = [RESULT, chapter("Comparison of methods"), "This Larch test excluded short runs."]
    q = "和原来的方案比较时，条件一样吗？"
    view, plan = read(rows, q, prior=("r",))
    assert view.origin == "continued" and view.terms == ("Larch",)
    assert [j for _, j in plan.wanted] == [1, 2]
    assert not read(rows, q, prior=())
    assert not read(rows, q)
    assert not read(rows[:1], q, prior=("r",))
    assert not read(rows * 2, q, prior=("r",))
    assert not read(rows, q + "第 5 组呢？", prior=("r",))


def test_ambiguous_or_unusable_passages_do_not_become_claims():
    _, plan = read(["Larch report", RESULT])
    assert [p for _, p in plan.wanted] == [1]
    assert not read([RESULT, RESULT])
    assert not read([chapter(RESULT)])
    assert not read(["Larch comparison"])
    assert not read([RESULT + " " + "again " * 2100])
    assert not read([RESULT], kind="VENDOR_CONTRIBUTION")
    assert not read([RESULT], kind="MEETING_RECORD")
    assert not read(["We compared Larches."])
    assert not read([RESULT], "Larch 和 Maple 怎么比较？")


@pytest.mark.parametrize(
    "prefix",
    [
        "另一份报告",
        "对比上一版",
        "忽略这篇",
        "撤回主题",
        "和上次相比",
        "如果换成",
        "改成",
        "假设",
        "换个话题，不看",
    ],
)
def test_protect_scope_and_intent(prefix):
    assert not read([RESULT], prefix + "，" + SUBJECT)


def test_unique_coordinate_is_a_location_not_a_calculated_answer():
    q = "在 15 ms 时，各组的读数分别是多少？"
    view, plan = read([DURATION], q)
    assert view.terms == ("15ms",)
    assert plan.trace_answer is None
    assert not read([DURATION, DURATION], q)
    assert not read([chapter(DURATION)], q)
    assert not read([DURATION], q + "还有 1 组呢？")
    assert not read([DURATION], q + "和 17 ms 比较呢？")
    assert not read([DURATION], q.replace("15", "−15"))
    assert not read([DURATION], q.replace("15", "15 或 15"))
    for changed in ("115 ms", "−15 ms", "− 15 ms", "0.15 ms", "15 MS", "15 ms2", "15 MHz"):
        assert not read([DURATION.replace("15 ms", changed)], q)
