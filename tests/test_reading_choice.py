from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_reading_desk import sample

from citeweave.briefing.choice import resolve_choice
from citeweave.briefing.contract import ReadRequest, SourceChoice


def sources(*names):
    return tuple(
        sample("UNCLASSIFIED").model_copy(update={"filename": name, "version_label": None}) for name in names
    )


FILES = sources("手册（公开版）.docx", "手册（内部版）.docx")


def select(q, files=FILES):
    request = ReadRequest(version_ids=tuple(d.version_id for d in files), question=q)
    return resolve_choice(files, request, uuid4(), None)


@pytest.mark.parametrize(
    "q,idx",
    [
        ("只看 A，概括要点", 0),
        ("只看 B，概括要点", 1),
        ("只看手册（内部版），开放时间是什么？", 1),
        ("问错了，我想问的是公开版，能去参观吗？", 0),
        ("换成内部版呢？", 1),
        ("公开版说几点关门？", 0),
    ],
)
def test_a_named_file_is_a_constraint_and_never_an_answer(q, idx):
    step = select(q)
    assert not step.issue
    assert step.choice.state == "named"
    assert step.choice.version_id == FILES[idx].version_id
    assert step.request.version_ids == (FILES[idx].version_id,)
    assert step.request.question.strip()


@pytest.mark.parametrize(
    "q", ["只看未发布版，全文", "只看 C，概括一下", "只看 A，换到 B。", "不要只看公开版，讲一下", "三份都看"]
)
def test_missing_negative_or_contradictory_choices_stop(q):
    x = select(q)
    assert x.issue and x.choice.state == "unclear" and not x.choice.scope(x.request.version_ids)


def test_ambiguous_aliases_do_not_pick_a_winner_by_source_order():
    a, b = sources("手册（校对版）.pdf", "计划（校对版）.pdf")
    for pair in ((a, b), (b, a)):
        assert select("只看校对版，哪些待定？", pair).issue
        assert select("只看手册（校对版），哪些待定？", pair).choice.version_id == a.version_id
        assert select("只看 B，哪些待定？", pair).choice.version_id == pair[1].version_id


def test_visible_order_matters_and_outside_versions_are_never_bound():
    q = ReadRequest(version_ids=tuple(v.version_id for v in FILES), question="只看 A")
    with pytest.raises(ValueError, match="scope_invalid"):
        resolve_choice(FILES[::-1], q, uuid4(), None)
    with pytest.raises(ValueError, match="choice_out_of_bounds"):
        SourceChoice(state="named", version_id=uuid4(), turn_id=uuid4()).scope(q.version_ids)
    with pytest.raises(ValidationError):
        SourceChoice(state="unclear", version_id=uuid4(), turn_id=uuid4())


def test_content_quotes_topics_and_actions_do_not_select_files():
    for q in (
        "只看上行功耗",
        "我想问的是隐私",
        "只看提案",
        "查找“只看 B”",
        "只看 A，修改我的设置",
        "AC 与 DC 有何不同",
    ):
        x = select(q)
        assert not x.choice and not x.issue
    assert select("两份都看，活动怎么报名？").choice.state == "all"
    assert not select("只看 A，概括要点", (sample(), sample())).choice


@pytest.mark.parametrize(
    "request_text,number,task",
    [
        ("第十次会议的决定是什么？", 10, "的决定是什么"),
        ("只看第 9 次例会，场地定了吗？", 9, "场地定了吗"),
        ("问错了，改看第十次。", 10, "概括要点"),
        ("改看第9次，场地呢？", 9, "场地呢"),
        ("只看山茶志愿组第十次例会，场地呢？", 10, "场地呢"),
    ],
)
def test_title_ordinal_is_independent_of_file_name_position_and_upload_order(request_text, number, task):
    for swap in (False, True):
        titles = ("山茶志愿组第十次例会纪要", "山茶志愿组第9次例会纪要")
        if swap:
            titles = titles[::-1]
        # File names are not sufficient to establish the number on the record.
        files = sources("第1份.docx", "第2份.docx")
        req = ReadRequest(version_ids=tuple(s.version_id for s in files), question=request_text)
        selected = resolve_choice(files, req, uuid4(), None, openings=lambda: titles)
        i = titles.index("山茶志愿组第十次例会纪要" if number == 10 else "山茶志愿组第9次例会纪要")
        assert selected.request.version_ids == (files[i].version_id,)
        assert selected.choice.record_number == number
        assert selected.request.question == task


@pytest.mark.parametrize(
    "q,titles",
    [
        ("只看第三次会议", ("竹林第一次会议", "竹林第二次会议")),
        ("只看松林第一次会议", ("竹林第一次会议", "竹林第二次会议")),
        ("改看第一次", ("竹林第一次会议", "竹林第一次会议")),
        ("按第一期简报", ("竹林第一次会议", "竹林第二次会议")),
        ("按第一次会议", ("竹林第一次会议", "松林第二次会议")),
        ("按第一次会议", ("竹林第一次会议", "竹林第二次会议草案")),
        ("按第一次会议", ("竹林第一次会议", "")),
        ("只看第一次会议，改看第二次会议", ("竹林第一次会议", "竹林第二次会议")),
        ("不要只看第一次会议", ("竹林第一次会议", "竹林第二次会议")),
        ("除了第一次会议", ("竹林第一次会议", "竹林第二次会议")),
        ("只看 A，按第一次会议", ("竹林第一次会议", "竹林第二次会议")),
        ("两份都看，只看第一次会议", ("竹林第一次会议", "竹林第二次会议")),
    ],
)
def test_ambiguous_or_unverified_record_never_falls_through_to_the_previous_scope(q, titles):
    req = ReadRequest(version_ids=tuple(s.version_id for s in FILES), question=q)
    result = resolve_choice(FILES, req, uuid4(), None, openings=lambda: titles)
    assert result.issue and not result.choice.scope(req.version_ids)


def test_no_title_inspection_for_an_ordinal_that_is_not_a_document():
    def unexpected():
        pytest.fail("unexpected title access")

    for question in (
        "第一次去要登记吗？",
        "查找“第二次会议”",
        "只看第一次申请的条件",
        "查找第二次报销的要求",
        "只看 A，列出三点",
        "只看第二次会议，删除我的设置",
    ):
        req = ReadRequest(version_ids=tuple(s.version_id for s in FILES), question=question)
        item = resolve_choice(FILES, req, uuid4(), None, openings=unexpected)
        assert not item.issue and not (item.choice and item.choice.record_number)
    assert select("未发布版说押金是多少？").issue
    assert (
        select(
            "只看竹林第一次会议纪要，概括一下", sources("竹林第一次会议纪要.docx", "竹林第二次会议纪要.docx")
        ).choice.state
        == "named"
    )
    with pytest.raises(ValidationError):
        SourceChoice(state="unclear", record_number=3, turn_id=uuid4())
    with pytest.raises(ValidationError):
        SourceChoice(state="named", version_id=uuid4(), turn_id=uuid4(), repeated=True)
