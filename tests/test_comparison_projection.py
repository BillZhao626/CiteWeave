import json
from types import SimpleNamespace as Obj

import pytest

from citeweave.generation_context import comparison_rule, generation_user_content, option_scope
from citeweave.settings import settings


@pytest.mark.parametrize(
    "query",
    [
        "Compare strategy A with B.",
        "How many messages are waiting?",
        "Would changing modes change when it runs?",
        "两班合计多少人？",
    ],
)
def test_comparison_projection(monkeypatch, query):
    pack = '{"evidence":[{"label":"E1","text":"page total"}]}'
    ctx = Obj(
        original_question=query,
        retrieval_query=query,
        history=[],
        working_state=[],
        interpretation=Obj(mode="standalone", topic_relation="shift", facts=[]),
        evidence=Obj(pack=Obj(prompt_json=pack)),
    )
    monkeypatch.setattr(settings(), "generation_consistency", False)
    a = generation_user_content(ctx)
    monkeypatch.setattr(settings(), "generation_consistency", True)
    b = generation_user_content(ctx)
    assert a.split("\n")[1] == b.split("\n")[1] == pack
    intent = json.loads(b.split("\n")[0])
    assert intent.pop("comparison_rule") == comparison_rule(query)
    assert intent == json.loads(a.split("\n")[0])
    ctx.original_question = "Which manifest contains telemetry?"
    assert "comparison_rule" not in generation_user_content(ctx)
    assert comparison_rule("What is the accountant's name?") is None
    ctx.original_question = "Which value would --left=two and --right require?"
    before = generation_user_content(ctx)
    assert "option_scope" not in before
    monkeypatch.setattr(settings(), "generation_option_scope", True)
    after = generation_user_content(ctx)
    assert before.split("\n")[1] == after.split("\n")[1] == pack
    changed = json.loads(after.split("\n")[0])
    assert changed.pop("option_scope") == option_scope(ctx.original_question)
    assert changed == json.loads(before.split("\n")[0])
    assert option_scope("Use --day twice: --day=1 or --day=2?") is None
    assert option_scope("a--x and --path") is None
    assert option_scope("What about -- and --safe?") is None
