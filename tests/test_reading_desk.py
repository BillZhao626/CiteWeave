"""Independently authored, non-provider controls for the document desk."""

from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_office_parsing import archive, docx_parts

from citeweave.briefing.compose import compose
from citeweave.briefing.contract import ReadPoint, ReadRequest, ReadSource, Reference
from citeweave.briefing.extract import select
from citeweave.briefing.focus import route
from citeweave.briefing.numbering import number_map
from citeweave.briefing.review import assess
from citeweave.briefing.sources import Document, ProjectionCache, Unit, window
from citeweave.office_parsing import OfficeLimits, Package


def sample(kind="MEETING_RECORD", publisher=None):
    return ReadSource(
        version_id=uuid4(),
        filename="meeting #777.docx",
        sequence=1,
        source_sha256="a" * 64,
        canonical_sha256="b" * 64,
        kind=kind,
        publisher=publisher,
        version_label="r1",
        catalogue_status="APPROVED",
        format="DOCX",
        blocks=1,
        considered=1,
        sections=0,
        gaps=0,
        matched=0,
        label="",
    )


def doc(rows, kind="MEETING_RECORD", publisher=None):
    units = []
    section = None
    for i, r in enumerate(rows):
        s, props = (r, {}) if type(r) is str else r
        if props.get("level"):
            section = i
        units.append(Unit(i, f"p-{i}", s, f"para-{i}", section=section, **props))
    return Document(sample(kind, publisher), tuple(units))


def ask(q, ds, prior=None):
    return route(ReadRequest(question=q, version_ids=tuple(d.source.version_id for d in ds)), uuid4(), prior)


def test_ambiguous_version_or_incorrect_history_shape_rejected():
    v = uuid4()
    for ids in [[], [v, v], [uuid4() for _ in range(5)]]:
        with pytest.raises(ValidationError):
            ReadRequest(question="比较", version_ids=ids)
    for q in ("", " ", "\x00"):
        with pytest.raises(ValidationError):
            ReadRequest(question=q, version_ids=[v])
    with pytest.raises(ValidationError):
        ReadRequest(question="比较", version_ids=[v], thread_id=uuid4())
    with pytest.raises(ValidationError):
        ReadRequest(question="比较", version_ids=[v], expected_head=uuid4())


def test_document_focus_requires_common_scope_and_respects_change_and_clear():
    left, right = doc([]), doc([])
    before, _ = ask("只看费用", [left])
    prior = SimpleNamespace(
        effective_ids=(left.source.version_id,),
        focus=before,
        request=ReadRequest(question="只看费用", version_ids=[left.source.version_id]),
    )
    after, _ = ask("那两份有什么变化？", [left, right], prior)
    assert after.terms == before.terms and after.origin == "continued" and after.turn_id == before.turn_id
    change, _ = ask("刚才说错了，改看隐私，不看费用。", [left], prior)
    assert change.topic == "隐私" and change.origin == "explicit"
    other, _ = ask("那已经明确了哪些？", [right], prior)
    assert not other.terms and other.origin == "none"
    clear, _ = ask("取消主题限定，概括全文", [left], prior)
    assert clear.origin == "cleared" and not clear.terms
    noop, msg = ask("撤回我的个人设置", [left], prior)
    assert noop.purpose == "clarify" and noop.terms == before.terms and msg


def test_open_condition_cannot_be_lifted_into_a_meeting_decision_or_another_section():
    paper = doc(
        [
            ("Privacy", {"level": 1}),
            "Agreement:",
            "No consensus on the minimum audit duration.",
            ("Privacy testing", {"level": 1}),
            "Decision: We will release all test notes.",
        ]
    )
    f, _ = ask("梳理隐私的结论", [paper])
    result = select(paper, f)
    assert not result.identity and result.label == paper.source.filename
    assert [(p.kind, p.positions()) for p in result.items] == [("open", (0, 1, 2))]
    assert "待定" in result.items[0].qualifiers


def test_formal_paper_and_archive_status_do_not_upgrade_proposals():
    paper = doc(
        [
            "Title: Privacy",
            "Proposal 1: Keep the audit sample for 30 days.",
            "Agreement: The board adopts everything.",
        ],
        "VENDOR_CONTRIBUTION",
        "Author One",
    )
    f, _ = ask("只看隐私", [paper])
    plan = compose((paper,), f, "")
    assert all(p.category != "decision" for d in plan.documents for p in d.points)
    assert "提议" in plan.guidance and [i for _, i in plan.wanted] == [0, 1]


