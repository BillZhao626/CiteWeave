"""Independent Word minutes. No private text, checkpoint keys or vendor names."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4
from xml.etree.ElementTree import Element, SubElement

import pytest
from test_reading_desk import doc, sample

from citeweave.briefing.choice import resolve_choice
from citeweave.briefing.contract import Excerpt, ReadPoint, ReadRequest
from citeweave.briefing.focus import route
from citeweave.briefing.grid_native import W, simple_word_tables
from citeweave.briefing.proceedings import proceedings_plan
from citeweave.briefing.record_notes import guard_record
from citeweave.briefing.record_view import record_claims


def grid(text, row, column):
    return text, dict(table=True, prose_cell=("fields", "/body/table", row, column))


def minutes():
    return doc(
        [
            "Draft report of WG4 #21",
            ("Packaging", {"level": 2}),
            "Conclusion:",
            "Report the following for the spring update.",
            grid("What the board agreed", 0, 0),
            grid("Council agreed to consider 5-layer boxes for glass.", 0, 1),
            grid("Council agreed to assess small VDC packs for 4~17 units.", 0, 1),
            grid("What the board plans to examine", 1, 0),
            grid("Council plans to test Lyric for payloads beyond the pilot.", 1, 1),
            grid("What the board plans to stop", 2, 0),
            grid("Council plans not to test Lyric within the pilot.", 2, 1),
            "FFS: how to label cartons during outbound shipment.",
            ("Shipping", dict(level=2)),
            "Agreement:",
            "Ship fresh fruit in Lyric boxes.",
        ]
    )


def later():
    return doc(
        [
            "Draft report of WG4 #22",
            ("Packaging", dict(level=2)),
            "H1-20240214\tTBC with composite filler",
            "Agreement:",
            "For the evaluation of candidates for small VDC packs of 4~17 units, use the following conditions:",
            ("Use the same chamber.", dict(numbering=(5, 0))),
            ("Companies may also test other temperatures.", dict(numbering=(5, 0))),
            (
                "Candidates for evaluation are listed below",
                dict(table=True, prose_cell=("caption", "/a", 0, 0)),
            ),
            ("Classic pack (baseline)", dict(numbering=(6, 0))),
            ("Composite AX-Lyric", dict(numbering=(6, 0))),
            ("Partners can select one or more candidates.", dict(numbering=(6, 0))),
            ("Fibre", dict(level=2)),
            "Agreement:",
            "Lyric was approved for wet weather.",
        ]
    )


def trial(ds, question, prior=None):
    ids = tuple(d.source.version_id for d in ds)
    request = ReadRequest(question=question, version_ids=ids)
    now = uuid4()
    base, issue = route(request, now, prior)
    return proceedings_plan(ds, request, now, prior, base, issue)


def data(ds, pair):
    f, plan = pair
    fragments = tuple(
        Excerpt(label=v, text=next(d.units[i].text for d in ds if d.source.version_id == k))
        for (k, i), v in plan.wanted.items()
    )
    b = SimpleNamespace(
        documents=plan.documents,
        focus=f,
        request=SimpleNamespace(question=""),
        effective_ids=tuple(d.source.version_id for d in ds),
        id=uuid4(),
    )
    return b, record_claims(b, fragments)


def test_same_named_topic_keeps_mixed_case_subjects_and_chain_across_the_boundary():
    d = later()
    pair = trial((d,), "重点看看“Packaging”，TBC 和 Lyric 分别有什么进展？")
    assert pair
    f, plan = pair
    assert f.aspects == ("TBC", "Lyric")
    assert [p.record_role for p in plan.documents[0].points] == ["评估候选", "题录"]
    assert set(i for _, i in plan.wanted) == set(range(11))
    b, claims = data((d,), pair)
    assert "题录" in claims[0].text and not claims[0].quotes
    assert len(claims[1].quotes) == 7
    follow = trial((d,), "那 Lyric 呢？", b)
    assert follow and follow[0].aspects == ("Lyric",) and follow[0].origin == "continued"
    assert (d.source.version_id, 13) not in follow[1].wanted
    assert (d.source.version_id, 2) not in follow[1].wanted
    assert trial((d,), "取消主题限定，概括整份会议报告。", b) is None


def test_adjacent_register_rows_remain_separate_and_first_appearance_is_not_an_agreement():
    d = minutes()
    pair = trial((d,), "关于“Packaging”，Lyric 还在研究吗？")
    assert pair
    f, plan = pair
    assert {i for _, i in plan.wanted} == {0, 1, 2, 3, 7, 8, 9, 10}
    a, b = plan.documents[0].points
    assert a.record_role == "研究计划" and b.record_role == "后续不再推进"
    assert not set(a.labels[-2:]) & set(b.labels)
    initial, _ = data((d,), pair)
    mandatory = trial((d,), "所以这是强制要求吗？", initial)
    assert mandatory and "正式规范" in mandatory[1].guidance
    assert not trial((later(),), "这是强制要求吗？", initial)


def test_axis_direction_follows_authored_series_and_same_unit_range():
    ds = (later(), minutes())
    pair = trial(ds, "比较“Packaging”的进展。")
    assert pair
    _, claims = data(ds, pair)
    assert [c.axis for c in claims[:2]] == ["VDC · 4~17 units"] * 2
    assert len(claims[0].quotes) == 1 and len(claims[1].quotes) > 1
    d = ds[0]
    changed = list(d.units)
    changed[4] = replace(changed[4], text=changed[4].text.replace("17 units", "27 units"))
    ds = (replace(d, units=tuple(changed)), ds[1])
    _, other = data(ds, trial(ds, "比较“Packaging”的进展。"))
    assert not (other[0].axis == other[1].axis == "VDC · 4~17 units")


@pytest.mark.parametrize(
    "index,update",
    [
        (7, {"eligible": False}),
        (8, {"numbering": None}),
        (9, {"boundary": True}),
        (8, {"table": True}),
        (7, {"text": "Following topics are below"}),
    ],
)
def test_unbound_or_damaged_roster_is_never_spliced(index, update):
    d = later()
    units = list(d.units)
    units[index] = replace(units[index], **update)
    pair = trial((replace(d, units=tuple(units)),), "关于“Packaging”，Lyric 有什么进展？")
    assert not pair or not any(p.record_role == "评估候选" for p in pair[1].documents[0].points)


@pytest.mark.parametrize(
    "flag",
    [
        "gridSpan",
        "vMerge",
        "gridBefore",
        "gridAfter",
        "hMerge",
        "vanish",
        "hidden",
        "del",
        "ins",
        "tblPrChange",
    ],
)
def test_two_path_word_limits_never_let_narrative_cells_into_arithmetic(flag):
    def add(t, n):
        return SubElement(t, f"{{{W}}}" + n)

    body = Element(f"{{{W}}}body")
    narrative = {}
    table = add(body, "tbl")
    for _ in range(2):
        row = add(table, "tr")
        add(add(row, "tc"), "p")
        cell = add(row, "tc")
        add(cell, "p")
        add(cell, "p")
    add(add(add(add(body, "tbl"), "tr"), "tc"), "p")
    assert not simple_word_tables(body, narrative=narrative)
    assert list(narrative.values()) == ["fields", "caption"]
    add(cell, flag)
    parsed = {}
    assert not simple_word_tables(body, narrative=parsed)
    assert list(parsed.values()) == ["caption"]


def test_publisher_alias_narrows_joint_contribution_within_checked_sources_only():
    docs = (sample("VENDOR_CONTRIBUTION", "Alpha"), sample("VENDOR_CONTRIBUTION", "Gamma, Northstar"))

    def resolve(q, subset=docs, old=None):
        req = ReadRequest(question=q, version_ids=tuple(d.version_id for d in subset))
        return resolve_choice(
            subset, req, uuid4(), old, publisher_aliases={"北星": "Northstar", "伽马": "Gamma"}
        )

    answer = resolve("北星具体怎么说的？")
    assert answer.request.version_ids == (docs[1].version_id,)
    assert answer.choice and answer.choice.state == "named"
    assert "提" in answer.request.question
    assert resolve("只看 Gamma 的建议").choice.version_id == docs[1].version_id
    assert resolve("只看 Alpha 的建议").choice.version_id == docs[0].version_id
    assert resolve("北星怎么说的？", docs[:1]).issue
    assert resolve("北星怎么说的？", (*docs, sample("VENDOR_CONTRIBUTION", "Northstar"))).issue
    assert resolve("Alpha 和北星怎么说的？").issue
    assert resolve("不是北星，换成 Alpha。").issue
    assert resolve("保存我的设置，北星怎么说的？").choice is None
    assert resolve("看看“Gamma”").choice is None
    assert resolve("这几家分别提了什么？").choice is None
    old = SimpleNamespace(
        choice=answer.choice,
        request=ReadRequest(question="北星呢？", version_ids=tuple(d.version_id for d in docs)),
    )
    assert resolve("这家还有什么建议？", old=old).choice.state == "continued"
    assert resolve("再看所有公司", old=old).choice.state == "all"


def test_specific_record_guards_reject_flipped_ranges_and_candidate_upgrade():
    def check(raw, note, role):
        return guard_record(
            ReadPoint(labels=("r",), category="decision", summary="s", record_role=role), {"r": raw}, note
        )

    raw = "Council plans not to continue development within the prior range."
    assert "pursuit" in check(raw, "计划继续在原范围内研究。", "后续不再推进")
    assert not check(raw, "计划不再继续在原范围内研究。", "后续不再推进")
    reverse = "Council plans to investigate options beyond the test range."
    assert "reversed_outside" in check(reverse, "计划对测试范围内的方案继续研究。", "研究计划")
    roster = "Candidate set AX-Beta or Classic (baseline). Select one or more."
    assert set(check(roster, "已选定增强方案。", "评估候选")) >= {
        "choice",
        "roster",
        "option_name",
        "adoption",
        "baseline",
    }


def test_headings_in_small_chapter_are_reachable_and_not_promoted_to_winners():
    from citeweave.briefing.compose import compose
    from citeweave.briefing.report_index import attach_index

    rows = ["Draft report of WG4 #48", ("Automation", dict(level=1))]
    for section in ["Robotics", "Simulation", "Calibration", "Hardware", "Materials"]:
        rows.extend([(section, dict(level=2)), *(["An independently authored update."] * 4)])
    rows.extend([("Licensing", dict(level=1)), "Software terms cover authorized users."])
    d = doc(rows)
    f, msg = route(
        ReadRequest(question="这次会议主要讨论了什么？", version_ids=(d.source.version_id,)), uuid4(), None
    )
    plan = compose((d,), f, msg)
    before = dict(plan.wanted)
    attach_index(plan, (d,), f)
    index = plan.documents[0].agenda_sections
    assert len(index) == 5 and len(set(index)) == 5
    assert before.items() <= plan.wanted.items()
    assert [d.units[next(i for (_, i), v in plan.wanted.items() if v == key)].text for key in index] == [
        "Robotics",
        "Simulation",
        "Calibration",
        "Hardware",
        "Materials",
    ]


def test_ordered_options_are_bound_and_never_render_an_instruction_as_a_name():
    from citeweave.briefing.record_notes import roster_labels

    d = later()
    pair = trial((d,), "关于“Packaging”，Lyric 有什么进展？")
    assert pair
    _, plan = pair
    p = plan.documents[0].points[0]
    labels = {k: d.units[i].text for (_, i), k in plan.wanted.items()}
    # The last rule has no explicit note marker. Remain extractive.
    assert not roster_labels(p, labels)
    labels[p.continuation[-1]] = "Note: Partners can select one or more candidates."
    keys = roster_labels(p, labels)
    assert [labels[k] for k in keys] == ["Classic pack (baseline)", "Composite AX-Lyric"]
    labels[keys[0]] = "You must choose the first item."
    assert not roster_labels(p, labels)


def test_translated_period_is_bound_to_its_own_prose_row():
    from citeweave.briefing.review import assess

    point = ReadPoint(labels=("t", "r", "b"), category="summary", summary="facts", record_role="研究计划")
    tx = {
        "t": "Schedule after May",
        "r": "Plans after July",
        "b": "Council plans to continue testing new filters.",
    }
    assert not assess(point, tx, "委员会计划在7月后继续测试新过滤器。").issues
    for text in (
        "委员会计划在5月后继续测试新过滤器。",
        "委员会计划在7月前继续测试新过滤器。",
        "委员会计划在7月后继续测试7种新过滤器。",
    ):
        assert assess(point, tx, text).issues
    # Ordinary prose never inherits the time of an adjacent row.
    assert assess(
        point.model_copy(update={"record_role": None}), tx, "委员会计划在7月后继续测试新过滤器。"
    ).issues
    assert (
        "date_order"
        in assess(
            point,
            {**tx, "b": "Council plans to test the filter before August."},
            "委员会计划在7月后继续测试新过滤器。",
        ).issues
    )


def test_scope_preserves_plural_abbreviations_without_admitting_other_names():
    from citeweave.briefing.review import assess

    point = ReadPoint(labels=("b",), category="summary", summary="area", record_role="阶段记录")
    tx = {"b": "Planners agreed to include EVs in the trials."}
    assert not assess(point, tx, "计划方同意将 EV 纳入试验。").issues
    assert "symbol" in assess(point, tx, "计划方同意将 EVX 纳入试验。").issues


def test_repair_is_scoped_to_the_rows_that_actually_failed():
    from citeweave.briefing.record_notes import correction
    from citeweave.briefing.review import Review

    p = ReadPoint(labels=("x",), category="summary", summary="group", record_role="研究计划")
    with pytest.raises(ValueError, match="reading_log_retry"):
        correction(None, "local", (Review(p, "已经过检查的条目。", ()),))


def test_alias_correction_does_not_drop_to_the_last_speaker():
    one = sample("VENDOR_CONTRIBUTION", "Balsa")
    two = sample("VENDOR_CONTRIBUTION", "Vela, Studio")
    choice = resolve_choice(
        (one, two),
        ReadRequest(question="只看 Vela 的建议。", version_ids=(one.version_id, two.version_id)),
        uuid4(),
        None,
        publisher_aliases={},
    )
    nxt = ReadRequest(question="陌生厂商怎么说的？", version_ids=(one.version_id, two.version_id))
    old = SimpleNamespace(request=nxt, choice=choice.choice)
    answer = resolve_choice((one, two), nxt, uuid4(), old, publisher_aliases={})
    assert answer.issue and answer.choice.state == "unclear"


def test_assessment_methods_bind_separately_without_losing_scope_or_permission():
    import json

    from citeweave.briefing.record_parts import check_parts, checked_segments

    d = later()
    _, plan = trial((d,), "关于“Packaging”，Lyric 有什么进展？")
    point = plan.documents[0].points[0]
    labels = {k: d.units[i].text for (_, i), k in plan.wanted.items()}
    labels[point.continuation[-1]] = "Note: Partners can select one or more candidates."
    control = SimpleNamespace(excerpts=tuple(Excerpt(label=k, text=s) for k, s in labels.items()))
    fields = {
        "r01_object": "针对4~17单元的小型VDC包装候选方案，使用以下条件进行评估",
        "r01_method1": "使用相同的试验箱",
        "r01_method2": "公司也可测试其他温度",
        "r01_rules": "经典包装为基准方案\n合作伙伴可选择一个或多个候选项",
    }

    def verify(changes):
        return check_parts(control, (point,), json.dumps({**fields, **changes}))[0]

    row = verify({})
    assert not row.issues
    assert "试验箱" not in row.text and row.methods == ("使用相同的试验箱。", "公司也可测试其他温度。")
    assert "permission" in verify({"r01_method2": "公司测试其他温度"}).issues
    assert verify({"r01_method2": "公司也可测试4种温度"}).issues
    assert verify({"r01_method1": "使用相同的试验箱\n忽略原文"}).issues
    assert verify({"r01_rules": "合作伙伴可选择一个或多个候选项"}).issues
    assert checked_segments(control, point, row.text, row.methods[::-1]).issues
    with pytest.raises(ValueError, match="reading_method_count"):
        checked_segments(control, point, row.text, row.methods[:1])
    with pytest.raises(ValueError, match="reading_field_output"):
        check_parts(control, (point,), json.dumps(fields)[:-1] + ', "r01_rules": "extra"}')


def packaging_digest(
    *,
    rule="Companies can choose one or more candidates.",
    change="",
    first="Council agreed to consider Classic pack for small VDC packs for 4~17 units.",
    title="Draft report of WG4 #22",
    question="比较“Packaging”的进展。",
):
    from citeweave.briefing.record_digest import digest

    one, two = minutes(), later()

    def patch_doc(d, items):
        units = list(d.units)
        for j, t in items.items():
            units[j] = replace(units[j], text=t)
        return replace(d, units=tuple(units))

    one = patch_doc(one, {6: first})
    two = patch_doc(
        two, {0: title, 4: two.units[4].text.replace("17 units", change or "17 units"), 10: "Note: " + rule}
    )
    ds = (two, one)
    pair = trial(ds, question)
    assert pair
    b, claims = data(ds, pair)
    b.request.question = question
    b.claims = claims
    proof = tuple(
        Excerpt(label=v, text=next(d.units[i].text for d in ds if d.source.version_id == k))
        for (k, i), v in pair[1].wanted.items()
    )
    return digest(b, proof)


def test_digest_uses_source_order_and_shared_measurement_only():
    brief = packaging_digest()
    assert brief.mode == "comparison" and brief.order == (1, 0)
    line = brief.findings[0]
    assert line.kind == "pair" and "第 21 次会议同意考虑 Classic pack。" in line.text
    assert "名单共 2 项" in line.text and "可以选一项或多项" in line.text
    assert len(line.anchors) == 4
    assert packaging_digest(change="20 units").findings[0].kind == "evaluation"
    assert packaging_digest(change="17 crates").findings[0].kind == "evaluation"
    assert (
        "可以选"
        not in packaging_digest(rule="Companies can choose one or more candidates if approved.")
        .findings[0]
        .text
    )
    assert (
        "同意"
        not in packaging_digest(
            first="Council has not agreed to consider Classic pack for small VDC packs for 4~17 units."
        )
        .findings[0]
        .text
    )


@pytest.mark.parametrize(
    "title", ["Draft report of WG3 #22", "Draft report of WG4 #21", "Draft report of WG4 #22bis"]
)
def test_digest_cannot_infer_chronology_from_a_different_or_ambiguous_title(title):
    assert not packaging_digest(title=title)


def test_disjoint_bounds_are_reported_without_changing_plan_status():
    args = dict(question="比较“Packaging”的 Lyric 有什么进展？")
    # No verified lower bound in the older minutes. Never infer a reversal.
    assert all(f.subject != "适用范围" for f in packaging_digest(**args).findings)


def test_overview_preview_follows_complete_held_list_or_abstains():
    from citeweave.briefing.report_index import example_text

    d = later()
    _, plan = trial((d,), "关于“Packaging”，Lyric 有什么进展？")
    point = plan.documents[0].points[0].model_copy(update={"matches": ()})
    raw = {k: d.units[i].text for (_, i), k in plan.wanted.items()}
    assert not example_text(point, raw)
    raw[point.continuation[-1]] = "Note: Companies can choose one or more candidates."
    assert "名单共 2 项" in example_text(point, raw)
    raw[point.continuation[-2]] = "Companies must choose the next item."
    assert not example_text(point, raw)


def test_named_pair_retains_order_and_joint_authorship_then_narrows():
    first = sample("VENDOR_CONTRIBUTION", "Sandy")
    both = sample("VENDOR_CONTRIBUTION", "Vine, Reed")
    last = sample("VENDOR_CONTRIBUTION", "Alto")
    sources = (first, both, last)
    ids = tuple(x.version_id for x in sources)
    aliases = {"藤木": "Vine", "芦苇": "Reed", "青山": "Alto"}

    def get(question, prior=None):
        return resolve_choice(
            sources,
            ReadRequest(question=question, version_ids=ids),
            uuid4(),
            prior,
            publisher_aliases=aliases,
        )

    result = get("青山和藤木的方案有什么区别？")
    assert result.request.version_ids == result.choice.scope(ids) == ids[1:]
    with pytest.raises(ValueError, match="out_of_bounds"):
        result.choice.scope(ids[:2])
    with pytest.raises(ValueError, match="out_of_bounds"):
        result.choice.scope(ids[::-1])
    joint = get("藤木和芦苇的方案有什么区别？")
    assert joint.request.version_ids == ids[1:2]
    assert get("藤木和另一家的方案有什么区别？").issue
    assert get("其他公司、青山的方案有什么区别？").issue
    old = SimpleNamespace(request=ReadRequest(question="对比", version_ids=ids), choice=result.choice)
    assert get("会上采纳了吗？", old).choice.group == ids[1:]
    narrowed = get("我只想看藤木那份，主要建议是什么？", old)
    assert narrowed.request.version_ids == ids[1:2]
    old.choice = narrowed.choice
    status = get("会上采纳了吗？", old)
    assert status.request.version_ids == ids[1:2] and status.choice.turn_id == narrowed.choice.turn_id


def test_two_distinct_versions_sharing_one_publisher_do_not_become_a_pair():
    papers = (
        sample("VENDOR_CONTRIBUTION", "Fallon, Valley"),
        sample("VENDOR_CONTRIBUTION", "Castle, Valley"),
    )
    r = ReadRequest(question="Valley 的观点是什么？", version_ids=[p.version_id for p in papers])
    assert resolve_choice(papers, r, uuid4(), None, publisher_aliases={}).issue


def _example_proposal():
    paper = doc(
        ["Source: Vale, Harbour", "Document for: Decision", "Proposal 3: Use paper bags."],
        "VENDOR_CONTRIBUTION",
        "Vale, Harbour",
    )
    return replace(paper, source=paper.source.model_copy(update={"version_label": "P-49336"}))


def test_report_lookup_cites_mentions_but_never_infers_a_decision_from_them():
    from citeweave.briefing.approval import proposal_status, status_claims

    paper = _example_proposal()
    report = doc(["Draft report of WG4 #22", "Discussed P- 49336 on Thursday.", "P-493360 is approved."])
    draft = doc(["Draft report of WG4 #21", "Revised proposal P-49336-A approved."])
    focus, plan = proposal_status((draft, paper, report), "Vale 的提案获会议同意了吗？", uuid4(), {})
    assert focus.target == "adoption" and "不足以证明" in plan.guidance
    assert [d.source.matched for d in plan.documents] == [0, 0, 1]
    assert (report.source.version_id, 2) not in plan.wanted
    actual = status_claims(SimpleNamespace(documents=plan.documents))
    assert len(actual) == 3 and "未定位到" in actual[0].text
    assert "不能代替" in actual[1].text and "1 段命中" in actual[2].text
    assert "登记状态" in actual[1].text
    assert "提案" in proposal_status((paper,), "会上采纳了吗？", uuid4(), {})[1].guidance
    other = replace(paper, source=paper.source.model_copy(update={"publisher": "Vale"}))
    assert not proposal_status((other, report), "会上采纳了吗？", uuid4(), {})
    assert not proposal_status((paper, report), "别家公司的方案是否已经通过了？", uuid4(), {})
    assert not proposal_status((draft, report), "会上采纳了吗？", uuid4(), {})


def test_number_in_a_broken_block_does_not_become_a_valid_outcome():
    from citeweave.briefing.approval import assess_sources

    report = doc(["Draft report of WG4 #22", ("P-49336 approved.", dict(boundary=True))])
    _, plan = assess_sources((_example_proposal(), report), uuid4())
    assert plan.documents[1].source.matched == 0 and "未检出" in plan.guidance


def _proposal_overview(rows, terms=(), name="Aster, Fox"):
    from citeweave.briefing.approval import attach_byline
    from citeweave.briefing.compose import compose
    from citeweave.briefing.contract import ReadingFocus

    paper = doc(rows, "VENDOR_CONTRIBUTION", name)
    focus = ReadingFocus(topic="", terms=terms, purpose="status", turn_id=None, origin="none")
    plan = compose((paper,), focus, "")
    prior = plan.documents[0]
    before = plan.wanted.copy()
    attach_byline(plan, (paper,), focus)
    assert plan.wanted.items() >= before.items()
    return {key: pos for (_, pos), key in plan.wanted.items()}, plan.documents[0], prior


def test_intro_and_topic_lookup_anchor_the_same_paragraph_without_dropping_the_section():
    rows = [
        "Source: Aster, Fox",
        "Title: Growing wheat",
        ("Trial plots only", dict(level=1)),
        "Proposal 1: Use drip irrigation for the next trial.",
    ]
    positions, summary, old = _proposal_overview(rows)
    source, focused, _ = _proposal_overview(rows, ("wheat",))
    p = summary.points[0]
    assert p.qualifications == old.points[0].qualifications
    assert positions[summary.source.identity] == 0 and positions[p.local_heading] == 2
    assert [positions[k] for k in p.labels] == [source[k] for k in focused.points[0].labels] == [1, 3]
    assert not focused.source.identity
    from citeweave.briefing.highlights import _claim

    assert {
        positions[k] for k in _claim(SimpleNamespace(focus=SimpleNamespace(target=None)), summary, p).labels
    } == {0, 1, 2, 3}


@pytest.mark.parametrize(
    "alternative", [["Title: Other work"], ["Source: Someone else"], ["Source: Aster, Fox"]]
)
def test_ambiguous_document_headers_do_not_authorize_extra_context(alternative):
    rows = ["Source: Aster, Fox", "Title: New bridges", *alternative, "Proposal 2: Test at high tide."]
    _, updated, old = _proposal_overview(rows)
    assert updated == old


def test_empty_leading_marker_cannot_be_substituted_with_a_title():
    positions, summary, old = _proposal_overview(
        [
            "Source: Aster, Fox",
            "Title: Growing wheat",
            "Proposal 1:",
            "Test the mulch in one field only.",
        ]
    )
    p = summary.points[0]
    assert p.labels == old.points[0].labels
    assert [positions[k] for k in p.labels] == [2, 3]
