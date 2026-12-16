"""The answerability decision must not displace facts or changes from the current turn."""

import json
from types import SimpleNamespace as Box

from citeweave.generation_context import generation_user_content
from citeweave.settings import settings


def test_documentary_rule_cannot_override_a_state_effect(monkeypatch):
    context = Box(
        original_question="Which value?",
        retrieval_query="Which value?",
        interpretation=Box(mode="USE_ORIGINAL", topic_relation="shift", facts=[]),
        history=(),
        working_state=(),
        evidence=Box(pack=Box(prompt_json='{"evidence":[]}')),
    )
    config = settings()
    monkeypatch.setattr(config, "generation_answerability", False)
    original = generation_user_content(context)
    assert "documentary_answer_rule" not in original
    monkeypatch.setattr(config, "generation_answerability", True)
    intent, pack = generation_user_content(context).splitlines()
    assert "证据不足，无法回答。" in json.loads(intent)["documentary_answer_rule"]
    assert pack == original.splitlines()[1]
    context.turn_changes = ({"operation": "withdraw", "key": "render"},)
    delta = generation_user_content(context)
    assert "documentary_answer_rule" not in delta and "changes_this_turn" in delta
    context.turn_changes = ()
    context.interpretation.facts = [Box(model_dump=lambda **kw: {"value": "0"})]
    assert "documentary_answer_rule" not in generation_user_content(context)
    context.interpretation.facts = []
    context.working_state = [Box(model_dump=lambda **kw: {"value": "False"})]
    assert "documentary_answer_rule" not in generation_user_content(context)


def test_local_claim_instructions_do_not_change_evidence_or_state(monkeypatch):
    config = settings()
    context = Box(
        original_question="Set the stage to inactive. What happens on completion?",
        retrieval_query="What happens on completion?",
        interpretation=Box(mode="USE_REWRITE", topic_relation="continue", facts=[]),
        history=(),
        working_state=(),
        turn_changes=({"operation": "replace", "key": "stage", "value": "inactive"},),
        evidence=Box(pack=Box(prompt_json='{"evidence":[{"label":"E7","text":"Status unknown"}]}')),
    )
    monkeypatch.setattr(config, "turn_memory", "lifecycle-v4")
    monkeypatch.setattr(config, "generation_local_claims", False)
    old, pack = generation_user_content(context).splitlines()
    monkeypatch.setattr(config, "generation_local_claims", True)
    new, actual = generation_user_content(context).splitlines()
    intent = json.loads(new)
    assert "trigger" in intent.pop("documentary_claim_rule")
    assert intent == json.loads(old)
    assert pack == actual == context.evidence.pack.prompt_json
    assert intent["changes_this_turn"]["operations"][0]["value"] == "inactive"
