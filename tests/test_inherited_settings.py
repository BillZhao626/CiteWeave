"""A preference can constrain a plan without making a documentary capability false."""

import json
from types import SimpleNamespace as Box

import pytest
from test_turn_memory import setup_turn

from citeweave.conversation_interpretation import IntentFact
from citeweave.generation_context import generation_user_content
from citeweave.settings import settings


@pytest.mark.parametrize(
    "defect",
    [
        "",
        "old",
        "different",
        "changed",
        "unbound",
        "entity",
        "no_history",
        "retired",
        "duplicate",
        "withdraw",
        "replace",
        "off",
    ],
)
def test_guide_only_for_inherited_and_attested_user_choice(monkeypatch, defect):
    ctx, _, _, entry = setup_turn()

    def output():
        return generation_user_content(data)

    source = entry.introduced_by
    fact = IntentFact(kind="constraint", value=entry.item.value, source=source, state_item_id=entry.item.id)
    if defect == "old":
        entry = entry.model_copy(update={"active": False})
    if defect == "different":
        fact = fact.model_copy(update={"source": setup_turn()[3].introduced_by})
    if defect == "changed":
        fact = fact.model_copy(update={"value": "batch enabled"})
    if defect == "unbound":
        fact = fact.model_copy(update={"state_item_id": None})
    if defect == "entity":
        fact = fact.model_copy(update={"kind": "entity"})
    data = Box(
        original_question=ctx.request.question,
        retrieval_query=ctx.request.question,
        interpretation=Box(mode="USE_REWRITE", topic_relation="continue", facts=[fact]),
        history=()
        if defect == "no_history"
        else (Box(model_dump=lambda **_: dict(source=source.model_dump(mode="json"))),),
        working_state=() if defect == "retired" else (entry, entry) if defect == "duplicate" else (entry,),
        turn_changes=({"operation": "replace", "key": "batch"},) if defect == "replace" else (),
        withdrawn_settings=("other",) if defect == "withdraw" else (),
        evidence=Box(pack=Box(prompt_json='{"evidence":[]}')),
    )
    monkeypatch.setattr(settings(), "turn_memory", "off" if defect == "off" else "lifecycle-v4")
    monkeypatch.setattr(settings(), "turn_constraint_scope", False)
    before = output()
    monkeypatch.setattr(settings(), "turn_constraint_scope", True)
    after = output()
    if defect:
        assert after == before
        return
    a, pack = before.splitlines()
    b, again = after.splitlines()
    payload = json.loads(b)
    hint = payload.pop("inherited_constraints")
    assert hint["fact_indices_zero_based"] == [0]
    assert entry.item.key not in str(hint) and entry.item.value not in str(hint)
    assert json.loads(a) == payload and pack == again
