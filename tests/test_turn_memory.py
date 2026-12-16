"""No implicit operation, owner choice, stale value or source promotion."""

import json
from types import SimpleNamespace as Box
from uuid import uuid4

import pytest

from citeweave.conversation_contract import (
    Admission,
    CoreConflict,
    HistoryRelation,
    ResolvedConversationDelta,
    Scope,
    SourceRef,
    StateEntry,
    StateValue,
    WorkingState,
)
from citeweave.interpretation_format import Mention
from citeweave.turn_memory import changes_for, independent_empty, link_existing


def setup_turn():
    source = SourceRef(acceptance_id=uuid4(), turn_id=uuid4())
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    item = StateValue(id=uuid4(), kind="constraint", key="drift.sample.batch", value="batch disabled")
    entry = StateEntry(item=item, introduced_by=source, scope=scope)
    previous = WorkingState(
        source_turn_id=source.turn_id,
        previous_snapshot_id=None,
        source=source,
        scope=scope,
        entries=[entry],
        delta=ResolvedConversationDelta(source_turn_id=source.turn_id, previous_snapshot_id=None, put=[item]),
    )
    ctx = Box(
        request=Admission(
            question="For this sample use the current batch.", scope=scope, expected_head=source.acceptance_id
        ),
        previous=Box(state=previous),
        turn_id=uuid4(),
        history=Box(state_projection=(entry,), candidates=()),
    )
    wire = dict(
        relevant_sources=[source.model_dump(mode="json")],
        facts=[],
        corrections=[],
        put=[],
        ambiguities=[],
        references=[dict(mention=dict(quote="this sample", occurrence=0))],
        dependency="required",
        topic_relation="continue",
    )
    use = Box(use="inherit_value", mention=Mention(quote="current batch", occurrence=0), item_id=item.id)
    return ctx, wire, use, entry


def test_same_fact_link():
    ctx, wire, use, entry = setup_turn()
    audit = []
    link_existing(wire, [use], ctx, Box(working_state=(entry,)), audit)
    (fact,) = wire["references"][0]["candidates"]
    assert fact["origin"]["state_item_id"] == str(entry.item.id)
    assert fact["value"] == entry.item.value and audit and not wire["facts"] and not wire["put"]


@pytest.mark.parametrize(
    "fault",
    [
        "scope",
        "stale",
        "retired_peer",
        "ambiguous",
        "two_active",
        "write",
        "identity",
        "return",
        "missing_source",
        "unrelated",
        "no_topic",
    ],
)
def test_never_guess_link(fault):
    ctx, wire, use, e = setup_turn()
    if fault == "scope":
        ctx.request = ctx.request.model_copy(update={"scope": Scope(kb_id=uuid4(), version_ids=(uuid4(),))})
    elif fault == "stale":
        use.item_id = uuid4()
    elif fault in ("retired_peer", "two_active"):
        other = e.model_copy(
            update={
                "active": fault == "two_active",
                "item": e.item.model_copy(update={"id": uuid4(), "key": "east.sample.batch"}),
            }
        )
        ctx.previous.state = ctx.previous.state.model_copy(update={"entries": (other, e)})
    elif fault == "ambiguous":
        wire["ambiguities"] = [dict(reason="multiple_candidates")]
    elif fault == "write":
        wire["put"] = [{}]
    elif fault == "identity":
        use.use = "invalidate_target"
    elif fault == "return":
        wire["topic_relation"] = "return"
    elif fault == "missing_source":
        wire["relevant_sources"] = []
    elif fault == "unrelated":
        wire["references"][0]["mention"]["quote"] = "this order"
        ctx.request = ctx.request.model_copy(update={"question": "For this order use the current batch."})
    elif fault == "no_topic":
        use.mention = Mention(quote="current", occurrence=0)
        ctx.request = ctx.request.model_copy(update={"question": "For this sample use the current count."})
    audit = []
    link_existing(wire, [use], ctx, Box(working_state=(e,)), audit)
    assert not audit and "candidates" not in wire["references"][0]


