"""Finite grant and geometry controls; these supplied labels prove no answer quality."""

import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from real_e2e_execution import PilotBudget, paired_interpretation
from real_e2e_scoring import MQTT_SHA, margin_label_valid

from citeweave.evaluation.foundation.e2_budget import BudgetBlocked, CampaignGrant


def budget(tmp_path):
    return PilotBudget(
        tmp_path,
        CampaignGrant(
            id="test-only",
            manifest_sha256="a" * 64,
            journal_directory=tmp_path,
            owned_database="cw_conversation_test_" + "a" * 32,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            rag_calls=180,
            judge_calls=30,
            input_tokens=100000,
            output_tokens=100000,
            max_yuan=Decimal(50),
            judge_yuan=Decimal(10),
            pilot_calls=48,
            pilot_yuan=Decimal(10),
        ),
    )


def send(b, n):
    call = "call-" + str(n)
    b.reserve(
        call_id=call,
        task_id="prefix-turn-does-not-reset-logical-case",
        request_sha256="b" * 64,
        input_tokens=100,
        output_tokens=100,
        pilot=False,
    )
    b.transition(call, "DISPATCHED")
    return call


def test_eight_requests_across_prefix_turns_and_no_ninth(tmp_path):
    b = budget(tmp_path)
    b.active_case = "pool20:case-1"
    for n in range(8):
        b.transition(send(b, n), "COMPLETED")
    with pytest.raises(BudgetBlocked, match="logical_case_request_limit"):
        send(b, 8)
    b.active_case = "pool60:case-1"
    b.transition(send(b, 9), "COMPLETED")
    assert b.summary()["rag_calls"] == 9


def test_unknown_keeps_existing_campaign_guard_closed(tmp_path):
    b = budget(tmp_path)
    b.active_case = "pool20:case-1"
    b.transition(send(b, 0), "UNKNOWN")
    b.active_case = "pool20:case-2"
    with pytest.raises(BudgetBlocked, match="previous_outcome_unresolved"):
        send(b, 1)


def test_numbers_in_body_cannot_be_margin_labels():
    piece = dict(source_sha256=MQTT_SHA, page_number=97, quote_sha256=hashlib.sha256(b"2878").hexdigest())
    box = dict(left=0.052, right=0.093, page_index=96)
    assert margin_label_valid(piece, "2878", [box])
    assert not margin_label_valid(piece, "2879", [box])
    assert not margin_label_valid(piece, "2878", [dict(box, left=0.2, right=0.24)])
    assert not margin_label_valid(piece, "2878", [dict(box, page_index=95)])
    assert not margin_label_valid(dict(piece, source_sha256="0" * 64), "2878", [box])
    assert not margin_label_valid(piece, "2878", [])


def test_pair_reuses_actual_original_intent_and_rejects_different_questions():
    baseline = dict(arm="pool20", accepted=True, turns=[{}])
    intent = dict(
        original_question="Original question?",
        validated_query="Original question?",
        history=[],
        working_state=[],
        interpretation=dict(mode="USE_ORIGINAL", topic_relation="shift", facts=[]),
    )
    body = dict(
        messages=[
            dict(role="system", content="unchanged"),
            dict(role="user", content=json.dumps(intent) + "\n[]"),
        ]
    )
    draft, receipt = paired_interpretation(baseline, body, "Original question?")
    assert draft.topic_relation == "shift" and not draft.facts and receipt["gold_used"] is False
    with pytest.raises(ValueError, match="identical_single_intent"):
        paired_interpretation(baseline, body, "Changed question?")
    intent["history"] = [dict(fabricated="history")]
    body["messages"][1]["content"] = json.dumps(intent) + "\n[]"
    with pytest.raises(ValueError, match="identical_single_intent"):
        paired_interpretation(baseline, body, "Original question?")