@pytest.mark.parametrize(
    "stop",
    [
        ("Hidden", {"eligible": False, "boundary": True}),
        ("Other topic", {"level": 1}),
        ("Table header", {"table": True}),
        ("Proposal 8: move the store to B.", {}),
        ("R1-1234567 Another submission", {}),
        ("", {}),
    ],
)
def test_qualification_cannot_jump_across_boundaries(stop):
    paper = doc(["Agreement:", stop, "The opposite choice is mandatory."])
    f, _ = ask("哪些已经明确？", [paper])
    assert not select(paper, f).items


def test_full_list_includes_conditions_but_stops_before_a_new_declaration():
    rows = [
        "Meeting report #12",
        "Agreement:",
        "For publication, use the following limits:",
        ("Release records for 5 days.", {"numbering": (7, 0)}),
        ("Exception: public copies are optional.", {"numbering": (7, 1)}),
        ("FFS: special guests.", {"numbering": (7, 0)}),
        ("Input on a different subject.", {"numbering": (8, 0)}),
    ]
    paper = doc(rows)
    f, _ = ask("哪些已经明确，哪些还在讨论？", [paper])
    result = select(paper, f)
    main = next(p for p in result.items if p.kind == "decision")
    assert main.positions() == (1, 2, 3, 4, 5) and "含待定项" in main.qualifiers
    assert next(p for p in result.items if p.kind == "open").positions() == (2, 4, 5)
    plan = compose((paper,), f, "")
    p = plan.documents[0].points[0]
    assert p.target == p.continuation[0] and p.target != p.labels[-1]
    assert plan.wanted[paper.source.version_id, 3] == p.target


def test_plain_lead_collects_the_first_result_and_note_only():
    paper = doc(
        [
            "Decision:",
            "The following rules apply to travel:",
            "The ticket is valid for 7 days.",
            "Note: The return is optional.",
            "An unrelated future resolution.",
        ]
    )
    f, _ = ask("已确认的事项", [paper])
    assert select(paper, f).items[0].positions() == (0, 1, 2, 3)


def test_never_complete_a_broken_numbered_list_by_reading_through_a_gap():
    paper = doc(
        [
            "Decision:",
            "The following rules apply to travel:",
            ("Take the form.", {"numbering": (2, 0)}),
            ("", {"eligible": False, "boundary": True, "numbering": (2, 0)}),
            ("Or do not take it.", {"numbering": (2, 0)}),
        ]
    )
    f, _ = ask("已确认的事项", [paper])
    main = select(paper, f).items[0]
    assert main.positions() == (0, 1) and "清单未完整解析" in main.qualifiers


def test_numbering_requires_verified_word_main_part_and_does_not_infer_from_a_name():
    data = archive(
        docx_parts(
            '<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="8"/></w:numPr></w:pPr><w:r><w:t>Example.</w:t></w:r></w:p><w:p><w:r><w:t>Not numbered.</w:t></w:r></w:p>'
        )
    )
    pkg = Package(data, OfficeLimits())
    hashes = {pkg.main_part: sha256(pkg.read(pkg.main_part)).hexdigest()}
    assert number_map(data, hashes) == {"/document/body/p[1]": (8, 1)}
    with pytest.raises(ValueError):
        number_map(data, {})


def test_cache_evicts_by_cost_and_recency():
    c = ProjectionCache(entries=2)
    a, b, d = doc([]), doc([]), doc([])
    c.put("a", a)
    c.put("b", b)
    assert c.get("a") == a
    c.put("d", d)
    assert c.get("b") is None and c.get("d") == d
    tiny = ProjectionCache(capacity=64)
    tiny.put("a", a)
    assert tiny.get("a") is None


