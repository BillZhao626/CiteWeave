"""Original tiny numbered proposals, unrelated to any live demo documents."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_office_parsing import archive, docx_parts, relationship
from test_reading_desk import doc

from citeweave.briefing.choice import resolve_choice
from citeweave.briefing.contract import ListMarker, ReadRequest
from citeweave.briefing.focus import route
from citeweave.briefing.numbering import word_body
from citeweave.briefing.submissions import (
    build_submissions,
    common_focus,
    continues_attribute,
    proposal_plan,
    statements,
)
from citeweave.office_parsing import W


def native(override="", extra="", mode="Internal", fmt="decimal", paragraph="", template="Proposal %1:"):
    rows = docx_parts(
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="11"/>'
        + paragraph
        + "</w:numPr></w:pPr><w:r><w:t>Recommend field trials.</w:t></w:r></w:p>"
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="11"/></w:numPr></w:pPr><w:r><w:t>Only in winter.</w:t></w:r></w:p>'
    )
    rows["word/_rels/document.xml.rels"] = relationship("numbering.xml", "numbering", TargetMode=mode)
    rows["[Content_Types].xml"] = rows["[Content_Types].xml"].replace(
        "</Types>",
        '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/></Types>',
    )
    rows["word/numbering.xml"] = (
        f'<w:numbering xmlns:w="{W}"><w:abstractNum w:abstractNumId="5"><w:lvl w:ilvl="0"><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{template}"/></w:lvl></w:abstractNum><w:num w:numId="11"><w:abstractNumId w:val="5"/>{override}</w:num>{extra}</w:numbering>'
    )
    return archive(rows), {name: sha256(data.encode()).hexdigest() for name, data in rows.items()}


def test_template_is_bound_to_main_part_and_numbering_not_inserted_into_body():
    raw, hashes = native()
    out = {}
    body = word_body(raw, hashes, markers=out)
    assert len(out) == 1
    assert out["/document/body/p[1]"] == ListMarker(
        number_id=11, definition=5, template="Proposal %1:", sha256=hashes["word/numbering.xml"]
    )
    assert "Proposal" not in "".join(body.itertext())
    for key in ("word/_rels/document.xml.rels", "word/numbering.xml", "word/document.xml"):
        with pytest.raises(ValueError, match="reading_numbering_changed"):
            word_body(raw, {**hashes, key: "a" * 64}, markers={})


@pytest.mark.parametrize(
    "delta",
    [
        dict(override='<w:lvlOverride w:ilvl="0"><w:startOverride w:val="5"/></w:lvlOverride>'),
        dict(extra='<w:num w:numId="11"><w:abstractNumId w:val="5"/></w:num>'),
        dict(extra='<w:abstractNum w:abstractNumId="5"/>'),
        dict(mode="External"),
        dict(fmt="bullet"),
        dict(template="Proposal %1-%2:"),
        dict(paragraph='<w:numId w:val="8"/>'),
        dict(paragraph="<w:ins/>"),
    ],
)
def test_ambiguous_lists_never_supply_a_role(delta):
    raw, hashes = native(**delta)
    out = {}
    word_body(raw, hashes, markers=out)
    assert not out


def numbered(text, kind="Proposal", level=0):
    proof = ListMarker(number_id=5, definition=7, template=kind + " %1:", sha256="1" * 64)
    return (text, dict(numbering=(5, level), marker=proof if not level else None))


def paper(*rows, author="Umbra"):
    return doc(["Source: " + author, "Title: Soil trials", *rows], "VENDOR_CONTRIBUTION", author)


def test_first_level_qualifications_do_not_become_independent_proposals():
    d = paper(
        numbered("We should evaluate AB9 using both methods:"),
        numbered("Only with treated water.", level=1),
        numbered("A second set of downstream samples may be added.", level=1),
        numbered("A separate AB9 evaluation should focus on clay."),
        numbered("AB9 did not reproduce the effect.", "Observation"),
        numbered("Proposal 6: Test every field.", "Observation"),
        numbered("All AB9 trials have been approved.", "Decision"),
    )
    items = statements(d)
    assert [p.kind for p in items] == ["proposal", "proposal", "observation"]
    assert [u.pos for u in items[0].details] == [3, 4]
    assert items[1].body.pos == 5 and not items[1].details


def test_broken_or_overlong_children_cannot_be_silently_cut_off():
    broken = paper(
        numbered("Timing constraints for evaluation:"),
        ("Only", dict(numbering=(5, 1), boundary=True, eligible=False)),
    )
    assert not statements(broken)
    long = paper(
        numbered("Recommended tests:"), *(numbered("Use the same humidity.", level=1) for _ in range(13))
    )
    assert not statements(long)


def ask(papers, question, prior=None, selected=None, aliases=None):
    selector = selected or papers
    ids = tuple(d.source.version_id for d in selector)
    turn = uuid4()
    request = ReadRequest(version_ids=ids, question=question)
    scope = resolve_choice(
        tuple(d.source for d in selector),
        request,
        turn,
        prior,
        publisher_aliases={},
        continue_attribute=continues_attribute(request, prior, aliases or {}),
    )
    assert not scope.issue
    query = scope.request
    ds = tuple(p for p in papers if p.source.version_id in query.version_ids)
    raw, _ = route(query, turn, prior)
    pair = proposal_plan(ds, query, turn, prior, raw, aliases or {}, contrast=scope.contrast)
    if not pair:
        return None
    f, plan = pair
    assert build_submissions(ds, f) == plan
    return SimpleNamespace(
        request=request, id=turn, focus=f, choice=scope.choice, effective_ids=query.version_ids, plan=plan
    )


def test_signed_comparison_switches_aspect_without_widening_scope():
    a = paper("Proposal 1: Evaluate AB9 with humidity sensors.", author="Old")
    b = paper(
        numbered("AB9 evaluation should measure complexity at constant pressure:"),
        numbered("Use a humidity sensor.", level=1),
        numbered("Test AB9 moisture resistance with small sensors."),
        numbered("AB9 shows lower complexity in our measurements.", "Observation"),
        numbered("Measure CD7 moisture with a directional sensor."),
        author="Bramble, Berry",
    )
    c = paper(
        "Proposal 1: AB9 evaluation should be performed twice.",
        "Proposal 2: Test the average complexity of AB9 in the final evaluation.",
        author="Cyan",
    )
    glossary = {"防潮": ("moisture",)}
    all_papers = (a, b, c)
    p = ask(all_papers, "想比较 Bramble 和 Cyan，两家对 AB9 评估有何建议？")
    assert p.choice.group == p.effective_ids == (b.source.version_id, c.source.version_id)
    assert len(p.plan.documents) == 2 and p.plan.documents[0].points[0].marker
    assert "复杂度" in p.plan.guidance
    assert len(p.plan.documents[0].points[0].continuation) == 1
    assert (c.source.version_id, 3) in p.plan.wanted
    more = ask(all_papers, "它们对复杂度的建议呢？", p)
    assert (
        more.focus.origin == "continued"
        and more.focus.topic == "AB9"
        and more.focus.refinements == ("复杂度",)
    )
    assert more.effective_ids == p.effective_ids
    narrow = ask(all_papers, "只看 Bramble 那份，它的防潮建议是什么？", more, aliases=glossary)
    assert narrow.effective_ids == (b.source.version_id,)
    assert narrow.focus.refinements == ("防潮",)
    assert narrow.plan.documents[0].source.label == "Bramble, Berry"
    assert (b.source.version_id, 4) in narrow.plan.wanted
    assert (b.source.version_id, 6) not in narrow.plan.wanted
    assert (b.source.version_id, 5) not in narrow.plan.wanted
    all_sources = resolve_choice(
        tuple(s.source for s in all_papers),
        p.request.model_copy(update={"question": "回到三家，各自提了什么？"}),
        uuid4(),
        narrow,
        publisher_aliases={},
    )
    assert all_sources.choice.state == "all" and all_sources.request.version_ids == p.request.version_ids
    assert "三家" not in all_sources.request.question


def test_cross_document_observations_cannot_fill_missing_proposal():
    a = paper(numbered("Evaluate ZZ7 with water."), author="Hillside")
    b = paper(
        numbered("Evaluate ZZ7 after a trial.", "Observation"),
        numbered("Test a different coating."),
        author="Dew",
    )
    result = ask((a, b), "分别说说两家对 ZZ7 评估的建议？")
    assert result.plan.documents[0].points
    assert not result.plan.documents[1].points
    assert "部分材料" in result.plan.guidance
    assert not ask((b,), "说说 ZZ7 评估的建议？")
    assert not ask((a,), "ZZ7 评估的建议是否已经采纳？")
    assert not ask((a,), "把 ZZ7 评估的建议写入我的偏好")
    mismatch = replace(a, source=a.source.model_copy(update={"publisher": "Bramble"}))
    assert not ask((mismatch,), "说说 ZZ7 评估的建议？")


def test_presentation_of_reference_never_invents_a_timeline_or_swaps_roles():
    from citeweave.briefing.contract import ReadPoint
    from citeweave.briefing.review import assess

    raw, kw = numbered(
        "The AX procedure should be used to evaluate P3, while BY results may serve as a reference."
    )
    point = ReadPoint(category="proposal", summary="test", labels=("E1",), marker=kw["marker"])

    def errors(note):
        return assess(point, {"E1": raw}, note).issues

    valid = "采用AX评估P3，BY结果可作为参考。"
    assert not errors(valid)
    assert not errors(valid.replace("，", ","))
    assert errors(valid + "试验阶段，尚未完成评估。") == ("added_progress",)
    assert "added_progress" in errors(valid + "目前已经完成评估。")
    assert "reference" in errors("采用BY评估P3，AX结果可作为参考。")
    assert "reference" in errors("用AX和BY评估P3。")
    assert "subject" in errors("采用AX评估P3，其他结果可作为参考。")


def test_proposal_references_retain_unqualified_parameter_sequence():
    from citeweave.briefing.contract import ReadPoint
    from citeweave.briefing.review import assess

    text, kw = numbered("Use a sequence of 4, 6, 9, then 10 to test AZ2.")
    p = ReadPoint(category="proposal", summary="test", labels=("E1",), marker=kw["marker"])
    assert not assess(p, {"E1": text}, "用4、6、9、10的顺序测试AZ2。").issues
    assert "parameter_order" in assess(p, {"E1": text}, "用4、9、6、10的顺序测试AZ2。").issues
    assert "parameter_order" in assess(p, {"E1": text}, "用4、6、10的顺序测试AZ2。").issues


def test_matched_comparison_is_balanced_and_follow_up_keeps_the_authors():
    a = paper("Proposal 1: Limit costs for TG1.", author="Orchid")
    b = paper(
        "Proposal 1: Introduce AB9 trials at low humidity.",
        "Proposal 2: Evaluate PG7 at two sites with constant costs.",
        "Proposal 3: Evaluate PG7 only on coarse soil.",
        author="Salix",
    )
    c = paper(
        numbered("Evaluate PG7 on clay and measure costs."),
        numbered("Evaluate PG7 on chalk at a fixed temperature."),
        author="Clover",
    )
    seen = (a, c, b)
    start = ask(seen, "Salix 和 Clover 的方案有什么区别？")
    assert start.focus.origin == "matched" and start.focus.topic == "PG7"
    assert start.focus.refinements == ("评估",)
    assert start.effective_ids == tuple(d.source.version_id for d in (c, b))
    assert "共同议题举例" in start.plan.title
    assert start.plan.suggestions[0] == "那费用方面呢？"
    for question in ("那费用方面呢？", "那平均费用呢？", "两家都提到费用吗？"):
        now = ask(seen, question, start)
        assert now.effective_ids == start.effective_ids
        assert now.focus.topic == "PG7" and now.focus.refinements == ("费用",)
        assert now.choice.turn_id == start.id and now.focus.turn_id == start.id
    explicit = ask(seen, "Orchid 对 TG1 费用有什么建议？", start)
    assert explicit.focus.topic == "TG1" and explicit.effective_ids == (a.source.version_id,)
    other = ask(seen, "Salix 和 Clover 对 AB9 分别提了什么？")
    assert other.focus.origin == "explicit" and other.focus.topic == "AB9"
    assert not other.plan.documents[0].points


def test_disagreement_in_group_count_is_not_a_scope_switch():
    docs = tuple(
        paper("Proposal 1: Evaluate TG1 performance.", author=x)
        for x in ("Orchid", "Clover", "Salix", "Holly")
    )
    start = ask(docs, "Orchid 和 Clover 对 TG1 分别提了什么？")
    request = start.request.model_copy(update={"question": "这三家分别怎么说的？"})
    resolved = resolve_choice(tuple(d.source for d in docs), request, uuid4(), start, publisher_aliases={})
    assert resolved.issue and resolved.choice.state == "unclear"
    for q in (
        "那另一家费用方面呢？",
        "那外部公司的费用呢？",
        "取消限定，费用方面呢？",
        "换个话题，平均费用呢？",
        "只看 C，费用呢？",
    ):
        assert not continues_attribute(request.model_copy(update={"question": q}), start, {})
    assert not continues_attribute(
        request.model_copy(update={"question": "那费用呢？", "version_ids": request.version_ids[::-1]}),
        start,
        {},
    )


def test_shared_examples_do_not_turn_summaries_mentions_or_ties_into_topics():
    p = "Evaluate PG7 on three farms."
    a = paper(
        "Proposal 1: " + p,
        "Proposal 2: " + p,
        numbered("Evaluate PG7 by weight.", "Observation"),
        author="Reed",
    )
    b = paper(numbered(p), numbered("Evaluate PG7 manually."), author="Moss")
    assert common_focus((a, b), uuid4()) is None
    c = paper(
        numbered("Evaluate PG7 with UV3 at night."), numbered("Evaluate UV3 with PG7 twice."), author="Bark"
    )
    d = paper(numbered("Evaluate PG7 and UV3 manually."), numbered("Evaluate PG7 and UV3 separately."))
    assert common_focus((c, d), uuid4()) is None
    assert common_focus((d, d), uuid4()) is None
    assert common_focus((a,), uuid4()) is None
