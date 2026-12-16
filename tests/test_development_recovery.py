"""Wire budgets, late evidence and independent scheduling; synthetic controls."""

import logging
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
from uuid import UUID, uuid4

import pytest
import test_conversation_evidence as evidence_tests
from test_conversation_evidence import original

from citeweave.conversation_contract import CoreConflict
from citeweave.conversation_evidence import assemble
from citeweave.conversation_interpretation import interpret
from citeweave.conversation_runtime import RuntimeCalls
from citeweave.evaluation.foundation.development_policy import development_stop, planned_status
from citeweave.generation_context import generation_user_content, observe_context_budget
from citeweave.index import child_payload
from citeweave.llm import completion_payload
from citeweave.log_redaction import redact
from citeweave.provider_accounting import serialize_request
from citeweave.structural_retrieval import StructuralRetriever

context = evidence_tests.context
fixture = evidence_tests.fixture


@pytest.mark.parametrize("history", [False, True])
def test_generation_wire_bound_excludes_geometry_but_retains_identity(context, fixture, history):
    if history:
        from test_conversation_interpretation import completion

        context, draft, _ = completion(context)
    else:
        draft = original()
    decision = interpret(context, draft=draft)
    material = fixture.material().model_copy(deep=True)
    citation = material.citations[0]
    # Geometry is durable audit data, never sent to generation.
    large = citation.span.model_copy(update={"boxes": citation.span.boxes * 1500})
    material = material.model_copy(update={"citations": (citation.model_copy(update={"span": large}),)})
    rows = []
    with observe_context_budget(rows):
        assembled = assemble(fixture.workspace, uuid4(), context, decision, material, max_input_bytes=65536)
    assert rows[0]["internal_dto_bytes"] > 65536 > rows[0]["generation_user_bytes"]
    user = generation_user_content(assembled)
    assert assembled.evidence.citations[0].span == large
    assert str(citation.document_version_id) in user and citation.span.quote in user
    assert '"boxes"' not in user and '"contextual_intent_not_evidence"' in user
    assert bool(assembled.history) == history


def test_assembly_exact_utf8_boundary_and_no_silent_trimming(context, fixture):
    decision = interpret(context, draft=original())
    assembled = assemble(
        fixture.workspace, uuid4(), context, decision, fixture.material(), max_input_bytes=65536
    )
    boundary = len(generation_user_content(assembled).encode("utf-8"))
    assert (
        assemble(
            fixture.workspace,
            assembled.run_id,
            context,
            decision,
            fixture.material(),
            max_input_bytes=boundary,
        )
        == assembled
    )
    with pytest.raises(CoreConflict, match="context_overflow"):
        assemble(
            fixture.workspace,
            assembled.run_id,
            context,
            decision,
            fixture.material(),
            max_input_bytes=boundary - 1,
        )


@pytest.mark.parametrize("delta,token_limit", [(0, 100), (-1, 100), (100, 99)])
def test_complete_request_includes_system_and_json_overhead_before_dispatch(delta, token_limit):
    messages = [
        {"role": "system", "content": "required instruction\n" * 90},
        {"role": "user", "content": '汉字\n"evidence"'},
    ]
    body = completion_payload(messages, "deepseek-flash", 200)
    boundary = len(serialize_request(body))
    policy = NS(
        backend="deepseek",
        phases=[NS(purpose="generation", input_tokens=token_limit, output_tokens=200, request_hash=None)],
        context_max_bytes=boundary + delta,
    )
    accounting = NS(measure=lambda _: {"input_tokens": 100})
    calls = RuntimeCalls(None, None, policy, accounting)
    if delta < 0 or token_limit < 100:
        with pytest.raises(CoreConflict):
            calls.request("generation", messages)
    else:
        assert calls.request("generation", messages)[0] == body


@pytest.mark.parametrize(
    "error",
    [
        "conversation_context_overflow",
        "interpretation_incomplete_provenance",
        "documentary_answer_citation_conflict",
        "model_timeout",
    ],
)
def test_known_local_unknown_keeps_independent_tasks_running(error):
    row = dict(
        status="UNKNOWN",
        accepted=False,
        error_code=error,
        provider=[{"status": "COMPLETED"}],
        provider_durable={"phases": [{"state": "COMPLETED"}]},
    )
    assert development_stop(row) is None
    assert planned_status(None, {"failed-prefix": row}) == (None, None)
    assert planned_status("failed-prefix", {"failed-prefix": row})[0] == "SKIPPED_BY_DEPENDENCY"


def test_unresolved_transport_and_safety_stop():
    assert development_stop(dict(provider=[{"status": "UNKNOWN"}]))
    assert development_stop(dict(error_code="database_transaction_failed"))
    assert planned_status(None, {}, "budget_exhausted")[0] == "NOT_RUN"


