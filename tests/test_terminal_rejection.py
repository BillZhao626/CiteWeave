"""Synthetic terminal receipts: preserve true UNKNOWN and every original hold."""

import gzip
import hashlib
import json
from decimal import Decimal

import pytest
from test_settled_budget import budget, reserve

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget


def recorded(tmp_path):
    old = budget(tmp_path)
    b = SettledCampaignBudget(tmp_path, old.grant.model_copy(update={"max_yuan": Decimal(".20")}))
    request = json.dumps({"max_tokens": 8000}).encode()
    request_hash = hashlib.sha256(request).hexdigest()
    b.reserve(
        call_id="a",
        task_id="a",
        request_sha256=request_hash,
        input_tokens=8000,
        output_tokens=8000,
        pilot=False,
    )
    b.transition("a", "DISPATCHED")
    b.transition("a", "UNKNOWN", error_code="original_synthetic_rejection")
    folder = tmp_path / "runs/a/provider/a"
    folder.mkdir(parents=True)
    (folder / "request.json").write_bytes(request)
    chunk = dict(
        id="synthetic-actual-id",
        choices=[dict(index=0, finish_reason="length", delta={})],
        usage=dict(prompt_tokens=100, completion_tokens=8000, total_tokens=8100),
    )
    wire = gzip.compress(("data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n").encode())
    (folder / "response-wire-test.bin").write_bytes(wire)
    meta = dict(
        file="response-wire-test.bin",
        request_sha256=request_hash,
        http_status=200,
        content_type="text/event-stream",
        content_encoding="gzip",
        kind="RAW_HTTP_RESPONSE_BODY_NO_HEADERS",
        bytes=len(wire),
        sha256=hashlib.sha256(wire).hexdigest(),
        body_complete=False,
    )
    (folder / "response-wire-test.json").write_text(json.dumps(meta), encoding="utf8")
    return b, folder, meta, request_hash


def test_proven_length_is_append_only_holds_full_money_and_never_resends(tmp_path):
    b, _, _, request_hash = recorded(tmp_path)
    original = b.path.read_bytes()
    b.reconcile_terminal_rejection("a")
    assert b.path.read_bytes().startswith(original)
    assert b.summary()["settled_peak_exposure_yuan"] == "0.08"
    with pytest.raises(BudgetBlocked, match="must_not_be_resent"):
        b.reserve(
            call_id="other",
            task_id="other",
            request_sha256=request_hash,
            input_tokens=1,
            output_tokens=1,
            pilot=False,
        )
    reserve(b, "b")  # A genuinely independent request; old hold still charged.
    assert b.summary()["settled_peak_exposure_yuan"] == "0.16"


@pytest.mark.parametrize("fault", ["truncated_gzip", "missing_done", "wrong_request", "usage", "nonterminal"])
def test_partial_or_unbound_response_cannot_clear_unknown(tmp_path, fault):
    b, folder, meta, _ = recorded(tmp_path)
    wire = gzip.decompress((folder / meta["file"]).read_bytes())
    if fault == "missing_done":
        wire = wire.replace(b"data: [DONE]", b": no terminal")
    if fault == "usage":
        wire = wire.replace(b'"total_tokens": 8100', b'"total_tokens": 8101')
    if fault == "nonterminal":
        wire = wire.replace(b'"length"', b'"stop"')
    raw = gzip.compress(wire)
    if fault == "truncated_gzip":
        raw = raw[:-5]
    if fault == "wrong_request":
        meta["request_sha256"] = "0" * 64
    meta.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    (folder / meta["file"]).write_bytes(raw)
    (folder / "response-wire-test.json").write_text(json.dumps(meta), encoding="utf8")
    with pytest.raises(BudgetBlocked, match="not_proven"):
        b.reconcile_terminal_rejection("a")
    assert b.summary()["states"]["a"] == "UNKNOWN"
    with pytest.raises(BudgetBlocked, match="previous_outcome_unresolved"):
        reserve(b, "b")


def test_later_changed_proof_fails_closed(tmp_path):
    b, folder, _, _ = recorded(tmp_path)
    b.reconcile_terminal_rejection("a")
    (folder / "response-wire-test.bin").write_bytes(b"changed")
    with pytest.raises(BudgetBlocked, match="not_proven"):
        reserve(b, "b")
