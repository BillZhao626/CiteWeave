"""A follow-up reads only the verified group, including negative and incomplete outcomes."""

from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_reading_desk import sample

from citeweave.briefing import decision_scope
from citeweave.briefing.contract import (
    ConditionGroup,
    ConditionLine,
    ConditionPassages,
    Reading,
    ReadingFocus,
    ReadRequest,
    ReadResult,
    Reference,
    SourceBrief,
    condition_digest,
)
from citeweave.settings import Settings


def example(sentence, caption="Agreement:"):
    src = sample("UNCLASSIFIED")
    root = uuid4()
    lines = tuple(ConditionLine(label=f"Q{i + 1}", text=t) for i, t in enumerate([caption, sentence]))
    refs = tuple(
        Reference(
            label=line.label,
            version_id=src.version_id,
            ordinal=i,
            block_id=f"p{i}",
            section="Thermal envelope",
            location=str(i),
            evidence_ids=(uuid4(),),
            text_sha256=sha256(line.text.encode()).hexdigest(),
        )
        for i, line in enumerate(lines)
    )
    groups = (ConditionGroup(anchor=1, references=refs),)
    q = ReadRequest(question="What does the report say about heat at 8 W?", version_ids=(src.version_id,))
    val = Reading(
        id=root,
        thread_id=root,
        kb_id=uuid4(),
        created_at=datetime.now(UTC),
        request=q,
        focus=ReadingFocus(topic="heat", terms=("heat",), origin="explicit", turn_id=root, purpose="find"),
        title="Heat",
        guidance="",
        documents=(SourceBrief(source=src, points=()),),
        claims=(),
        references=(),
        suggestions=(),
    )
    proof = ConditionPassages(
        method="quantity-context-v2",
        expression="8 W",
        groups=groups,
        view_sha256=condition_digest("8 W", groups, lines, val),
    )
    a = val.model_copy(update={"condition_passages": proof})
    child = ReadRequest(
        question="仍有哪些待确认的事项？", version_ids=q.version_ids, thread_id=root, expected_head=root
    )
    return a, child, lines


@pytest.mark.parametrize(
    ("statement", "role"),
    [
        ("For heat at 8 W the choice remains open.", "open"),
        ("Heat at 8 W needs to be confirmed by the lab.", "confirmation"),
        ("There is no consensus on whether to throttle at 8 W.", "consensus-gap"),
        ("For heat at 8 W, active cooling is supported.", "support"),
        ("Option A: active cooling at 8 W.", "option"),
        ("在 8 W 条件下，温升仍需确认。", "confirmation"),
        ("Neither cooling mode is supported.", None),
        ("The proposal was TBD but is now accepted.", None),
        ("Note: There is no evidence that the design is supported.", None),
        ("The design is not yet supported.", None),
        ("If needed, the value needs to be confirmed.", None),
        ("It is not true that the setting is TBD.", None),
        ("The FFS module is ready.", None),
        ("原稿中待定，现已确定。", None),
        ("Option C: using fans (withdrawn).", None),
        ("Should we check whether this is supported?", None),
        ("The new lab can confirm this.", None),
    ],
)
def test_status_cues_do_not_promote_unqualified_or_historical_text(statement, role):
    a, child, lines = example(statement)
    turn = uuid4()
    focus = decision_scope.intent(child, a, turn)
    assert focus and focus.turn_id == a.id
    b = decision_scope.build(a, child, turn, datetime.now(UTC), focus, lines)
    proof = b.condition_passages
    assert proof.groups == a.condition_passages.groups
    assert proof.review.parent_sha256 == a.condition_passages.view_sha256 != proof.view_sha256
    assert [(x.kind, x.label) for x in proof.review.signals] == ([(role, "Q2")] if role else [])
    assert not b.claims and not b.references and b.request.question == child.question
    assert ("不能据此认定" in b.guidance) == (role not in ("confirmation", "consensus-gap", "open"))
    ReadResult.model_validate_json(
        ReadResult(reading=b, excerpts=(), condition_lines=lines).model_dump_json()
    )
    assert decision_scope.intent(child.model_copy(update={"expected_head": b.id}), b, uuid4()) is None


def test_support_does_not_escape_declared_scope():
    a, _, lines = example("At 8 W passive cooling is supported.", caption="Proposal:")
    assert not decision_scope.signals(a.condition_passages, lines)


@pytest.mark.parametrize(
    "q",
    [
        "还有什么没定下来？",
        "那这些哪些还在讨论？",
        "哪些仍需讨论？",
        "What's still pending?",
        "What issues are unresolved?",
    ],
)
def test_ellipsis(q):
    a, b, _ = example("Thermal checks at 8 W remain open.")
    assert decision_scope.intent(b.model_copy(update={"question": q}), a, uuid4())


@pytest.mark.parametrize(
    "q",
    [
        "撤回限定，哪些还没定？",
        "换个话题，哪些待定？",
        "更正为零，还有哪些没定？",
        "在 12 W 下哪些还需要确认？",
        "方案 B 哪些还在讨论？",
        "我假设条件不变，有哪些未决问题？",
        "说说隔壁的接口还有哪些没定。",
        "Which tests are pending for the clock?",
        "Open issues for all files",
        "已经通过了什么？",
        "What was rejected?",
        "回到之前的议题，还有哪些待定？",
    ],
)
def test_unknown_subject_or_operation_is_not_a_scoped_follow_up(q):
    a, b, _ = example("Active cooling at 8 W remains open.")
    assert not decision_scope.intent(b.model_copy(update={"question": q}), a, uuid4())


def test_links_editions_and_intact_lines_are_part_of_the_receipt():
    assert Settings.model_fields["reading_decision_scope_enabled"].default is False
    parent, request, lines = example("The 8 W mode needs to be confirmed.")
    for part in (
        dict(thread_id=uuid4()),
        dict(version_ids=(uuid4(),)),
        dict(expected_head=uuid4()),
        dict(reply_to=uuid4()),
    ):
        assert not decision_scope.intent(request.model_copy(update=part), parent, uuid4())
    turn = uuid4()
    focus = decision_scope.intent(request, parent, turn)
    val = decision_scope.build(parent, request, turn, datetime.now(UTC), focus, lines)
    data = ReadResult(reading=val, excerpts=(), condition_lines=lines).model_dump(mode="json")
    for field, new in (("parent", str(uuid4())), ("parent_sha256", "f" * 64), ("signals", [])):
        broken = deepcopy(data)
        broken["reading"]["condition_passages"]["review"][field] = new
        with pytest.raises(ValidationError):
            ReadResult.model_validate(broken)
    data["condition_lines"][1]["text"] = "Unconditional approval."
    with pytest.raises(ValidationError):
        ReadResult.model_validate(data)
