"""Current question and directly established note ownership, including negative controls."""

from types import SimpleNamespace as N

import pytest

from citeweave.lookup_topic import NOTE_ROLE, SAMPLE, note_hint, parallel_quotes, scenario_hint
from citeweave.withdrawal_binding import matches


def request(q):
    return dict(
        question=q, scope=dict(version_ids=["version"]), candidate_history=dict(groups=[], working_state=[])
    )


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "quoted",
        "not",
        "or",
        "three",
        "two-versions",
        "active",
        "duplicate",
        "fiction",
        "misleading",
        "instead",
    ],
)
def test_parallel_literals_are_exact_current_offers_only(bad):
    value = request(
        "Remember two tags. Our code for Lime is A7 and our code for Lime-B is B7. What is a tag?"
    )
    if bad == "two-versions":
        value["scope"]["version_ids"].append("other")
    if bad == "active":
        value["candidate_history"]["working_state"].append("occupied")
    for why, old, new in [
        ("quoted", "Our code", '"Our code"'),
        ("not", "is B7", "is not B7"),
        ("or", " and ", " or "),
        ("three", "is B7", "is B7 and C7"),
        ("duplicate", "Lime-B is B7", "Lime is A7"),
        ("fiction", "two tags", "two fictional tags"),
        ("misleading", "Remember", "They wrote Remember"),
        ("instead", "is B7", "is B7 instead"),
    ]:
        if bad == why:
            value["question"] = value["question"].replace(old, new)
    assert bool(parallel_quotes(value)) == (not bad)
    expected = ["Our code for Lime is A7", "our code for Lime-B is B7"]
    assert value.get("current_clauses") == (None if bad else expected)
    assert set(value).isdisjoint({"put", "facts", "references", "state_uses"})


@pytest.mark.parametrize(
    "bad", ["", "do not", "unrelated", "hypothetical", "that", "my", "above", "just", "forget", "cancel"]
)
def test_example_in_an_independent_document_question(bad):
    value = request(f"Note that our team uses ABC. Which tool does the {bad} example use?")
    assert not note_hint(value)
    assert note_hint(value, split_example=True) == ("" if bad else NOTE_ROLE)
    value = request("Note that our team's example uses ABC. Which tool is used?")
    assert not note_hint(value, split_example=True)


@pytest.mark.parametrize(
    "bad", ["", "unrelated", "update", "save", "scope", "no-match", "competes", "plain", "mention"]
)
def test_hypothetical_example_is_classified_not_applied(bad):
    value = request("Suppose we used another type for an example. How can two inputs be combined?")
    row = dict(
        active=True,
        item=dict(kind="constraint", id="old", value="Our type is file"),
        scope=value["scope"],
        introduced_by="source",
    )
    value["candidate_history"]["working_state"] = [row]
    value["history_fact_catalogue"] = [
        dict(
            kind="constraint",
            value="Our type is file",
            origin=dict(type="state", source="source", state_item_id="old"),
        )
    ]
    if bad == "scope":
        row["scope"] = {}
    elif bad == "no-match":
        value["history_fact_catalogue"] = []
    elif bad == "competes":
        value["candidate_history"]["working_state"].append(row)
    elif bad == "plain":
        value["question"] = value["question"].replace("Suppose ", "")
    elif bad == "mention":
        value["question"] += " Is it true?"
    elif bad:
        value["question"] = bad + " " + value["question"]
    assert not scenario_hint(value)
    assert scenario_hint(value, illustrations=True) == ("" if bad else SAMPLE)


@pytest.mark.parametrize("replaced", [False, True])
@pytest.mark.parametrize(
    "bad",
    [
        "",
        "first",
        "owner",
        "near",
        "qualified",
        "property",
        "negation",
        "quote",
        "stale",
        "unbound",
        "source",
        "dual",
        "competing",
        "key",
        "split",
        "composite",
    ],
)
def test_withdrawal_proof_does_not_depend_on_token_overlap_alone(replaced, bad):
    if replaced:
        item = N(key="swift.output_format", value="a.txt", kind="constraint", replaces=["old"])
        first = "Update our Swift output format to a.txt."
        change = "Clear the output format for Swift."
        current = "Is there any stored output format for Swift?"
    else:
        item = N(key="swift.runs", value="Swift has 0 runs", kind="constraint", replaces=[])
        first = "Record that Swift has 0 runs."
        change = "Clear the run count from our Swift settings."
        current = "Does Swift still have a saved run count?"
    if bad == "first":
        first = first.replace("Swift", "Swift.Prod")
    if bad == "owner":
        change = change.replace("Swift", "Swift-West")
    if bad == "near":
        current = current.replace("Swift", "Swift.Prod")
    if bad == "qualified":
        current = current.replace("Swift", "Swift West")
    if bad == "property":
        current = current.replace("output", "source").replace("run", "job")
    if bad == "negation":
        change = "Do not " + change
    if bad == "quote":
        first = '"' + first + '"'
    if bad == "stale":
        item.value = "stale"
    if bad == "unbound":
        first = "We mentioned Swift."
    if bad == "source":
        item.kind = "entity"
    if bad == "dual":
        change = change.replace("Swift", "Swift or Swift2")
    if bad == "key":
        item.key += ".region"
    if bad == "split":
        current = current.replace("Swift", "Swift_QA")
    if bad == "composite":
        current = current.replace("Swift", "Swift and Fox")
    args = N(item=item), first, change, current, ["swift.region"] if bad == "competing" else []
    if replaced and bad in {"", "negation", "quote", "stale", "unbound", "source", "key"}:
        # The earlier fallback accepts these even when attribution is missing.
        assert matches(*args, notes_owner=True)
    else:
        assert not matches(*args, notes_owner=True)
    assert matches(*args, notes_owner=True, note_attribution=True) == (not bad)