def test_withdrawal_separates_delta_from_snapshot():
    ctx, _, _, e = setup_turn()
    delta = ResolvedConversationDelta(
        source_turn_id=ctx.turn_id,
        previous_snapshot_id=ctx.request.expected_head,
        topic_relation="continue",
        deactivate=(e.item.id,),
        relations=(HistoryRelation(target=e.introduced_by, kind="correction", state_item_ids=(e.item.id,)),),
    )
    decision = Box(mode="USE_ORIGINAL", delta=delta, scope=ctx.request.scope)
    assert changes_for(ctx, decision) == ({"operation": "withdraw", "key": e.item.key},)
    new_value = StateValue(id=uuid4(), kind=e.item.kind, key=e.item.key, value="0", replaces=[e.item.id])
    decision.delta = delta.model_copy(update={"put": (new_value,), "deactivate": ()})
    change = changes_for(ctx, decision)
    assert change == ({"operation": "replace", "key": e.item.key, "current": "0"},)
    assert e.item.value not in json.dumps(change)
    decision.delta = delta.model_copy(update={"topic_relation": "shift"})
    assert not changes_for(ctx, decision)
    decision.delta = delta.model_copy(update={"source_turn_id": uuid4()})
    with pytest.raises(CoreConflict, match="turn_effect_scope"):
        changes_for(ctx, decision)
    decision.delta = delta
    ctx.history.state_projection = ()
    with pytest.raises(CoreConflict, match="turn_effect_target"):
        changes_for(ctx, decision)
    decision.mode = "CLARIFY"
    assert not changes_for(ctx, decision)


@pytest.mark.parametrize(
    "fault",
    [
        "valid",
        "head",
        "previous",
        "task",
        "put",
        "active",
        "choice",
        "explicit_null",
        "ambiguity",
        "groups",
        "omitted_facts",
    ],
)
@pytest.mark.parametrize("writes", [True, False])
def test_empty_interface_is_only_for_new_independent_requests(fault, writes):
    ctx, _, _, e = setup_turn()
    payload = Box(working_state=(), groups=())
    if fault != "head":
        ctx.request = ctx.request.model_copy(update={"expected_head": None})
    if fault != "previous":
        ctx.previous = None
    ctx.history.state_projection = ()
    v = dict(
        topic_relation="shift",
        dependency="none",
        facts=[],
        put=[],
        references=[],
        ambiguities=[],
        corrections=[],
        relevant_sources=[],
        turn_task=dict(kind="task", value=ctx.request.question, origin=dict(type="current", occurrence=0)),
    )
    if fault == "task":
        v["turn_task"]["value"] = "a different question"
    if fault == "put":
        v["put"] = [{}]
    if fault == "active":
        payload.working_state = (e,)
    if fault == "choice":
        v["relevant_sources"] = [{}]
    if fault == "explicit_null":
        v["state_uses"] = None
    if fault == "ambiguity":
        v["ambiguities"] = [{}]
    if fault == "groups":
        payload.groups = (object(),)
    if fault == "omitted_facts":
        del v["facts"]
    audit = []
    independent_empty(v, ctx, payload, audit, allow_writes=writes)
    assert (v.get("state_uses") == []) == (fault == "valid") == bool(audit)


@pytest.mark.parametrize(
    "case", ["explicit", "replacement", "no_precondition", "index", "source", "wrong_occurrence", "rephrased"]
)
def test_initial_current_writes_have_no_prior_target(case):
    ctx, _, _, e = setup_turn()
    ctx.previous = None
    ctx.request = ctx.request.model_copy(update={"expected_head": None, "question": "Remember batch 0."})
    ctx.history.state_projection = ()
    v = dict(
        topic_relation="shift",
        dependency="none",
        facts=[dict(kind="constraint", value="batch 0", origin=dict(type="current", occurrence=0))],
        put=[dict(key="batch", fact_index=0, replaces=[])],
        references=[],
        ambiguities=[],
        corrections=[],
        relevant_sources=[],
        turn_task=dict(kind="task", value=ctx.request.question, origin=dict(type="current", occurrence=0)),
    )
    if case == "explicit":
        empty_log = []
        independent_empty(v, ctx, Box(working_state=(), groups=()), empty_log, allow_writes=False)
        assert "state_uses" not in v and not empty_log
    if case == "replacement":
        v["put"][0]["replaces"] = [str(e.item.id)]
    if case == "no_precondition":
        del v["put"][0]["replaces"]
    if case == "index":
        v["put"][0]["fact_index"] = 1
    if case == "source":
        v["facts"][0]["origin"] = dict(type="history", source=e.introduced_by.model_dump(mode="json"))
    if case == "wrong_occurrence":
        v["facts"][0]["origin"]["occurrence"] = 1
    if case == "rephrased":
        v["facts"][0]["value"] = "batch disabled"
    before = json.dumps(v)
    if case in ("wrong_occurrence", "rephrased"):
        with pytest.raises(CoreConflict):
            independent_empty(v, ctx, Box(working_state=(), groups=()), [])
    else:
        independent_empty(v, ctx, Box(working_state=(), groups=()), [])
    assert ("state_uses" in v) == (case == "explicit")
    assert v.pop("state_uses", []) == [] and json.dumps(v) == before


