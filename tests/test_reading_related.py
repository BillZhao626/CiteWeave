"""An additional condition is exact, local, and visibly separate."""

from dataclasses import replace
from uuid import uuid4

import pytest

from citeweave.briefing.contract import ReadingFocus, ReadSource
from citeweave.briefing.related import _split_boundary, companion
from citeweave.briefing.sources import Document, Unit


def fixture():
    source = ReadSource(
        version_id=uuid4(),
        filename="表演观摩须知.pdf",
        sequence=1,
        kind="UNCLASSIFIED",
        source_sha256="0" * 64,
        canonical_sha256="1" * 64,
        publisher=None,
        version_label=None,
        catalogue_status=None,
        format="PDF",
        blocks=6,
        considered=6,
        sections=2,
        gaps=0,
        matched=0,
        label="观摩须知",
    )
    doc = Document(
        source,
        (
            Unit(0, "a", "入场要求", "p1", 1, 0),
            Unit(1, "b", "观众必须自行登记，不允许他人预约。", "p1", section=0),
            Unit(2, "c", "使用线上表格登记。", "p1", section=0),
            Unit(3, "d", "特殊情形", "p3", 1, 3),
            Unit(4, "e", "领队可以为已登记的团队成员预约。", "p3", section=3),
            Unit(5, "f", "办理时请携带团队凭证。", "p3", section=3),
        ),
    )
    focus = ReadingFocus(
        topic="预约", terms=("预约",), origin="explicit", turn_id=uuid4(), purpose="find", target="passage"
    )
    return doc, focus


def test_preserve_a_separate_complete_condition_and_its_own_heading():
    doc, focus = fixture()
    assert companion(doc, focus, "怎么预约", doc.units[1]) == doc.units[3:]
    overlap = focus.model_copy(update={"topic": "人预约", "terms": ("人预约",)})
    assert companion(doc, overlap, "能否让别人预约", doc.units[1]) == doc.units[3:]
    assert not companion(doc, overlap, "人预约", doc.units[1])
    assert not _split_boundary("未成年人入场", "成年人")


@pytest.mark.parametrize(
    ("position", "update"),
    [
        (3, dict(level=2)),
        (3, dict(eligible=False)),
        (3, dict(text="其他展馆")),
        (4, dict(table=True)),
        (4, dict(section=0)),
        (4, dict(boundary=True)),
        (4, dict(text="领队可以不带身份证。")),
        (5, dict(eligible=False)),
        (5, dict(text="大厅有饮用水。")),
        (5, dict(text="字" * 821)),
    ],
)
def test_do_not_synthesize_a_general_policy_from_another_section(position, update):
    doc, focus = fixture()
    rows = list(doc.units)
    rows[position] = replace(rows[position], **update)
    assert not companion(Document(doc.source, tuple(rows)), focus, "怎么预约", rows[1])


def test_decline_scoped_or_ambiguous_conditions():
    d, f = fixture()
    for change in [
        {"refinements": ("周日",)},
        {"target": "clock"},
        {"purpose": "status"},
        {"aspects": ("其他",)},
    ]:
        assert not companion(d, f.model_copy(update=change), "怎么预约", d.units[1])
    for change in [{"kind": "VENDOR_CONTRIBUTION"}, {"gaps": 1}]:
        assert not companion(Document(d.source.model_copy(update=change), d.units), f, "怎么预约", d.units[1])
    extra = (Unit(6, "g", "例外", "p4", 1, 6), Unit(7, "h", "可以现场预约。", "p4", section=6))
    assert not companion(Document(d.source, d.units + extra), f, "怎么预约", d.units[1])
