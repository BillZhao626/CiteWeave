"""A sign belongs to the complete literal operand in a displayed equality."""

from types import SimpleNamespace

import pytest

from citeweave.candidate_validation import SIGNED_GROUPS_CHECK, assess_candidate


def check(text, enabled=True):
    return assess_candidate(
        "Calculate.",
        text + " [E1]",
        [SimpleNamespace(label="E1")],
        signed_groups=enabled,
        allow_arithmetic_correction=True,
    )


@pytest.mark.parametrize(
    "sample", ["`-(2+(-9)) = 7`", "−(6/2) = -3", "-max(1,2) = -2", "+(1+2) = 3", "-(1+3)*2 = -8"]
)
def test_group_sign_retained(sample):
    result = check(sample)
    assert result.eligible and not result.corrections
    assert any(c.name == SIGNED_GROUPS_CHECK and c.status == "PASS" for c in result.checks)
    assert result.original_sha256 == result.candidate_sha256
    assert result == check(sample, any(c.name == SIGNED_GROUPS_CHECK for c in result.checks))


@pytest.mark.parametrize("sample", ["-(6/2) = 3", "−(8-3) = **5**", "-(1/0) = 0", "-min(1,2) = 1"])
def test_group_sign_never_dropped_or_auto_repaired(sample):
    result = check("Compute: " + sample)
    assert not result.eligible and not result.corrections
    (issue,) = result.issues
    assert result.text[issue.start : issue.end] == sample == issue.excerpt


def test_signed_group_policy_replays_old_rows_and_never_interprets_a_bullet_as_a_sign():
    assert check("`-(2+(-9)) = 7`", False).text == "`-(2+(-9)) = -7` [E1]"
    assert not check("```\n-(2+(-9)) = 7\n```", False).eligible
    assert check("- (1+3) = 4") == check("- (1+3) = 4", False)
    assert check("x-(1+3) = 5").eligible
    assert check("x -(1+3) = 5").eligible
    assert check("2 -(1+1) = 0").eligible
    assert not check("2 -(1+1) = 1. The result is 1").eligible
    assert not assess_candidate(
        "Calculate.", "-(1+3) = -4 [E2]", [SimpleNamespace(label="E1")], signed_groups=True
    ).eligible