@pytest.mark.parametrize(
    "original,result,expected",
    [
        ("Support up to 50 bits.", "支持最多 5 比特。", "number"),
        ("Use it beyond the first phase.", "只限第一阶段使用。", "beyond"),
        ("The choice is optional for children.", "儿童必须使用该选项。", "optional"),
        ("If introduced, assess the UL case.", "评估上行条件。", "conditional"),
        ("Consider changing the form.", "必须更换表单。", "consider"),
        ("No consensus was reached.", "已经通过方案。", "open"),
        ("Review the network.", "若条件满足就审查网络。", "invented_condition"),
        ("Meetings are held each month.", "下个月进行以下安排：", "unfinished"),
        ("Support up to 20 MHz.", "允许最多20 MHz。", None),
        ("If introduced, study the DL case.", "若引入该方案，研究其DL条件。", None),
        ("Study the North route.", "研究北线，未说明行车条件。", "gap_inference"),
    ],
)
def test_translation_screen_preserves_qualifiers_and_numbers(original, result, expected):
    p = ReadPoint(category="proposal", labels=["a"], summary="sample", qualifications=("清单未完整解析",))
    checked = assess(p, {"a": original}, result)
    if expected:
        assert expected in checked.issues
    else:
        assert not checked.issues


def test_bound_neighbor_reading_and_label_integrity():
    paper = doc([f"Original item {i}" for i in range(50)])
    u = paper.units[13]
    r = Reference(
        label="E1",
        version_id=paper.source.version_id,
        ordinal=u.pos,
        block_id=u.block_id,
        location=u.location,
        section="",
        evidence_ids=[uuid4()],
        text_sha256=sha256(u.text.encode()).hexdigest(),
    )
    view = window(paper, r, None)
    assert [b.text for b in view.blocks if b.selected] == [u.text]
    assert view.previous is not None and view.next is not None
    assert not any(row.selected for row in window(paper, r, view.next).blocks)
    with pytest.raises(ValidationError):
        ReadPoint(category="open", labels=["a"], summary="stub", continuation=["bad"])
    after = paper.source.model_copy(update={"version_id": uuid4()})
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        window(Document(after, paper.units), r, None)


def test_follow_up_keeps_chapter_and_all_constraints_inside_one_clause():
    paper = doc(
        [
            ("Privacy", {"level": 1}),
            "Decision: X42 must support downlink mode at 40MHz.",
            "Decision: X42 must support uplink mode at 140MHz.",
            "Decision: X24 must support uplink mode at 40 MHz.",
            "Decision: X42 can use uplink mode at 40 MHz.",
            ("Latency", {"level": 1}),
            "Decision: X42 must use uplink mode at 40 MHz.",
        ]
    )
    before, _ = ask("看看隐私", [paper])
    prior = SimpleNamespace(
        effective_ids=(paper.source.version_id,),
        focus=before,
        request=ReadRequest(question="看看隐私", version_ids=[paper.source.version_id]),
    )
    f, issue = ask("我问的是上行 X42，40MHz 也要吗？", [paper], prior)
    assert not issue and f.topic == "隐私" and f.origin == "continued"
    assert f.refinements == ("上行", "X42", "40MHz")
    assert [i.body.pos for i in select(paper, f).items] == [4]
    g, _ = ask("刚才说错了，改成下行 X42，40 MHz 呢？", [paper], prior)
    assert [i.body.pos for i in select(paper, g).items] == [1]


@pytest.mark.parametrize("query", ["找一下 25 MHz", "25MHz 呢？", "25 MHz"])
def test_quantity_matches_original_unit_spacing_but_never_substrings(query):
    paper = doc(
        [
            "Decision: 25MHz is the maximum width.",
            "Decision: another design allows 25 MHz.",
            "Decision: this uses 125MHz.",
            "Decision: 0.25 MHz is sufficient.",
        ]
    )
    f, issue = ask(query, [paper])
    assert not issue
    assert {p.body.pos for p in select(paper, f).items} == {0, 1}


def test_no_inference_when_user_cleared_the_chapter():
    paper = doc(["Open issue: the exact amount is unknown."])
    f, _ = ask("取消主题限定，概括整份报告。", [paper])
    prior = SimpleNamespace(
        effective_ids=(paper.source.version_id,),
        focus=f,
        request=ReadRequest(question="概括全文", version_ids=[paper.source.version_id]),
    )
    unset, msg = ask("刚才那件事定了吗？", [paper], prior)
    assert msg and unset.purpose == "clarify" and not unset.terms and unset.turn_id is None
    assert not select(paper, unset).items
    ambiguous, msg = ask("回到那份报告，哪些尚未决定？", [paper], prior)
    assert msg and ambiguous.purpose == "clarify"


