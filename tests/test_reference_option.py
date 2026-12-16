"""The option is an interpretation input. It never fills a missing history fact."""

from copy import deepcopy

import pytest
from test_lookup_topic import HEAD, SCOPE, setup_payload

from citeweave.lookup_choices import reference_choice


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "stale",
        "two",
        "raw",
        "other",
        "retired",
        "superseded",
        "version",
        "owner",
        "pronoun",
        "mixed",
        "another",
        "missing",
        "different",
        "sentence",
        "typo",
        "task",
        "absent",
        "dormant",
        "new_property",
    ],
)
def test_reference_option(bad):
    v = setup_payload()
    g = v["candidate_history"]["groups"][0]
    row = g["sources"][0]
    if bad == "stale":
        row["source"] = {}
    if bad == "two":
        g["sources"].append(dict(row))
    if bad == "raw":
        row["original_question"] = "Which queue method can hold two messages?"
        row["signals"]["topic"] = None
    if bad == "other":
        v["question"] = "What can this server do?"
    if bad == "retired":
        g["sources"].append(dict(source={}, signals={"constraints": ["another method"]}))
    if bad == "superseded":
        g["superseded"] = [HEAD]
    if bad == "version":
        v["scope"] = dict(SCOPE, version_ids=["1", "2"])
    if bad == "owner":
        v["question"] = "Which default do we use for this method?"
    if bad == "pronoun":
        v["question"] = "Can this method send it?"
    if bad == "mixed":
        v["question"] = "Is that method different from this method?"
    if bad == "another":
        v["question"] = "Does this method create another?"
    if bad == "missing":
        v["history_fact_catalogue"] = []
    if bad == "different":
        v["history_fact_catalogue"][0]["value"] = "a different method"
    if bad == "sentence":
        v["question"] = "What about such methods?"
    if bad == "typo":
        v["question"] = "Why is that metthod available?"
    if bad == "task":
        row["signals"]["task"] = "prior method review"
    if bad == "absent":
        g["sources"] = []
    if bad == "dormant":
        v["state_restoration_catalogue"] = [{"value": "use a different method"}]
    if bad == "new_property":
        v["question"] = "Where does this method store messages?"
    before = deepcopy(v)
    if bad not in ("", "new_property"):
        assert not reference_choice(v, HEAD)
        assert v == before
        return
    assert reference_choice(v, HEAD)
    option = v.pop("reference_option")
    assert v == before
    assert option["topic_relation"] == "continue" and option["dependency"] == "required"
    assert option["relevant_sources"] == [HEAD]
    assert option["references"][0]["candidates"] == v["history_fact_catalogue"]
    assert option["references"][0]["mention"]["quote"] in v["question"]
    assert len(option) == 4


def test_offer_remains_optional_at_decode():
    v = setup_payload()
    assert reference_choice(v, HEAD)
    assert "reference_option" not in v["reference_option"]
    assert all(
        k not in v["reference_option"] for k in ["put", "facts", "state_uses", "turn_task", "corrections"]
    )


def test_distinguish_shared_owner_and_shared_key():
    from citeweave.lookup_choices import property_choices

    row = dict(
        scope=SCOPE,
        active=True,
        item=dict(id="abc", kind="constraint", key="tulip.color", value="Tulip is blue"),
        introduced_by=HEAD,
    )
    p = dict(question="Set our Tulip size to large.", scope=SCOPE, candidate_history={"working_state": [row]})
    copy = deepcopy(p)
    assert property_choices(p)
    roles = p.pop("property_options")
    assert p == copy
    assert roles["same_property"]["item_id"] == "abc"
    assert roles["same_property"]["relevant_sources"] == [HEAD]
    assert (
        not roles["different_property"]["relevant_sources"] and not roles["different_property"]["state_uses"]
    )
    p["question"] = "Set our Tulip2 size to large."
    assert not property_choices(p)
