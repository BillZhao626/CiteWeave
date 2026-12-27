"""Guard explicit requests for recommendations in a selected, signed set."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_reading_submissions import paper

from citeweave.briefing.choice import resolve_choice
from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import route
from citeweave.briefing.proposal_query import proposal_subject
from citeweave.briefing.revisit import review
from citeweave.briefing.submissions import build_submissions, proposal_claims, proposal_plan, short_topic


def run(docs, question, *, prior=None, enabled=True, aliases=None):
    request = ReadRequest(version_ids=tuple(d.source.version_id for d in docs), question=question)
    turn = uuid4()
    options = resolve_choice(
        tuple(d.source for d in docs),
        request,
        turn,
        prior,
        publisher_aliases={},
        explicit_proposals=enabled,
        continue_attribute=enabled and bool(short_topic(request, prior, aliases or {})),
    )
    if options.issue:
        return options, None
    query = options.request
    focus, _ = route(query, turn, prior, linked=True)
    selected = tuple(d for d in docs if d.source.version_id in query.version_ids)
    resolved = proposal_plan(
        selected,
        query,
        turn,
        prior,
        focus,
        aliases or {},
        explicit_proposals=enabled,
        original_request=request,
    )
    if not resolved:
        return options, None
    focus, plan = resolved
    assert build_submissions(selected, focus, retain_empty=not any(d.points for d in plan.documents)) == plan
    current = SimpleNamespace(
        revision="document-brief-1",
        request=request,
        id=turn,
        thread_id=turn,
        focus=focus,
        choice=options.choice,
        effective_ids=query.version_ids,
        plan=plan,
        documents=plan.documents,
        references=(),
    )
    current.claims = proposal_claims(current)
    return options, current


@pytest.fixture
def authors():
    one = paper(
        "Proposal: Use PK7 near the north gate.",
        "Proposal: Measure the latency of a different unit.",
        "Observation: PK7 latency is an open question.",
        "建议：夜间接驳只在周末加开两班。",
        "建议：记录耗材费用，附上收据。",
        author="Moor",
    )
    two = paper(
        "Observation: Use PK7 if latency permits.",
        "Proposal: Observe PK7 in the field.",
        "建议：夜间接驳按预约人数发车。",
        "建议：统一记录费用，分期报销。",
        author="Linden",
    )
    return one, two


@pytest.mark.parametrize(
    ("q", "terms"),
    [
        ("各方对于夜间接驳提出了哪些建议？", ("夜间接驳",)),
        ("针对 PK7 的时延有何提议？", ("PK7", "时延")),
        ("三家关于 AB-CD2 交接时间分别给出了什么提案？", ("AB-CD2", "交接时间")),
        ("两家对高峰费用分别有什么建议？", ("高峰费用",)),
        ("请问各方对 U-1 有什么建议？", ("U-1",)),
    ],
)
def test_literal_slot(q, terms):
    assert proposal_subject(q) == terms


@pytest.mark.parametrize(
    "q",
    [
        "对哪家有什么建议？",
        "对于取消接驳有什么建议？",
        "各方都有什么建议？",
        "关于周末有什么结论？",
        "对 PK7 和 LY6 提了什么建议？",
        "只查“接驳”",
        "对 PK7 3.5 ms 有什么建议？",
        "对除了接驳以外的项目有什么建议？",
        "对接驳有什么建议？后来通过了吗？",
        "关于怎么通知他们有什么建议？",
    ],
)
def test_unsupported_forms_do_not_activate_specific_comparison(q):
    assert not proposal_subject(q)


def test_no_cross_statement_or_observation_fallback_and_no_fabricated_source(authors):
    q = "双方针对 PK7 的时延各自有什么建议？"
    assert run(authors, q, enabled=False)[1] is None
    _, result = run(authors, q)
    assert [f.name for f in result.focus.facets] == ["PK7", "时延"]
    assert result.plan.suggestions == ()
    assert "全部" in result.plan.guidance
    assert len(result.plan.wanted) == 2 and all(pos == 0 for _, pos in result.plan.wanted)
    assert len(result.claims) == 2 and all(not c.quotes for c in result.claims)
    assert all(not d.points and d.source.identity and not d.source.matched for d in result.documents)
    ask = result.request.model_copy(
        update={"thread_id": result.id, "expected_head": result.id, "question": "可以看原文吗？"}
    )
    res = review(ask, uuid4(), result)
    assert res and "没有可直接引用的建议" in res.issue


def test_whole_necessary_phrase_and_aliases(authors):
    _, answer = run(authors, "各方对夜间接驳有哪些建议？")
    assert [d.source.matched for d in answer.documents] == [1, 1]
    _, limits = run(authors, "两家对耗材费用有什么建议？")
    assert [d.source.matched for d in limits.documents] == [1, 0]
    assert limits.focus.terms == ("耗材费用",)
    _, aliases = run(authors, "两家对夜班交通分别提了什么建议？", aliases={"夜班交通": ("夜间接驳",)})
    assert aliases.focus.terms == ("夜班交通", "夜间接驳")
    assert aliases.plan.documents == answer.plan.documents
    _, no = run(authors, "两家对站台费用有什么建议？")
    assert all(not d.points for d in no.documents)


def test_clear_pair_retains_two_names_but_not_identity_collisions(authors):
    third = paper("Proposal: Evaluate PK7 near the bridge.", author="Orchid")
    q = "Moor 和 Linden 对 PK7 有什么建议？"
    assert run((*authors, third), q, enabled=False)[0].issue
    scope, hit = run((*authors, third), q)
    assert len(scope.request.version_ids) == 2
    assert [x.source.publisher for x in hit.documents] == ["Moor", "Linden"]
    ambiguous = paper("Proposal: Use PK7 in summer.", author="Moor")
    assert run((*authors, ambiguous), q)[0].issue
    assert run((*authors, third), "Moor 和 Linden 和 Birch 对 PK7 有什么建议？")[0].issue
    alternate = replace(authors[0], source=authors[0].source.model_copy(update={"publisher": "Other"}))
    assert not run((alternate, authors[1]), "双方对 PK7 有何建议？")[1]


def test_specific_new_topic_is_not_a_modifier_of_last_identifier(authors):
    _, initial = run(authors, "两家对 PK7 有何建议？")
    _, more = run(authors, "两家对夜间接驳分别有什么建议？", prior=initial)
    assert more.focus.topic == "夜间接驳"
    assert more.focus.origin == "explicit" and more.focus.turn_id == more.id
    assert [d.source.matched for d in more.documents] == [1, 1]


@pytest.mark.parametrize("prefix", ["双方", "请问双方", "请问这两家", "那两家厂商", "2家", "二家公司"])
def test_count_can_keep_a_pair_but_never_pick_one(authors, prefix):
    papers = (*authors, paper("建议：夜间接驳用校车。", author="Orchid"))
    q = f"{prefix}对夜间接驳有哪些建议？"
    scope, unresolved = run(papers, q)
    assert scope.issue and scope.choice.state == "unclear" and unresolved is None
    _, named = run(papers, "Moor 和 Linden 对 PK7 有什么建议？")
    kept, answer = run(papers, q, prior=named)
    assert kept.choice.state == "continued" and kept.choice.turn_id == named.id
    assert answer.effective_ids == named.effective_ids
    assert answer.focus.terms == ("夜间接驳",)
    assert [d.source.publisher for d in answer.documents] == ["Moor", "Linden"]
    # Same number of files but a different version cannot revive the pair.
    changed = (*authors, paper("建议：夜间接驳改用小巴。", author="Elm"))
    assert run(changed, q, prior=named)[0].issue
    assert run(papers, "请问三家对夜间接驳有什么建议？", prior=named)[0].issue
    assert run(authors, q)[1].effective_ids == named.effective_ids


def test_conflicting_count_and_duplicate_publisher_fail_closed(authors):
    papers = (*authors, paper("建议：夜间接驳用校车。", author="Orchid"))
    assert run(papers, "Moor 和 Linden 三家对夜间接驳有什么建议？")[0].issue
    assert run(papers, "Moor 和 Linden 双方对夜间接驳有什么建议？")[1].effective_ids == tuple(
        d.source.version_id for d in authors
    )
    assert run(authors, "请问三家对夜间接驳有什么建议？")[0].issue
    repeated = (*authors, paper("建议：夜间接驳用校车。", author="MOOR"))
    assert run(repeated, "三家对夜间接驳有哪些建议？")[0].issue
    for name in ("三家", "各方", "几家公司"):
        _, accept = run(papers, f"{name}对夜间接驳有哪些建议？")
        assert len(accept.effective_ids) == 3
    assert not run(papers, "请问双方对夜间接驳有哪些建议？", enabled=False)[0].issue


def test_an_alias_does_not_create_an_extra_name(authors):
    request = ReadRequest(
        version_ids=tuple(d.source.version_id for d in authors),
        question="Moor 和 木栈 双方对夜间接驳有什么建议？",
    )
    result = resolve_choice(
        tuple(d.source for d in authors),
        request,
        uuid4(),
        None,
        publisher_aliases={"木栈": "Moor"},
        explicit_proposals=True,
    )
    assert result.issue and result.choice.state == "unclear"


def test_unchanged_ordinary_and_single_source(authors):
    q = "各方对费用分别有什么建议？"
    off = run(authors, q, enabled=False)[1]
    on = run(authors, q)[1]
    assert off.plan == on.plan and off.focus.facets == on.focus.facets
    assert not run(authors[:1], "对 PK7 的时延有什么建议？")[1]
    assert not run(authors, "对接驳的建议采纳了吗？")[1]
