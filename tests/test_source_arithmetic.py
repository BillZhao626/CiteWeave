"""Exact substitution, units, source identity and refusal to infer missing inputs."""

import json
from types import SimpleNamespace as NS

import pytest

from citeweave.generation_context import generation_user_content
from citeweave.settings import settings
from citeweave.source_arithmetic import (
    UnverifiableCalculation,
    calculate_source_assignment,
    source_arithmetic_witnesses,
)


def test_complete_source_assignment_computes_literal_rtt_parameters_without_protocol_special_case():
    quote = "PTO = smoothed_rtt + max(4*rttvar, kGranularity) + max_ack_delay"
    question = "smoothed_rtt=40ms、rttvar=5ms、kGranularity=1ms、max_ack_delay=25ms"
    result = calculate_source_assignment(question, quote)
    assert result["result"] == dict(numerator=85, denominator=1, unit="ms")
    assert "NOT_INFERRED" in result["applicability"]
    assert result["source_assignment"] == quote
    assert all(question[b["start"] : b["end"]] == b["literal"] for b in result["input_bindings"])
    # A second real erroneous answer's 60+25=86 is an exact, unit-safe subexpression.
    assert (
        calculate_source_assignment("base=60ms, delay=25ms", "duration = base + delay")["result"]["numerator"]
        == 85
    )


@pytest.mark.parametrize(
    "question,expected",
    [
        ("a=40ms,b=0ms,g=1ms,d=25ms", 66),
        ("a=40ms,b=5ms,g=25ms,d=0ms", 65),
        ("a=0.04s,b=0.005s,g=0.001s,d=0.025s", 85),
        ("a=40ms,b=5000us,g=1ms,d=25ms", 85),
    ],
)
def test_floor_boundary_zero_and_explicit_unit_conversion(question, expected):
    result = calculate_source_assignment(question, "duration = a + max(4*b, g) + d")["result"]
    # a determines display unit; all cases are time quantities.
    value = result["numerator"] / result["denominator"]
    assert value * (1000 if result["unit"] == "s" else 1) == expected


def test_dimensionless_backoff_is_explicit_and_missing_zero_is_never_inferred():
    quote = "duration = (a + max(4*b, g)) * 2**count"
    assert calculate_source_assignment("a=40ms,b=5ms,g=1ms,count=2", quote)["result"]["numerator"] == 240
    with pytest.raises(UnverifiableCalculation, match="missing.*count"):
        calculate_source_assignment("a=40ms,b=5ms,g=1ms，无退避", quote)


def test_decimal_source_literal_retains_its_exact_value_without_float_rounding():
    result = calculate_source_assignment("a=1s", "x = a * 0.1000000000000000001")["result"]
    assert result == dict(numerator=1000000000000000001, denominator=10**19, unit="s")


@pytest.mark.parametrize(
    "question,formula",
    [
        ("a=40ms,b=1bytes", "x = a + b"),
        ("a=40ms,a=50ms,b=1ms", "x = a + b"),
        ("a=40ms,b=unknown", "x = a + b"),
        ("a=40ms*100,b=1ms", "x = a + b"),
        ("a=40 ms * 100,b=1ms", "x = a + b"),
        ("a=40 milliseconds,b=1ms", "x = a + b"),
        ("a=-40ms,b=1ms", "x = a + b"),
        ("a=40ms", "x = a + 25"),  # no inferred unit for the bare source literal
        ("a=40ms,b=0", "x = a / b"),
        ("a=40ms,count=100000", "x = a * 2**count"),
        ("a=40ms", "x = a + 1e999"),
        ("a=40ms", "x = a; y = 5"),
        ("a=40ms", "x = __import__('os').system('anything')"),
        ("a=40ms", "x = sum([a])"),
        ("a=40ms", "x = a + True"),
        ("a=40ms", "x = a * 0x10"),
    ],
)
def test_unsafe_incomplete_ambiguous_or_unit_inconsistent_computations_have_no_witness(question, formula):
    with pytest.raises(UnverifiableCalculation):
        calculate_source_assignment(question, formula)


def evidence_context():
    quote = "delay = a + max(4*b, g) + d"
    citation = NS(
        label="E1", evidence_id="immutable-atom", document_version_id="version-1", span=NS(quote=quote)
    )
    pack = json.dumps(dict(evidence=[dict(label="E1", text=quote)]))
    return pack, citation


def test_only_actual_citation_bound_quote_can_authorize_arithmetic():
    pack, citation = evidence_context()
    result = source_arithmetic_witnesses("a=40ms,b=5ms,g=1ms,d=25ms", pack, (citation,))
    assert len(result) == 1 and result[0]["evidence_id"] == citation.evidence_id
    assert result[0]["result"]["numerator"] == 85
    with pytest.raises(UnverifiableCalculation, match="context_citation_mismatch"):
        source_arithmetic_witnesses("a=40ms", pack, ())
    citation.span.quote = "a different rule"
    with pytest.raises(UnverifiableCalculation, match="context_citation_mismatch"):
        source_arithmetic_witnesses("a=40ms", pack, (citation,))


def test_opt_in_keeps_original_question_pack_and_disabled_input_exact(monkeypatch):
    pack, citation = evidence_context()
    question = "a=40ms,b=5ms,g=1ms,d=25ms"
    context = NS(
        original_question=question,
        retrieval_query=question,
        interpretation=NS(mode="USE_ORIGINAL", topic_relation="shift", facts=[]),
        history=[],
        working_state=[],
        evidence=NS(pack=NS(prompt_json=pack), citations=(citation,)),
    )
    monkeypatch.setattr(settings(), "generation_arithmetic_witnesses", False)
    before = generation_user_content(context)
    monkeypatch.setattr(settings(), "generation_arithmetic_witnesses", True)
    after = generation_user_content(context)
    intent, actual_pack = after.split("\n", 1)
    assert actual_pack == pack and json.loads(intent)["original_question"] == question
    assert json.loads(intent)["verified_arithmetic"][0]["result"]["numerator"] == 85
    context.original_question = "no literal parameter assignments"
    without_inputs = generation_user_content(context)
    assert "verified_arithmetic" not in json.loads(without_inputs.split("\n", 1)[0])
    context.original_question = question
    monkeypatch.setattr(settings(), "generation_arithmetic_witnesses", False)
    assert generation_user_content(context) == before
