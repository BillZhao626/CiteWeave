"""Small original authored examples. Exercise routes, not held-out documents."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_desk import doc

from citeweave.briefing import guide
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.guide_papers import study
from citeweave.briefing.guide_procedures import procedure
from citeweave.briefing.guide_records import records
from citeweave.briefing.guide_units import paragraphs


def chapter(s):
    return (s, {"level": 1})


def text(*items):
    return paragraphs(doc(items, "UNCLASSIFIED"))


SCOPE = (
    "A Pine sensor for Roadway",
    "This study presents a Pine sensor for Roadway. The proposed design employs a local clock and thus reduces latency. "
    "The results show that it recorded ten short events.",
    chapter("Conclusions"),
)
COMPARISON = "Compared with the previous design, our device reduces latency by 13%."


def run(d, q, prior=None, enabled=True, **kwargs):
    request = ReadRequest(
        question=q,
        version_ids=(d.source.version_id,),
        thread_id=prior.thread_id if prior else None,
        expected_head=prior.id if prior else None,
    )
    turn = uuid4()
    answer = guide.build((d,), request, turn, prior, questions=enabled, **kwargs)
    if not answer:
        return None
    f, p = answer
    refs = [SimpleNamespace(label=k, ordinal=i) for (_, i), k in p.wanted.items()]
    return SimpleNamespace(
        focus=f,
        request=request,
        thread_id=request.thread_id or turn,
        id=turn,
        effective_ids=request.version_ids,
        documents=p.documents,
        references=refs,
        title=p.title,
    )


def test_method_changes_to_a_quantity_only_in_the_same_edition():
    d = doc((*SCOPE, COMPARISON), "UNCLASSIFIED")
    q = "Pine 在 Roadway 做了什么研究？"
    assert run(d, q, enabled=False) is None
    first = run(d, q)
    why = run(d, "它如何降低时延？", first)
    how = run(d, "相比以前快了多少？", why)
    assert first.focus.terms == ("Pine", "Roadway")
    assert why.focus.turn_id == first.id and how.focus.turn_id == why.id
    assert {r.ordinal for r in first.references} == {1}
    assert [r.ordinal for r in how.references] == [3] and "13%" in how.title
    for changed in (
        d.source.model_copy(update={"version_id": uuid4()}),
        d.source.model_copy(update={"kind": "MEETING_RECORD"}),
    ):
        assert run(replace(d, source=changed), "相比以前快了多少？", why) is None
    assert run(d, "只看这份，快了多少？", why) is None
    assert run(d, "撤回之前的时延设置。", why) is None
    assert run(d, "怎么降低功耗？", first) is None
    assert run(d, "River 和 Pine 主要研究了什么？") is None
    assert not run(d, "它如何降低时延？")


@pytest.mark.parametrize(
    "finding",
    [
        "Compared with the previous design, our device never reduces latency by 13%.",
        "Compared to the baseline our pipeline reduces latency to 13%.",
        "Compared with the previous design, our device might reduce latency by 13%.",
        "Compared with the previous design, our device reduces latency by up to 13%.",
        "Compared with the previous design, our device reduces latency by 13% to 22%.",
        "Compared with the previous design, our device reduces latency by 13% under dry conditions.",
        "Compared with our method, another device reduces latency by 13%.",
        "Compared with a rack controller, our device reduces latency variance by 13%.",
        "Compared with our proposal, the previous design reduces cost by 13%.",
        "We compare two designs. Our device cuts latency by 13%.",
        "Compared with the previous design, our device cuts latency by 20%. " + COMPARISON,
    ],
)
def test_no_scalar_when_metric_subject_scope_or_direction_can_be_wrong(finding):
    rows = text(*SCOPE, finding)
    result = study(rows, "相差多少？", (), previous="时延如何降低？", previous_names=(), overview=False)
    assert not result
    result = study(rows, "快多少？", (), previous="时延如何降低？", previous_names=(), overview=False)
    assert not result


def test_constraints_of_an_experiment_are_not_authored_disadvantages():
    abstract = "This study proposes a technique for noisy data. The results show that our technique performs better than the previous method."
    setup = "We compare both methods with the iteration count limited to 30."
    caution = "Compared with earlier methods, our approach has no advantage in adverse conditions."

    def select(*extra):
        return study(
            text(abstract, chapter("Results"), setup, *extra),
            "有哪些优势和局限？",
            (),
            previous="研究了什么？",
            previous_names=(),
            overview=False,
        )

    assert not select()
    selected = select(caution)
    assert selected and selected.groups[0][-1].rows[0].text == caution


def notes(
    no,
    revision,
    *,
    team="North",
    event="Festival",
    change="X",
    request="Bo: Please submit an update to the list.",
):
    return text(
        chapter(f"Minutes for {team} at {event} {no}"),
        chapter("1. Topic: Field monitoring"),
        f"Draft: https://example.org/design-{change}/{revision}/",
        "Sol: Will both interfaces be combined?",
        "Lo: No.",
        request,
        chapter("2. Topic: Divergence"),
        "Draft: https://example.org/separate/01/",
        "Mae: The field samples do not agree.",
    )


def test_match_document_identity_on_either_side_and_keep_short_dissent():
    earlier, later = notes(4, "02"), notes(5, "03")
    single = records((earlier,), "这次会议讨论了什么？", previous=())
    assert single and single.groups[0][2].rows[-1].text == "Lo: No."
    for pair in ((earlier, later), (later, earlier)):
        change = records(pair, "和上次对照，哪项有进展？", previous=())
        assert change and "02 变为 03" in change.title
        previous = tuple(tuple(p.members for p in g) for g in change.groups)
        task = records(pair, "接下来该做什么？", previous=previous)
        assert task and task.continued
        assert "Please" in task.groups[pair.index(later)][-1].rows[0].text
        assert not records(pair, "接下来该做什么？", previous=((), ()))
    for bad in (
        notes(5, "02"),
        notes(4, "03"),
        notes(5, "03", event="Other"),
        notes(5, "03", team="West"),
        notes(5, "03", change="Y"),
    ):
        assert not records((earlier, bad), "和上次对照，哪项有进展？", previous=())


def test_withdrawal_or_normative_requirement_is_not_an_action_item():
    early = notes(6, "01")
    old = (((1,),), ((1,),))
    for q in (
        "Alex: Please do not submit this document.",
        "Alex: The cache should hold short objects.",
        "Alex: Please share your comments. The request has been withdrawn.",
    ):
        later = notes(7, "02", request=q)
        assert not records((early, later), "接下来要做什么？", previous=old)


def test_count_rule_and_attendance_requirement_are_different_author_statements():
    rows = text(
        chapter("Council"),
        "**Consensus.** The editors try to agree.",
        "**Calling a vote.** If consensus fails, the majority of votes decides.",
        "**Quorum.** A minimum of 60% must attend. Empty votes count for attendance.",
    )
    first = procedure(rows, "如何做决定？", (), previous=None)
    assert first and first.groups[0][0].members == (1,)
    second = procedure(rows, "表决时怎么算通过？", (), previous="如何做决定？")
    assert second and second.continued and second.groups[0][1].members == (3,)
    assert not procedure(rows[:-1], "投票时的法定人数？", (), previous=None)
    assert not procedure(rows, "另一组 Delta 怎么表决？", ("Delta",), previous=None)


def test_guide_preserves_the_change_and_qualifier_in_each_section():
    rows = text(
        chapter("Major change: adding a public method when no private method exists."),
        "All consumers must be updated.",
        chapter("Minor change: adding private methods when one already exists."),
        "A consumer cannot call them.",
        "Except when an external hook exists.",
    )
    q = "新增方法影响兼容性吗？"
    a = procedure(rows, q, (), previous=None)
    b = procedure(rows, "原来已有私有方法呢？", (), previous=q)
    assert a and a.groups[0][0].members == (0,)
    assert b and b.groups[0][-1].members == (3, 4)
    assert not procedure(rows, "现在没有私有方法呢？", (), previous=q)
    assert not procedure(rows, "原来已有私有参数呢？", (), previous=q)
    assert not procedure(rows, "原来已有私有方法呢？", (), previous=None)
