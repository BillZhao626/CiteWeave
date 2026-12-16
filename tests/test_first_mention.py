"""A first mention requires a complete, authenticated prefix, not a relevance shortlist."""

from types import SimpleNamespace as N
from uuid import uuid4

import pytest
from test_conversation_history import state_step
from test_history_relevance import candidate_context, compact_source

from citeweave.conversation_contract import Scope
from citeweave.first_mention import first_mention


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "similar",
        "prior",
        "case",
        "scope",
        "owner",
        "cut",
        "dropped",
        "head",
        "no-head",
        "ask",
        "ambiguous",
        "changed",
        "value",
        "other",
    ],
)
def test_first_mention(bad):
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    prev = state_step(scope)
    name = "FerryNext"
    q = f"We are creating a new team named {name}. Have we given a code for {name}? What does the name mean?"
    if bad == "value":
        q = q.replace(". Have", " with code A. Have")
    if bad == "other":
        q = q.replace("for FerryNext", "for Ferry")
    earlier = {"prior": "FerryNext", "similar": "Ferry-Next", "case": "ferrynext"}.get(bad, "Ferry")
    source = compact_source(prev, "Remember that " + earlier + " uses code A.")
    ctx, _ = candidate_context(scope, (source,), previous=prev, question=q)
    hist = ctx.history
    if bad == "cut":
        hist = hist.model_copy(update=dict(search_incomplete=True))
    elif bad == "dropped":
        hist = hist.model_copy(update=dict(candidates=()))
    elif bad == "head":
        hist = hist.model_copy(update=dict(head=uuid4()))
    elif bad == "scope" or bad == "owner":
        s = source.model_copy(deep=True)
        if bad == "scope":
            s = s.model_copy(
                update=dict(
                    request=s.request.model_copy(
                        update={"scope": Scope(kb_id=uuid4(), version_ids=(uuid4(),))}
                    )
                )
            )
        else:
            s = s.model_copy(
                update=dict(acceptance=s.acceptance.model_copy(update=dict(conversation_id=uuid4())))
            )
        hist = hist.model_copy(
            update=dict(candidates=(hist.candidates[0].model_copy(update=dict(sources=(s,))),))
        )
    ctx = ctx.model_copy(
        update={
            "history": hist,
            "conversation_id": prev.conversation_id,
            "previous": None if bad == "no-head" else prev,
        }
    )
    d = N(
        mode="CLARIFY" if bad == "ask" else "USE_ORIGINAL",
        scope=scope,
        delta=N(topic_relation="shift", put=bad == "changed"),
        sources=(),
        ambiguities=bad == "ambiguous",
        bindings=(),
    )
    assert first_mention(ctx, d) == (None if bad else name)
