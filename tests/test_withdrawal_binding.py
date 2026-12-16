"""Synthetic owner/attribute counterexamples, no prompts from the measured set."""

from types import SimpleNamespace as Box

import pytest

from citeweave.withdrawal_binding import matches


def offered(
    question,
    key="orchid.report.style",
    first="Keep the report style for Orchid as simple.",
    change="Remove the report style for Orchid.",
    other=(),
):
    return matches(Box(item=Box(key=key)), first, change, question, other)


@pytest.mark.parametrize(
    "question",
    [
        "Any saved report style for Orchid?",
        "What is Orchid's saved report style?",
        "Does Orchid still have a report style?",
        "Do we still have a report style for ORCHID? Explain paging.",
        "For Orchid, is a report style still set?",
    ],
)
def test_name_and_removed_attribute(question):
    assert offered(question)


@pytest.mark.parametrize(
    "question",
    [
        "Do we still have a report style for Orchids?",
        "Do we still have a report style for Orchid.QA?",
        "Do we still have a report style for Orchid-qa?",
        "Do we still have a report style for Orchid_beta?",
        "Do we still have a report style for Orchid/QA?",
        "Do we still have a report style for Orchid 2?",
        "Do we still have a report style for Orchid East?",
        "Do we still have a report style for Orchid or Birch?",
        "Do we still have a report style for Birch? Explain the Orchid API.",
        "Is the report style still set for Birch in Orchid?",
        "What is the report style for Orchid?",
        "Where is the style guide?",
        "Did I save the timezone for Orchid?",
        "What is my saved report style?",
        "Is Orchid still a project?",
    ],
)
def test_withhold_without_identity(question):
    assert not offered(question)


def test_competitors_and_missing_original():
    q = "Any saved report style for Orchid?"
    assert not offered(q, other=["orchid_report_style"])
    assert not offered(q, other=["orchid_timezone"])
    assert offered(q, other=["birch.report.style"])
    assert not offered(q, first="Please remember a report style.")
    assert not offered(q, change="Remove the report style.")
    assert not offered(q, change="Remove the report style for Orchid East.")
    assert not offered(q, change="Remove a report style for someone else.")
    assert not offered(q, first="Keep a report style for Birch. Compare Orchid.")
    assert not offered(q, change="Remove the report style for Orchid, not for Birch.")


def test_compound_name_and_possessive():
    opts = dict(
        key="tango_3.preference",
        first="Save the preference for Tango-3.",
        change="Remove Tango-3’s preference.",
    )
    assert offered("Does Tango-3 still have a preference?", **opts)
    assert not offered("Does Tango still have a preference?", **opts)
    assert not offered("Does Tango-30 still have a preference?", **opts)