def test_delegation_is_distinct_from_completed_adoption():
    from citeweave.briefing.review import _upgraded

    raw = "Further exceptions are left to the general assembly for decision."
    assert not _upgraded(raw, "其他例外由全体会议决定。")
    assert _upgraded("We propose to study this.", "其他例外由全体会议决定。")
    assert _upgraded(raw, "例外由全体会议决定。会议决定立即实施。")
    assert _upgraded(raw, "全体会议已决定采纳此例外。")


def test_parallel_note_requires_a_restated_exception_and_exact_role_per_cell():
    import json

    from citeweave.briefing.clauses import split_units, translated
    from citeweave.briefing.contract import Excerpt

    p = ReadPoint(category="decision", labels=("A", "B", "C"), summary="item", continuation=("B", "C"))
    group = SimpleNamespace(points=[p])
    b = SimpleNamespace(documents=[group])
    texts = [
        "General passes",
        "Passes are mandatory except for visits up to 5 days, i.e., passes for visits up to 5 days are optional.",
        "Other exceptions are left to the annual meeting for decision.",
    ]
    data = SimpleNamespace(
        reading=b, excerpts=tuple(Excerpt(label=k, text=v) for k, v in zip(p.labels, texts, strict=True))
    )
    assert len(split_units(data, p)) == 3
    valid = dict(
        r01="除不超过 5 天的访问外，必须持证。",
        r02="不超过 5 天的访问可选办证。",
        r03="其他例外由年度会议决定。",
    )
    assert not translated(data, p, json.dumps(valid)).issues
    for patch in [
        dict(r02="不超过 5 天的访问必须持证。"),
        dict(r03="年度会议已经通过。"),
        dict(r01="除不超过 55 天的访问外，必须持证。"),
    ]:
        assert translated(data, p, json.dumps(valid | patch)).issues
    with pytest.raises(ValueError):
        translated(data, p, json.dumps({"r03": valid["r03"]}))
    data.excerpts = tuple(Excerpt(label=x.label, text=x.text.replace("i.e.", "and")) for x in data.excerpts)
    with pytest.raises(ValueError):
        split_units(data, p)


def test_document_overview_preserves_hierarchy_and_filters_out_tables():
    from citeweave.briefing.outline import authored, chapters

    study = doc(
        [
            ("Scope", {"level": 1}),
            "A long description for a sample report about national travel programmes.",
            ("Budget", {"level": 2}),
            "Decision: Allow 5 days for applications.",
            ("Archive", {"level": 2}),
            "Open issue: the backup location remains unknown.",
            ("Technical attachment", {"table": True}),
            ("Scope", {"level": 1}),
            "Decision: Share the cost of the venue.",
        ]
    )
    full = authored(study)
    assert [s.body for s in full] == [3, 1, 1, 1]
    assert [s.unique for s in full] == [False, True, True, False]
    selected = chapters(study)
    assert len(selected) == 4 and selected[2].parent == selected[0].heading.pos
    f, _ = ask("概括这份会议报告，主要讨论了哪些事？", [study])
    assert f.purpose == "overview" and not f.terms
    plan = compose((study,), f, "")
    snippets = plan.documents[0]
    assert len(snippets.chapters) == 4
    assert sum(c.can_focus for c in snippets.chapters) == 2
    assert {p.category for p in snippets.points} == {"open", "decision"}
    assert all(p.chapter in {c.label for c in snippets.chapters} for p in snippets.points)
    f, _ = ask("会议上哪些事项还在讨论？", [study])
    assert f.purpose == "status" and f.category == "open"


def test_explicit_chapter_ends_at_next_equal_heading():
    study = doc(
        [
            ("North District", {"level": 1}),
            "Agreement: Open the park on Sunday.",
            ("South District", {"level": 1}),
            "Agreement: Close the park on Sunday.",
        ]
    )
    f, _ = ask("只看“North District”这一节，帮我整理重点。", [study])
    assert [p.body.pos for p in select(study, f).items] == [1]


