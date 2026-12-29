"""A mention can guide a reader to the source. It cannot resolve a condition."""

import pytest
from pydantic import ValidationError

from citeweave.briefing.contract import ConditionGroup, ConditionPassages, Reference
from citeweave.briefing.quantity import asked_value
from citeweave.settings import Settings


def test_location_opt_in():
    assert Settings(_env_file=None).reading_quantity_review_enabled is False


@pytest.mark.parametrize(
    "question",
    [
        "compare DAC at 60 kHz or 63 kHz",
        "from 5–8 mV",
        "baseline 5 mV/s",
        "−3.2 V",
        "0.2e-8 A",
        "fifty one W",
        "delay and area",
    ],
)
def test_keep_ambiguous_and_composite_queries_on_the_old_path(question):
    assert asked_value(question) is None


@pytest.mark.parametrize(
    "question,original,needle",
    [
        ("DSP 在 7 毫秒下是什么状态？", "The delay did not exceed seven ms before reset.", "seven ms"),
        ("At 1.25 V?", "ADC input ≤ 1.250 V (open circuit).", "1.250 V"),
        ("电机 0 W 的条件", "The motor draws ZERO W with the drive disabled.", "ZERO W"),
        ("6G 天线指向增益 3 dB 的条件？", "Approximately 3dB under one setup.", "3dB"),
        ("2 分贝在什么范围内？", "🚀 RF test\n2\u00a0dB at the lower bound.", "2\u00a0dB"),
        ("12 kHz 的输入", "below 12.0 kHz", "12.0 kHz"),
    ],
)
def test_ordinary_question_and_unconverted_measurement(question, original, needle):
    value = asked_value(question)
    assert value
    where = value.location(original)
    assert where is not None and original[slice(*where)] == needle


@pytest.mark.parametrize(
    "source",
    [
        "0.7 V",
        "27 V",
        "1e7 V",
        "V7 V",
        "+ 7 V",
        "±7 V",
        "7 v",
        "7 V/mm",
        "7 V⋅s",
        "7 V ∙ s",
        "7 V*ms",
        "7 V⁴",
        "7 V⁄Hz",
        "7 VA",
        "7 V / step",
        "7 V²",
        "7 mV",
        "7,7 V",
        "3–7 V",
        "point seven V",
        "twenty-seven V",
        "thirty seven V",
    ],
)
def test_do_not_match_a_suffix_or_different_scale(source):
    value = asked_value("voltage at 7 V")
    assert value and value.location(source) is None


def test_ordinary_group_cannot_accept_offsets_or_unbound_count():
    from uuid import uuid4

    ref = Reference(
        label="Q1",
        version_id=uuid4(),
        ordinal=4,
        block_id="p",
        location="body",
        section="",
        evidence_ids=(uuid4(),),
        text_sha256="a" * 64,
    )

    def sample(method="value-locations-v1", matched=1, span=(0, 3), stamp=None):
        return ConditionPassages(
            method=method,
            expression="3 A",
            matched_paragraphs=matched,
            groups=(ConditionGroup(anchor=4, references=(ref,), match_span=span),),
            view_sha256="b" * 64,
            projection_stamp=stamp,
        )

    assert sample().groups[0].match_span == (0, 3)
    for args in (
        dict(matched=None),
        dict(span=None),
        dict(span=(3, 3)),
        dict(span=(-1, 3)),
        dict(span=(2, 5401)),
        dict(stamp="a" * 64),
        dict(method="quantity-context-v2"),
        dict(method="quantity-context-v1", matched=None),
    ):
        with pytest.raises(ValidationError):
            sample(**args)
