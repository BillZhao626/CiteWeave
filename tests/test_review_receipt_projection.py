"""Source identity and actual visibility controls, using authored fixtures only."""

import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from test_a12_research import citation

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from review_receipt_projection import agent_visible_rows, share_locator, verify_locator_reading
from verify_release_quality_review import markdown_receipts

from citeweave.agent_closure import MARKER, ClosureTools, compact_working_set
from citeweave.agent_tools import excerpt
from citeweave.provider_accounting import serialize_request


def test_geometry_shared_losslessly_without_changing_source_quote_or_original():
    quote = "原文条件"
    original = dict(
        quote=quote,
        quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
        pdf_pages=[8],
        physical_locator=[dict(page_index=7, x0=1.25, y0=2.5, x1=3.75, y1=4.0)],
    )
    before = deepcopy(original)
    catalogue = {}
    first = share_locator(original, catalogue)
    second = share_locator(original, catalogue)
    assert original == before and first == second and len(catalogue) == 1
    assert verify_locator_reading(first, catalogue) == original["physical_locator"]
    damaged = deepcopy(catalogue)
    next(iter(damaged.values()))[0]["page_index"] = 6
    with pytest.raises(ValueError, match="value_hash"):
        verify_locator_reading(first, damaged)
    wrong_page = {**first, "pdf_pages": [7]}
    with pytest.raises(ValueError, match="pdf_pages"):
        verify_locator_reading(wrong_page, catalogue)


def projected_trace():
    rows = [excerpt(citation("condition " + str(i), label=f"E{i}")) for i in [1, 2]]
    result = dict(call_id="actual-call", tool="search_evidence", status="OK", data=dict(evidence=rows))
    tools = object.__new__(ClosureTools)
    tools.receipts = [dict(proposal={}, result=result)]
    projection = deepcopy(tools.working_set("condition", len(serialize_request(rows[0]))))
    assert len(projection["evidence"]) == 1
    body = dict(messages=[dict(role="user", content=MARKER + json.dumps(compact_working_set(projection)))])
    wire = serialize_request(body).decode()
    return dict(
        trace=[
            dict(kind="tool_result", result=result, model_observation="AUTHORED_OBSERVATION"),
            dict(
                kind="evidence_working_set",
                step=1,
                mode="FRESH_RECEIPT_CONTEXT",
                projection=projection,
                visible_labels=[r["label"] for r in projection["evidence"]],
                actual_conservative_bytes=len(wire.encode()) + 2048,
            ),
            dict(
                kind="model_request",
                step=1,
                body=body,
                wire_body=wire,
                request_sha256=hashlib.sha256(wire.encode()).hexdigest(),
            ),
        ]
    )


def test_actual_projection_reading_excludes_unseen_tool_rows():
    view = projected_trace()
    result = agent_visible_rows(view)
    assert result["status"] == "AVAILABLE"
    assert result["steps"][0]["evidence"] == view["trace"][1]["projection"]["evidence"]
    assert len(result["steps"][0]["evidence"]) == 1
    assert len(view["trace"][0]["result"]["data"]["evidence"]) == 2


def test_request_tampering_and_unobserved_projection_are_rejected():
    view = projected_trace()
    view["trace"][-1]["body"]["messages"][0]["content"] += "changed"
    with pytest.raises(ValueError, match="actual_request_identity"):
        agent_visible_rows(view)
    view = projected_trace()
    view["trace"][0]["result"]["data"]["evidence"][0]["quote"] = "not the actual projected source"
    with pytest.raises(ValueError, match="unobserved_projection_row"):
        agent_visible_rows(view)


def test_no_captured_request_has_explicit_missing_reason():
    assert agent_visible_rows(None)["status"] == "NOT_AVAILABLE"
    value = agent_visible_rows(dict(trace=[]))
    assert value["status"] == "NOT_AVAILABLE" and value["reason"] and value["steps"] == []


def test_streamed_markdown_keeps_complete_receipts_and_ignores_fenced_question_headings(tmp_path):
    value = {"actual": "真实输出\n[引用]"}
    path = tmp_path / "review.md"
    path.write_text(
        "## actual — 真实任务\n### 原问题\n`````\n"
        "## spoof — untrusted question text\n### 完整本题结构化收据\n````\n{}\n````\n`````\n"
        "### 完整本题结构化收据\n````\n"
        + json.dumps(value, ensure_ascii=False)
        + '\n````\n## 完整共享收据与历史因果基线\n\n````\n{"shared":true}\n````\n',
        "utf8",
    )
    assert list(markdown_receipts(path)) == [
        ("record", "actual", value),
        ("shared", "actual", {"shared": True}),
    ]
    path.write_text("## actual — 任务\n### 完整本题结构化收据\n````\n{}\n", "utf8")
    with pytest.raises(ValueError, match="not_closed"):
        list(markdown_receipts(path))
