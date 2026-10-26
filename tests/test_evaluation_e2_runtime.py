"""Provider observations preserve bytes, accounting and UNKNOWN gates."""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr
from synthetic_grants import synthetic_campaign_grant

from citeweave.evaluation.foundation import e2_runtime as runtime
from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignBudget
from citeweave.llm import DeepSeekProvider, ProviderError, completion_payload
from citeweave.provider_accounting import request_hash, serialize_request
from citeweave.settings import settings


class SyntheticAccounting:
    identity = "SYNTHETIC-NOT-TOKEN-EVIDENCE"

    def measure(self, body):
        return dict(input_tokens=20, request_hash=request_hash(body), identity=self.identity)


def setup(tmp_path, monkeypatch, handler, *, database="cw_conversation_test_" + "a" * 32):
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-key-never-sent"))
    grant = synthetic_campaign_grant(
        journal_directory=tmp_path / "journal",
        owned_database=database,
        id="synthetic-transport-only",
        manifest_sha256="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        rag_calls=4,
        judge_calls=0,
        input_tokens=1000,
        output_tokens=1000,
        max_yuan=Decimal("0.1"),
        judge_yuan=Decimal(0),
        pilot_calls=4,
        pilot_yuan=Decimal("0.1"),
    )
    budget = CampaignBudget(tmp_path / "journal", grant)
    store = runtime.ReceiptStore(tmp_path / ".runtime/evaluation/e2/synthetic")
    provider = runtime.ObservingProvider(
        DeepSeekProvider(
            transport=httpx.MockTransport(handler), circuit=SimpleNamespace(change=lambda *a: None)
        ),
        budget=budget,
        store=store,
        accounting=SyntheticAccounting(),
        task_id="task-one",
        call_id="one",
        purpose="interpretation",
        pilot=True,
        guard=lambda: None,
    )
    body = completion_payload(
        [dict(role="system", content="规定"), dict(role="user", content="问题")], "deepseek-flash", 40
    )
    return provider, body, budget, store


async def consume(provider, body, before_send):
    return [part async for part in provider.stream_request(body, before_send=before_send)]


def response(text="answer", *, prompt_tokens=20):
    values = [
        dict(
            id="mock-id",
            model="reported-version",
            choices=[dict(delta=dict(content=text), finish_reason="stop")],
        ),
        dict(
            id="mock-id",
            model="reported-version",
            choices=[],
            usage=dict(prompt_tokens=prompt_tokens, completion_tokens=2),
        ),
    ]
    return httpx.Response(
        200, text="".join("data: " + json.dumps(v) + "\n\n" for v in values) + "data: [DONE]\n\n"
    )


def test_exact_serialization_global_reservation_then_product_dispatch(tmp_path, monkeypatch):
    wire, ordering = [], []

    def handler(request):
        ordering.append("http")
        assert budget.summary()["states"]["one"] == "DISPATCHED"
        wire.append(request.content)
        return response()

    provider, body, budget, store = setup(tmp_path, monkeypatch, handler)

    def product_dispatch():
        assert budget.summary()["states"]["one"] == "RESERVED"
        ordering.append("product-ledger")

    parts = asyncio.run(consume(provider, body, product_dispatch))
    assert ordering == ["product-ledger", "http"]
    assert wire == [serialize_request(body)]
    assert (store.root / "request-one.json").read_bytes() == wire[0]
    assert provider.observation["stream_parts"] == parts
    assert provider.observation["observed_models"] == ["reported-version"]
    assert provider.observation["text"] == "answer"
    assert budget.summary()["states"]["one"] == "COMPLETED"
    assert budget.summary()["rag_calls"] == 1


def test_local_ledger_rejection_never_reaches_http(tmp_path, monkeypatch):
    provider, body, budget, _ = setup(tmp_path, monkeypatch, lambda r: pytest.fail("must not send"))

    def reject():
        raise ValueError("synthetic-local-rejection")

    with pytest.raises(ProviderError, match="llm_protocol_error"):
        asyncio.run(consume(provider, body, reject))
    assert budget.summary()["states"]["one"] == "KNOWN_NOT_SENT"
    assert "synthetic-local-rejection" not in json.dumps(provider.observation)


def test_review_never_uses_generic_campaign_permission(tmp_path, monkeypatch):
    provider, body, budget, _ = setup(tmp_path, monkeypatch, lambda r: pytest.fail("must not send"))
    provider.purpose = "generation_review"
    provider.pilot = False
    with pytest.raises(ProviderError, match="llm_protocol_error"):
        asyncio.run(consume(provider, body, lambda: pytest.fail("must not dispatch")))
    assert budget.summary()["rag_calls"] == 0
    assert provider.observation["status"] == "KNOWN_NOT_SENT"


