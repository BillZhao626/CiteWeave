"""Independently authored binary fixtures, not licensed specification objects."""

import pytest

from citeweave.equation_source import mathml_expression
from citeweave.mtef5_source import to_mathml


def char(value):
    return bytes([2, 0, 131]) + ord(value).to_bytes(2, "little")


def equation(contents, *, style=0):
    header = bytes([5, 1, 0, 6, 0]) + b"AUTHORED\0\0"
    font = bytes([17, 1]) + b"AuthoredFont\0"
    prefs = bytes([18, 0, 0, 0, 6]) + bytes([1, style]) * 6
    return header + font + prefs + bytes([10, 1, 0]) + contents + b"\0\0"


def subscript(contents):
    return bytes([3, 0, 27, 0, 0, 11, 1, 0]) + contents + bytes([0, 1, 1, 0])


def test_unicode_tokens_and_script_bind_to_only_the_preceding_atom():
    raw, proof = to_mathml(equation(char("u") + char("+") + char("v") + subscript(char("i"))))
    assert mathml_expression(raw) == "u + (v)_{i}"
    assert proof["revision"] == "mtef5-unicode-postfix-scripts-v1"


def test_truncation_and_unconsumed_bytes_never_become_successful_formulas():
    data = equation(char("α") + subscript(char("j")))
    for cut in range(1, len(data)):
        with pytest.raises(ValueError):
            to_mathml(data[:cut])
    with pytest.raises(ValueError, match="complete_stream"):
        to_mathml(data + b"unread")


def test_non_ascii_unicode_roundtrips_through_real_mathml_parser():
    raw, _ = to_mathml(equation(char("α") + char("⋅") + char("β")))
    assert mathml_expression(raw) == "α ⋅ β"


@pytest.mark.parametrize(
    "contents",
    [
        bytes([100]),
        char("\ue000"),
        char("v") + bytes([3, 0, 27, 0, 0, 1, 1, 1, 1, 0]),
        bytes([2, 32, 131]) + b"X\0",
        bytes([2, 2, 131]) + b"X\0",
    ],
)
def test_unknown_records_private_codes_ambiguous_slots_and_unbound_font_codes_are_not_guessed(contents):
    with pytest.raises(ValueError):
        to_mathml(equation(contents))


def test_mathematically_significant_bold_style_is_not_silently_lost():
    with pytest.raises(ValueError, match="font_style"):
        to_mathml(equation(char("x"), style=1))
