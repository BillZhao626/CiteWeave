"""An offered subject has no binding or persistence authority."""

from types import SimpleNamespace as Box

import pytest
from test_lookup_topic import HEAD, SCOPE, setup_payload
from test_turn_memory import setup_turn

from citeweave.interpretation_format import Mention
from citeweave.lookup_choices import offer_subject, previously_named, technical_pronoun
from citeweave.turn_memory import link_existing


@pytest.mark.parametrize(
    "question,literal",
    [
        ("Which mixer supports parallel threads?", "mixer supports parallel threads"),
        ("Unrelated question. Which decoder can read two buffers?", "decoder can read two buffers"),
        ("What does codec.encoder do with input?", "codec.encoder"),
        ("How does cache.api.Store fetch blobs?", "cache.api.Store"),
        ("How does this work?", None),
        ("Which item supports it?", None),
        ("Which server can host our file?", None),
        ("Can you save this?", None),
        ("What does a.b change?", None),
        ("Which option can the user set and revoke?", None),
        ("Restore this choice. Which library can parse bytes?", None),
        ("How does one use a.b?", None),
        ("Which object can cause harm? And when?", None),
        ("Which loader can read one of these?", None),
    ],
)
def test_only_current_literals_are_offered(question, literal):
    p = dict(question=question, scope=SCOPE)
    assert not offer_subject(dict(p, scope={}))
    assert not offer_subject(dict(p, required=[{}]))
    assert bool(offer_subject(p)) == bool(literal)
    if literal:
        assert p.pop("current_subject_choice") == dict(
            kind="topic", value=literal, origin={"type": "current", "occurrence": 0}
        )
    assert p == dict(question=question, scope=SCOPE)


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "raw",
        "shifted",
        "stale",
        "active",
        "retired",
        "dupe",
        "source",
        "name",
        "other",
        "superseded",
        "scope",
    ],
)
def test_one_typed_subject(fault):
    p = setup_payload()
    p["question"] = "Which method opens a socket in it?"
    r = p["candidate_history"]["groups"][0]["sources"][0]
    r["original_question"] = "How does net.Listener work?"
    p["history_fact_catalogue"][0]["value"] = r["signals"]["topic"] = "net.Listener"
    if fault == "raw":
        r["signals"]["topic"] = None
    if fault == "shifted":
        p["question"] = "What is the capital of France?"
    if fault == "active":
        p["candidate_history"]["working_state"] = [{}]
    if fault == "retired":
        p["state_restoration_catalogue"] = [{}]
    if fault == "superseded":
        p["candidate_history"]["groups"][0]["partially_superseded"] = [HEAD]
    if fault == "dupe":
        p["history_fact_catalogue"] *= 2
    if fault == "source":
        r["source"] = {}
    if fault == "name":
        r["original_question"] = "How does net.Client work?"
    if fault == "other":
        p["question"] = "Is that the same as it?"
    if fault == "scope":
        r["scope"] = {}
    assert bool(technical_pronoun(p, {} if fault == "stale" else HEAD)) == (not fault)


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "different",
        "compound",
        "inactive",
        "other_scope",
        "several",
        "rival",
        "mismatch",
        "question",
        "conditional",
        "quoted",
        "lowercase",
        "property",
    ],
)
def test_compare_property_but_do_not_infer_a_correction(fault):
    row = {
        "item": {"kind": "constraint", "key": "cedar.copy_mode", "value": "Cedar keeps all copies"},
        "active": True,
        "scope": SCOPE,
    }
    p = {
        "question": "Change our Cedar output setting to minimal. What is the option?",
        "candidate_history": {"working_state": [row]},
        "scope": SCOPE,
    }
    if fault == "different":
        p["question"] = p["question"].replace("Cedar", "Cedar2")
    if fault == "compound":
        p["question"] = p["question"].replace("Cedar", "Cedar DR")
    if fault == "inactive":
        row["active"] = False
    if fault == "other_scope":
        row["scope"] = {}
    if fault == "several":
        p["candidate_history"]["working_state"] *= 2
    if fault == "rival":
        p["state_restoration_catalogue"] = [{}]
    if fault == "mismatch":
        row["item"]["value"] = "Cedar-East keeps all copies"
    if fault == "question":
        p["question"] = "Can I change our Cedar setting to minimal?"
    if fault == "conditional":
        p["question"] = "If needed, change our Cedar setting to minimal."
    if fault == "quoted":
        p["question"] = '"Change our Cedar setting to minimal."'
    if fault == "lowercase":
        p["question"] = p["question"].lower()
    if fault == "property":
        row["item"]["key"] = "copy_mode"
    snapshot = repr(p)
    assert bool(previously_named(p)) == (not fault)
    assert repr(p) == snapshot


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "other",
        "different",
        "two",
        "earlier",
        "unresolved",
        "foreign",
        "mismatch",
        "noun",
        "similar",
        "compound",
        "question",
        "verb",
        "trailing",
        "wrong_alias",
    ],
)
def test_possessive_alias_needs_selection_and_unchanged_assertion(fault):
    ctx, wire, use, e = setup_turn()
    q = "Is our batch still disabled? How can I list files?"
    phrase = "our batch"
    if fault == "other":
        q = q.replace("disabled", "enabled")
    if fault == "compound":
        q = q.replace("disabled", "disabled for Ash")
    if fault == "question":
        q = q.replace("?", ".", 1)
    if fault == "verb":
        q = q.replace("Is", "Make")
    if fault == "trailing":
        q = q.replace("disabled", "disabled or running")
    if fault == "similar":
        q = q.replace("disabled", "non-disabled")
    if fault == "noun":
        phrase = "my server"
        q = q.replace("our batch", phrase)
    use.mention = Mention(quote=phrase, occurrence=0)
    wire["references"][0]["mention"]["quote"] = phrase
    if fault == "mismatch":
        use.mention = Mention(quote="disabled", occurrence=0)
    if fault == "wrong_alias":
        use.use = "invalidate_target"
    if fault == "different":
        wire["relevant_sources"] = []
    if fault == "unresolved":
        wire["dependency"] = "unresolved"
    if fault == "foreign":
        ctx.request = ctx.request.model_copy(
            update={"scope": ctx.request.scope.model_copy(update={"version_ids": ()})}
        )
    if fault == "earlier":
        q = "Was our batch disabled?"
    ctx.request = ctx.request.model_copy(update=dict(question=q))
    rows = (e, e) if fault == "two" else (e,)
    audit = []
    link_existing(wire, [use], ctx, Box(working_state=rows), audit, same_mention=True)
    assert not audit
    link_existing(wire, [use], ctx, Box(working_state=rows), audit, same_mention=True, same_predicate=True)
    assert bool(audit) == (not fault)
    if audit:
        assert wire["references"][0]["candidates"][0]["value"] == "batch disabled"
        assert not wire["facts"] and not wire["put"]