def test_require_both_subject_and_lens_before_comparing():
    from citeweave.briefing.contract import SourceBrief
    from citeweave.briefing.highlights import parallel

    left = ReadPoint(category="open", summary="l", labels=["l"], topics=["预算", "审批"])
    right = ReadPoint(category="decision", summary="r", labels=["r"], topics=["预算", "审批"])
    a = SourceBrief(source=sample(), points=[left])

    def match(*args):
        return parallel(a, SourceBrief(source=sample(), points=args))

    assert match(right) == ("审批 · 预算", left, right)
    assert match(right.model_copy(update={"topics": ("预算", "费用")})) is None
    assert match(right, right.model_copy(update={"labels": ("other",)})) is None
    assert match(right.model_copy(update={"topics": ("预算", "审批", "DL")})) is None
    assert match(right.model_copy(update={"qualifications": ("清单未完整解析",)})) is None


def test_bound_counts_are_not_replaced_by_another_larger_limit():
    p = ReadPoint(category="decision", summary="tiered tariffs", labels=("x",))
    raw = {"x": "Use at most 2 thresholds for up to 3 tiers."}
    assert "quantity" in assess(p, raw, "阈值最多支持3个分档。").issues
    assert not assess(p, raw, "最多使用2个阈值设置最多3个分档。").issues
    assert "quantity" in assess(p, raw, "最多可使用12个阈值，分为最多3档。").issues


def test_anchored_repair_separates_an_open_clause_and_rejects_dropped_scope():
    import json

    from citeweave.briefing.contract import Excerpt
    from citeweave.briefing.review import Review
    from citeweave.briefing.scoped import inspected, strict

    p = ReadPoint(category="decision", summary="policy", labels=("x", "y"), continuation=("y",))
    data = SimpleNamespace(
        excerpts=(
            Excerpt(label="x", text="Apply a spending cap for QA staff."),
            Excerpt(label="y", text="FFS: weekend exception."),
        )
    )
    detected = strict(data, (Review(p, "设置预算上限，具体事项待定。", ()),))
    assert set(detected[0].issues) == {"subject", "separate_open"}
    good = {"r01": "对QA人员设置支出上限。", "r01_1": "周末例外仍待定。"}
    assert not inspected(data, detected, json.dumps(good))[0].issues
    assert "subject" in inspected(data, detected, json.dumps(good | {"r01": "设置支出上限。"}))[0].issues
    assert (
        "unspecified_open"
        in inspected(data, detected, json.dumps(good | {"r01_1": "具体事项待定。"}))[0].issues
    )
    with pytest.raises(ValueError):
        inspected(data, detected, '{"r01":"xx","r01":"zz"}')


@pytest.mark.parametrize(
    "original,answer,issue",
    [
        ("A study on whether and how to enable automated routing.", "研究如何启用自动路由。", "feasibility"),
        ("Only signed requests are accepted.", "受理签署的请求。", "exclusive"),
    ],
)
def test_modality_limits_are_phrased_as_limits(original, answer, issue):
    from citeweave.briefing.scoped import limits

    assert issue in limits(original, answer)
    assert not limits(original, "研究是否以及如何启用路由，仅限已签署请求。")


def test_introducing_a_new_acronym_expansion_is_not_literal_reuse():
    p = ReadPoint(category="proposal", summary="fixture", labels=("x",))
    assert (
        "unverified_expansion" in assess(p, {"x": "Enable the FI report."}, "启用财务入账（FI）报表。").issues
    )
    assert not assess(p, {"x": "Enable the File Index (FI) report."}, "启用文件索引（FI）报表。").issues
    assert not assess(p, {"x": "Enable the FI report."}, "启用 FI 报表。").issues


def reading_plan(query, docs, prior=None, earlier=None):
    from citeweave.briefing.passages import bind_question

    req = ReadRequest(question=query, version_ids=tuple(d.source.version_id for d in docs))
    turn = uuid4()
    focus, issue = route(req, turn, prior, earlier)
    current, issue = bind_question(docs, req, turn, focus, issue)
    return SimpleNamespace(focus=current, id=turn, request=req, effective_ids=req.version_ids), compose(
        docs, current, issue
    )


