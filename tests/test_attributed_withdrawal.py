"""An absence receipt must describe the same accepted property, never the old value."""

from types import SimpleNamespace as N

import pytest

from citeweave.withdrawal_binding import matches


@pytest.mark.parametrize(
    "question",
    [
        "Is there a current access mode for Headland?",
        "Do I still have any recorded access mode left for Headland?",
        "Please restore the access mode we removed for Headland.",
        "Reinstate the access mode for Headland.",
    ],
)
@pytest.mark.parametrize(
    "bad",
    [
        "",
        "quote",
        "declaration",
        "different_value",
        "subject",
        "order",
        "fragment",
        "rival",
        "replace",
        "alias",
        "unsupported",
        "key",
        "plural",
        "different_action",
        "denial",
        "suffix",
        "comparison",
        "other_clause",
        "old_subject",
        "different_role",
    ],
)
def test_one_attributed_field(question, bad):
    item = N(
        key="headland_access_mode",
        value="access mode of Headland is disabled",
        kind="constraint",
        replaces=[],
    )
    first = "Remember that the access mode of Headland is disabled. Why?"
    change = "Remove the access mode for Headland. Can I query the dataset?"
    current = question + " How are errors handled?"
    others = []
    if bad == "quote":
        first = '"' + first + '"'
    if bad == "declaration":
        first = first.replace("Remember", "Suppose")
    if bad == "different_value":
        item.value = item.value.replace("disabled", "enabled")
    if bad == "subject":
        change = change.replace("Headland", "Headland2")
    if bad == "order":
        current = current.replace("access mode", "mode access")
    if bad == "fragment":
        current = current.replace("access mode", "mode")
    if bad == "rival":
        others = ["headland.mode"]
    if bad == "replace":
        item.replaces = ["old"]
    if bad == "alias":
        item.value = "disabled"
    if bad == "unsupported":
        item.kind = "entity"
    if bad == "key":
        item.key += ".region"
    if bad == "plural":
        change = change.replace("access mode", "access modes")
    if bad == "different_action":
        change = change.replace("Remove", "Update")
    if bad == "denial":
        current = "Don't " + current
    if bad == "suffix":
        current = current.replace("Headland", "Headland-A")
    if bad == "comparison":
        current = current.replace("Headland", "Headland and another project")
    if bad == "other_clause":
        current += " Is this for Marsh?"
    if bad == "old_subject":
        first = first.replace("Headland", "Marsh")
    if bad == "different_role":
        current = current.replace("access mode", "access mode limit")
    assert matches(N(item=item), first, change, current, others, note_attribution=True) == (not bad)


@pytest.mark.parametrize(
    "active,restore,expected", [(True, True, True), (True, False, False), (False, True, False)]
)
def test_explain_non_restorable_withdrawal_without_a_stale_value(monkeypatch, active, restore, expected):
    import json

    from citeweave.generation_context import generation_user_content
    from citeweave.settings import settings

    monkeypatch.setattr(settings(), "turn_memory", "lifecycle-v4")
    monkeypatch.setattr(settings(), "turn_note_attribution", active)
    question = "Restore the access mode for Headland." if restore else "Is there an access mode for Headland?"
    intent, pack = generation_user_content(
        N(
            original_question=question,
            retrieval_query="lookup",
            interpretation=N(mode="USE_ORIGINAL", topic_relation="shift", facts=()),
            withdrawn_settings=("headland_access_mode",),
            working_state=(),
            history=(),
            evidence=N(pack=N(prompt_json='{"evidence":[]}')),
        )
    ).splitlines()
    parsed = json.loads(intent)
    assert ("fresh value" in parsed["withdrawn_settings"]["meaning"]) == expected
    assert "changes_this_turn" not in parsed and "disabled" not in intent
    assert pack == '{"evidence":[]}' and not parsed["working_state"]
