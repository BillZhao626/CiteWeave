"""Original controls for an explicit matching state use and duplicate reference."""

from types import SimpleNamespace

import pytest

from citeweave.corrected_count import same_field

DECLARATION = "Remember 7 spare tickets for the Atlas trial."
CORRECTION = "Change the Atlas spare-ticket count to 0."
QUESTION = "With that trial's setting, how many spare tickets did we select? Which command prints help?"
QUOTE = "that trial's setting"
ITEM = SimpleNamespace(key="atlas.trial.spare_ticket", value="to 0")


@pytest.mark.parametrize("value", ["0", "to 0", "18"])
def test_exact_quoted_value_and_all_units(value):
    item = SimpleNamespace(key=ITEM.key, value=value)
    edit = CORRECTION.replace("0", value.split()[-1])
    assert same_field(QUESTION, QUOTE, item, DECLARATION, DECLARATION, edit)
    assert same_field(
        "Under this plan what spare ticket count did we set?",
        "this plan",
        item,
        DECLARATION,
        DECLARATION,
        edit,
    )


@pytest.mark.parametrize(
    "before,after",
    [
        ("spare tickets", "tickets"),
        ("spare tickets", "free tickets"),
        ("spare tickets", "spare slots"),
        ("spare tickets", "tickets or seats"),
        ("With", "Without"),
        ("did we select", "did we previously select"),
        ("did we select", "did we select for Atlas2"),
        ("did we select", "could we buy"),
        ("did we select", "did we select before the revision"),
        ("With", "Ignore that change. With"),
        ("Which command prints help?", "Change it back."),
        ("Which command prints help?", "Do we still keep that plan?"),
    ],
)
def test_other_subject_history_intervention_or_qualifier(before, after):
    changed = QUESTION.replace(before, after)
    assert changed != QUESTION
    assert not same_field(changed, QUOTE, ITEM, DECLARATION, DECLARATION, CORRECTION)


@pytest.mark.parametrize(
    "quote", ["that run", "that second trial", "that other plan", "that Atlas2", "that plan’s setting"]
)
def test_nearby_nouns_are_not_evidence(quote):
    assert not same_field(QUESTION.replace(QUOTE, quote), quote, ITEM, DECLARATION, DECLARATION, CORRECTION)


@pytest.mark.parametrize(
    "change",
    [
        CORRECTION.replace("Atlas", name)
        for name in ["Atlas-QA", "Atlas2", "Atlas East", "atlas", "Vermont", "Atlas or Gem"]
    ]
    + [
        CORRECTION.replace("0", "1"),
        "Set the Atlas spare ticket price to 0.",
        "Would you change the Atlas spare ticket count to 0?",
    ],
)
def test_other_owner_measure_or_value(change):
    assert not same_field(QUESTION, QUOTE, ITEM, DECLARATION, DECLARATION, change)


@pytest.mark.parametrize(
    "unit",
    [
        "refundable spare-ticket",
        "spare-ticket return",
        "spare-ticket row",
        "ticket spare",
        "spare-ticket count per day",
        "spare-ticket cost",
        "spare-ticket-total",
        "spare-ticket for another venue",
        "refunded spare-ticket",
    ],
)
def test_more_specific_or_reordered_measure_is_not_the_same_count(unit):
    changed = CORRECTION.replace("spare-ticket", unit)
    assert not same_field(QUESTION, QUOTE, ITEM, DECLARATION, DECLARATION, changed)


def test_prior_action_is_usable_only_if_attested_next_to_the_same_count():
    original = "For Atlas we accept 7 spare tickets."
    edit = "Correct the accepted spare-ticket count for Atlas to 0."
    assert same_field(QUESTION, QUOTE, ITEM, original, original, edit)
    for text in (
        "For Atlas we accept refunds and hold 7 spare tickets.",
        "For Atlas we accept 7 tickets and 2 spare tickets.",
        "For Atlas we accept 7 refundable spare tickets.",
    ):
        assert not same_field(QUESTION, QUOTE, ITEM, text, text, edit)


def test_correction_is_not_a_substitute_for_initial_owner():
    assert not same_field(
        QUESTION, QUOTE, ITEM, "7 spare tickets", DECLARATION.replace("Atlas", "Atlas2"), CORRECTION
    )