def test_unquoted_title_and_evidence_type_precede_unrelated_pending_item():
    before = doc(
        [
            ("器材借用期限", {"level": 1}),
            "统一由总务处负责处理逾期事宜。",
            "采集设备可以借用 7 天。不得续期。",
            ("室内活动", {"level": 1}),
            "是否增加至 30 天留待例会讨论。",
        ],
        kind="UNCLASSIFIED",
    )
    after = doc(
        [
            ("器材借用期限", {"level": 1}),
            "借用期限调整为 9 天，归还后可以重新申请。",
            ("室内活动", {"level": 1}),
            "人数限制仍在讨论，待定。",
        ],
        kind="UNCLASSIFIED",
    )
    hist, b = reading_plan("对比两版，借用期限有什么变化？", (before, after))
    assert hist.focus.target == "duration" and hist.focus.origin == "matched"
    assert hist.focus.topic == "器材借用期限"
    assert set(b.wanted) == {(before.source.version_id, n) for n in (0, 2)} | {
        (after.source.version_id, n) for n in (0, 1)
    }
    assert all(len(d.points) == 1 for d in b.documents)


def test_followup_location_is_not_the_same_as_every_event_on_a_day():
    d = doc(
        [
            ("试验室接待时间", {"level": 1}),
            "实验楼接待时间为周一 9 时至 14 时。",
            ("实习安排", {"level": 1}),
            "周一实习仍在讨论，暂未确定。",
        ],
        kind="UNCLASSIFIED",
    )
    a, _ = reading_plan("试验室几点接待？", (d,))
    b, plan = reading_plan("那周一呢？", (d,), a)
    assert b.focus.origin == "continued" and b.focus.refinements == ("周一",)
    assert {pos for _, pos in plan.wanted} == {0, 1}
    c, plan = reading_plan("还有哪些没定？", (d,), b)
    assert not c.focus.terms and {pos for _, pos in plan.wanted} == {2, 3}
    off, _ = reading_plan("取消主题限定，概括全文", (d,), b)
    assert off.focus.origin == "cleared" and off.focus.terms == ()


def test_quantity_after_correction_cannot_pick_an_arbitrary_department():
    d = doc(
        [
            ("交通安排", {"level": 1}),
            "每班最多安排 6 人上车。",
            ("安全培训", {"level": 1}),
            "每期安全培训仅接收 8 人。",
        ],
        kind="UNCLASSIFIED",
    )
    a, _ = reading_plan("先看交通安排。", (d,))
    b, plan = reading_plan("我不是问交通安排。安全培训能去几个人？", (d,), a)
    assert b.focus.topic == "安全培训" and {pos for _, pos in plan.wanted} == {2, 3}
    c, plan = reading_plan("有多少人？", (d,))
    assert c.focus.purpose == "clarify" and not plan.documents[0].points
    assert "多处" in plan.guidance


def test_report_results_need_the_limitations_and_not_a_recommendation():
    d = doc(
        [
            ("调查设计", {"level": 1}),
            "采用方便抽样，一次性调查了两个班。",
            ("调查结果", {"level": 1}),
            "受访者中 31% 表示经常骑车。",
            ("不足", {"level": 1}),
            "样本局限于同一校区，外推要谨慎。",
            ("建议", {"level": 1}),
            "可以在所有校区投放更多单车。",
        ],
        kind="UNCLASSIFIED",
    )
    a, b = reading_plan("这项研究怎么做的，有什么发现？", (d,))
    assert a.focus.target == "study"
    assert [p.labels[-1] for p in b.documents[0].points] == [
        b.wanted[d.source.version_id, n] for n in (1, 3, 5)
    ]
    assert (d.source.version_id, 7) not in b.wanted


def test_deferred_review_does_not_imply_a_rejection_or_a_decision():
    d = doc(
        [
            ("议事记录", {"level": 1}),
            "新增薪资预算，理事会未批准。",
            "临时用地申请尚未批准。",
            "若未获批准，申请人可以在本月重新提交材料。",
            "是否增开分会场，留待联席会议决定。",
            "缩短公示时间的申请被否决。",
        ],
        kind="UNCLASSIFIED",
    )
    _, a = reading_plan("哪些还没定下来？", (d,))
    assert [p.labels[-1] for p in a.documents[0].points] == [a.wanted[d.source.version_id, n] for n in (2, 4)]
    _, b = reading_plan("哪些没有通过？", (d,))
    assert [p.labels[-1] for p in b.documents[0].points] == [b.wanted[d.source.version_id, n] for n in (1, 5)]
    assert {p.category for p in b.documents[0].points} == {"unapproved"}


