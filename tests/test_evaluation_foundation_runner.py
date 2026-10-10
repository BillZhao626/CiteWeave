"""Certification and public readback mutations; no provider or services."""

import json
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
from conversation_evidence_fixtures import Fixture

from citeweave.conversation_contract import Scope
from citeweave.conversation_public import TurnSubmit
from citeweave.evaluation.foundation.identity import (
    CertificationBinding,
    IdentityError,
    capture_identity,
    verify_identity,
)
from citeweave.evaluation.foundation.runner import ConversationRunner


def source_tree(root):
    for path in (
        "src/citeweave/api.py",
        "src/citeweave/history_relevance.py",
        "src/citeweave/interpretation_response.py",
        "src/citeweave/evaluation/foundation/identity.py",
        "src/citeweave/evaluation/foundation/runner.py",
        "prompts/conversation-interpretation-relevance-v1.txt",
        "migrations/env.py",
        "migrations/versions/0014_operational_trace.py",
        "alembic.ini",
        "deploy/app.Dockerfile",
        "pyproject.toml",
        "uv.lock",
    ):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("original synthetic bytes: " + path, encoding="utf-8")
    return root


def binding():
    return CertificationBinding(
        release_commit="9" * 40,
        profile="CONTROLLED_PRODUCT_E0",
        adapter="conversation-public-api-v1",
        fixture_sha256="1" * 64,
        dataset_sha256="2" * 64,
        rubric_sha256="3" * 64,
        configuration_sha256="4" * 64,
    )


def test_identity_is_byte_bound_and_excludes_local_sensitive_files(tmp_path):
    source_tree(tmp_path)
    for name in (".env", "审计私有/old.py", ".runtime/provider-policy.json"):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("not implementation input", encoding="utf-8")
    first = capture_identity(tmp_path, binding())
    assert first == capture_identity(tmp_path, binding())
    assert verify_identity(tmp_path, first) == first.identity_sha256
    assert "src/citeweave/history_relevance.py" in first.files
    assert "src/citeweave/interpretation_response.py" in first.files
    assert "src/citeweave/evaluation/foundation/runner.py" in first.files
    assert not any("审计私有" in name or name.startswith(".") for name in first.files)


@pytest.mark.parametrize(
    "path",
    ["prompts/conversation-interpretation-relevance-v1.txt", "src/citeweave/history_relevance.py"],
)
def test_changed_prompt_or_current_product_dependency_changes_certificate(tmp_path, path):
    source_tree(tmp_path)
    first = capture_identity(tmp_path, binding())
    (tmp_path / path).write_text("mutated", encoding="utf-8")
    assert capture_identity(tmp_path, binding()).identity_sha256 != first.identity_sha256
    with pytest.raises(IdentityError, match="certification_source_drift"):
        verify_identity(tmp_path, first)


@pytest.mark.parametrize("change", ["added", "deleted", "omitted"])
def test_file_set_drift_and_omitted_manifest_entry_fail_closed(tmp_path, change):
    source_tree(tmp_path)
    first = capture_identity(tmp_path, binding())
    if change == "added":
        (tmp_path / "src/citeweave/new_dependency.py").write_text("addition", encoding="utf-8")
    elif change == "deleted":
        (tmp_path / "src/citeweave/api.py").unlink()
    else:
        first = first.model_copy(
            update={"files": {k: v for k, v in first.files.items() if "history" not in k}}
        )
    with pytest.raises(IdentityError):
        verify_identity(tmp_path, first)


@pytest.mark.parametrize("path", ["../private.py", "审计私有/file.py", ".env", "C:/external.py"])
def test_forged_manifest_cannot_read_outside_allowlist(tmp_path, path):
    source_tree(tmp_path)
    first = capture_identity(tmp_path, binding())
    first = first.model_copy(update={"files": {**first.files, path: "0" * 64}})
    with pytest.raises(IdentityError, match="certification_unsafe_path"):
        verify_identity(tmp_path, first)


def test_source_symlink_is_rejected_before_bytes_are_read(tmp_path, monkeypatch):
    from pathlib import Path

    source_tree(tmp_path)
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path.name == "api.py" or original(path))
    with pytest.raises(IdentityError, match="certification_unsafe_path"):
        capture_identity(tmp_path, binding())


