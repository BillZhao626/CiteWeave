"""The explicitly stated subject cannot choose authority or revive an item."""

import pytest

from citeweave.turn_memory import explicit_subject


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "partial",
        "two",
        "same",
        "missing",
        "working",
        "catalogue",
        "other_scope",
        "other_source",
        "restore",
        "history",
        "key",
        "missing_scope",
        "source_alias",
    ],
)
def test_explicit_same_topic_hint(fault):
    hit = {
        "source": "two",
        "original_question": "A separate subject. Explain the river survey policy.",
        "scope": "east",
    }
    archive = {"value": "The crane log is off", "retired_by": "two", "original_key": "crane.log"}
    question = "For that river survey, how many weeks?"
    entries = []
    facts = []
    sources = [hit]
    if fault == "partial":
        question = "For that survey, how many weeks?"
    if fault == "two":
        question += " Also that bridge crossing."
    if fault == "same":
        archive["value"] = "Compare that river survey"
    if fault == "missing":
        hit["original_question"] = "New unrelated work"
    if fault == "working":
        entries.append({})
    if fault == "catalogue":
        facts.append({"kind": "task"})
    if fault == "other_scope":
        hit["scope"] = "west"
    if fault == "other_source":
        archive["retired_by"] = "unrelated"
    if fault == "restore":
        question = "Restore my preferences for that river survey"
    if fault == "history":
        question = "What did we remember for that river survey?"
    if fault == "key":
        archive["original_key"] = "river_survey.active"
    if fault == "missing_scope":
        del hit["scope"]
    if fault == "source_alias":
        sources.append({**hit, "source": "three"})
    value = {
        "scope": "east",
        "question": question,
        "history_fact_catalogue": facts,
        "state_restoration_catalogue": [archive],
        "candidate_history": {"working_state": entries, "groups": [{"sources": sources}]},
    }
    assert explicit_subject(value) is (not fault)