def test_task_selection_cannot_override_explicit_quotes_scope_and_operations():
    d = doc([("入场人数", {"level": 1}), "每批次参加者以 10 人为限。"], kind="UNCLASSIFIED")
    for q in ("帮我修改个人设置，最多几个人？", "这份和上次比，人数上限是多少？", "还记得它吗？"):
        f, p = reading_plan(q, (d,))
        assert f.focus.purpose == "clarify" and not p.documents[0].points
    _, p = reading_plan("我问的是“入场费”，多少钱？", (d,))
    assert not p.documents[0].points
    hidden = doc(
        [
            ("器材室上限", {"level": 1, "eligible": False}),
            ("目前允许进入 6 人。", {"table": True}),
            ("至少要有 8 人才可以使用。", {"eligible": False}),
            "实际情况由现场负责人员解释。",
        ],
        kind="UNCLASSIFIED",
    )
    _, p = reading_plan("器材室可容纳多少人？", (hidden,))
    assert not p.documents[0].points


def test_only_a_current_explicit_threshold_can_lead_with_an_exception():
    from citeweave.briefing.clauses import SPLIT_VERSION
    from citeweave.briefing.highlights import _exception, _has_subject

    note = SimpleNamespace(
        pipeline=SPLIT_VERSION,
        text="除不超过 5 天的访问外，登记是强制的。不超过 5 天的访问可选登记。其他例外由大会确定。",
    )

    def select_for(q):
        # The stored filter is unchanged on all four turns.
        b = SimpleNamespace(focus=SimpleNamespace(refinements=("5天",)), request=SimpleNamespace(question=q))
        return _exception(b, SimpleNamespace(note=note))

    assert select_for("那最多 5 天呢？") == "不超过 5 天的访问可选登记。"
    for q in ("所有人都要登记吗？", "那 2 天呢？", "如果 5 天或 12 天呢？"):
        assert select_for(q) is None
    assert not _has_subject("未决：其在其他地方的使用范围待定。")
    assert _has_subject("未决：若采用新的认证方式，其在境外的适用条件待定。")


def test_clause_1_identity_survives_transport_extensions_but_not_a_changed_span():
    from uuid import UUID

    from citeweave.briefing.contract import CellAddress
    from citeweave.briefing.notes import source_key
    from citeweave.document_profiles import content_hash

    workspace, kb, version, evidence = (UUID(int=i) for i in range(1, 5))
    source = sample().model_copy(update={"version_id": version})
    point = ReadPoint(category="decision", summary="test", labels=("E1",))
    # The existing clause-1 wire predates grid references. Define it explicitly
    # so extending the response model cannot change both sides of the test.
    identity = {
        "version_id": str(version),
        "ordinal": 7,
        "block_id": "p-7",
        "location": "Page 2",
        "section": "Hours",
        "evidence_ids": [str(evidence)],
        "text_sha256": "e" * 64,
    }
    expected = content_hash(
        [
            "clause-1",
            str(workspace),
            str(kb),
            str(version),
            "a" * 64,
            "b" * 64,
            "MEETING_RECORD",
            "decision",
            [],
            0,
            [identity],
        ]
    )
    ref = Reference(label="E1", **identity)
    base = SimpleNamespace(kb_id=kb, documents=[SimpleNamespace(source=source)], references=[ref])
    assert source_key(workspace, base, point) == expected
    for attr, changed in [
        ("text_sha256", "c" * 64),
        ("block_id", "p-8"),
        ("location", "Page 3"),
        ("ordinal", 8),
        ("section", "Policy"),
        ("evidence_ids", (UUID(int=6),)),
    ]:
        base.references = [ref.model_copy(update={attr: changed})]
        assert source_key(workspace, base, point) != expected
    base.references = [ref.model_copy(update={"label": "E7"})]
    assert source_key(workspace, base, point.model_copy(update={"labels": ("E7",)})) == expected
    base.references = [ref.model_copy(update={"cell": CellAddress(frame="a" * 64, row=1, column=2)})]
    with pytest.raises(ValueError, match="reading_clause_not_prose"):
        source_key(workspace, base, point)