def test_missing_required_product_dependency_is_not_a_certificate(tmp_path):
    source_tree(tmp_path)
    (tmp_path / "src/citeweave/interpretation_response.py").unlink()
    with pytest.raises(IdentityError, match="certification_source_incomplete"):
        capture_identity(tmp_path, binding())


def test_real_git_checkout_cannot_claim_a_different_commit(tmp_path, monkeypatch):
    from citeweave.evaluation.foundation import identity

    source_tree(tmp_path)
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(identity, "_git_head", lambda root: "8" * 40)
    with pytest.raises(IdentityError, match="certification_commit_drift"):
        capture_identity(tmp_path, binding())


def sample():
    workspace, conversation, run, turn, acceptance = (uuid4() for _ in range(5))
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    body = TurnSubmit(question="Original synthetic question", scope=scope, expected_head=None)
    now = datetime.now(timezone.utc).isoformat()
    accepted = dict(
        revision="conversation-result-v1",
        acceptance_id=str(acceptance),
        conversation_id=str(conversation),
        turn_id=str(turn),
        run_id=str(run),
        created_at=now,
        result={"kind": "clarification", "text": "Please identify the standard."},
    )
    view = dict(
        revision="conversation-api-v1",
        id=str(run),
        conversation_id=str(conversation),
        turn_id=str(turn),
        retry_of=None,
        expected_head=None,
        status="ACCEPTED",
        created_at=now,
        completed_at=now,
        deadline_elapsed=False,
        accepted=accepted,
    )
    trace = dict(
        revision="conversation-trace-v1",
        conversation_id=str(conversation),
        turn_id=str(turn),
        run_id=str(run),
        retry_of=None,
        input_head_id=None,
        acceptance_id=str(acceptance),
        output_state_id=str(acceptance),
        original_question=body.question,
        scope=body.scope.model_dump(mode="json"),
        status="ACCEPTED",
        created_at=now,
        completed_at=now,
        metadata_availability="control_bundle",
    )
    return workspace, conversation, run, body, view, accepted, trace


def controlled(sample, *, mutate=None, post_status=200):
    workspace, conversation, run, body, view, accepted, trace = sample
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            assert json.loads(request.content) == body.model_dump(mode="json")
            assert request.headers["idempotency-key"] == "execution-1"
            return httpx.Response(post_status, json=view if post_status == 200 else {"private": "ignored"})
        values = {"result": accepted, "trace": trace}
        value = values.get(request.url.path.rsplit("/", 1)[-1], view)
        if mutate:
            value = mutate(request, value)
        return httpx.Response(200, json=value)

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://controlled.invalid")
    return ConversationRunner(client, workspace_id=workspace), calls


def test_public_route_success_requires_three_matching_durable_readbacks():
    case = sample()
    runner, calls = controlled(case)
    outcome = runner.submit(case[1], case[3], "execution-1")
    assert outcome.status == "ACCEPTED" and outcome.result.result.kind == "clarification"
    assert outcome.trace.acceptance_id == outcome.result.acceptance_id
    assert sum(method == "POST" for method, _ in calls) == 1
    assert {path.rsplit("/", 1)[-1] for method, path in calls if method == "GET"} == {
        str(case[2]),
        "result",
        "trace",
    }
    assert outcome.semantic_quality == "NOT_ASSESSED"


@pytest.mark.parametrize("target", ["run", "result", "trace"])
def test_http_200_with_malformed_or_unbound_readback_is_never_success(target):
    case = sample()

    def mutate(request, value):
        suffix = request.url.path.rsplit("/", 1)[-1]
        match = suffix == str(case[2]) if target == "run" else suffix == target
        return {"status": "ACCEPTED"} if match else value

    runner, calls = controlled(case, mutate=mutate)
    outcome = runner.submit(case[1], case[3], "execution-1")
    assert outcome.status == "INVALID" and outcome.error_code == "product_readback_invalid"
    assert sum(method == "POST" for method, _ in calls) == 1


