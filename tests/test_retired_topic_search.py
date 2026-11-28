from types import SimpleNamespace
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_conversation_interpretation import span
from test_history_relevance import candidate_context
from test_navigation_query import catalogue

from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_interpretation import IntentFact, NavigationInterpretationDraft, interpret
from citeweave.navigation_contract import NavigationSelection
from citeweave.retrieval_planning import actual_retrieval_query, retired_topic_search


@pytest.mark.parametrize(
    ("query", "retired"),
    [
        ("更正：这次关注缓冲队列而非 oldFlag。耗时怎么计算？", "而非 oldFlag"),
        (
            "Correction: now focus on receive buffers rather than oldFlag. What applies?",
            " rather than oldFlag",
        ),
    ],
)
def test_removes_only_a_retired_topic_from_the_search_copy(query, retired):
    plan = retired_topic_search(query)
    assert plan is not None
    assert plan.original_query == query
    assert query[plan.withdrawn_start : plan.withdrawn_end] == retired
    assert plan.projected_query == query.replace(retired, "")


@pytest.mark.parametrize(
    "query",
    [
        "更正：关注接收缓冲区而非 oldFlag。oldFlag 的行为如何？",
        "更正：不要忽略缓冲区中的 oldFlag。",
        "更正：这次关注接收端为何用 buffer 而非 oldFlag？",
        "更正：关注缓冲队列而非 oldFlag。\n这里是已解析继承的话题。",
        "Use oldFlag rather than newFlag. Why?",
        "Correction: focus on the receive limit rather than oldFlag and other modes.",
    ],
)
def test_repeated_subject_constraints_and_rewrites_remain_intact(query):
    assert retired_topic_search(query) is None


def test_snapshot_and_exact_query_proof_are_recomputed():
    question = "更正：这次关注接收缓冲队列而非 oldFlag。边界是什么？"
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    workspace = uuid4()
    context, _ = candidate_context(scope, question=question)
    outline = catalogue(Fixture(workspace, scope)).model_copy(update={"nodes": ()})
    draft = NavigationInterpretationDraft(
        topic_relation="shift",
        dependency="none",
        lexical_hint="",
        turn_task=IntentFact(kind="task", value=question, span=span(context, question)),
        navigation=NavigationSelection(catalogue=outline, routes=()),
    )
    decision = interpret(context, draft=draft)
    proof = retired_topic_search(question)
    assert proof is not None
    snapshot = SimpleNamespace(workspace_id=str(workspace), bindings=outline.bindings)
    pack = SimpleNamespace(decisions=[proof.model_dump(mode="json")])
    assert actual_retrieval_query(decision, pack, snapshot=snapshot) == proof.projected_query
    assert decision.selected_query == question and not decision.facts
    with pytest.raises(CoreConflict, match="retired_topic_search_identity"):
        actual_retrieval_query(
            decision, pack, snapshot=SimpleNamespace(workspace_id=str(uuid4()), bindings=())
        )
    pack.decisions[0]["withdrawn_end"] -= 1
    with pytest.raises(CoreConflict, match="retired_topic_search_identity"):
        actual_retrieval_query(decision, pack, snapshot=snapshot)
