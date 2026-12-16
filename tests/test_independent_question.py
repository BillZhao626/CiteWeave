"""Self-contained technical suffixes require a separate, unambiguous symbol."""

import pytest

from citeweave.independent_question import independent_tail


@pytest.mark.parametrize("sym", ["StreamBuffer", "queue.flush", "MAX_JOBS", "--list-files"])
@pytest.mark.parametrize("middle", ["", " Which was it?"])
def test_exact_question_span(sym, middle):
    change = "Restore the colour for North."
    tail = f"How does {sym} work?"
    full = change + middle + " " + tail
    for end in {len(change), len(change + middle)}:
        span, symbols = independent_tail(full, end)
        assert full[span.start : span.end] == tail and symbols == (sym,)


@pytest.mark.parametrize(
    "tail",
    [
        "Does that rely on FileReader?",
        "Will it enable FileReader?",
        "What happens if FileReader follows the saved settings?",
        "How does FileReader work unless configured?",
        "Is FileReader enabled for my project?",
        "Should we use the same FileReader?",
        "Is FileReader supported? Save the other name.",
        "Which was it? Save another value. Can FileReader read tables?",
        "What about it?",
        "How does this work?",
        "Can you set FileReader?",
        "Set FileReader now?",
        "Was it FileReader? When does FileReader run?",
        "Do FileReader and FileWriter share that path?",
        "Should FileReader be enabled; if so where?",
        'Is "FileReader" valid?',
        "Can FileReader read tables",
        "How does FileReader work? How does FileWriter work?",
    ],
)
def test_dependent_or_additional_requests_are_not_split(tail):
    head = "Restore the colour for North."
    assert independent_tail(head + " " + tail, len(head)) is None


def test_no_overlap_or_ambiguous_offsets():
    head = "Restore the mode for FileReader."
    question = head + " Does FileReader support stdin?"
    assert independent_tail(question, len(head)) is None
    question = head + " Does FileWriter support stdout?"
    assert independent_tail(question, len(question)) is None
    assert independent_tail(question, 0) is None
    assert independent_tail(question, len(head) - 4) is None