def test_review_reserves_separate_permission_before_product_and_http(tmp_path, monkeypatch):
    order = []

    def handler(request):
        order.append("http")
        return response()

    provider, body, budget, _ = setup(tmp_path, monkeypatch, handler)
    provider.purpose = "generation_review"
    provider.pilot = False

    def reserve_review(**values):
        order.append("additional-review-authority")
        assert values["pilot"] is False
        return budget.reserve(**values)

    monkeypatch.setattr(budget, "reserve_generation_review", reserve_review, raising=False)
    asyncio.run(consume(provider, body, lambda: order.append("product-ledger")))
    assert order == ["additional-review-authority", "product-ledger", "http"]
    assert budget.summary()["states"]["one"] == "COMPLETED"


def test_expired_review_permission_has_no_http_or_product_dispatch(tmp_path, monkeypatch):
    provider, body, budget, _ = setup(tmp_path, monkeypatch, lambda r: pytest.fail("must not send"))
    provider.purpose = "generation_review"
    provider.pilot = False

    def expired(**values):
        raise BudgetBlocked("synthetic-review-expired")

    monkeypatch.setattr(budget, "reserve_generation_review", expired, raising=False)
    with pytest.raises(ProviderError, match="llm_protocol_error"):
        asyncio.run(consume(provider, body, lambda: pytest.fail("must not dispatch")))
    assert budget.summary()["rag_calls"] == 0


def test_uncertain_response_blocks_all_new_calls(tmp_path, monkeypatch):
    provider, body, budget, _ = setup(
        tmp_path, monkeypatch, lambda r: httpx.Response(503, text="private-error-body")
    )
    with pytest.raises(ProviderError, match="llm_http_503"):
        asyncio.run(consume(provider, body, lambda: None))
    assert budget.summary()["states"]["one"] == "UNKNOWN"
    assert "private-error-body" not in json.dumps(provider.observation)
    with pytest.raises(BudgetBlocked, match="previous_outcome_unresolved"):
        budget.reserve(
            call_id="two",
            task_id="task-two",
            request_sha256="b" * 64,
            input_tokens=20,
            output_tokens=40,
            pilot=True,
        )


def test_known_4xx_and_preconnection_failure_are_separate(tmp_path, monkeypatch):
    provider, body, budget, _ = setup(tmp_path, monkeypatch, lambda r: httpx.Response(429))
    with pytest.raises(ProviderError):
        asyncio.run(consume(provider, body, lambda: None))
    assert budget.summary()["states"]["one"] == "FAILED"
    assert runtime.transport_outcome(ProviderError("llm_connection_failed"), True, False) == "KNOWN_NOT_SENT"
    assert runtime.transport_outcome(ProviderError("llm_connection_failed"), True, True) == "UNKNOWN"


def test_read_timeout_diagnostics_do_not_clear_unknown_or_authorize_a_resend(tmp_path, monkeypatch):
    def timeout(request):
        raise httpx.ReadTimeout("private transport details")

    provider, body, budget, store = setup(tmp_path, monkeypatch, timeout)
    with pytest.raises(ProviderError, match="llm_timeout"):
        asyncio.run(consume(provider, body, lambda: None))
    assert budget.summary()["states"]["one"] == "UNKNOWN"
    receipt = json.loads((store.root / "provider-result-one.json").read_text("utf-8"))
    diagnostic = receipt["transport_diagnostics"]
    assert diagnostic["timeout_phase"] == "response_headers"
    assert diagnostic["response_headers_received"] is False
    assert "private transport details" not in json.dumps(receipt)
    with pytest.raises(BudgetBlocked, match="previous_outcome_unresolved"):
        budget.reserve(
            call_id="two",
            task_id="task-two",
            request_sha256="b" * 64,
            input_tokens=20,
            output_tokens=40,
            pilot=True,
        )


def test_actual_usage_overage_closes_campaign_without_changing_stream(tmp_path, monkeypatch):
    provider, body, budget, _ = setup(tmp_path, monkeypatch, lambda r: response(prompt_tokens=21))
    parts = asyncio.run(consume(provider, body, lambda: None))
    assert any(p.get("text") == "answer" for p in parts)
    assert budget.summary()["states"]["one"] == "UNKNOWN"
    assert provider.observation["error_code"] == "provider_usage_exceeded_authorization"