@pytest.mark.parametrize("mutation", ["scope", "version", "acceptance", "question", "head"])
def test_readback_identity_or_scope_mutations_do_not_establish_success(mutation):
    case = sample()

    def mutate(request, value):
        value = json.loads(json.dumps(value))
        if request.url.path.endswith("/trace"):
            if mutation == "scope":
                value["scope"]["kb_id"] = str(uuid4())
            elif mutation == "version":
                value["scope"]["version_ids"] = [str(uuid4())]
            elif mutation == "acceptance":
                value["acceptance_id"] = str(uuid4())
            elif mutation == "head":
                value["input_head_id"] = str(uuid4())
            else:
                value["original_question"] = "Wrong question"
        return value

    runner, _ = controlled(case, mutate=mutate)
    assert runner.submit(case[1], case[3], "execution-1").status == "INVALID"


def test_unknown_and_unfinished_are_preserved_never_resubmitted():
    for status in ("UNKNOWN", "ADMITTED", "FAILED", "CANCELLED", "INTERRUPTED", "STALE"):
        case = sample()
        for value in (case[4], case[6]):
            value["status"] = status
        case[4]["accepted"] = None
        case[6].update(acceptance_id=None, output_state_id=None, metadata_availability="no_accepted_bundle")
        runner, calls = controlled(case)
        outcome = runner.submit(case[1], case[3], "execution-1")
        assert outcome.status == status and outcome.result is None
        assert sum(method == "POST" for method, _ in calls) == 1
        assert not any(path.endswith("/result") for _, path in calls)


def test_submit_failure_or_lost_receipt_is_unavailable_and_never_redispatches():
    case = sample()
    runner, calls = controlled(case, post_status=503)
    result = runner.submit(case[1], case[3], "execution-1")
    assert result.status == "UNAVAILABLE" and result.error_code == "product_submit_outcome_unavailable"
    assert calls == [("POST", f"/v1/conversations/{case[1]}/turns")]
    assert "private" not in result.model_dump_json()


def test_get_retry_is_finite_and_never_dispatches_or_parses_provider_error_body():
    case = sample()
    requests = []

    def transport(request):
        requests.append(request.method)
        return httpx.Response(503, text="raw provider body must never be reported")

    api = httpx.Client(transport=httpx.MockTransport(transport), base_url="http://controlled.invalid")
    runner = ConversationRunner(api, workspace_id=case[0], readback_limit=2)
    outcome = runner.readback(case[1], case[2], case[3])
    assert outcome.status == "UNAVAILABLE" and requests == ["GET", "GET"]
    assert "raw provider" not in outcome.model_dump_json()


def test_nonaccepted_state_with_attached_acceptance_is_invalid():
    case = sample()
    case[4]["status"] = "UNKNOWN"
    runner, _ = controlled(case)
    assert runner.submit(case[1], case[3], "execution-1").status == "INVALID"


@pytest.mark.parametrize("mutation", ["workspace", "kb", "version", "quote", "evidence"])
def test_documentary_citation_identity_mutations_are_rejected(mutation):
    case = sample()
    fixture = Fixture(case[0], case[3].scope)
    citation = fixture.citation.model_dump(mode="json")
    if mutation == "workspace":
        citation["span"]["scope"]["workspace_id"] = str(uuid4())
    elif mutation == "kb":
        citation["span"]["scope"]["kb_id"] = str(uuid4())
    elif mutation == "version":
        citation["span"]["scope"]["revision_id"] = str(uuid4())
    elif mutation == "evidence":
        citation["evidence_id"] = str(uuid4())
    else:
        citation["span"]["quote"] = "x" * len(fixture.atom.text)
    case[5]["result"] = dict(
        kind="documentary_answer",
        text=fixture.atom.text + " [E1]",
        citations=[citation],
        documents=[dict(document_id=str(fixture.document), document_version_id=str(fixture.version))],
    )
    case[6].update(
        metadata_availability="documentary_bundle",
        documents=case[5]["result"]["documents"],
        evidence_ids=fixture.ids,
        citations=[
            dict(label="E1", evidence_id=citation["evidence_id"], document_version_id=str(fixture.version))
        ],
        validation="CURRENT_PACK_PHYSICAL_ONLY",
    )
    runner, _ = controlled(case)
    assert runner.submit(case[1], case[3], "execution-1").status == "INVALID"


