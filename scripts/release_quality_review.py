"""Receipt adapter for HUMAN_REVIEW_DELTA_PACK; no execution or Human signing."""

import hashlib
import json
from pathlib import Path

from real_e2e_delivery import actual_context_view
from real_e2e_environment import load
from review_canonical_stream import stream_digest, write_canonical
from review_receipt_projection import LOCATORS, agent_visible_rows, share_locator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Rubric, digest
from citeweave.evaluation.foundation.dataset_preparation import load_preparation
from citeweave.evaluation.foundation.dataset_review import excerpts
from citeweave.evaluation.foundation.development_human import blank_development_submission, development_plan
from citeweave.evaluation.foundation.owner_scoring_scope import OwnerScoringScope
from citeweave.evaluation.foundation.receipt_layout import resolve_case_directory
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/release-quality-20261017"
HISTORY = ROOT / ".runtime/evaluation/quality-repair-20261016"
CLOSURE = ROOT / ".runtime/evaluation/semantic-closure-20261017/final-01"


def byte_sha(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def answer_text(row):
    value = row.get("actual_answer")
    return value.get("text") if isinstance(value, dict) else value


def planned_class(record):
    return record["planned"]["execution_class"]


def requests(directory):
    return [
        dict(file=p.name, byte_sha256=byte_sha(p), body=load(p))
        for p in sorted(directory.glob("request-*.json"))
        if not p.name.startswith("request-identity-")
    ]


def raw_generations(row):
    result = []
    for turn in row.get("turns", []):
        for provider in turn.get("provider", []):
            if provider["purpose"] == "generation":
                result.append(dict(turn_id=turn.get("task_id"), provider=provider))
    for event in row.get("view", {}).get("trace", []):
        if event["kind"] in {"model_response", "model_decision"}:
            result.append(dict(agent_decision=event))
    return result


def raw_model_outputs(row):
    """Readable exact stream concatenation, including failed Interpreter outputs."""
    result = []
    for turn in row.get("turns", []):
        for provider in turn.get("provider", []):
            parts = provider.get("stream_parts")
            text = "".join(p.get("text", "") for p in parts) if parts is not None else None
            if (
                text is not None
                and provider.get("response_sha256")
                and hashlib.sha256(text.encode()).hexdigest() != provider["response_sha256"]
            ):
                raise ValueError("review_actual_raw_model_text_identity")
            result.append(
                dict(
                    task_id=turn["task_id"],
                    call_id=provider["call_id"],
                    purpose=provider["purpose"],
                    provider_status=provider["status"],
                    product_status=turn["status"],
                    error_code=turn.get("error_code"),
                    actual_raw_text=text,
                    response_sha256=provider.get("response_sha256"),
                    request_sha256=provider.get("request_sha256"),
                    availability="AVAILABLE"
                    if text is not None
                    else "NOT_AVAILABLE_NO_CAPTURED_STREAM_PARTS",
                    boundary="Exact captured stream text; not an accepted answer unless the actual Run accepted it",
                )
            )
    for event in row.get("view", {}).get("trace", []):
        if event["kind"] in {"model_response", "model_decision"}:
            result.append(dict(purpose="AGENT_NATIVE_MODEL_OUTPUT", actual_event=event))
    return result


def collect_release_records(*, execution_names=None):
    selected = None if execution_names is None else tuple(execution_names)
    if selected is not None and (not selected or len(set(selected)) != len(selected)):
        raise ValueError("explicit_unique_execution_delta_required")
    available = {p.name for p in RUN.glob("*-generation") if (p / "manifest.json").exists()}
    if selected is not None and not set(selected) <= available:
        raise ValueError("execution_delta_manifest_missing")
    causal = load(RUN / "causal-baseline.json")
    causal.pop("full_actual_rows")
    causal["full_actual_rows_file"] = "historical/causal-baseline.json"
    causal["full_actual_rows_byte_sha256"] = byte_sha(RUN / "causal-baseline.json")
    data = load_preparation(RUN / "candidate/dataset.json")
    rubric = Rubric.model_validate(load(CLOSURE / "rubric.json"))
    cases = {c.task.id: c for c in data.cases}
    materials = {(m.source.id, m.parser_revision, m.canonical_sha256): m for m in data.materials}
    evidence = {}
    locator_catalogue = {}
    for path in sorted((HISTORY / "run-01/ingestion").glob("*.json")):
        binding = load(path)["binding"]
        for span in binding["spans"]:
            # These are actual native immutable spans, not reference Gold spans.
            evidence[span["id"]] = dict(
                source_id=binding["source"]["id"],
                source_title=binding["source"]["id"],
                document_version=binding["document_version_id"],
                source_sha256=span["source_sha256"],
                evidence_id=span["id"],
                quote=span["quote"],
                quote_sha256=span["quote_sha256"],
                block_id=span["block_id"],
                start_offset=span["start_offset"],
                end_offset=span["end_offset"],
                pdf_pages=sorted({b["page_index"] + 1 for b in span["boxes"]}),
                physical_locator=span["boxes"],
                semantic_support="NOT_ASSESSED_BY_LOCATOR_CHECK",
            )
            if hashlib.sha256(span["quote"].encode()).hexdigest() != span["quote_sha256"]:
                raise ValueError("review_native_quote_hash_mismatch")

    def native_reading(identity):
        span = evidence[identity]
        if "physical_locator" in span:
            span = share_locator(span, locator_catalogue)
            evidence[identity] = span
        return span

    def actual_agent_reading(view):
        reading = agent_visible_rows(view)
        for step in reading["steps"]:
            actual_rows = step["evidence"]
            step["evidence"] = []
            for row in actual_rows:
                source = native_reading(row["evidence_id"])
                if (
                    row["quote"] != source["quote"]
                    or row["document_version_id"] != source["document_version"]
                    or row["source_sha256"] != source["source_sha256"]
                ):
                    raise ValueError("review_agent_source_reading_identity")
                step["evidence"].append(dict(label=row["label"], **source, actual_model_evidence_row=row))
        return reading

    historical = {}
    for name, arm in (("execution-02", "repair-v2"), ("execution-03", "repair-v3")):
        historical[name] = {
            row["case_id"]: row for row in load(HISTORY / name / "task-matrix.json") if row["arm"] == arm
        }
    ai = {}
    ai_history = {}
    for path in sorted(RUN.glob("ai-review-notes-*.json")):
        for key, value in load(path).items():
            if key in ai and ai[key] != value and value.get("previous_review_sha256") != digest(ai[key]):
                raise ValueError("review_ai_revision_needs_explicit_selection")
            ai_history.setdefault(key, []).append(value)
            ai[key] = value
    owner_ref = ArtifactRef(
        id="owner-e2e-decisions-transcription",
        version="20261017",
        sha256=byte_sha(ROOT / "docs/OWNER_E2E_DECISIONS_20261017.md"),
    )
    judge_batches = []
    for jp in sorted(RUN.glob("*/judge-manifest.json")):
        summary_path = jp.parent / "judge-summary.json"
        if summary_path.exists():
            judge_batches.append((jp.parent, load(jp), load(summary_path)))
    records = []
    for directory in sorted(RUN.glob("*-generation")):
        if selected is not None and directory.name not in selected:
            continue
        if not (directory / "manifest.json").exists():
            continue
        manifest = load(directory / "manifest.json")
        actual = {(r["arm"], r["case_id"]): r for r in load(directory / "task-matrix.json")}
        for planned in manifest["planned"]:
            arm, cid = planned["arm"], planned["case_id"]
            row = actual.get(
                (arm, cid),
                dict(
                    arm=arm,
                    case_id=cid,
                    input=planned,
                    status="NOT_RUN",
                    accepted=False,
                    actual_answer=None,
                    reason="NO_FROZEN_ACTUAL_ROW",
                ),
            )
            case = cases[cid]
            path = resolve_case_directory(directory, arm, cid, row=row)
            retrieved = []
            for turn in row.get("turns", []):
                for trace in turn.get("component_traces", []):
                    for stage in trace["stages"]:
                        ids = stage["evidence_ids"]
                        retrieved.append(
                            dict(
                                task_id=turn["task_id"],
                                stage=stage["stage"],
                                actual_observation=stage,
                                immutable_span_reading=[native_reading(i) for i in ids],
                                role="ACTUALLY_OBSERVED_STAGE_NOT_IMPLIED_GENERATION_CONTEXT",
                            )
                        )
            accepted = row.get("actual_answer")
            citations = (
                accepted.get("answer", {}).get("citations", [])
                if isinstance(accepted, dict)
                else row.get("citations", [])
            )
            citation_reading = []
            for citation in citations:
                span = native_reading(citation["evidence_id"])
                if (
                    citation["span"]["quote"] != span["quote"]
                    or citation["document_version_id"] != span["document_version"]
                ):
                    raise ValueError("review_actual_citation_binding_mismatch")
                citation_reading.append(dict(label=citation["label"], **span))
            record = dict(
                position_id=directory.name + ":" + arm + ":" + cid,
                execution_name=directory.name,
                execution_manifest=manifest,
                actual=row,
                planned=planned,
                task=case.task.model_dump(mode="json"),
                task_kind=case.case_kind,
                actual_user_visible_answer=answer_text(row),
                raw_generation_outputs=raw_generations(row),
                raw_model_outputs=raw_model_outputs(row),
                actual_sent_requests=requests(path),
                actual_agent_context_reading=actual_agent_reading(row.get("view"))
                if planned["execution_class"] == "AGENT_TOOL_TASK"
                else None,
                native_locator_catalog_file=LOCATORS,
                actual_judge_requests=[],
                retrieval_stages=retrieved,
                actual_citation_reading=citation_reading,
                required_aspects=[a.model_dump(mode="json") for a in case.aspects],
                gold=case.gold.model_dump(mode="json"),
                gold_groups=[g.model_dump(mode="json") for g in case.groups],
                reference_evidence=excerpts(case, materials),
                answerability=case.answerability,
                refusal_boundary=case.refusal_boundary,
                owner_boundary="D3 original receiver/sender Gold mismatch: no sender-side scoring"
                if cid.endswith("quic-reset-directions")
                else "Versioned Owner candidate where applicable; no formal Human Gold approval",
                previous_executions={name: cohort[cid] for name, cohort in historical.items()},
                previous_execution=historical["execution-03"][cid],
                previous_sent_requests=requests(HISTORY / "execution-03/repair-v3" / cid),
                previous_sent_requests_by_cohort={
                    "execution-02": requests(HISTORY / "execution-02/repair-v2" / cid),
                    "execution-03": requests(HISTORY / "execution-03/repair-v3" / cid),
                },
                ai_review=ai.get(arm + ":" + cid),
                ai_review_history=ai_history.get(arm + ":" + cid, []),
                human_decision=None,
                human_status="HUMAN_PENDING",
                exact_row_sha256=digest(row),
                answer_utf8_sha256=hashlib.sha256(answer_text(row).encode()).hexdigest()
                if answer_text(row) is not None
                else None,
            )
            record["owner_decisions_ref"] = owner_ref.model_dump(mode="json")
            if cid.endswith("quic-reset-directions"):
                scope = OwnerScoringScope(
                    decision_id="D3",
                    authority=owner_ref,
                    question_sha256=digest(record["task"]["question"]),
                    gold_sha256=digest(record["gold"]),
                    original_aspect_ids=tuple(a["aspect_id"] for a in record["required_aspects"]),
                    excluded_aspects=dict(
                        accounting="D3 confirmed GOLD_QUESTION_MISMATCH: original asks received STOP_SENDING; candidate Gold says after sending. This sender unit is unscorable; original third question remains visible and unresolved."
                    ),
                )
                record["owner_scoring_scope"] = scope.model_dump(mode="json")
            for jd, jm, js in judge_batches:
                if jm.get("source_output_binding", {}).get("kind") != "CURRENT_FROZEN_FINAL_ACTUAL_OUTPUT":
                    continue
                for item in js["planned"]:
                    if (
                        item.get("actual_output_row_sha256") == record["exact_row_sha256"]
                        and item["case_id"] == cid
                    ):
                        call = item.get("result", {}).get("call_id")
                        request_path = jd / ("request-" + call + ".json") if call else None
                        record["actual_judge_requests"].append(
                            dict(
                                batch=jd.name,
                                source_binding=jm["source_output_binding"],
                                actual_result=item,
                                request=dict(
                                    file="receipts/judge/" + jd.name + "/" + request_path.name,
                                    byte_sha256=byte_sha(request_path),
                                    body=load(request_path),
                                )
                                if request_path and request_path.exists()
                                else dict(
                                    status="NOT_AVAILABLE", reason="No actual sent Judge request captured"
                                ),
                                semantic_certification="NOT_CERTIFIED_FIRST_PARTITION_HUMAN_PAIRS_0",
                            )
                        )
            record["actual_context_view"] = actual_context_view(record)
            record["human_core_plan"] = development_plan(record, rubric).model_dump(mode="json")
            review = record["ai_review"]
            if review and (
                review["execution_byte_sha256"] != record["exact_row_sha256"]
                or review["answer_utf8_sha256"] != record["answer_utf8_sha256"]
                or review.get("human_decision") is not None
                or (review.get("formal_score") is not None and review.get("formal_score") is not False)
            ):
                raise ValueError("review_provisional_binding_mismatch")
            record["actual_request_capture"] = dict(
                filesystem_request_count=len(record["actual_sent_requests"]),
                native_agent_requests=[
                    event
                    for event in row.get("view", {}).get("trace", [])
                    if event["kind"] == "model_request"
                ],
                boundary="Agent request and wire_body are retained in native trace; no fabricated sidecar file. Prefix requests are not the unexecuted target's context.",
            )
            records.append(record)
    if len({r["position_id"] for r in records}) != len(records):
        raise ValueError("review_duplicate_position")
    for record in records:
        if record["actual"]["arm"] not in {"final-validation-01", "final-validation-02"}:
            continue
        others = [
            r
            for r in records
            if r["actual"]["case_id"] == record["actual"]["case_id"]
            and r["actual"]["arm"] in {"final-validation-01", "final-validation-02"}
            and r is not record
        ]
        if len(others) != 1:
            raise ValueError("review_complete_final_pair_required")
        other = others[0]
        record["paired_final_execution"] = dict(
            position_id=other["position_id"],
            actual_status=other["actual"]["status"],
            actual_answer=other["actual_user_visible_answer"],
            actual_row_sha256=other["exact_row_sha256"],
            boundary="Same frozen candidate, different actual execution. Do not merge aspects or imply identical model context.",
        )
    return dict(
        revision="release-quality-human-review-delta-2",
        records=records,
        review_scope=dict(
            kind="ALL_CAPTURED_EXECUTIONS" if selected is None else "EXPLICIT_COMPLETE_EXECUTION_DELTA",
            selected_executions=sorted({r["execution_name"] for r in records}),
            planned_positions=len(records),
            excluded_execution_names=sorted(available - set(selected)) if selected is not None else [],
            boundary="All planned states in each selected manifest are included, independent of acceptance/quality. A delta does not replace or rescore the separately verified full33 pair review.",
        ),
        owner_decisions=(ROOT / "docs/OWNER_E2E_DECISIONS_20261017.md").read_text("utf8"),
        rubric=rubric.model_dump(mode="json"),
        source_request_sha256=byte_sha(RUN / "owner-request.txt"),
        exporter_identity=dict(
            scope="REVIEW_ONLY_POST_EXECUTION_NOT_THE_FROZEN_PRODUCT_CANDIDATE",
            source_files={
                name: byte_sha(ROOT / name)
                for name in (
                    "scripts/release_quality_review.py",
                    "scripts/verify_release_quality_review.py",
                    "scripts/review_canonical_stream.py",
                    "scripts/review_receipt_projection.py",
                    "scripts/review_delta.js",
                    "scripts/import_development_human.py",
                    "src/citeweave/evaluation/foundation/development_human.py",
                    "src/citeweave/evaluation/foundation/owner_scoring_scope.py",
                )
            },
        ),
        quality_protocol=load(RUN / "quality-protocol.json"),
        grant=load(RUN / "grant.json"),
        causal_baseline=causal,
        historical_manifests={
            name: dict(
                file="historical/" + name + "-manifest.json",
                byte_sha256=byte_sha(HISTORY / name / "manifest.json"),
                actual=load(HISTORY / name / "manifest.json"),
            )
            for name in ("execution-02", "execution-03")
        },
        preflight_attempts=[
            dict(
                id="develop-02",
                status="BLOCKED_BEFORE_RESERVATION_HTTP_OR_RUN",
                reason="Official served alias changed; original strict parser rejected before dispatch.",
                actual_command="NOT_AVAILABLE: no command receipt was written before this preflight",
                actual_run="NOT_AVAILABLE: no Run created",
                provider_requests=0,
                price_file="receipts/preflight/develop-02/official-price.html",
                price_byte_sha256=byte_sha(RUN / "develop-02/official-price.html"),
            )
        ]
        if (RUN / "develop-02/official-price.html").exists()
        else [],
        judge_executions={path.parent.name: load(path) for path in sorted(RUN.glob("*/judge-summary.json"))},
        budget_journal=[
            json.loads(line)
            for line in (RUN / "budget/campaign-journal.jsonl").read_text("utf8").splitlines()
        ],
        scope_incidents=[load(path) for path in sorted(RUN.glob("scope-incident-*.json"))],
        formal_human_reviews=0,
        formal_human_gold=0,
        independent_test="NOT_RUN",
        source_role_boundary="Gold reference / retrieved candidates / Pack / actual sent contexts / accepted citations are separate actual fields; no inferred visibility",
        reproducibility_receipts=[
            dict(
                source=name,
                file="receipts/reproducibility/" + name.replace("/", "__"),
                byte_sha256=byte_sha(RUN / name),
                actual=load(RUN / name),
            )
            for name in (
                "final-validation-pair-results-01.json",
                "final-validation-pair-identity-02.json",
                "final-validation-01-actual-audit.json",
                "final-validation-02-actual-audit.json",
                "final-validation-01-agent-visibility-audit.json",
                "final-validation-02-agent-visibility-audit.json",
                "final-validation-02-interpreter-failure-replay.json",
                "final-validation-01-resume-terminal.json",
                "final-validation-02-process-terminal.json",
                "judge-current-final02-01-process-terminal.json",
                "resource-review-final-01.json",
                "budget-audit-13.json",
                "budget-audit-14.json",
                "budget-audit-15.json",
                "develop-12-invocation.json",
                "develop-12-process-terminal.json",
                "develop-12-actual-audit.json",
                "develop-12/database-cleanup.json",
                "develop-12/index-cleanup.json",
                "develop-12-generation/rag-browser-result.json",
                "resource-review-final-03.json",
                "develop-11-invocation.json",
                "develop-11-process-terminal.json",
                "develop-11-actual-audit.json",
                "develop-11/database-cleanup.json",
                "develop-11/index-cleanup.json",
                "develop-11-generation/rag-browser-result.json",
                "resource-review-final-02.json",
                "final-validation-01/database-cleanup.json",
                "final-validation-02/database-cleanup.json",
                "final-validation-02/index-cleanup.json",
                "final-validation-02-generation/rag-browser-result.json",
                "final-validation-02-generation/browser-readonly-result.json",
            )
            if (RUN / name).exists()
        ],
        final_cohort_execution={
            phase: dict(
                audit=load(RUN / (phase + "-actual-audit.json"))
                if (RUN / (phase + "-actual-audit.json")).exists()
                else dict(status="NOT_AVAILABLE", reason="Actual audit receipt missing"),
                terminal=load(RUN / (phase + "-process-terminal.json"))
                if (RUN / (phase + "-process-terminal.json")).exists()
                else load(RUN / (phase + "-resume-terminal.json"))
                if (RUN / (phase + "-resume-terminal.json")).exists()
                else dict(status="NOT_AVAILABLE", reason="Original command terminal unavailable"),
            )
            for phase in ("final-validation-01", "final-validation-02")
            if (RUN / (phase + "-generation/manifest.json")).exists()
        },
        final_pair_identity=load(RUN / "final-validation-pair-identity-02.json")
        if (RUN / "final-validation-pair-identity-02.json").exists()
        else load(RUN / "final-validation-pair-identity-01.json")
        if (RUN / "final-validation-pair-identity-01.json").exists()
        else dict(status="NOT_AVAILABLE", reason="No pair identity receipt"),
        native_locator_catalog=locator_catalogue,
        native_locator_storage="Complete glyph coordinates stored once by canonical SHA256; quote, version, pages, block and offsets remain per occurrence. Full catalogue is inline in JSON/shared Markdown and in portable native-locators.json. Actual model inputs/outputs and raw traces are unchanged.",
    )


def export_release(out, *, execution_names=None):
    """Render the existing Delta Pack fields; formal Human imports stay external."""
    import csv
    import html
    import re
    import shutil
    import zipfile
    from collections import Counter

    from citeweave.evaluation.foundation.contracts import canonical

    out = Path(out).resolve()
    if out.exists() or not out.is_relative_to(RUN):
        raise ValueError("fresh_private_review_directory_required")
    packet = collect_release_records(execution_names=execution_names)
    out.mkdir()
    (out / LOCATORS).write_bytes(canonical(packet["native_locator_catalog"]))
    (out / "records").mkdir()
    (out / "sources").mkdir()
    (out / "historical").mkdir()
    for receipt in packet["reproducibility_receipts"]:
        target = out / receipt["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        # Preserve original bytes; canonical identity is not byte identity.
        shutil.copyfile(RUN / receipt["source"], target)
    shutil.copyfile(RUN / "causal-baseline.json", out / "historical/causal-baseline.json")
    for historical in packet["historical_manifests"].values():
        (out / historical["file"]).write_bytes(
            (
                HISTORY / Path(historical["file"]).name.replace("-manifest.json", "") / "manifest.json"
            ).read_bytes()
        )
    for preflight in packet["preflight_attempts"]:
        target = out / preflight["price_file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RUN / preflight["id"] / "official-price.html", target)
    for directory in sorted(RUN.iterdir()):
        if not directory.is_dir() or not (directory / "judge-summary.json").exists():
            continue
        target = out / "receipts/judge" / directory.name
        target.mkdir(parents=True)
        for pattern in (
            "judge-summary.json",
            "judge-result-*.json",
            "plan-*.json",
            "blind-*.json",
            "request-*.json",
            "provider-result-*.json",
            "response-wire-*.json",
            "response-wire-*.bin",
            "reference-*.json",
        ):
            for source in directory.glob(pattern):
                shutil.copyfile(source, target / source.name)
    shutil.copyfile(ROOT / "docs/OWNER_E2E_DECISIONS_20261017.md", out / "owner-decisions.md")
    sources = load(HISTORY / "sources.json")
    (out / "HUMAN_REVIEW_README.md").write_text(
        "# 审核说明\n\n这是实际 Development 执行的完整审核包，不构成正式人工成绩。"
        "先读原问题、实际答案和必要方面，再对照实际引用与独立 Gold。"
        "失败位置没有最终答案时，保留原始失败草稿与原因，不能用 Gold 补齐。\n\n"
        "HTML 可按类型、运行状态、AI 暂定结论和最早失效阶段筛选。"
        "大型原始上下文和 Agent 完整工具轨迹可展开，PDF 链接按物理页定位。"
        "审核选择可导出 CSV/JSON 并重新导入；必须保留身份列。"
        "reviewer_id 与 reviewed_at 仅由实际审核者填写，页面不生成身份或时间。"
        "导入后仍为独立草稿，不覆盖原始 AI、Gold 或 Run。\n\n"
        "每题附 human_core_plan 与 human-forms/ 空白正式声明。可编辑同一 CSV 的 Core 评分、"
        "关键结论角色和 Gold 候选确认。正式导入命令为 scripts/import_development_human.py，"
        "需要真实提交声明与真实 Owner 身份证明；页面草稿没有正式提交权。"
        "本包 AI 建议可见，明确为非盲 Development 审核，不计为独立 Test 或盲校准。\n",
        "utf8",
    )
    for source in sources:
        path = ROOT / source["raw_path"]
        if byte_sha(path) != source["raw_sha256"]:
            raise ValueError("review_source_bytes_changed")
        shutil.copyfile(path, out / "sources" / (source["source_id"] + ".pdf"))
    (out / "sources/NOTICE.md").write_text(
        "Private local Owner review only. Original official source notices and third-party rights are retained. No public redistribution or publication is authorized by this package.\n",
        "utf8",
    )
    for n, record in enumerate(packet["records"], 1):
        record["record_file"] = f"records/r{n:04d}.json"
        source = resolve_case_directory(
            RUN / record["execution_name"],
            record["actual"]["arm"],
            record["actual"]["case_id"],
            row=record["actual"],
        )
        for prefix, directory in (
            ("actual", source),
            ("previous", HISTORY / "execution-03/repair-v3" / record["actual"]["case_id"]),
            ("previous2", HISTORY / "execution-02/repair-v2" / record["actual"]["case_id"]),
        ):
            target = out / "receipts" / prefix / f"r{n:04d}"
            target.mkdir(parents=True)
            for pattern in (
                "request-*.json",
                "provider-result-*.json",
                "response-wire-*.json",
                "response-wire-*.bin",
                "logical-result.json",
                "agent-view.json",
                "execution-*.json",
            ):
                for path in directory.glob(pattern):
                    shutil.copyfile(path, target / path.name)
        for req in record["actual_sent_requests"]:
            req["portable_file"] = f"receipts/actual/r{n:04d}/" + req["file"]
        for req in record["previous_sent_requests"]:
            req["portable_file"] = f"receipts/previous/r{n:04d}/" + req["file"]
        for cohort, items in record["previous_sent_requests_by_cohort"].items():
            for req in items:
                req["portable_file"] = (
                    f"receipts/{'previous2' if cohort == 'execution-02' else 'previous'}/r{n:04d}/"
                    + req["file"]
                )
    packet["receipt_sha256"] = stream_digest(packet)
    receipt = packet["receipt_sha256"]
    (out / "human-forms").mkdir()
    owner_policy = ArtifactRef(
        id="owner-release-quality-request", version="20261017", sha256=packet["source_request_sha256"]
    )
    write_canonical(out / "review.json", packet)

    def mdblock(value):
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
        ticks = "`" * max(4, max((len(m[0]) + 1 for m in re.finditer(r"`+", text)), default=4))
        return ticks + "\n" + text + "\n" + ticks + "\n"

    section_index = []
    (out / "sections").mkdir()

    def detail(title, value, cls=""):
        text = json.dumps(value, ensure_ascii=False, indent=2)
        if len(text) > 18000:
            filename = f"sections/s{len(section_index) + 1:04d}.html"
            section_index.append(dict(file=filename, title=title, value_sha256=digest(value)))
            (out / filename).write_text(
                '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>'
                + html.escape(title)
                + "</title><style>body{font:15px/1.6 system-ui;margin:20px;color:#16243a}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>"
                + html.escape(title)
                + '</h1><pre id="full-value">'
                + html.escape(text)
                + "</pre></html>",
                "utf8",
            )
            return (
                '<details class="lazy-section '
                + cls
                + '"><summary>'
                + html.escape(title)
                + '</summary><p><a class="detail-link" href="'
                + filename
                + '" target="_blank">独立打开完整可读内容</a></p><iframe title="'
                + html.escape(title)
                + '" data-src="'
                + filename
                + '" style="width:100%;height:550px;border:1px solid #ccd6e4"></iframe></details>'
            )
        return (
            "<details><summary>"
            + html.escape(title)
            + '</summary><pre class="'
            + cls
            + '">'
            + html.escape(text)
            + "</pre></details>"
        )

    rows, cards, markdown = (
        [],
        [],
        [
            "# CiteWeave 完整实际答案审核包\n",
            "AI_PROVISIONAL / HUMAN_PENDING / RELEASE_NO_GO。每个执行分母独立，未接受草稿不替代用户实际答案。\n",
            "审核范围：" + json.dumps(packet["review_scope"], ensure_ascii=False) + "\n",
            "Receipt SHA256: " + receipt + "\n",
            "[结构化 JSON](review.json) · [可编辑审核 CSV](human-decisions.csv) · [质量记分卡](quality-scorecard.md)\n",
        ],
    )
    summaries = {}
    article_ids = {r["position_id"]: "r" + str(n) for n, r in enumerate(packet["records"], 1)}
    markdown_file = (out / "review.md").open("w", encoding="utf8")
    markdown_file.write("\n".join(markdown))
    for record in packet["records"]:
        actual, task = record["actual"], record["task"]
        arm, cid = actual["arm"], actual["case_id"]
        ai = record["ai_review"] or dict(
            verdict="UNSURE",
            reason="NOT_AVAILABLE: actual output has not yet received an AI provisional assessment",
        )
        category = (
            "SOURCE_VERSION_GOVERNANCE"
            if planned_class(record) == "SOURCE_VERSION_GOVERNANCE"
            else "AGENT"
            if "view" in actual
            else "MULTI_TURN"
            if len(actual.get("turns", [])) > 1 or actual["input"]["model_input"]["history"]
            else record["task_kind"]
        )
        summary = summaries.setdefault(
            arm, dict(planned=0, legal=0, runtime=Counter(), ai=Counter(), by_execution_class={})
        )
        cls_summary = summary["by_execution_class"].setdefault(
            planned_class(record), dict(planned=0, legal=0, statuses=Counter())
        )
        cls_summary["planned"] += 1
        cls_summary["legal"] += bool(actual.get("accepted"))
        cls_summary["statuses"][actual["status"]] += 1
        summary["planned"] += 1
        summary["legal"] += bool(actual.get("accepted"))
        summary["runtime"][actual["status"]] += 1
        summary["ai"][ai["verdict"]] += 1
        visible = record["actual_user_visible_answer"]
        display = (
            visible
            if visible is not None
            else "NOT_AVAILABLE：本次目标题没有已接受的最终答案。原始草稿、失败原因和前缀回合均保留在下方。"
        )
        aspect_rows, aspect_html = [], []
        observations = ai.get("aspects", {})
        for aspect in record["required_aspects"]:
            observed = observations.get(
                aspect["aspect_id"],
                ["UNSURE", "NOT_AVAILABLE: this necessary aspect has no completed assessment"],
            )
            excluded = (
                record.get("owner_scoring_scope", {}).get("excluded_aspects", {}).get(aspect["aspect_id"])
            )
            if excluded:
                observed = [
                    "UNSCORABLE_GOLD_QUESTION_MISMATCH",
                    excluded + " Actual AI assessment retained separately: " + observed[1],
                ]
            aspect_rows.append(dict(aspect=aspect, ai_status=observed[0], reason=observed[1]))
            aspect_html.append(
                '<li class="aspect-result" data-aspect-status="'
                + html.escape(observed[0])
                + '"><strong>'
                + html.escape(aspect["aspect_id"] + " · " + observed[0])
                + "</strong><p>"
                + html.escape(aspect["description"])
                + "</p><p>"
                + html.escape(observed[1])
                + "</p></li>"
            )
        citation_html = "".join(
            '<li><a href="sources/'
            + html.escape(c["source_id"])
            + ".pdf#page="
            + str(c["pdf_pages"][0])
            + '">'
            + html.escape(c["label"] + " · " + c["source_id"] + " · PDF " + str(c["pdf_pages"]))
            + "</a><blockquote>"
            + html.escape(c["quote"])
            + "</blockquote><small>"
            + html.escape(
                c["document_version"]
                + " / "
                + c["evidence_id"]
                + " / "
                + c["block_id"]
                + " "
                + str([c["start_offset"], c["end_offset"]])
            )
            + "</small></li>"
            for c in record["actual_citation_reading"]
        )
        previous = {
            name: dict(
                status=row["status"],
                answer=answer_text(row),
                actual=row,
                actual_sent_requests=record["previous_sent_requests_by_cohort"][name],
            )
            for name, row in record["previous_executions"].items()
        }
        ident = "r" + str(len(cards) + 1)
        units = [("task", "whole_task", ai["verdict"], ai.get("core_conclusion", ai.get("reason", "UNSURE")))]
        units += [("aspect", a["aspect"]["aspect_id"], a["ai_status"], a["reason"]) for a in aspect_rows]
        units += [
            ("dimension", name, "UNSURE", ai.get(name, "HUMAN_PENDING: no independent semantic assessment"))
            for name in (
                "support",
                "severity",
                "refusal_correctness",
                "citation_semantic_support",
                "conclusion_consistency",
            )
        ]
        plan = record["human_core_plan"]
        for metric, ids in plan["units"].items():
            for unit in ids:
                content = (
                    plan["judge_input"]["planned_claims"].get(unit)
                    or plan["judge_input"]["planned_aspects"].get(unit)
                    or task["question"]
                )
                units.append(("core:" + metric, unit, "UNSURE", "HUMAN_PENDING：独立检查此单元 / " + content))
        units += [
            (
                "claim_role",
                unit,
                "UNSURE",
                "请按实际答案说明角色：CRITICAL 核心结论 / ANCILLARY 附带结论 / STRUCTURAL 标题等非事实结构。原文："
                + text,
            )
            for unit, text in plan["judge_input"]["planned_claims"].items()
        ]
        units.append(
            (
                "gold_candidate",
                "current_version",
                "UNSURE",
                "确认当前 Gold 候选及 Owner 边界是否适用于本题；不改写 Gold，不自动签署 Gold 治理审批。",
            )
        )
        controls = []
        for kind, unit, status, reason in units:
            key = digest(dict(position=record["position_id"], kind=kind, unit=unit))
            row = dict(
                receipt_sha256=receipt,
                position_id=record["position_id"],
                case_id=cid,
                execution_sha256=record["exact_row_sha256"],
                answer_sha256=record["answer_utf8_sha256"] or "NOT_AVAILABLE",
                gold_sha256=digest(record["gold"]),
                item_kind=kind,
                item_id=unit,
                ai_status=status,
                ai_reason=reason,
                decision="",
                custom_status="",
                comment="",
                reviewer_id="",
                reviewed_at="",
            )
            rows.append(row)
            controls.append(
                '<div class="choice" data-key="'
                + key
                + '"><label>'
                + html.escape(kind + " / " + unit + " / AI " + status)
                + '<select class="decision"><option value="">未提交</option><option value="agree">同意 AI 建议</option><option value="reject">拒绝 AI 建议</option><option value="custom">自定义</option></select></label><select class="custom"><option value="">自定义结论</option>'
                + "".join(
                    "<option>" + x + "</option>"
                    for x in (
                        ("CRITICAL", "ANCILLARY", "STRUCTURAL", "UNSURE")
                        if kind == "claim_role"
                        else ("APPROVE", "REVISE", "UNSURE")
                        if kind == "gold_candidate"
                        else ("PASS", "PARTIAL", "FAIL", "UNSURE")
                    )
                )
                + '</select><textarea class="comment" aria-label="修订意见" placeholder="说明具体修订或争议"></textarea></div>'.replace(
                    "</select><textarea",
                    '</select><p class="unit-text">' + html.escape(reason) + "</p><textarea",
                )
            )
        card = (
            '<article id="'
            + ident
            + '" data-kind="'
            + category
            + '" data-status="'
            + html.escape(actual["status"])
            + '" data-quality="'
            + html.escape(ai["verdict"])
            + '" data-stage="'
            + html.escape(ai.get("earliest_stage", "NOT_ASSESSED"))
            + '"><h2>'
            + html.escape(cid)
            + '</h2><p class="badge">'
            + html.escape(arm + " · " + actual["status"] + " · AI " + ai["verdict"] + " · HUMAN_PENDING")
            + '</p><h3>原始问题</h3><p class="question">'
            + html.escape(task["question"])
            + '</p><h3>本次用户实际可见答案</h3><pre class="answer">'
            + html.escape(display)
            + "</pre><h3>必要方面与 AI_PROVISIONAL 建议</h3><ul>"
            + "".join(aspect_html)
            + "</ul>"
        )
        card += (
            '<p class="ai-reason"><strong>AI_PROVISIONAL 核心评价：</strong>'
            + html.escape(ai.get("core_conclusion", ai.get("reason", "NOT_AVAILABLE")))
            + "</p><p><strong>最早失效阶段：</strong>"
            + html.escape(ai.get("earliest_stage", "NOT_ASSESSED"))
            + "；<strong>严重程度：</strong>"
            + html.escape(ai.get("severity", "NOT_ASSESSED"))
            + "</p>"
        )
        if actual.get("turns"):
            card += (
                '<details class="turn-reading"><summary>逐轮真实问题与实际答案（包括前缀和失败）</summary>'
            )
            for n, turn in enumerate(actual["turns"], 1):
                accepted = turn["readback"].get("accepted")
                text = accepted["result"]["text"] if accepted else "NOT_AVAILABLE：该回合未接受最终答案。"
                card += (
                    "<h4>第"
                    + str(n)
                    + "轮 · "
                    + html.escape(turn["status"])
                    + '</h4><p class="turn-question">'
                )
                card += (
                    html.escape(turn["readback"]["turn"]["request"]["question"])
                    + '</p><pre class="turn-answer">'
                    + html.escape(text)
                    + "</pre>"
                )
            card += "</details>"
        if "view" in actual:
            card += '<details class="agent-reading"><summary>Agent 完整链路：决策 → 工具 → 观察 → 最终答案</summary><ol>'
            for n, event in enumerate(actual["view"]["trace"], 1):
                card += "<li>" + detail(str(n) + " · " + event["kind"], event) + "</li>"
            card += "</ol></details>"
        card += '<details class="answer-comparison"><summary>历史实际答案并列对照（各执行身份独立）</summary>'
        for name, prior in record["previous_executions"].items():
            prior_answer = answer_text(prior)
            card += (
                "<h4>" + html.escape(name + " · " + prior["status"]) + '</h4><pre class="previous-answer">'
            )
            card += (
                html.escape(
                    prior_answer if prior_answer is not None else "NOT_AVAILABLE：历史该位置没有已接受答案。"
                )
                + "</pre>"
            )
        card += "</details>"
        if record.get("paired_final_execution"):
            pair = record["paired_final_execution"]
            card += (
                '<details class="paired-final"><summary>同一冻结候选另一遍的实际答案对照</summary><p><a href="review.html#'
                + article_ids[pair["position_id"]]
                + '">'
                + html.escape(pair["position_id"] + " · " + pair["actual_status"])
                + "</a></p><pre>"
                + html.escape(
                    pair["actual_answer"]
                    if pair["actual_answer"] is not None
                    else "NOT_AVAILABLE：该遍没有已接受的最终答案"
                )
                + "</pre><p>两个执行的实际模型上下文分别保留，不能拼接最佳方面计作一次成功。</p></details>"
            )
        card += detail(
            "运行身份、配置、时间与执行状态",
            dict(
                position=record["position_id"],
                manifest=record["execution_manifest"],
                actual_status=actual["status"],
                reason=actual.get("reason"),
                turns=[
                    dict(
                        task_id=t["task_id"],
                        run_id=t["run_id"],
                        status=t["status"],
                        question=t["readback"]["turn"]["request"]["question"],
                        actual_answer=t["readback"].get("accepted"),
                    )
                    for t in actual.get("turns", [])
                ],
            ),
        )
        card += (
            '<details class="gold-reading"><summary>Gold 候选理想内容与原文对照（不是本次实际答案）</summary><pre>'
            + html.escape(record["gold"]["reference"])
            + "</pre><ul>"
        )
        for e in record["reference_evidence"]:
            locator = e["locator"]
            card += (
                '<li><a href="sources/'
                + html.escape(e["source"]["id"])
                + ".pdf#page="
                + str(locator["page_number"])
                + '">'
                + html.escape(e["source"]["id"] + " · PDF " + str(locator["page_number"]))
                + "</a><blockquote>"
                + html.escape(e["quote"])
                + "</blockquote><small>Gold 原文定位 / FILE_ONLY；"
                + html.escape(str(locator))
                + "</small></li>"
            )
        card += "</ul></details>"
        card += (
            "<h3>实际最终引用原文</h3><ul>"
            + (citation_html or "<li>NOT_AVAILABLE：没有已接受的引用，不能以原始失败草稿或 Gold 代替。</li>")
            + "</ul>"
        )
        card += detail(
            "Gold、必要来源与 Owner 已确认边界（不代表实际模型上下文）",
            dict(
                gold=record["gold"],
                reference=record["reference_evidence"],
                owner_boundary=record["owner_boundary"],
                owner_scoring_scope=record.get("owner_scoring_scope"),
                answerability=record["answerability"],
                refusal_boundary=record["refusal_boundary"],
            ),
        )
        card += detail(
            "全部原始模型输出 / 多轮实际历史 / Agent 完整决策工具轨迹",
            dict(
                raw_models=record["raw_model_outputs"],
                raw_generation=record["raw_generation_outputs"],
                actual=actual,
            ),
            "raw-output",
        )
        card += detail("完整实际发送上下文（不是 Gold）", record["actual_context_view"], "actual-context")
        card += detail(
            "本次实际输出绑定的 Judge 请求和结果（非正式人工成绩）",
            record["actual_judge_requests"]
            or dict(status="NOT_AVAILABLE", reason="No current-output Judge assessment for this actual row"),
        )
        if record["actual_agent_context_reading"] is not None:
            card += detail(
                "Agent 每次模型调用真正可见的证据原文（按实际请求解码）",
                record["actual_agent_context_reading"],
            )
        card += '<p><a href="native-locators.json">完整共享字形坐标（按原文定位引用 SHA256 查找）</a></p>'
        card += detail("各检索阶段实际候选 / Pack / 原始跨度全文", record["retrieval_stages"])
        card += detail(
            "历史真实版本对照：完整全新 Interpreter 第二轮与含20个意图复用的第三轮分别保留", previous
        )
        card += detail(
            "完整 AI 评价、因果归属和被替代的预审记录", dict(current=ai, history=record["ai_review_history"])
        )
        card += (
            '<details class="human"><summary>独立填写审核选择（保存为草稿，不修改 Run / Gold / AI）</summary>'
            + "".join(controls)
            + '</details><p><a class="record-link" href="'
            + record["record_file"]
            + '">完整单题 JSON</a></p></article>'
        )
        from citeweave.evaluation.foundation.hybrid import ReviewPlan

        form_name = "human-forms/" + ident + ".json"
        (out / form_name).write_bytes(
            canonical(
                blank_development_submission(
                    ReviewPlan.model_validate(plan),
                    receipt_sha256=receipt,
                    position_id=record["position_id"],
                    owner_policy=owner_policy,
                )
            )
        )
        card = card.replace(
            "</article>",
            '<p><a href="' + form_name + '">空白正式提交声明（仅真实审核者填写）</a></p></article>',
        )
        cards.append(card)
        markdown_file.write(
            "\n".join(
                [
                    "\n## " + record["position_id"] + " — " + actual["status"] + "\n",
                    "### 原始问题\n" + task["question"] + "\n",
                    "### 用户实际最终答案\n" + mdblock(display),
                    "### 必要方面及明确待审项\n" + mdblock(aspect_rows),
                    "### 全部实际模型原始输出（含失败 Interpreter）\n" + mdblock(record["raw_model_outputs"]),
                    "### 实际引用原文\n" + mdblock(record["actual_citation_reading"]),
                    "### 实际发送上下文与完整工具轨迹\n" + mdblock(record["actual_context_view"]),
                    "### 独立 Gold、原始来源与边界\n"
                    + mdblock(
                        dict(
                            gold=record["gold"],
                            reference=record["reference_evidence"],
                            boundary=record["owner_boundary"],
                        )
                    ),
                    "### Agent 每次实际发送的可见证据原文\n"
                    + mdblock(record["actual_agent_context_reading"]),
                    "### 全部检索阶段候选全文\n" + mdblock(record["retrieval_stages"]),
                    "### 历史实际版本对照\n" + mdblock(previous),
                    "### AI_PROVISIONAL 评价\n" + mdblock(ai),
                    "### 实际答案与上下文绑定的 Evaluation Core 人工评分计划\n" + mdblock(plan),
                    "### 完整本题结构化收据\n" + mdblock(record),
                ]
            )
        )
        (out / record["record_file"]).write_bytes(canonical(record))
    write_canonical(out / "review.json", packet)
    with (out / "human-decisions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    shared = {k: v for k, v in packet.items() if k != "records"}
    markdown_file.write(
        "\n".join(
            [
                "\n## 完整共享收据与历史因果基线\n",
                mdblock(shared),
                "\n## Owner 已确认决议原文\n",
                packet["owner_decisions"],
            ]
        )
    )
    markdown_file.close()
    (out / "shared-receipt.json").write_bytes(canonical(shared))
    (out / "section-index.json").write_bytes(canonical(section_index))
    scorecard = (
        "# 质量记分卡\n\nReceipt: "
        + receipt
        + "\n\n完整主质量成功率、方面正确率、语义支持率：HUMAN_PENDING。没有正式 Human 提交，不能把 AI 建议或工程通过计作人工成绩。独立 Test：NOT_RUN。\n\n"
    )
    scorecard += "\n审核范围与缺失说明：\n" + mdblock(packet["review_scope"])
    scorecard += mdblock(summaries)
    scorecard += "\n|指标|分子 / 分母或状态|\n|---|---|\n"
    scorecard += "|正式完整任务成功率|HUMAN_PENDING；正式提交0|\n"
    scorecard += (
        "|必要方面覆盖率|HUMAN_PENDING；正式评价0 / "
        + str(sum(len(r["required_aspects"]) for r in packet["records"]))
        + " 个执行方面位置|\n"
    )
    scorecard += "|关键结论语义支持率|HUMAN_PENDING；引用字节匹配不等于语义支持|\n"
    scorecard += "|合理拒答、严重错误、Agent与多轮质量|HUMAN_PENDING；AI 分项见逐题正文|\n"
    scorecard += "|独立 Test|NOT_RUN；开发区未打开受保护材料|\n"
    final_runs = {k: v for k, v in summaries.items() if k.startswith("final-validation-")}
    scorecard += (
        "|最终 Gate A|两次真实33题分别保留；"
        + "; ".join(k + "=" + str(v["legal"]) + "/" + str(v["planned"]) for k, v in final_runs.items())
        + "；逐类门槛见下方，不能拼接成功|\n"
    )
    scorecard += "\n## 最终冻结候选的实际两遍运行与身份\n\n" + mdblock(
        dict(pair=packet["final_pair_identity"], cohorts=packet["final_cohort_execution"])
    )
    scorecard += "\n## 门槛、真实 Judge 结果及未完成评价\n\n" + mdblock(
        dict(protocol=packet["quality_protocol"], judge=packet["judge_executions"])
    )
    scorecard += "\n|Judge 批次|结构有效 / 计划|状态|\n|---|---|---|\n"
    for name, batch in packet["judge_executions"].items():
        scorecard += (
            "|"
            + name
            + "|"
            + str(batch["scored"])
            + "/"
            + str(batch["denominator"])
            + "|"
            + str(dict(Counter(x["status"] for x in batch["planned"])))
            + "；首分区，Human 配对0，语义未认证|\n"
        )
    scorecard += "\n运行 Accepted 只说明最终结构被接受；AI_PROVISIONAL 是非盲开发建议。Judge 结构有效率不证明语义准确率，实际 Human 配对0。公开发布、默认启用和独立 Test 访问均未由本包授权。\n"
    scorecard += (
        "\n各 Judge 批次的历史/当前输出来源单独绑定；当前输出仅评价首个分区的结构可靠性，不构成整题认证。历史 PUBLIC 标签读取事件与受限门禁分别保留，不宣称未发生任何历史 Holdout 访问。\n"
        + mdblock(packet["scope_incidents"])
    )
    scorecard += "\n各执行的 planned/运行成功/AI 建议分别计算，不能拼成新的33题结果。最终同冻结候选两次完整33题、正式 Human 和独立 Test 门禁是否完成，以实际收据为准；本包不自动产生 GO。\n"
    (out / "quality-scorecard.md").write_text(scorecard, "utf8")
    attribution = (
        "# 失败归属与修复结果\n\n所有结论均为可复核的开发诊断；UNPROVEN 原因保持不确定。\n\n"
        + mdblock(packet["causal_baseline"]["clusters"])
    )
    attribution += "\n" + "\n".join(
        "## "
        + record["position_id"]
        + "\n"
        + mdblock(record["ai_review"] or dict(status="NOT_AVAILABLE", reason="No completed assessment"))
        for record in packet["records"]
    )
    (out / "bad-case-attribution.md").write_text(attribution, "utf8")
    ui_rows = [
        {**row, "key": digest(dict(position=row["position_id"], kind=row["item_kind"], unit=row["item_id"]))}
        for row in rows
    ]
    embedded = json.dumps(
        dict(receipt_sha256=receipt, rows=ui_rows), ensure_ascii=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    style = "body{font:16px/1.7 system-ui,'Microsoft YaHei',sans-serif;background:#f2f5fa;color:#16243a;max-width:1180px;margin:auto;padding:24px}article{background:white;border:1px solid #ccd6e4;border-radius:12px;padding:24px;margin:24px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f8;padding:16px}details{margin:14px 0;border-top:1px solid #ddd;padding-top:12px}summary{cursor:pointer;font-weight:600}blockquote{border-left:4px solid #6193ca;padding-left:16px}select,input,button,textarea{font:inherit;margin:5px;padding:8px;max-width:95%}.choice{border:1px solid #ddd;padding:12px;margin:12px 0}.comment{display:block;width:90%;height:65px}.badge{font-weight:bold;color:#695000}article[data-quality=FAIL]{border-left:6px solid #b83232}article[data-quality=PARTIAL]{border-left:6px solid #b37b00}article[data-quality=PASS]{border-left:6px solid #217b55}.toolbar{position:sticky;top:0;background:#f2f5faf5;padding:10px;z-index:2}.hidden{display:none}a{color:#175d9d}small{overflow-wrap:anywhere}"
    style += '[data-aspect-status="PASS"]{border-left:4px solid #217b55;padding-left:10px}[data-aspect-status="FAIL"]{border-left:4px solid #b83232;padding-left:10px}[data-aspect-status="PARTIAL"]{border-left:4px solid #b37b00;padding-left:10px}'
    style += ".toolbar select{max-width:220px}.unit-text{white-space:pre-wrap;overflow-wrap:anywhere}.gold-reading{border-left:4px solid #b37b00;padding-left:12px}"
    script = (ROOT / "scripts/review_delta.js").read_text("utf8")

    content = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CiteWeave 实际答案审核</title><style>'
        + style
        + "</style><h1>CiteWeave 完整实际答案审核</h1><p>AI_PROVISIONAL / HUMAN_PENDING / RELEASE_NO_GO。Gold、实际模型上下文与用户实际答案分别保留。</p><small>Receipt SHA256: "
        + receipt
        + "</small><p>本包范围："
        + html.escape(packet["review_scope"]["kind"])
        + "；已选执行全部计划位置均展示，包括失败；增量包不替代既有完整33题审核。</p><details><summary>已确认 D1–D5 / R1–R5 Owner 决议全文</summary><pre>"
        + html.escape(packet["owner_decisions"])
        + "</pre></details><small>"
        + '</small><nav><a href="review.md">完整 Markdown</a> · <a href="review.json">完整 JSON</a> · <a href="human-decisions.csv">可编辑人工 CSV</a> · <a href="quality-scorecard.md">质量记分卡</a> · <a href="bad-case-attribution.md">因果归属</a> · <a href="native-locators.json">完整共享坐标</a> · <a href="manifest.json">Hash manifest</a></nav><div class="toolbar">'
        + "".join(
            "<label>" + title + '<select id="' + field + '"><option value="">全部</option></select></label>'
            for field, title in [
                ("kind", "任务类型"),
                ("status", "运行状态"),
                ("quality", "AI结论"),
                ("stage", "最早失效阶段"),
            ]
        )
        + '<span id="count"></span></div><p><button id="export">导出审核选择草稿</button><button id="export-csv">导出审核 CSV 草稿</button><label>重新导入 CSV / JSON 草稿<input id="import" type="file" accept=".csv,.json,text/csv,application/json"></label><span id="saved">没有正式 Human 提交</span></p><p>页面选择和导出仅保存独立审核草稿。正式人工评分须经既有 Evaluation Core 导入并保留实际提交来源；不会覆盖 AI、Gold 或 Run。</p>'
        + "".join(cards)
        + '<script id="review-data" type="application/json">'
        + embedded
        + "</script><script>"
        + script
        + "</script></html>"
    )
    (out / "review.html").write_text(content, "utf8")
    members = {p.relative_to(out).as_posix(): byte_sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    manifest = dict(
        revision="human-review-delta-sha256-v3",
        receipt_sha256=receipt,
        planned=len(packet["records"]),
        members=members,
        excluded_self_and_archive=True,
        human_formal_imports=0,
    )
    (out / "manifest.json").write_bytes(canonical(manifest))
    with zipfile.ZipFile(out / "portable.zip", "x", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(out.rglob("*")):
            if path.is_file() and path.name != "portable.zip":
                info = zipfile.ZipInfo(path.relative_to(out).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
                info.external_attr = 0o100644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with path.open("rb") as source, archive.open(info, "w", force_zip64=True) as target:
                    shutil.copyfileobj(source, target, length=1024 * 1024)
    (out / "portable.sha256").write_text(byte_sha(out / "portable.zip") + "  portable.zip\n", "ascii")
    return packet