def test_only_restorable_source_and_its_echo_are_routed_to_original_key():
    from citeweave.turn_memory import restoration_channels

    _, _, _, entry = setup_turn()

    def as_fact(ref):
        return dict(
            kind=entry.item.kind,
            value=entry.item.value,
            origin=dict(type="history", source=ref.model_dump(mode="json")),
        )

    unrelated = SourceRef(acceptance_id=uuid4(), turn_id=uuid4())
    echo = SourceRef(acceptance_id=uuid4(), turn_id=uuid4())
    visible = {echo: Box(relations=(HistoryRelation(kind="dependency", target=entry.introduced_by),))}
    raw = dict(history_fact_catalogue=[as_fact(f) for f in [entry.introduced_by, echo, unrelated]])
    old = json.dumps(raw)
    restoration_channels(raw, {}, visible)
    assert json.dumps(raw) == old
    retired = entry.model_copy(update={"active": False, "change": "deactivated", "changed_by": echo})
    restoration_channels(raw, {entry.item.id: (retired, as_fact(entry.introduced_by))}, visible)
    assert raw["history_fact_catalogue"] == [as_fact(unrelated)]
    (choice,) = raw["state_restoration_catalogue"]
    assert choice["original_key"] == entry.item.key
    assert choice["introduced_by"] == entry.introduced_by.model_dump(mode="json")
    assert "fact" not in choice and "restore_value" in raw["return_decision"]["state_uses"]


def test_object_key_and_current_value_can_have_distinct_topic_terms():
    ctx, w, use, e = setup_turn()
    key = "drift.sample.setting"
    e = e.model_copy(update={"item": e.item.model_copy(update={"key": key})})
    ctx.previous.state = ctx.previous.state.model_copy(update={"entries": (e,)})
    ctx.request = ctx.request.model_copy(
        update={"question": "For this sample is the batch enabled? Use the current setting."}
    )
    use.mention = Mention(quote="current setting", occurrence=0)
    link_existing(w, [use], ctx, Box(working_state=(e,)), [])
    assert w["references"][0]["candidates"][0]["value"] == "batch disabled"


def test_withdrawn_value_is_not_presented_as_awaiting_user_action():
    from citeweave.generation_context import generation_user_content

    data = Box(
        original_question="Drop the preference.",
        retrieval_query="Drop the preference.",
        interpretation=Box(mode="USE_ORIGINAL", topic_relation="continue", facts=[]),
        turn_changes=({"operation": "withdraw", "key": "batch"},),
        history=(),
        working_state=(),
        evidence=Box(pack=Box(prompt_json="{}")),
    )
    decision = json.loads(generation_user_content(data).splitlines()[0])["changes_this_turn"]
    assert "no further user action" in decision["scope"]
    assert "Acceptance" not in json.dumps(decision)
    assert decision["operations"] == [{"operation": "withdraw", "key": "batch"}]
    data.turn_changes = ()
    assert "changes_this_turn" not in generation_user_content(data)


@pytest.mark.parametrize("implicit", [False, True])
def test_ambiguous_owner_can_only_explain_its_own_source(implicit):
    from citeweave.turn_memory import disambiguate_owners

    ctx, wire, _, entry = setup_turn()
    other = entry.model_copy(
        update=dict(
            item=entry.item.model_copy(
                update=dict(key="replica.sample.batch", value="batch enabled", id=uuid4())
            )
        )
    )
    both = (entry, other)
    ctx.previous.state = ctx.previous.state.model_copy(update=dict(entries=both))
    mention = dict(quote="batch", occurrence=0)
    wire.update(
        state_uses=[],
        references=[],
        dependency="unresolved",
        ambiguities=[dict(mention=mention, reason="unresolved_reference")],
    )
    audit = []
    if implicit:
        ctx.request = ctx.request.model_copy(update=dict(question="Which of those two samples?"))
        mention["quote"] = "those two samples"
        del wire["state_uses"]
    disambiguate_owners(wire, ctx, Box(working_state=both), audit)
    assert audit[0]["empty_roles_implicit"] == implicit
    assert wire["ambiguities"][0]["reason"] == "multiple_candidates"
    assert {v["origin"]["state_item_id"] for v in wire["ambiguities"][0]["candidates"]} == {
        str(e.item.id) for e in both
    }
    assert audit and not wire["put"] and not wire["facts"] and not wire["state_uses"]
    for change in (
        dict(relevant_sources=[]),
        dict(put=[{}]),
        dict(dependency="required"),
        dict(state_uses=[{}]),
        dict(state_uses=None),
        dict(state_actions=[]),
        dict(corrections=[{}]),
        dict(facts=[{}]),
    ):
        payload = wire | change | dict(ambiguities=[dict(mention=mention, reason="unresolved_reference")])
        audit = []
        disambiguate_owners(payload, ctx, Box(working_state=both), audit)
        assert not audit and "candidates" not in payload["ambiguities"][0]