def test_cross_version_documentary_citation_is_rejected_even_with_physically_valid_span():
    case = sample()
    fixture = Fixture(case[0], case[3].scope)
    wrong_version = uuid4()
    citation = fixture.citation.model_dump(mode="json")
    citation["document_version_id"] = str(wrong_version)
    case[5]["result"] = dict(
        kind="documentary_answer",
        text=fixture.atom.text + " [E1]",
        citations=[citation],
        documents=[dict(document_id=str(fixture.document), document_version_id=str(wrong_version))],
    )
    case[6].update(
        metadata_availability="documentary_bundle",
        documents=case[5]["result"]["documents"],
        evidence_ids=fixture.ids,
        citations=[dict(label="E1", evidence_id=fixture.ids[0], document_version_id=str(wrong_version))],
        validation="CURRENT_PACK_PHYSICAL_ONLY",
    )
    runner, _ = controlled(case)
    assert runner.submit(case[1], case[3], "execution-1").status == "INVALID"


def test_runner_receipt_binds_plan_and_never_copies_synthetic_usage():
    from test_evaluation_foundation_contracts import task
    from test_evaluation_foundation_reporting import experiment

    from citeweave.evaluation.foundation.contracts import digest
    from citeweave.evaluation.foundation.runner import outcome_to_receipt

    case = sample()
    runner, _ = controlled(case)
    outcome = runner.submit(case[1], case[3], "execution-1")
    exp = experiment()
    receipt = outcome_to_receipt(
        exp,
        exp.planned[0],
        outcome,
        {"public_readback": digest(outcome)},
        task=task(),
        expected=case[3],
        allowed_version_ids=case[3].scope.version_ids,
    )
    assert receipt.execution_id == exp.planned[0].execution_id
    assert receipt.manifest_sha256 == digest(exp) and receipt.certificate_sha256 == exp.certificate_sha256
    assert receipt.acceptance_id == str(outcome.result.acceptance_id)
    assert receipt.provider_calls == 0 and receipt.input_tokens is None and receipt.estimated_cost is None
    assert receipt.status == "ACCEPTED" and receipt.result_kind == "clarification"


def test_runner_receipt_cannot_promote_an_unplanned_or_real_model_execution():
    from test_evaluation_foundation_contracts import task
    from test_evaluation_foundation_reporting import experiment

    from citeweave.evaluation.foundation.runner import outcome_to_receipt

    case = sample()
    runner, _ = controlled(case)
    outcome = runner.submit(case[1], case[3], "execution-1")
    exp = experiment()
    with pytest.raises(ValueError, match="execution_not_planned"):
        outcome_to_receipt(
            exp,
            exp.planned[0].model_copy(update={"family_id": "unplanned-family"}),
            outcome,
            {},
            task=task(),
            expected=case[3],
            allowed_version_ids=case[3].scope.version_ids,
        )
    real = exp.model_copy(update={"execution_kind": "REAL_MODEL", "authorization": "NOT_AUTHORIZED"})
    with pytest.raises(ValueError, match="controlled_execution_required"):
        outcome_to_receipt(
            real,
            real.planned[0],
            outcome,
            {},
            task=task(),
            expected=case[3],
            allowed_version_ids=case[3].scope.version_ids,
        )


def test_constructed_success_without_durable_bundle_is_invalid():
    from pydantic import ValidationError

    from citeweave.evaluation.foundation.runner import RunnerOutcome

    with pytest.raises(ValidationError, match="accepted_readback_bundle_required"):
        RunnerOutcome(status="ACCEPTED", elapsed_ms=10)


@pytest.mark.parametrize("target", ["result", "trace"])
def test_serialized_accepted_bundle_cannot_launder_foreign_identity(target):
    from pydantic import ValidationError

    from citeweave.evaluation.foundation.runner import RunnerOutcome

    case = sample()
    runner, _ = controlled(case)
    outcome = runner.submit(case[1], case[3], "execution-1")
    serialized = outcome.model_dump(mode="json")
    serialized[target]["conversation_id"] = str(uuid4())
    if target == "result":
        serialized["run"]["accepted"] = serialized["result"]
    with pytest.raises(ValidationError, match="accepted_readback_bundle_mismatch"):
        RunnerOutcome.model_validate(serialized)


def test_clarification_cannot_claim_documentary_trace_metadata():
    case = sample()
    case[6]["metadata_availability"] = "documentary_bundle"
    runner, _ = controlled(case)
    assert runner.submit(case[1], case[3], "execution-1").status == "INVALID"


