"""Portable review integrity: byte bindings, full denominator, injection and ZIP."""

import json
from copy import deepcopy

import pytest

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.evaluation.foundation.portable_review import FILES, build, check, sha, verify


def fixture():
    receipt = canonical(
        dict(
            answer="Exact 原文\n```\n</script><script>secret</script>",
            context=[{"role": "user", "content": "actual evidence"}],
        )
    )
    task = dict(
        key="candidate/task",
        identity={"status": "ACCEPTED"},
        actual_input={"question": "original"},
        raw_answer=json.loads(receipt)["answer"],
        visible_answer=json.loads(receipt)["answer"],
        actual_generation_context=json.loads(receipt)["context"],
        agent_trace=[],
        before_after={},
        evaluation={m: "PENDING" for m in ("Human Reviewed", "Calibrated Judge", "Owner Development Review")},
        bindings=[
            dict(receipt="receipts/execution.json", sha256=sha(receipt), receipt_pointer=a, task_pointer=b)
            for a, b in (
                ("/answer", "/raw_answer"),
                ("/answer", "/visible_answer"),
                ("/context", "/actual_generation_context"),
            )
        ],
    )
    missing = {
        **deepcopy(task),
        "key": "baseline/task",
        "identity": {"status": "UNKNOWN"},
        "raw_answer": None,
        "visible_answer": None,
        "actual_generation_context": [],
        "bindings": [],
    }
    data = dict(
        revision="portable-owner-review-v1",
        summary={"human_labels": 0},
        planned_task_keys=["baseline/task", "candidate/task"],
        tasks=[missing, task],
    )
    return data, {"receipts/execution.json": receipt}


def test_repeatable_all_states_and_full_raw_output_portable_package():
    data, receipts = fixture()
    first, second = build(data, receipts), build(data, receipts)
    assert first == second
    assert verify(first)["tasks"] == 2
    assert data["tasks"][1]["raw_answer"] in first[FILES[1]].decode()
    assert "&lt;/script&gt;" in first[FILES[0]].decode()


@pytest.mark.parametrize(
    "mutation", ["answer", "context", "hash", "human", "missing", "duplicate", "unbound"]
)
def test_false_output_unseen_context_and_fabricated_reviews_rejected(mutation):
    data, receipts = fixture()
    task = data["tasks"][1]
    if mutation == "answer":
        task["raw_answer"] += "rewritten"
    elif mutation == "context":
        task["actual_generation_context"] = [{"role": "user", "content": "Gold that model never saw"}]
    elif mutation == "hash":
        task["bindings"][0]["sha256"] = "a" * 64
    elif mutation == "human":
        task["evaluation"]["Human Reviewed"] = "PASS"
    elif mutation == "missing":
        data["tasks"].pop(0)
    elif mutation == "duplicate":
        data["tasks"].append(deepcopy(task))
    else:
        task["bindings"] = []
    with pytest.raises(ValueError):
        check(data, receipts)


def test_manifest_and_zip_tampering_detected():
    data, receipts = fixture()
    outputs = build(data, receipts)
    outputs[FILES[1]] += b"altered"
    with pytest.raises(ValueError, match="hash_conflict"):
        verify(outputs)


@pytest.mark.parametrize("path", ["receipts/../secret", "C:/private/secret", "/abs", "receipts\\relative"])
def test_absolute_or_escaping_material_paths_denied(path):
    data, receipts = fixture()
    receipts[path] = b""
    with pytest.raises(ValueError, match="portable_receipt_path"):
        check(data, receipts)


@pytest.mark.parametrize("mutation", ["arm", "execution", "task"])
def test_cross_arm_or_execution_identity_is_rejected(mutation):
    data, old = fixture()
    task = data["tasks"][1]
    name = "receipts/candidate/execution.json"
    record = dict(json.loads(old["receipts/execution.json"]), task_id="t1", run_id="run1")
    receipt = canonical(record)
    for binding in task["bindings"]:
        binding.update(receipt=name, sha256=sha(receipt))
    task["identity"].update(
        task_id="t1", execution_id="run1", arm="candidate", receipt=name, receipt_sha256=sha(receipt)
    )
    task["identity_binding"] = dict(
        receipt=name,
        task_id="t1",
        arm="candidate",
        receipt_task_pointer="/task_id",
        receipt_execution_pointer="/run_id",
    )
    assert check(data, {name: receipt})
    task["identity"][{"arm": "arm", "execution": "execution_id", "task": "task_id"}[mutation]] = "wrong"
    with pytest.raises(ValueError, match="identity_conflict"):
        check(data, {name: receipt})