def test_redaction_in_actual_failed_pytest_xml_and_console(tmp_path):
    secret = "synthetic-test-password-86765"
    source = Path(__file__).parent / "conftest.py"
    (tmp_path / "conftest.py").write_bytes(source.read_bytes())
    (tmp_path / "test_deliberate.py").write_text(
        "import os, logging\ndef test_failure():\n    v=os.environ['CW_TEST_POSTGRES_ADMIN_URL']\n    try:\n        raise RuntimeError(v)\n    except RuntimeError:\n        logging.exception(v)\n    assert False, v\n",
        encoding="utf8",
    )
    env = {
        **os.environ,
        "CW_TEST_POSTGRES_ADMIN_URL": "postgresql+psycopg://test:" + secret + "@127.0.0.1:5432/postgres",
    }
    xml = tmp_path / "result.xml"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            # A sibling under a shared system temp directory can disappear
            # during discovery. Treat the synthetic failure as its own suite.
            "--rootdir=.",
            "--confcutdir=.",
            "test_deliberate.py",
            "--log-cli-level=ERROR",
            "--junitxml=" + str(xml),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert secret.encode() not in result.stdout + result.stderr + xml.read_bytes()
    assert b"REDACTED" in xml.read_bytes()


def test_redaction_unknown_url_and_plain_password(caplog):
    assert "secret" not in redact("postgresql://other:secret@localhost/db password=secret")
    with caplog.at_level(logging.ERROR):
        logging.error("postgresql://other:secret@localhost/db")
    assert "secret" not in caplog.text
    assert "secret" not in redact('{"password":"secret"}')


def test_budget_block_is_preserved_and_stops_paid_schedule():
    from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
    from citeweave.evaluation.foundation.e2_runtime import execution_error_code

    code = execution_error_code(BudgetBlocked("campaign_budget_exhausted"))
    assert code == "campaign_budget_exhausted"
    assert development_stop({"error_code": code}) == "budget_campaign_budget_exhausted"
    assert execution_error_code(BudgetBlocked("postgresql://user:secret@localhost/db")) == "internal_error"


@pytest.mark.parametrize("pool,fail_second", [(20, False), (60, False), (60, True)])
def test_late_rrf_candidates_reach_bge_in_bounded_batches_and_partial_failure_is_atomic(
    fixture, pool, fail_second
):
    from conversation_evidence_fixtures import FakeModel

    from citeweave.model_client import GatewayError
    from citeweave.trace import bounded_stage

    children = {}
    for i in range(60):
        child = deepcopy(fixture.child)
        child["row"].id = UUID(int=i + 1)
        children[str(child["row"].id)] = child
    fixture.repository.children = lambda ids: {i: children[i] for i in ids}
    ids = list(children)

    def branch(binding, snapshot, name, query, cancelled):
        result = []
        for i in ids[:40] if name == "dense" else ids[20:]:
            c = children[i]
            payload = child_payload(
                dict(
                    id=i,
                    artifact_id=str(c["row"].artifact_id),
                    version_id=str(c["row"].version_id),
                    span_ids=c["span_ids"],
                    membership_hash=c["row"].membership_hash,
                    text_hash=c["row"].text_hash,
                    parent_node_id=str(c["row"].parent_node_id),
                ),
                dict(
                    unit_kind=binding.unit_kind,
                    artifact_id=binding.artifact_id,
                    index_profile_hash=binding.index_profile_hash,
                    embedding_identity=binding.embedding_identity,
                    bm25_hash=binding.bm25_hash,
                ),
                dict(workspace_id=snapshot.workspace_id, kb_id=snapshot.kb_id, version_id=binding.version_id),
            )
            result.append(NS(id=i, score=1.0, payload=payload))
        return result

    class Model(FakeModel):
        def __init__(self):
            self.batches = []

        def structural_rerank(self, question, texts):
            self.batches.append(texts)
            if fail_second and len(self.batches) == 2:
                raise GatewayError("model_timeout")
            response = super().structural_rerank(question, texts)
            response["scores"] = list(
                range((len(self.batches) - 1) * 20, (len(self.batches) - 1) * 20 + len(texts))
            )
            return response

    model = Model()
    retriever = StructuralRetriever(
        fixture.snapshot,
        model=model,
        repository=fixture.repository,
        branch_query=branch,
        rerank_pool_size=pool,
    )
    with bounded_stage(10):
        retriever.retrieve("receiver", [str(fixture.version)])
    assert all(len(batch) <= 20 for batch in model.batches)
    if fail_second:
        assert retriever.pack.degraded == "degraded_reranker_unavailable"
        assert not any(c.bge for c in retriever.candidates)
    else:
        scored = [c for c in retriever.candidates if c.bge]
        assert len(scored) == pool and max(c.rrf_rank for c in scored) == pool
        assert next(c for c in scored if c.bge.output_rank == 1).rrf_rank == pool
