"""Bounded display math and the surrounding literal, source and citation checks."""

from types import SimpleNamespace

import pytest

from citeweave.candidate_validation import assess_candidate
from citeweave.delimited_arithmetic import CHECK, LEGACY


def check(text, enabled=True, repair=False):
    return assess_candidate(
        "Compute.",
        text,
        [SimpleNamespace(label="E1")],
        tex_arithmetic=enabled,
        allow_arithmetic_correction=repair,
    )


INLINE = r"\(4 \times (0.1 + 0.2) = 1.2\)"
DISPLAY = r""" \[
4 \cdot (0.1 + 0.2) = 2.4 \div 2 = 1.2\text{ seconds}.
\]"""


@pytest.mark.parametrize("ending", [",", ";", "。", "，", "!"])
def test_frame_terminal_and_older_receipts(ending):
    alternate = DISPLAY.replace("}.", "}" + ending)
    text = INLINE + alternate + " [E1]"
    old = check(text, LEGACY)
    assert not old.eligible and any(c.name == LEGACY for c in old.checks)
    assert check(text).eligible and check(text.replace(r"\text", r"\,\text")).eligible
    assert not check(text.replace("2.4", "2.7")).eligible
    assert not check(text.replace("2.4", "2.4,0")).eligible
    assert not check(text.replace("2.4", "2.4,")).eligible
    assert not check(text.replace(r"\text{ seconds}", r"\text{ seconds} + 2")).eligible


@pytest.mark.parametrize("frame", [INLINE, DISPLAY, INLINE + DISPLAY])
def test_nothing_rewritten(frame):
    text = frame + " [E1]"
    assert not check(text, False).eligible
    value = check(text)
    assert value.eligible and value.text == text and value.candidate_sha256 == value.original_sha256
    assert not value.corrections and value.semantic_support == "NOT_CERTIFIED"
    assert "6/5 = 6/5" in next(c for c in value.checks if c.name == CHECK).detail


@pytest.mark.parametrize(
    "change",
    [
        ("4 ", "3 "),
        ("1.2", "1.3"),
        ("2.4", "2.8"),
        ("div 2", "div 0"),
        ("div 2", "div (2"),
        ("div 2", "div 2 ** 2"),
        ("div 2", "div 2 // 1"),
    ],
)
def test_whole_chain_blocked(change):
    text = "Other calculation 4 + 5 = 10. " + DISPLAY.replace(*change, 1) + " [E1]"
    value = check(text, repair=True)
    assert not value.eligible and not value.corrections and value.text == text
    issue = next(i for i in value.issues if i.code == "ARITHMETIC_TEX_INVALID")
    assert (
        text[issue.start : issue.end] == issue.excerpt
        and issue.excerpt.strip() == DISPLAY.replace(*change, 1).strip()
    )


@pytest.mark.parametrize("bad", [" [E800]", " 8 > 9. [E1]", " 2 + 2 = 5. [E1]"])
def test_non_math_guards_still_active(bad):
    for text in (bad + DISPLAY, INLINE + bad):
        result = check(text)
        assert not result.eligible
        for issue in result.issues:
            assert issue.excerpt == text[issue.start : issue.end]


@pytest.mark.parametrize(
    "text",
    [
        INLINE[:-2],
        INLINE.replace(r"\times", r"\over"),
        INLINE.replace("0.1", "func()"),
        "4 * 4 = 16.",
        r"\(a \times c = d\)",
    ],
)
def test_never_give_partial_formulas_an_exemption(text):
    text += " [E1]"
    assert check(text) == check(text, False)
