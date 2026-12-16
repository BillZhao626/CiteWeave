"""Only scoped, still-valid typed subjects can motivate a follow-up hint."""

import pytest

from citeweave.lookup_topic import (
    NOTE_ROLE,
    REFERENCE,
    SCENARIO,
    SUBJECT,
    note_hint,
    reading_hint,
    scenario_hint,
    typed_lookup_hint,
)

HEAD = {"turn_id": "current", "acceptance_id": "accepted"}
SCOPE = {"kb_id": "space", "version_ids": ["manual"]}


def setup_payload():
    name = "queue method can hold two messages"
    history = {"type": "history", "source": HEAD}
    src = {"scope": SCOPE, "signals": {"topic": name}, "source": HEAD}
    return {
        "question": "Which return type does that method use?",
        "scope": SCOPE,
        "history_fact_catalogue": [dict(origin=history, kind="topic", value=name)],
        "candidate_history": {"groups": [{"sources": [src]}], "working_state": []},
    }


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "history",
        "head",
        "scope",
        "changed",
        "partial",
        "retired",
        "stored",
        "ambiguous",
        "raw",
        "authority",
        "dormant_alias",
        "wrong_property",
        "restore",
        "many",
    ],
)
def test_reference_tip_never_selects_a_fact(bad):
    payload = setup_payload()
    group = payload["candidate_history"]["groups"][0]
    origin = group["sources"][0]
    if bad == "history":
        payload["history_fact_catalogue"] = []
    if bad == "scope":
        origin["scope"] = {"kb_id": "other"}
    if bad == "changed":
        origin["signals"]["topic"] = "another phrase"
    if bad == "partial":
        group["partially_superseded"] = [HEAD]
    if bad == "retired":
        group["superseded"] = [HEAD]
    if bad == "stored":
        payload["candidate_history"]["working_state"] = [{}]
    if bad == "ambiguous":
        payload["history_fact_catalogue"] *= 2
    if bad == "raw":
        origin["original_question"] = origin["signals"]["topic"]
        origin["signals"]["topic"] = None
    if bad == "authority":
        payload["history_fact_catalogue"][0]["origin"] = {"type": "current"}
    if bad == "dormant_alias":
        payload["state_restoration_catalogue"] = [{"original_key": "old.method_name"}]
    if bad == "wrong_property":
        payload["question"] = "Is that driver new?"
    if bad == "restore":
        payload["question"] = "Can we restore that method?"
    if bad == "many":
        payload["question"] = "Does that method call this function?"
    snapshot = repr(payload)
    hint = typed_lookup_hint(payload, {} if bad == "head" else HEAD)
    assert hint == ("" if bad else REFERENCE)
    assert repr(payload) == snapshot


@pytest.mark.parametrize(
    "question,expected",
    [
        ("New subject. Which loader reads files?", SUBJECT),
        ("Which API can invert this image?", ""),
        ("Which function can handle input?", SUBJECT),
        ("Which API can handle A or B?", ""),
        ("What plugin lets me save the file?", ""),
        ("Drop the editor entry. Which function handles input?", ""),
        ("Which function handles exceptions? When?", ""),
        ("Keep the old choice. What tool lets users convert videos?", ""),
        ("Restore this setting.", ""),
        ("Is it allowed?", ""),
    ],
)
def test_targeted_instruction(question, expected):
    payload = setup_payload()
    payload["question"] = question
    assert typed_lookup_hint(payload, HEAD) == expected
    assert not typed_lookup_hint(payload, None)
    assert not typed_lookup_hint(dict(payload, required=["exact"]), HEAD)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "scope",
        "inactive",
        "topic",
        "ambiguous",
        "new",
        "unrelated",
        "no_reference",
        "no_condition",
        "wrong_fact",
        "wrong_origin",
    ],
)
def test_hypothetical_has_only_the_offered_scope(bad):
    payload = setup_payload()
    v = "For Finch keep the default logging level low"
    payload["question"] = "What if we tried switching it on briefly?"
    fact = dict(kind="constraint", value=v, origin=dict(type="state", source=HEAD, state_item_id="3"))
    entry = dict(item=dict(id="3", value=v, kind="constraint"), active=True, introduced_by=HEAD, scope=SCOPE)
    payload["history_fact_catalogue"] = [fact]
    payload["candidate_history"]["working_state"] = [entry]
    if bad == "scope":
        entry["scope"] = {"kb_id": "elsewhere"}
    if bad == "inactive":
        entry["active"] = False
    if bad == "topic":
        entry["item"]["kind"] = "topic"
    if bad == "ambiguous":
        payload["candidate_history"]["working_state"].append(entry.copy())
    if bad == "new":
        payload["question"] += " Actually replace the file."
    if bad == "unrelated":
        payload["question"] = "Unrelated. Suppose we moved it?"
    if bad == "no_reference":
        payload["question"] = "Suppose we use a new client?"
    if bad == "no_condition":
        payload["question"] = "How does it work?"
    if bad == "wrong_fact":
        fact["value"] = "other"
    if bad == "wrong_origin":
        fact["origin"]["source"] = {"turn_id": "other"}
    snapshot = repr(payload)
    assert scenario_hint(payload) == ("" if bad else SCENARIO)
    assert repr(payload) == snapshot


@pytest.mark.parametrize(
    "q,requested",
    [
        ("Please take note of the service port for Delta, 400. What does the guide recommend?", True),
        ("Note that Falcon uses the blue path. Where is the setting?", True),
        ("Note that this is an example. What is the syntax?", False),
        ("Please don't note anything. What is the version?", False),
        ("Note that we never store tokens. Any examples?", False),
        ("Note that this is quoted text. What does the API support?", False),
        ("What do the notes say?", False),
        ("Please note that River uses 0 retries.", False),
        ("Assume a temporary setting for River. What then?", False),
    ],
)
def test_only_a_hint_for_direct_note_taking(q, requested):
    base = {"question": q, "scope": SCOPE, "candidate_history": {"groups": [], "working_state": []}}
    assert note_hint(base) == (NOTE_ROLE if requested else "")
    assert not note_hint(dict(base, candidate_history={"groups": [{}], "working_state": []}))
    assert not note_hint(dict(base, scope={}))


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "multiple",
        "missing",
        "object",
        "active",
        "withdrawn",
        "history",
        "conjunction",
        "scope",
        "assumption",
    ],
)
def test_reporting_verb_in_single_document_scope(bad):
    v = {
        "scope": SCOPE,
        "question": "Which size does it recommend for Oak?",
        "candidate_history": {"working_state": []},
        "history_fact_catalogue": [],
    }
    if bad == "multiple":
        v["scope"] = {"version_ids": ["a", "b"]}
    if bad == "missing":
        v["scope"] = {}
    if bad == "object":
        v["question"] = "Which item does it keep for Oak?"
    if bad == "active":
        v["candidate_history"]["working_state"] = [{}]
    if bad == "withdrawn":
        v["state_restoration_catalogue"] = [{}]
    if bad == "history":
        v["history_fact_catalogue"] = [{}]
    if bad == "scope":
        v["question"] = "What does it show?"
    if bad == "conjunction":
        v["question"] = "Which flag does it show for Oak or Ash?"
    if bad == "assumption":
        v["question"] = "Which flag does it show for our example?"
    assert bool(reading_hint(v)) == (not bad)