@pytest.mark.parametrize(
    "fault",
    [
        "shift",
        "return",
        "replaced",
        "current",
        "unselected",
        "different-owner",
        "cross-scope",
        "missing-source",
        "none",
    ],
)
def test_negative_projection_requires_latest_real_withdrawal(fault):
    from citeweave.turn_memory import prior_withdrawals

    ctx, _, _, entry = setup_turn()
    owner = uuid4()
    edited = SourceRef(acceptance_id=uuid4(), turn_id=uuid4())
    ctx.request = ctx.request.model_copy(update=dict(expected_head=edited.acceptance_id))
    old = entry.model_copy(update=dict(active=False, changed_by=edited, change="deactivated"))
    if fault == "cross-scope":
        old = old.model_copy(update=dict(scope=Scope(kb_id=uuid4(), version_ids=(uuid4(),))))
    entries = (old, entry) if fault == "current" else (old,)
    rel = HistoryRelation(kind="correction", target=entry.introduced_by, state_item_ids=[entry.item.id])
    shift = fault if fault in ("shift", "return") else "continue"
    replacement = entry.item.model_copy(update=dict(replaces=(entry.item.id,), id=uuid4()))
    delta = ResolvedConversationDelta(
        source_turn_id=edited.turn_id,
        previous_snapshot_id=entry.introduced_by.acceptance_id,
        topic_relation=shift,
        relations=(rel,),
        deactivate=(entry.item.id,),
        put=(replacement,) if fault == "replaced" else (),
    )
    newstate = WorkingState(
        source_turn_id=edited.turn_id,
        previous_snapshot_id=delta.previous_snapshot_id,
        source=edited,
        scope=ctx.request.scope,
        entries=entries,
        delta=delta,
    )
    ctx.conversation_id = owner
    first = Box(acceptance=Box(conversation_id=owner), request=ctx.request, ref=entry.introduced_by)
    update = Box(
        acceptance=Box(conversation_id=uuid4() if fault == "different-owner" else owner, state=newstate),
        request=ctx.request,
        ref=edited,
    )
    ctx.previous = Box(conversation_id=owner, id=edited.acceptance_id, state=newstate)
    sources = [] if fault == "unselected" else [update] if fault == "missing-source" else [first, update]
    ctx.history.candidates = (Box(sources=sources),)
    decision = Box(mode="ANSWER", scope=ctx.request.scope, delta=Box(put=[]))
    actual = prior_withdrawals(ctx, decision)
    assert actual == ((entry.item.key,) if fault == "none" else ())
    assert entry.item.value not in str(actual)

    def question(value):
        return ctx.request.model_copy(update=dict(question=value))

    first.request = question("Remember a sample batch for Drift.")
    update.request = question("Remove the sample batch for Drift.")
    ctx.request = question("Is a sample batch still saved for Drift?")
    assert prior_withdrawals(ctx, decision, bind_owner=True) == actual
    ctx.request = question("Is a sample batch still saved for Drift-West?")
    assert prior_withdrawals(ctx, decision) == actual
    assert not prior_withdrawals(ctx, decision, bind_owner=True)
    ctx.request = question("Is a sample batch still saved for Drift?")
    decision.mode = "CLARIFY"
    assert not prior_withdrawals(ctx, decision, bind_owner=True)


def test_same_mention_one_active_owner():
    ctx, wire, use, entry = setup_turn()
    entry = entry.model_copy(
        update=dict(item=entry.item.model_copy(update=dict(value="our sample count is zero")))
    )
    use.mention = Mention(quote="this sample", occurrence=0)
    ctx.previous.state = ctx.previous.state.model_copy(update=dict(entries=(entry,)))
    ctx.request = ctx.request.model_copy(update=dict(question="For this sample, what did I choose?"))
    audit = []
    link_existing(wire, [use], ctx, Box(working_state=(entry,)), audit, same_mention=True)
    assert wire["references"][0]["candidates"][0]["value"] == entry.item.value
    assert len(audit) == 1


