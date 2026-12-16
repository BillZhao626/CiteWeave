"""Choose an illustration's topic and factual dependency independently."""

import pytest

from citeweave.lookup_topic import illustration_choices


@pytest.mark.parametrize(
    "bad",
    ["", "old", "owner", "multiple", "superseded", "plain", "missing", "explicit", "it", "change", "topic"],
)
def test_illustration_cannot_bind_a_previous_fact(bad):
    head = dict(turn_id="t", acceptance_id="a")
    sc = dict(version_ids=["1"])
    q = "Imagine we used another editor for a demonstration. Which editor is in the example?"
    src = dict(
        source=head, scope=sc, original_question="Save the editor for River as Blue. Which editor works?"
    )
    group = dict(sources=[src], superseded=[], partially_superseded=[])
    entry = dict(
        active=True, item=dict(kind="constraint", value="editor Blue", id="one"), scope=sc, introduced_by=head
    )
    value = dict(
        candidate_history=dict(working_state=[entry], groups=[group]),
        scope=sc,
        question=q,
        history_fact_catalogue=[
            dict(
                kind="constraint",
                value="editor Blue",
                origin=dict(type="state", source=head, state_item_id="one"),
            )
        ],
    )
    if bad == "old":
        head = {"turn_id": "other", "acceptance_id": "a"}
    if bad == "owner":
        src["scope"] = {"version_ids": ["2"]}
    if bad == "multiple":
        group["sources"].append(src)
    if bad == "superseded":
        group["partially_superseded"].append(head)
    if bad == "missing":
        src.pop("original_question")
    if bad == "plain":
        value["question"] = q.replace("Imagine", "Now")
    if bad == "it":
        value["question"] = q.replace("another editor", "it")
    if bad == "explicit":
        value["question"] = "Unrelated. " + q
    if bad == "change":
        value["question"] = "Replace the editor. " + q
    if bad == "topic":
        entry["active"] = False
    result = illustration_choices(value, head)
    assert bool(result) == (not bad)
    if not bad:
        option = value["illustration_choices"]
        assert option["continuation"]["topic_relation"] == "continue"
        assert option["departure"]["topic_relation"] == "shift"
        assert option["self_contained"] == dict(dependency="none", relevant_sources=[], state_uses=[])
        assert not {"facts", "put", "state_uses", "topic_relation"} & value.keys()
    else:
        assert "illustration_choices" not in value
