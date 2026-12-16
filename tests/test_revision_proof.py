"""Same-project withdrawal and revision proof controls. No model calls."""

from types import SimpleNamespace as Box

import pytest
from test_state_fact_writes import current
from test_state_restoration import resolve, retired_case

from citeweave.conversation_contract import CoreConflict
from citeweave.settings import settings
from citeweave.state_restoration import restoration_candidates
from citeweave.withdrawal_binding import matches


@pytest.mark.parametrize(
    "defect",
    [
        "",
        "key",
        "subject-first",
        "subject-second",
        "near",
        "file",
        "different",
        "qualified",
        "two",
        "alias",
        "unrelated",
        "negation",
        "quoted",
        "competing",
        "not_known",
    ],
)
def test_removed_from_notes_needs_owner_and_property(defect):
    initial = "Keep the build label for Delta as sprint-7."
    change = "Remove the build label from our Delta notes."
    query = "Does Delta still have a saved build label?"
    key = "delta.build_label"
    if defect == "key":
        key = "delta.label"
    if defect == "subject-first":
        initial = initial.replace("Delta", "Delta-EU")
    if defect == "subject-second":
        change = change.replace("Delta", "Delta West")
    if defect == "near":
        query = query.replace("Delta", "Delta2")
    if defect == "file":
        query = query.replace("Delta", "Delta.Prod")
    if defect == "different":
        query = query.replace("build", "review")
    if defect == "qualified":
        query = "Does Delta have a saved build label for Echo?"
    if defect == "two":
        query = "Does Delta or Echo have a saved build label?"
    if defect == "alias":
        query = query.replace("Delta", "Delta-UK")
    if defect == "unrelated":
        query = "How can one save a build label?"
    if defect == "negation":
        change = "Do not remove the build label from our Delta notes."
    if defect == "quoted":
        change = "They wrote: Remove the build label from our Delta notes."
    if defect == "not_known":
        initial = "We reviewed the build label."
    other = ["delta.other_label"] if defect == "competing" else []
    args = Box(item=Box(key=key)), initial, change, query, other
    assert not matches(*args)
    assert matches(*args, notes_owner=True) == (not defect)


def test_cannot_restore_uncommitted_revision(monkeypatch, tmp_path):
    ctx, history, nav, item, raw = retired_case(monkeypatch, tmp_path)
    q = "Back to Canary. Restore the corrected backend."
    ctx = ctx.model_copy(update={"request": ctx.request.model_copy(update={"question": q})})
    raw["turn_task"] = current(q, "task")
    monkeypatch.setattr(settings(), "turn_memory", "lifecycle-v4")
    monkeypatch.setattr(settings(), "turn_require_revision", False)
    payload = history.validate_for(ctx)
    assert set(restoration_candidates(ctx, payload)) == {item.id}
    monkeypatch.setattr(settings(), "turn_require_revision", True)
    blocked = []
    assert not restoration_candidates(ctx, payload, withheld=blocked)
    assert blocked == [item.id]
    with pytest.raises(CoreConflict, match="state_return_unproven_revision"):
        resolve((ctx, history, nav, item, raw))
    value = dict(
        raw,
        topic_relation="continue",
        dependency="unresolved",
        relevant_sources=[],
        state_uses=[],
        ambiguities=[
            dict(
                mention=dict(quote="corrected backend", occurrence=0),
                reason="unresolved_reference",
                candidates=[],
            )
        ],
    )
    _, _, result = resolve((ctx, history, nav, item, value))
    assert result.mode == "CLARIFY"
    assert all(v.kind == "ambiguity" for v in result.delta.put)
