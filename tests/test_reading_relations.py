"""An old response is stable even if a new question uses a better selector."""

from dataclasses import replace

import pytest

from citeweave.briefing.guide_minutes import minutes
from citeweave.briefing.guide_origins import submissions
from citeweave.briefing.guide_relations import meeting_request, section_observation
from citeweave.briefing.guide_units import Paragraph


def para(i, text, section=4, heading=False):
    return Paragraph((i,), text, heading, section)


@pytest.mark.parametrize(
    "text",
    [
        "Ria: The sensor needs to acknowledge every transfer.",
        "Ria: The software requests an update to the document.",
        "Ria: The receiver should advance to the next stage.",
        "Ria: Please do not circulate the draft.",
        "Pat: Please give feedback. The agreement refers to another document.",
        "Ria: The authors have already completed their action item.",
        "Pat: Can we update the slides?",
        "Ria: Action item: None.",
        "李：系统需要提交请求。",
        "李：请勿把修改稿发给参会者。",
        "李：已取消，请不再征求对报告的反馈。",
    ],
)
def test_modal_verb_or_closed_work_is_not_an_assignment(text):
    assert not meeting_request(text)


@pytest.mark.parametrize(
    "text",
    [
        "Ria: Please circulate the report.",
        "Pat: It would be good to have a clarification in the minutes.",
        "Action item: Eric to review the findings.",
        "Ria: The chair can move it forward after approval.",
        "李：请在下一版文稿中补充适用条件。",
    ],
)
def test_proposed_follow_up_is_identifiable_in_its_own_sentence(text):
    assert meeting_request(text)


def test_speaker_turn_binds_the_object_to_the_action_and_replays_prior_selection():
    rows = (
        para(1, "Agenda item: Gateways"),
        para(2, "Amy: The switch needs to pass requests to the device."),
        para(3, "Pat: Please ask the authors for more comments"),
        para(4, "in the draft."),
        para(5, "Alex: Which version?"),
    )
    options = dict(overview=False, compare=False, linked=True)
    legacy = minutes((rows,), "会后有哪些跟进？", **options, resolve_relations=False)
    current = minutes((rows,), "会后有哪些跟进？", **options)
    # The old short-turn shortcut returned the whole agenda including the modal.
    assert legacy.groups[0][-1].members == (2, 3, 4, 5)
    assert current.groups[0][-1].members == (3, 4)
    assert not minutes((rows[:2],), "会后有哪些跟进？", **options)
    swapped = (*rows[:3], para(4, "Alex: In my draft."))
    # The first speaker has already requested comments from the authors.
    same_speaker = minutes((swapped,), "会后有哪些跟进？", **options)
    assert same_speaker.groups[0][-1].members == (3,)
    incomplete = (*rows[:2], para(3, "Pat: Please add more comments"), swapped[-1])
    assert not minutes((incomplete,), "会后有哪些跟进？", **options)


HEADER = para(4, "Sampling window", heading=True)
PROPOSAL = para(13, "Proposal 8: For outdoor concerts the sampling window is 150 ms.")
BASIS = para(8, "We find that a sampling window of 150 ms is suitable for outdoor concerts.")
SELECTION = (HEADER, BASIS, PROPOSAL)


def test_distinct_source_ranges_inside_one_section_remain_separate():
    assert section_observation(PROPOSAL, SELECTION) == (HEADER, BASIS)
    assert not section_observation(PROPOSAL, (*SELECTION, replace(BASIS, at=(9,))))
    assert not section_observation(PROPOSAL, (replace(HEADER, heading=False), BASIS, PROPOSAL))
    assert not section_observation(PROPOSAL, (HEADER, replace(BASIS, section=2), PROPOSAL))
    assert not section_observation(PROPOSAL, (HEADER, replace(BASIS, at=(14,)), PROPOSAL))


@pytest.mark.parametrize(
    "text",
    [
        "We find that a sampling window of 150 s is suitable for outdoor concerts.",
        "We find that a sampling window of 150 ms is not suitable for outdoor concerts.",
        "We believe a sampling window of 150 ms would suffice if outdoor concerts end early.",
        "We believe a sampling window of 150 ms is sufficient for recorded interviews.",
        "We find that a sampling window of 1500 ms is suitable for outdoor concerts.",
        "We believe the playback window of 150 ms is right for outdoor concerts.",
        "We find that the sampling window of 150 ms is unsuitable for outdoor concerts.",
        "We find a sampling window of 150 ms works for indoor concerts. Outdoor concerts were different.",
        "We find the sampling window of 150 ms inadequate for outdoor concerts.",
        "We find a sampling window of 150 ms fails, but a retry is sufficient for outdoor concerts.",
        "We find that a sampling window of 150 ms is adequate for outdoor concerts if the sky is clear.",
    ],
)
def test_unrelated_values_and_rejecting_statements_are_not_explanations(text):
    assert section_observation(PROPOSAL, (HEADER, replace(BASIS, text=text), PROPOSAL)) is None


def test_no_first_hit_bias_in_a_two_proposal_follow_up():
    rows = (
        para(0, "Source: Field team"),
        para(1, "Title: Sound recording"),
        para(2, "Document for: Discussion"),
        *SELECTION[:2],
        para(10, "Proposal 1: We propose two crews so that both entrances are covered."),
        PROPOSAL,
    )
    q = dict(overview=False, compare=False, why=True, status=False, previous=(((10,), (13,)),))
    before = submissions((rows,), "为什么？", (), **q, resolve_relations=False)
    after = submissions((rows,), "为什么？", (), **q)
    assert [p.members for p in before.groups[0]] == [(0,), (10,)]
    assert [p.members for p in after.groups[0]] == [(0,), (10,), (13,), (4,), (8,)]
    filtered = submissions((rows,), "为什么要选 sampling？", ("sampling",), **q)
    assert [p.members for p in filtered.groups[0]] == [(0,), (13,), (4,), (8,)]
    assert not submissions((rows,), "为什么选择 Harbor？", ("Harbor",), **q)
