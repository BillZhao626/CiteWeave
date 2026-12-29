"""Original measurement and source-identity controls. No product score from fixtures."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_reading_desk import sample
from test_reading_evolution import ATOM, fragment

from citeweave.briefing.condition_passages import _group, groups
from citeweave.briefing.contract import (
    ConditionGroup,
    ConditionLine,
    ConditionPassages,
    Reference,
    condition_digest,
)
from citeweave.briefing.focus import pattern
from citeweave.briefing.quantity import criterion, matches
from citeweave.briefing.research_notation import inline_views, replay_notation
from citeweave.briefing.sources import Document, Unit
from citeweave.settings import Settings


def test_off_by_default():
    assert Settings.model_fields["reading_condition_passages_enabled"].default is False


@pytest.mark.parametrize(
    ("question", "candidate", "other"),
    [
        ("回波至少 8 毫秒有要求吗？", "For echo ≥ 8.0 ms, check the appendix.", "Echo >8ms."),
        ("纹波不超过 50 mV 时呢？", "Echo at most 50mV.", "Echo at least 50 mV."),
        ("回波低于 3.2 分贝？", "Echo below 3.20 dB.", "Echo below 3.2 dBm."),
        ("范围 6 到 9 米", "Test the echo at 6–9 m.", "Echo at 6–19 m."),
        ("码字长 7 至 12 位，怎么测？", "For 7-12 echo bits, measure loss.", "For echo, 7-12 spare bits."),
        ("超过 28 比特", "For echo (i.e., larger than 28 bits), test both.", "Echo up to 28 bits."),
        ("功率 16 mW", "Echo 16 mW.", "Echo 16 MW."),
    ],
)
def test_same_range_direction_unit_and_explicit_infix(question, candidate, other):
    m = criterion(question)
    assert m and m.raw in question
    target = pattern(("echo",))
    assert matches(candidate, target, m.quantity)
    assert not matches(other, target, m.quantity)


@pytest.mark.parametrize(
    "ambiguous",
    [
        "不应高于 12 dB",
        "between -2 and 5 ms or 10 ms",
        "- 2 mW",
        "3 位工程师",
        "第 7 位",
        "8ms - 16ms",
        "6~4 m",
        "预计 10 bits/s",
        "18 bits per second",
        "10,000 kg",
        "around 4 kg",
        "not over 20 ms",
        "3/4 V",
        "从 -1 到 2 V",
        "要 12% 还是 6%？",
        "1 ms ± 0.5 ms",
        "约 12 dBm",
        "7m²",
        "5.4.3 ms",
    ],
)
def test_unsupported_expression_keeps_the_regular_reader(ambiguous):
    assert not criterion(ambiguous)


@pytest.mark.parametrize(
    "source",
    [
        "Echo rule. repeat 5 ms.",
        "Echo window。数据到 5 ms。",
        "Echo rule; repeat 5 ms.",
        "Echo 15 ms.",
        "Echo2 takes 5ms.",
        "Echo was not measured at 0.5 ms.",
        "Echo 5 ms/s.",
    ],
)
def test_no_cross_sentence_or_partial_number(source):
    assert not matches(source, pattern(("echo",)), criterion("5 ms").quantity)


def prose(*rows):
    return Document(
        sample("UNCLASSIFIED"),
        tuple(
            Unit(i, f"word/document.xml:/document/body/p[{i + 1}]", t, str(i + 1), numbering=n)
            for i, (t, n) in enumerate(rows)
        ),
    )


def context(doc):
    return _group(doc, doc.units[1], None)


def test_a_nested_note_does_not_end_the_list_and_outer_exception_stays_visible():
    doc = prose(
        ("Decision:", None),
        ("For echo under 8 ms, use the following:", None),
        ("Use two windows", (4, 0)),
        ("Note: include a sync interval.", (4, 1)),
        ("Log the channel", (4, 0)),
        ("Exception: unsupported clocks are excluded.", None),
        ("Proposal: defer logging.", None),
    )
    assert context(doc).positions == tuple(range(6))
    # A verified older display must not be replaced by a shorter excerpt.
    assert _group(doc, doc.units[1], 6) is None


def test_nested_numbering_can_change_series_but_a_new_root_cannot_be_assigned():
    doc = prose(
        ("Decision:", None),
        ("For echo 6 ms,", None),
        ("Choose a mode", (7, 0)),
        ("Option one", (9, 1)),
        ("Option two", (9, 1)),
        ("Save the trace", (9, 0)),
        ("Note: not an instruction to deploy.", None),
    )
    assert context(doc).positions == tuple(range(7))
    ambiguous = replace(doc, units=doc.units[:3] + (replace(doc.units[3], numbering=(8, 0)),))
    assert context(ambiguous) is None
    assert _group(ambiguous, ambiguous.units[1], 2).positions == (0, 1, 2)


@pytest.mark.parametrize(
    "change",
    [
        {"level": 1},
        {"table": True},
        {"eligible": False},
        {"section": 1},
        {"boundary": True},
        {"block_id": "word/document.xml:/document/body/p[5]"},
        {"block_id": "word/document.xml:/document/body/p[3]#representation[0:10]"},
    ],
)
def test_neither_gaps_nor_partial_answers_can_cross_into_another_object(change):
    doc = prose(
        ("Decision:", None), ("For echo 6 ms,", None), ("Read this:", (7, 0)), ("Do not include.", (7, 0))
    )
    assert (
        context(replace(doc, units=doc.units[:2] + (replace(doc.units[2], **change),) + doc.units[3:]))
        is None
    )


def test_no_partial_list_if_a_later_numbered_member_is_opaque_or_the_list_exceeds_budget():
    doc = prose(("Decision:", None), ("At 8 ms,", None), ("First.", (11, 0)), ("Second.", (11, 0)))
    assert context(replace(doc, units=doc.units[:3] + (replace(doc.units[3], eligible=False),))) is None
    assert context(prose(("Decision:", None), ("For 6 ms,", None), *(("row", (1, 0)),) * 17)) is None
    assert context(prose(("Decision:", None), ("For 6 ms,", None), ("x" * 5400, (1, 0)))) is None


def test_two_declarations_preserve_a_negative_statement_and_a_different_outcome():
    doc = prose(
        ("Conclusion:", None),
        ("No agreement on improvements for echo in 12–18 ms.", None),
        ("Decision:", None),
        ("For echo in 12–18 ms, keep the current design.", None),
    )
    base = SimpleNamespace(claims=(), references=(), focus=SimpleNamespace(terms=("echo",)))
    assert [g.positions for g in groups(doc, base, criterion("12到18毫秒"))] == [(0, 1), (2, 3)]


@pytest.mark.parametrize("tag", ["sub", "sup"])
def test_canonical_math_replay_preserves_sub_and_sup_without_inventing_a_second_source(tag):
    wrapper = "sSub" if tag == "sub" else "sSup"
    args = fragment(f"<m:{wrapper}><m:e>{ATOM}</m:e><m:{tag}>{ATOM}</m:{tag}></m:{wrapper}>")
    block = args[2][0]
    projected = inline_views(*args)[block["block_id"]]
    assert projected and replay_notation(block["text"]) == projected
    assert any(p.kind == tag for p in projected)
    with pytest.raises(ValueError):
        replay_notation(block["text"].split("m:oMath")[0] + "malformed\n")


def test_reading_positions_are_ordered_scoped_and_contiguous():
    version = uuid4()
    ref = Reference(
        label="Q1",
        version_id=version,
        ordinal=7,
        block_id="p7",
        location="7",
        section="Body",
        evidence_ids=(uuid4(),),
        text_sha256=sha256(b"hello").hexdigest(),
    )
    end = ref.model_copy(update={"label": "Q2", "ordinal": 8, "block_id": "p8", "location": "8"})
    lines = (ConditionLine(label="Q1", text="hello"), ConditionLine(label="Q2", text="hello"))

    def stored(second):
        parts = (ConditionGroup(anchor=7, references=(ref, second)),)
        return ConditionPassages(
            method="quantity-context-v1",
            expression="1 kg",
            groups=parts,
            view_sha256=condition_digest("1 kg", parts, lines),
        )

    assert stored(end).links() == (ref, end)
    for change in ({"ordinal": 9}, {"label": "Q1"}, {"version_id": uuid4()}):
        with pytest.raises(ValidationError):
            stored(end.model_copy(update=change))