def test_serialized_unknown_cannot_attach_foreign_run_or_publication():
    from pydantic import ValidationError

    from citeweave.evaluation.foundation.runner import RunnerOutcome

    case = sample()
    for value in (case[4], case[6]):
        value["status"] = "UNKNOWN"
    case[4]["accepted"] = None
    case[6].update(acceptance_id=None, output_state_id=None, metadata_availability="no_accepted_bundle")
    runner, _ = controlled(case)
    outcome = runner.submit(case[1], case[3], "execution-1")
    for field in ("run_id", "acceptance_id"):
        serialized = outcome.model_dump(mode="json")
        serialized["trace"][field] = str(uuid4())
        with pytest.raises(ValidationError, match="unaccepted_readback_status_mismatch"):
            RunnerOutcome.model_validate(serialized)


def test_remote_network_client_and_unattested_local_app_are_rejected_before_io():
    from test_conversation_api import client

    with httpx.Client(base_url="http://unrequested.invalid") as network:
        with pytest.raises(ValueError, match="controlled_local_client_required"):
            ConversationRunner(network, workspace_id=uuid4())
    with pytest.raises(ValueError, match="controlled_product_attestation_required"):
        ConversationRunner(client(), workspace_id=uuid4())


def test_mock_default_transport_cannot_hide_a_remote_mount():
    with httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200)),
        mounts={"http://": httpx.HTTPTransport()},
    ) as mounted:
        with pytest.raises(ValueError, match="controlled_local_client_required"):
            ConversationRunner(mounted, workspace_id=uuid4())


@pytest.mark.parametrize("mutation", ["task", "question", "source", "prefix", "trace"])
def test_receipt_cannot_promote_wrong_task_input_or_source_mapping(mutation):
    from test_evaluation_foundation_contracts import task
    from test_evaluation_foundation_reporting import experiment

    from citeweave.evaluation.foundation.runner import outcome_to_receipt

    case = sample()
    runner, _ = controlled(case)
    outcome = runner.submit(case[1], case[3], "execution-1")
    exp, selected_task, expected, allowed = experiment(), task(), case[3], case[3].scope.version_ids
    if mutation == "task":
        selected_task = selected_task.model_copy(update={"id": "wrong-task"})
    elif mutation == "question":
        expected = expected.model_copy(update={"question": "wrong question"})
    elif mutation == "source":
        allowed = (uuid4(),)
    elif mutation == "prefix":
        selected_task = selected_task.model_copy(update={"history_turns": 1})
    else:
        expected = expected.model_copy(update={"scope": Scope(kb_id=uuid4(), version_ids=allowed)})
    with pytest.raises(ValueError):
        outcome_to_receipt(
            exp,
            exp.planned[0],
            outcome,
            {},
            task=selected_task,
            expected=expected,
            allowed_version_ids=allowed,
        )


@pytest.mark.parametrize("mutation", ["task", "source", "workspace", "kb", "version"])
def test_explicit_task_source_resolver_rejects_wrong_fixture_mapping(mutation):
    from test_evaluation_foundation_contracts import task

    from citeweave.evaluation.foundation.runner import ProductScopeBinding

    case = sample()
    selected = task()
    binding = ProductScopeBinding(
        task_id=selected.id,
        workspace_id=case[0],
        kb_id=case[3].scope.kb_id,
        source_versions={selected.source_ids[0]: case[3].scope.version_ids[0]},
    )
    assert binding.resolve(selected, case[3], case[0]) == case[3].scope.version_ids
    if mutation == "task":
        binding = binding.model_copy(update={"task_id": "foreign-task"})
    elif mutation == "source":
        binding = binding.model_copy(
            update={"source_versions": {"foreign-source": case[3].scope.version_ids[0]}}
        )
    elif mutation == "workspace":
        binding = binding.model_copy(update={"workspace_id": uuid4()})
    elif mutation == "kb":
        binding = binding.model_copy(update={"kb_id": uuid4()})
    else:
        binding = binding.model_copy(update={"source_versions": {selected.source_ids[0]: uuid4()}})
    with pytest.raises(ValueError):
        binding.resolve(selected, case[3], case[0])
