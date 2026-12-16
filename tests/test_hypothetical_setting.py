"""Only a matching selected setting can supply a missing hypothetical referent."""

from types import SimpleNamespace as Box
from uuid import uuid4

import pytest
from test_turn_memory import setup_turn

from citeweave.interpretation_format import Mention
from citeweave.turn_memory import link_existing


@pytest.mark.parametrize(
    "defect",
    [
        "",
        "single",
        "alias",
        "enabled",
        "wrong_polarity",
        "assertion",
        "quoted",
        "multiple",
        "write",
        "new_subject",
        "off_scope",
        "foreign",
        "missing_signal",
        "mismatch",
        "ambiguous",
        "wrong_entry",
        "inside_verb",
        "earlier_role",
        "mixed",
        "clipped",
        "different_head",
        "different_chat",
        "extra_source",
        "stale_signal",
        "other_version",
        "negative",
        "no_source",
        "not_in_context",
        "old_choice",
        "missing_projection",
        "competing",
        "another_slot",
        "correction",
        "topic",
        "off",
        "different_candidate",
        "invalid_scope",
        "negated",
        "withdraw",
        "not_bound",
    ],
)
def test_hypothetical_setting_reference(defect):
    ctx, w, u, e = setup_turn()
    q = "Imagine I temporarily switched it on for a brief trial. How do I omit duplicate items?"
    if defect == "single":
        q = "Suppose we enabled it?"
    if defect == "alias":
        q = "What if I turn it on once?"
    if defect == "enabled":
        q = "What if I disabled it?"
    if defect == "wrong_polarity":
        q = "What if I disabled it?"
    if defect == "assertion":
        q = "Switch it on now."
    if defect == "quoted":
        q = '"What if I enabled it?"'
    if defect == "multiple":
        q += " Would it work?"
    if defect == "write":
        q += " Remember a new default."
    if defect == "new_subject":
        q = "Suppose I enabled it for an unrelated job?"
    if defect == "negated":
        q = "Suppose I did not enable it?"
    if defect == "competing":
        q = "What if I enabled it or the other filter?"
    if defect in ("enabled", "negative", "mixed", "another_slot"):
        phrase = dict(
            enabled="filter enabled",
            negative="filter not disabled",
            mixed="filter and limiter disabled",
            another_slot="filter disabled for project",
        )[defect]
        e = e.model_copy(update={"item": e.item.model_copy(update={"value": phrase})})
    delta = ctx.previous.state.delta
    signals = delta.signals.model_copy(
        update=dict(constraints=() if defect == "missing_signal" else (e.item.value,))
    )
    if defect == "topic":
        signals = signals.model_copy(update=dict(topic="temporary"))
    delta = delta.model_copy(update=dict(signals=signals, put=() if defect == "stale_signal" else (e.item,)))
    state = ctx.previous.state.model_copy(update=dict(delta=delta, entries=(e,)))
    ctx.previous.state = state
    ctx.previous.id = uuid4() if defect == "different_head" else e.introduced_by.acceptance_id
    ctx.previous.conversation_id = uuid4()
    ctx.conversation_id = uuid4() if defect == "different_chat" else ctx.previous.conversation_id
    ctx.request = ctx.request.model_copy(update=dict(question=q))
    other = e.scope.model_copy(update={"version_ids": (uuid4(),)})
    if defect == "off_scope":
        ctx.request = ctx.request.model_copy(update={"scope": other})
    if defect == "invalid_scope":
        ctx.previous.state = state.model_copy(update={"scope": other})
    ref = Box(
        ref=None if defect == "foreign" else e.introduced_by,
        acceptance=Box(state=None if defect == "different_candidate" else state),
        request=Box(
            scope=other if defect == "other_version" else e.scope,
            question="Remember " + ("batch" if defect == "not_in_context" else e.item.value),
        ),
    )
    sources = () if defect == "no_source" else (ref, ref) if defect == "extra_source" else (ref,)
    ctx.history = Box(
        state_projection=() if defect == "missing_projection" else (e,),
        candidates=(Box(sources=sources),),
        search_incomplete=defect == "not_in_context",
        cutoff=defect == "clipped",
        failure=None,
    )
    position = int("switched" in q and defect != "inside_verb")
    u.mention = Mention(quote="it" if defect != "mismatch" else "on", occurrence=position)
    if defect == "wrong_entry":
        u.item_id = uuid4()
    if defect == "old_choice":
        u.use = "restore_value"
    if defect == "withdraw":
        u.use = "invalidate_target"
    w["references"] = [dict(mention=dict(quote="it", occurrence=position), candidates=[])]
    if defect == "ambiguous":
        w["ambiguities"] = [{}]
    if defect == "earlier_role":
        w["topic_relation"] = "return"
    if defect == "correction":
        w["corrections"] = [{}]
    if defect == "not_in_context":
        ctx.history.search_incomplete = True
    if defect == "not_bound":
        w["dependency"] = "unresolved"
    if defect == "no_source":
        ctx.history.candidates = ()
    if defect == "not_in_context":
        ref.request.question = "Which filter?"
    audit = []
    payload = Box(working_state=(e,))
    link_existing(w, [u], ctx, payload, audit, same_mention=True, same_predicate=True)
    assert not audit
    link_existing(w, [u], ctx, payload, audit, same_mention=True, same_predicate=True, binary=defect != "off")
    assert bool(audit) == (defect in ("", "single", "alias", "enabled"))
    if audit:
        (candidate,) = w["references"][0]["candidates"]
        assert candidate["origin"]["state_item_id"] == str(e.item.id)
        assert candidate["value"] == e.item.value
        assert not w["put"] and not w["facts"] and audit[0]["kind"] == "same-selected-switch"
    else:
        assert w["references"][0]["candidates"] == []
