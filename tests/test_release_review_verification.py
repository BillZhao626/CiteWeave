"""Tiny synthetic complete pack exercises receipt identity with reproduction files."""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_release_quality_review import sha, verify

from citeweave.evaluation.foundation.contracts import canonical, digest


def test_reproduction_receipt_does_not_replace_main_cross_format_identity(tmp_path):
    actual = dict(arm="synthetic", case_id="case", status="BLOCKED", accepted=False)
    record = dict(
        position_id="synthetic-execution:synthetic:case",
        execution_name="synthetic-execution",
        execution_manifest=dict(planned=[dict(arm="synthetic", case_id="case")]),
        actual=actual,
        exact_row_sha256=digest(actual),
        actual_user_visible_answer=None,
        answer_utf8_sha256=None,
        human_status="HUMAN_PENDING",
        human_decision=None,
        required_aspects=[dict(aspect_id="a1")],
        gold=dict(id="synthetic-gold", version="1"),
        record_file="records/r0001.json",
        actual_sent_requests=[],
        previous_sent_requests=[],
        actual_citation_reading=[],
        actual_context_view=dict(actual_sent_requests=[]),
    )
    (tmp_path / "records").mkdir()
    baseline = tmp_path / "baseline.json"
    baseline.write_bytes(canonical(dict(full_actual_rows=[])))
    reproduction = dict(purpose="SYNTHETIC_CONTRACT_ONLY_NOT_A_REAL_RUN")
    (tmp_path / "reproduction.json").write_bytes(canonical(reproduction))
    packet = dict(
        revision="release-quality-human-review-delta-1",
        records=[record],
        formal_human_reviews=0,
        formal_human_gold=0,
        independent_test="NOT_RUN",
        causal_baseline=dict(full_actual_rows_file=baseline.name, full_actual_rows_byte_sha256=sha(baseline)),
        reproducibility_receipts=[
            dict(
                file="reproduction.json", byte_sha256=sha(tmp_path / "reproduction.json"), actual=reproduction
            )
        ],
    )
    packet["receipt_sha256"] = digest(packet)
    receipt = packet["receipt_sha256"]
    shared = {k: v for k, v in packet.items() if k != "records"}
    for name, value in (
        (record["record_file"], record),
        ("review.json", packet),
        ("shared-receipt.json", shared),
        ("section-index.json", []),
    ):
        (tmp_path / name).write_bytes(canonical(value))
    (tmp_path / "review.md").write_text(
        "## synthetic-execution:synthetic:case — BLOCKED\n\n### 完整本题结构化收据\n\n````\n"
        + json.dumps(record, ensure_ascii=False)
        + "\n````\n\n## 完整共享收据与历史因果基线\n\n````\n"
        + json.dumps(shared, ensure_ascii=False)
        + "\n````\n",
        "utf8",
    )
    (tmp_path / "review.html").write_text(
        '<article id="r1" data-status="BLOCKED"><a href="records/r0001.json">Complete synthetic record</a></article>',
        "utf8",
    )
    rows = [
        dict(
            receipt_sha256=receipt,
            position_id=record["position_id"],
            execution_sha256=record["exact_row_sha256"],
            answer_sha256="NOT_AVAILABLE",
            gold_sha256=digest(record["gold"]),
            item_kind=kind,
            item_id=unit,
            decision="",
            custom_status="",
            comment="",
            reviewer_id="",
            reviewed_at="",
        )
        for kind, unit in (("task", "whole_task"), ("aspect", "a1"))
    ]
    with (tmp_path / "human-decisions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    members = {p.relative_to(tmp_path).as_posix(): sha(p) for p in tmp_path.rglob("*") if p.is_file()}
    (tmp_path / "manifest.json").write_bytes(
        canonical(dict(receipt_sha256=receipt, planned=1, members=members))
    )
    result = verify(tmp_path)
    assert result["passed"] and result["receipt_sha256"] == receipt
    assert result["positions"] == 1 and result["review_units"] == 2 and result["formal_human"] == 0