def test_retrieval_observation_returns_identical_product_object_and_result(monkeypatch):
    from citeweave import conversation_evidence_pg as adapter

    result = object()

    class Original:
        def retrieve(self, *args):
            return result

    monkeypatch.setattr(adapter, "StructuralRetriever", Original)
    sink = []
    with runtime.observe_retrieval(sink):
        value = adapter.StructuralRetriever()
        assert type(value) is Original
        assert value.retrieve("question", []) is result
        with pytest.raises(ValueError, match="concurrent"):
            with runtime.observe_retrieval([]):
                pass
    assert adapter.StructuralRetriever is Original
    assert sink[0]["retriever"] is value and sink[0]["completed"]


@pytest.mark.parametrize("failed", [False, True])
def test_opt_in_retrieval_performance_retains_exact_failure_and_restores_context(monkeypatch, failed):
    from sqlalchemy import create_engine

    from citeweave import conversation_evidence_pg as adapter
    from citeweave.trace import current_trace, stage

    target = create_engine("sqlite://")
    monkeypatch.setattr(runtime, "engine", lambda: target)
    result = object()

    class Original:
        def retrieve(self, *args):
            with stage("authored_retrieval_stage"):
                with target.connect() as connection:
                    assert connection.exec_driver_sql("SELECT 1").scalar() == 1
                if failed:
                    raise TimeoutError("stage_deadline_exhausted")
                return result

    monkeypatch.setattr(adapter, "StructuralRetriever", Original)
    sink = []
    try:
        with runtime.observe_retrieval(sink, performance=True):
            value = adapter.StructuralRetriever()
            if failed:
                with pytest.raises(TimeoutError, match="stage_deadline_exhausted"):
                    value.retrieve("q", [])
            else:
                assert value.retrieve("q", []) is result
        perf = sink[0]["performance"]
        assert any(s["name"] == "authored_retrieval_stage" for s in perf["stages"])
        assert any(c["parameters"] == "NOT_CAPTURED" for c in perf["calls"])
        assert sink[0]["completed"] is not failed
        assert current_trace.get() is None and adapter.StructuralRetriever is Original
        if failed:
            assert perf["exception"]["bounded_reason"] == "stage_deadline_exhausted"
        else:
            assert perf["exception"] is None
    finally:
        target.dispose()


@pytest.mark.parametrize(
    "name", ["citeweave", "cw_conversation_test_not-uuid", "cw_conversation_test_" + "a" * 31]
)
def test_application_and_impostor_databases_fail_closed(name):
    db = SimpleNamespace(scalar=lambda statement: name)
    with pytest.raises(ValueError, match="owned_uuid_database"):
        runtime.require_isolated_database(db)


def test_lost_admission_receipt_is_readback_only(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    store = runtime.ReceiptStore(tmp_path / ".runtime/evaluation/e2/synthetic")
    store.write("admission-task-one", dict(run_id="already-admitted"))
    with pytest.raises(ValueError, match="readback_only"):
        runtime.execute_task(
            SimpleNamespace(id="task-one"),
            {},
            (),
            conversation_id=None,
            expected_head=None,
            store=store,
            budget=None,
            accounting=None,
            limits=None,
            campaign_id="same",
            dataset_sha256="a" * 64,
            configuration=None,
            pilot=True,
            guard=lambda: None,
        )


def test_missing_execution_hash_cannot_resume_before_any_database_read(monkeypatch):
    monkeypatch.setattr(runtime, "transaction", lambda: pytest.fail("identity must reject before DB"))
    task = type(
        "Task",
        (),
        {
            "id": "task",
            "family_id": "family",
            "model_dump": lambda self, **kw: dict(id="task", family_id="family"),
        },
    )()
    with pytest.raises(ValueError, match="identity_drift"):
        runtime.validate_existing_execution(
            dict(task_id="task", family_id="family", accepted=True),
            dict(campaign_id="campaign"),
            task,
            None,
            None,
            (),
            None,
        )


@pytest.mark.parametrize(
    "previous_history,history,order", [(0, 2, ("first", "next")), (0, 1, ("next", "first"))]
)
def test_closed_loop_cannot_shorten_or_reorder_frozen_history(previous_history, history, order):
    tasks = {
        "first": SimpleNamespace(id="first", family_id="f", history_turns=previous_history),
        "next": SimpleNamespace(id="next", family_id="f", history_turns=history),
    }
    meta = dict(
        first=dict(mode="closed_loop", previous_task_id=None),
        next=dict(mode="closed_loop", previous_task_id="first"),
    )
    with pytest.raises(ValueError, match="lineage_conflict"):
        runtime.validate_task_modes(tasks, meta, order)


def test_fixed_prefix_is_not_silently_executed_as_closed_loop():
    task = SimpleNamespace(id="task", history_turns=2)
    with pytest.raises(ValueError, match="unsupported_execution_mode"):
        runtime.validate_task_modes({"task": task}, {"task": dict(mode="fixed_prefix")}, ("task",))
