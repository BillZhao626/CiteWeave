"""Typed user subjects and explicit substitutions are offered, never executed."""

from copy import deepcopy
from types import SimpleNamespace as Box

import pytest

from citeweave.setting_subject import no_historical_choice, parallel_reference, parallel_subject
from citeweave.substitution_option import substitute_choice

HEAD = {"turn_id": "a", "acceptance_id": "b"}
SCOPE = {"kb_id": "s", "version_ids": ["v"]}
NOTE = "Record that the image mode for Bay is Mono."
LOOKUP = "Which command allows inspecting image size?"
SUBJECT = "command allows inspecting image size"


def make_context(before=NOTE):
    source = dict(
        source=HEAD,
        scope=SCOPE,
        original_question=before + " " + LOOKUP,
        signals=dict(topic=SUBJECT, constraints=[before], task=None, entities=[]),
    )
    row = dict(
        item=dict(id="one", kind="constraint", value=before, key="Bay.mode", replaces=[]),
        introduced_by=HEAD,
        scope=SCOPE,
        active=True,
    )
    groups = [dict(sources=[source], superseded=[], partially_superseded=[])]
    ch = dict(groups=groups, working_state=[row])
    history = dict(type="history", source=HEAD)
    v = dict(
        scope=SCOPE,
        candidate_history=ch,
        required=[],
        history_fact_catalogue=[
            dict(kind="topic", value=SUBJECT, origin=history),
            dict(kind="constraint", value=before, origin=history),
            dict(
                kind="constraint", value=before, origin=dict(type="state", source=HEAD, state_item_id="one")
            ),
        ],
        question="Can I also use that command during export?",
    )
    ctx = Box(
        previous=Box(state=Box(entries=(row,))), history=Box(search_incomplete=False, failure=None, cutoff=())
    )
    return v, ctx, source, row


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "compete",
        "quote",
        "conditional",
        "second",
        "history",
        "anaphora",
        "personal",
        "repeat",
        "scope",
        "contradiction",
    ],
)
def test_note_does_not_become_document_topic(bad):
    q = NOTE + " " + LOOKUP
    x = dict(question=q, scope=SCOPE)
    if bad == "compete":
        x["question"] = q.replace("mode", "command")
    if bad == "quote":
        x["question"] = '"' + q + '"'
    if bad == "conditional":
        x["question"] = "If true, " + q
    if bad == "second":
        x["question"] += " What next?"
    if bad == "history":
        x["candidate_history"] = dict(groups=[{}])
    if bad == "anaphora":
        x["question"] = q.replace("image size", "that")
    if bad == "personal":
        x["question"] = q.replace("image size", "my draft")
    if bad == "repeat":
        x["question"] = q.replace("Mono", SUBJECT)
    if bad == "scope":
        x["scope"] = dict(SCOPE, version_ids=["v", "w"])
    if bad == "contradiction":
        x["question"] = q.replace("is", "is not", 1)
    before = deepcopy(x)
    hint = parallel_subject(x)
    assert bool(hint) == (not bad)
    if hint:
        assert x.pop("current_subject_choice") == dict(
            kind="topic", value=SUBJECT, origin=dict(type="current", occurrence=0)
        )
    assert before == x


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not_topic",
        "compete",
        "repeat",
        "history",
        "missing",
        "other",
        "owner",
        "hidden",
        "inactive",
        "scope",
        "two_sources",
        "superseded",
        "unrelated",
        "fact",
        "write",
        "stale",
    ],
)
def test_only_typed_fresh_subject_with_no_competing_subject(bad):
    v, ctx, s, w = make_context()
    if bad == "not_topic":
        s["signals"]["topic"] = None
    if bad == "compete":
        w["item"]["key"] = "Bay.command_origin"
    if bad == "repeat":
        v["question"] = "Can I use that command with this command?"
    if bad == "history":
        ctx.history.search_incomplete = True
    if bad == "missing":
        v["history_fact_catalogue"] = v["history_fact_catalogue"][1:]
    if bad == "other":
        s["source"] = {}
    if bad == "owner":
        w["introduced_by"] = {}
    if bad == "hidden":
        v["state_restoration_catalogue"] = [{}]
    if bad == "inactive":
        w["active"] = False
    if bad == "scope":
        s["scope"] = {}
    if bad == "two_sources":
        v["candidate_history"]["groups"][0]["sources"] *= 2
    if bad == "superseded":
        v["candidate_history"]["groups"][0]["partially_superseded"] = [HEAD]
    if bad == "unrelated":
        v["question"] = "How can I use that option?"
    if bad == "fact":
        v["history_fact_catalogue"].append(dict(kind="topic", value="other"))
    if bad == "write":
        v["question"] = "Change our choice to that command."
    if bad == "stale":
        ctx.previous.state.entries *= 2
    before = deepcopy(v)
    hint = parallel_reference(v, HEAD, ctx)
    assert bool(hint) == (not bad)
    if hint:
        option = v.pop("reference_option")
        assert option["references"] == [
            dict(
                mention=dict(quote="that command", occurrence=0),
                candidates=[before["history_fact_catalogue"][0]],
            )
        ]
        assert "state_uses" not in option
    assert before == v


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "replace",
        "condition",
        "order",
        "quoted",
        "forbid",
        "use-other",
        "unseen",
        "two",
        "conflicting",
        "name",
        "different",
        "truncated",
        "repeated",
        "owner_prefix",
        "value_prefix",
        "old_change",
        "other_topic",
        "old_owner",
        "comment",
        "no_op",
        "second",
        "nested",
    ],
)
def test_scope_and_literal_substitution_proposal(bad):
    v, ctx, s, w = make_context()
    s["signals"]["topic"] = None
    q = "Use Color instead of Mono for Bay. Does Color have a default?"
    if bad == "replace":
        q = "Replace Mono with Color on Bay."
    if bad == "condition":
        q = "If necessary, " + q
    if bad == "order":
        q = "For Bay use Color instead of Mono."
    if bad == "quoted":
        q = '"' + q + '"'
    if bad == "forbid":
        q = q.replace("Does Color have a default?", "Unless I change a setting?")
    if bad == "use-other":
        q = q.replace("Mono", "Red")
    if bad == "unseen":
        s["original_question"] = LOOKUP
    if bad == "two":
        ctx.previous.state.entries *= 2
    if bad == "conflicting":
        w["item"]["value"] = NOTE.replace("Mono", "Mono and Blue")
    if bad == "name":
        q = q.replace("Bay", "Ash")
    if bad == "different":
        w["scope"] = {}
    if bad == "truncated":
        ctx.history.cutoff = (1,)
    if bad == "repeated":
        q = q.replace("Color have", "Bay have")
    if bad == "owner_prefix":
        q = q.replace("Bay", "Ba")
    if bad == "value_prefix":
        q = q.replace("Mono", "Mon")
    if bad == "old_change":
        w["item"]["replaces"] = ["old"]
    if bad == "other_topic":
        s["signals"]["topic"] = "printer"
    if bad == "old_owner":
        w["introduced_by"] = {}
    if bad == "comment":
        q = q + " Make the change."
    if bad == "no_op":
        q = q.replace("Color", "Mono")
    if bad == "second":
        q = q.replace("Color instead", "Red and Blue instead")
    if bad == "nested":
        q = "Use these rules. " + q
    v["question"] = q
    before = deepcopy(v)
    hint = substitute_choice(v, HEAD, ctx)
    assert bool(hint) == (bad in ("", "replace"))
    if hint:
        chosen = v.pop("substitution_option")
        assert chosen["relevant_sources"] == [HEAD] and chosen["dependency"] == "none"
        (usage,) = chosen["state_uses"]
        assert usage["mention"] == usage["replacement"] == dict(quote=q[: q.index(".") + 1], occurrence=0)
        assert usage["item_id"] == "one" and usage["use"] == "replace_target"
    assert before == v


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "incomplete",
        "signals",
        "active",
        "restored",
        "enforced",
        "source",
        "historic",
        "slot",
        "scope",
        "relation",
    ],
)
def test_empty_options_or_fail_closed(fault):
    v, ctx, src, _ = make_context()
    ctx.previous.state.source = Box(model_dump=lambda mode: HEAD)
    ctx.previous.state.entries = ()
    src["signals"] = dict(task=None, topic=None, entities=[], constraints=[])
    v.update(
        required=[],
        history_fact_catalogue=[],
        state_restoration_catalogue=[],
        unavailable_historical_state_facts=[],
    )
    v["candidate_history"]["working_state"] = []
    if fault == "incomplete":
        ctx.history.failure = True
    if fault == "signals":
        src["signals"]["topic"] = "topic"
    if fault == "active":
        ctx.previous.state.entries = (1,)
    if fault == "restored":
        v["state_restoration_catalogue"] = [{}]
    if fault == "enforced":
        v["required"] = [{}]
    if fault == "source":
        src["source"] = {}
    if fault == "historic":
        v["history_fact_catalogue"] = [{}]
    if fault == "slot":
        v["candidate_history"]["working_state"] = [{}]
    if fault == "scope":
        src["scope"] = {}
    if fault == "relation":
        src["relations"] = [{}]
    snapshot = deepcopy(v)
    assert bool(no_historical_choice(v, ctx)) == (not fault)
    if not fault:
        assert not any(v.pop("available_history").values())
    assert snapshot == v