@pytest.mark.parametrize(
    "fault",
    [
        "unrelated",
        "replacing",
        "unresolved",
        "additional",
        "other-active",
        "foreign",
        "wrong-source",
        "wrong-mention",
        "no-document",
        "allowed",
    ],
)
def test_complete_withdrawal_and_documentary_shift(fault):
    from citeweave.turn_memory import withdraw_and_switch

    ctx, wire, use, entry = setup_turn()
    phrase = "Discard the Drift batch"
    if fault == "wrong-mention":
        phrase = "Discard that batch"
    ctx.request = ctx.request.model_copy(
        update=dict(question=phrase + ("." if fault == "no-document" else ". Separately, what is a queue?"))
    )
    entry = entry.model_copy(
        update=dict(item=entry.item.model_copy(update=dict(value="Drift batch is small")))
    )
    entries = (entry,)
    if fault == "other-active":
        entries += (
            entry.model_copy(
                update=dict(item=entry.item.model_copy(update=dict(key="omega.batch", id=uuid4())))
            ),
        )
    ctx.previous.state = ctx.previous.state.model_copy(update=dict(entries=entries))
    wire.update(references=[], topic_relation="shift", dependency="none")
    use.mention = Mention(quote=phrase, occurrence=0)
    use.use = "invalidate_target"
    if fault == "unrelated":
        use.item_id = uuid4()
    if fault == "replacing":
        use.use = "replace_target"
    if fault == "unresolved":
        wire["ambiguities"] = [dict(reason="unresolved_reference")]
    if fault == "additional":
        wire["put"] = [dict(fact_index=0)]
    if fault == "foreign":
        ctx.request = ctx.request.model_copy(update=dict(scope=Scope(kb_id=uuid4(), version_ids=(uuid4(),))))
    if fault == "wrong-source":
        wire["relevant_sources"] = []
    audit = []
    withdraw_and_switch(wire, [use], ctx, Box(working_state=entries), audit)
    assert bool(audit) == (fault == "allowed")
    assert wire["topic_relation"] == ("continue" if fault == "allowed" else "shift")
    assert not wire["facts"]


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "prior_head",
        "wrong_key",
        "retired_peer",
        "not_corrected",
        "different_mention",
        "other_subject",
        "separate_clause",
        "unauthorized",
    ],
)
def test_only_selected_reference_may_follow_single_key_correction(fault):
    ctx, wire, use, entry = setup_turn()
    ref = SourceRef(acceptance_id=uuid4(), turn_id=uuid4())
    old = entry.item.model_copy(
        update=dict(
            id=uuid4(),
            key="drift.sample.quotas" if fault == "wrong_key" else "drift.sample.quota",
            value="Temporary quota of two samples",
        )
    )
    prior = entry.model_copy(update=dict(item=old, active=False, introduced_by=ref))
    current = entry.item.model_copy(update=dict(key="drift.sample.quota", value="0", replaces=(old.id,)))
    entry = entry.model_copy(update=dict(item=current))
    delta = ResolvedConversationDelta(
        source_turn_id=entry.introduced_by.turn_id,
        previous_snapshot_id=ref.acceptance_id,
        topic_relation="continue",
        put=(current,),
        relations=()
        if fault == "not_corrected"
        else (HistoryRelation(kind="correction", target=ref, state_item_ids=(old.id,)),),
    )
    entries = (prior, entry)
    if fault == "retired_peer":
        entries += (
            prior.model_copy(
                update={"item": old.model_copy(update=dict(id=uuid4(), key="new.sample.quota"))}
            ),
        )
    ctx.previous.state = ctx.previous.state.model_copy(update=dict(entries=entries, delta=delta))
    q = "With this setting how many samples remain?"
    if fault == "other_subject":
        q = "With this setting how many files remain?"
    if fault == "separate_clause":
        q = "With this setting how many files remain? Can I download more samples?"
    ctx.request = ctx.request.model_copy(
        update=dict(question=q, expected_head=uuid4() if fault == "prior_head" else ctx.request.expected_head)
    )
    wire["references"] = [dict(mention=dict(quote="this setting", occurrence=0))]
    use.mention = Mention(quote="setting" if fault == "different_mention" else "this setting", occurrence=0)
    audit = []
    link_existing(
        wire,
        [use],
        ctx,
        Box(working_state=(entry,)),
        audit,
        same_mention=True,
        correction_link=fault != "unauthorized",
    )
    if fault == "none":
        (candidate,) = wire["references"][0]["candidates"]
        assert candidate["value"] == "0"
        assert candidate["origin"]["state_item_id"] == str(current.id)
        assert audit and not wire["put"]
    else:
        assert not audit and "candidates" not in wire["references"][0]
