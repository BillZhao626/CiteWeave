"""Offline Owner decision closure. No service startup, Provider or Human import.

Writes exclusively to a new ignored local directory. Existing source artifacts
are read-only, hash-bound, and rechecked after generation. Failed attempts remain.
"""

import argparse
import copy
import difflib
import hashlib
import json
import socket
import subprocess
from collections import Counter
from pathlib import Path

from citeweave.evaluation.foundation.contracts import Rubric, digest
from citeweave.evaluation.foundation.dataset_preparation import validate_preparation
from citeweave.evaluation.foundation.hybrid import JudgeIdentity, JudgeProviderAdapter, ReviewPlan
from citeweave.evaluation.foundation.judge_partition import bind_batch_output
from citeweave.settings import ROOT

HISTORY = ROOT / ".runtime/evaluation/quality-repair-20261016"
DATA = ROOT / ".runtime/evaluation/recovery-20261015/precision-20261016/v6-r2/PRIMARY_DOMAIN_DATASET_VNEXT"
PILOT = ROOT / ".runtime/evaluation/real-e2e-20261016/execution-01"
OWNER = ROOT / "docs/OWNER_E2E_DECISIONS_20261017.md"
DECISIONS = {
    "D1": "h3-content-length-exception",
    "D2": "h3-control-stream",
    "D3": "quic-reset-directions",
    "D4": "mqtt-qos2-transaction-boundary",
    "D5": "mqtt-receive-quota",
    "R1": "h3-0rtt-settings",
    "R2": "cache-qualified-no-cache",
    "R3": "h3-control-stream",
    "R4": "quic-persistent-congestion",
    "R5": "mqtt-qos2-transaction-boundary",
}
RULES = {
    "D1": "Separate HEAD main correctness and additional assertions; severity needs evidence review.",
    "D2": "Apply R3's two-rule boundary; unique precedence is not required.",
    "D3": "GOLD_QUESTION_MISMATCH; sender-v2 NOT_RUN; never score original with sender Gold.",
    "D4": "Original FAILED immutable; latest R5 development PASS is a different execution.",
    "D5": "QoS>0 prohibition not independently required; cited support still pending.",
    "R1": "Task FAIL despite correct rule subsets because core conclusion contradicts body.",
    "R2": "Task PARTIAL; implementation limitation remains mandatory; qualified rule not overridden.",
    "R3": "Accurate applicable first-frame and DATA rules can pass first aspect; other aspects separate.",
    "R4": "Main conditional calculation PASS using user threshold; extra general attribution separate.",
    "R5": "Latest actual QoS2 Agent development semantic PASS; no formal Gold approval.",
}


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, sort_keys=True, indent=2)
        f.write("\n")


def json_lines(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").splitlines(True)


def text_of(row):
    answer = row["actual_answer"]
    return answer["text"] if isinstance(answer, dict) else answer


def execution_ref(row):
    answer = row["actual_answer"]
    identity = (
        answer.get("answer", {}).get("run_id") if isinstance(answer, dict) else row.get("view", {}).get("id")
    )
    return dict(
        case_id=row["case_id"],
        arm=row["arm"],
        runtime_id=identity,
        runtime_identity_status="BOUND" if identity else "MISSING_IN_FROZEN_ROW",
        runtime_status=row["status"],
        accepted=row["accepted"],
        row_sha256=digest(row),
        answer_sha256=hashlib.sha256(text_of(row).encode()).hexdigest() if text_of(row) is not None else None,
    )


def candidate_dataset(original, previous):
    raw = copy.deepcopy(original)
    raw.update(
        id="cw-owner-ten-semantic-closure",
        version="owner-decisions-candidate-3",
        source_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    )
    originals = {c["objective"]: c for c in original["cases"]}
    prior = {c["objective"]: c for c in previous["cases"]}
    raw["cases"] = []
    for objective in dict.fromkeys(DECISIONS.values()):
        old = prior.get(objective, originals[objective])
        c = copy.deepcopy(old)
        c.update(
            version="owner-decisions-candidate-3",
            previous_case=dict(id=old["task"]["id"], version=old["version"], sha256=digest(old)),
            revision_reason="Owner D1-D5/R1-R5; separate POST_HOC_RESCORING; Human approval pending",
        )
        c["gold"].update(
            version="owner-decisions-gold-candidate-3", status="PROVISIONAL", review_receipt=None
        )
        if objective == "h3-control-stream":
            c["aspects"][0]["description"] = (
                "分别说明非SETTINGS首帧的H3_MISSING_SETTINGS与控制流DATA的H3_FRAME_UNEXPECTED，"
                "均为连接错误；准确说明两规则适用条件即可通过首帧方面，不虚构唯一优先级。其余方面独立评价。"
            )
            c["aspects"][0]["required_groups"] = list(
                dict.fromkeys(c["aspects"][0]["required_groups"] + ["owner-control-data-rule"])
            )
            c["review_risks"] = [x for x in c["review_risks"] if "待Human裁定" not in x] + [
                "D2/R3评分边界已确认；正式Human Gold审批未完成。"
            ]
        if objective == "h3-0rtt-settings":
            c["forbidden_claims"].append("核心结论与正文条件推导相矛盾；有效引用不豁免任务级FAIL。")
        if objective == "cache-qualified-no-cache":
            c["forbidden_claims"].append("省略实际实现限制，或用一般规则无条件覆盖带字段名no-cache特殊规则。")
        if objective == "quic-persistent-congestion":
            c["aspects"][0]["description"] = (
                "使用题给阈值3计算(40+max(20,1)+25)*3=255ms；300ms超过门限。"
                "无需另证3为通用规范常量；若额外作一般参数归因，另行评价引用支持及实际误导程度。"
            )
        c["review_risks"].append("Owner案例决议不等于全部Gold/答案/Judge正式Human认证。")
        c["gold"]["reference"] = " ".join(a["description"] for a in c["aspects"])
        c["gold"]["evidence_refs"] = [digest(g) for g in c["groups"]]
        raw["cases"].append(c)
    data, validation = validate_preparation(raw)
    return data.model_dump(mode="json"), validation


def source_ranges(data, case):
    materials = {m["source"]["id"]: m for m in data["materials"]}
    results = []
    for group in case["groups"]:
        for alternative in group["alternatives"]:
            for span in alternative:
                material = materials[span["source_id"]]
                block = next(b for b in material["blocks"] if b["id"] == span["block_id"])
                quote = block["text"][span["start_offset"] : span["end_offset"]]
                if hashlib.sha256(quote.encode()).hexdigest() != span["quote_sha256"]:
                    raise ValueError("closure_fixed_quote_hash_mismatch")
                results.append(dict(group_id=group["group_id"], span=span, exact_quote=quote))
    return results


def replay_judge(out):
    root = HISTORY / "execution-02"
    summary = load(root / "judge-summary.json")
    rows = []
    for case in summary:
        for batch in case["batches"]:
            if batch["status"] == "NOT_RUN":
                continue
            plan = ReviewPlan.model_validate(load(root / ("plan-" + batch["id"] + ".json")))
            receipt = load(root / ("provider-result-" + batch["call_id"] + ".json"))
            saved = batch["result"]
            identity = JudgeIdentity.model_validate(saved["judge"])
            from citeweave.evaluation.foundation.contracts import ArtifactRef

            result = JudgeProviderAdapter(identity).grade(
                plan, receipt["text"], accounting=ArtifactRef.model_validate(saved["accounting"])
            )
            if result.model_dump(mode="json") != saved:
                raise ValueError("closure_judge_replay_changed_historical_result")
            blind = load(root / ("blind-" + batch["id"] + ".json"))
            constrained = bind_batch_output(plan, blind)
            rows.append(
                dict(
                    batch_id=batch["id"],
                    historical_status=saved["status"],
                    replay_status=result.status,
                    plan_sha256=digest(plan),
                    raw_response_sha256=receipt["response_sha256"],
                    constrained_request_sha256=digest(constrained),
                    new_template_provider_status="NOT_SENT",
                )
            )
    counts = dict(Counter(r["replay_status"] for r in rows))
    if counts != {"SCORED": 24, "INVALID": 36}:
        raise ValueError("closure_judge_replay_denominator_mismatch")
    report = dict(
        status="EXACT_OFFLINE_REPLAY_VERIFIED_REAL_TEMPLATE_STABILITY_UNVERIFIED",
        counts=counts,
        actual_calls=0,
        human_pairs=0,
        F1=None,
        rows=rows,
        historical_results_unchanged=True,
        calibration="NOT_MEASURED",
    )
    write(out / "judge-replay.json", report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    base = (ROOT / ".runtime/evaluation/semantic-closure-20261017").resolve()
    if not out.is_relative_to(base) or out == base:
        raise ValueError("new_ignored_semantic_closure_child_required")
    out.mkdir(parents=True, exist_ok=False)
    inputs = [
        DATA / "dataset.json",
        DATA / "core-development/rubric.json",
        OWNER,
        HISTORY / "owner-decisions-v2/candidate-dataset.json",
        HISTORY / "owner-decisions-v2/decisions.json",
        HISTORY / "execution-03/task-matrix.json",
        PILOT / "task-matrix.json",
    ]
    # Explicit historical roots only; no private audits, credentials or protected Test.
    frozen = {
        p.relative_to(ROOT).as_posix(): sha(p)
        for folder in (
            HISTORY / "owner-decisions-v2",
            HISTORY / "execution-01",
            HISTORY / "execution-02",
            HISTORY / "execution-03",
            HISTORY / "execution-04",
            HISTORY / "review-07",
        )
        for p in folder.rglob("*")
        if p.is_file()
    }
    frozen.update({p.relative_to(ROOT).as_posix(): sha(p) for p in inputs})
    write(out / "preservation-before.json", frozen)
    original = load(inputs[0])
    previous = load(inputs[3])
    data, validation = candidate_dataset(original, previous)
    write(out / "candidate-dataset.json", data)
    write(
        out / "candidate-dataset.admission.json",
        dict(
            custody="DEVELOPMENT_EXPOSED",
            dataset_filename="candidate-dataset.json",
            sha256=sha(out / "candidate-dataset.json"),
        ),
    )
    write(out / "candidate-validation.json", validation)
    rubric_old = load(inputs[1])
    rubric_new = copy.deepcopy(rubric_old)
    rubric_new["version"] = "semantic-closure-owner-3"
    rubric_new["critical_errors"].append("core_conclusion_contradicts_supported_body")
    rubric_new["review_policy"] += (
        "\nOwner D1-D5/R1-R5: preserve correct aspect credit despite contradictory task FAIL. "
        "Separate main answer and volunteered assertions with actual severity review. "
        "Use supplied hypothetical parameters conditionally; examples do not establish general constants. "
        "Report both applicable rules without inventing precedence. Qualified implementation limits remain required. "
        "Original direction mismatch cannot be scored with a revised sender task. "
        "Execution success never implies semantic PASS. Reassessment is POST_HOC_RESCORING; Human approval pending."
    )
    Rubric.model_validate(rubric_new)
    write(out / "rubric.json", rubric_new)
    original_cases = {c["objective"]: c for c in original["cases"]}
    candidate_cases = {c["objective"]: c for c in data["cases"]}
    old_decisions = {r["decision"]: r for r in load(inputs[4])["receipts"]}
    latest = {r["case_id"]: r for r in load(inputs[5])}
    baseline = {r["case_id"]: r for r in load(inputs[6]) if r["arm"] == "pool20"}
    decisions = []
    for decision, objective in DECISIONS.items():
        old, candidate = original_cases[objective], candidate_cases[objective]
        row = latest[old["task"]["id"]]
        if row["input"]["model_input"]["question"] != old["task"]["question"]:
            raise ValueError("closure_actual_question_identity_mismatch")
        original_row = (
            old_decisions[decision]["original_execution"]
            if decision.startswith("D")
            else baseline[old["task"]["id"]]
        )
        entry = dict(
            decision=decision,
            rule=RULES[decision],
            version="owner-ten-decisions-3",
            owner_source=dict(
                path=OWNER.relative_to(ROOT).as_posix(),
                sha256=sha(OWNER),
                kind="OWNER_MESSAGE_IMPLEMENTATION_TRANSCRIPTION_NOT_HUMAN_APPROVAL",
            ),
            original_case=dict(id=old["task"]["id"], version=old["version"], sha256=digest(old)),
            candidate_case=dict(
                id=candidate["task"]["id"], version=candidate["version"], sha256=digest(candidate)
            ),
            original_gold=old["gold"],
            candidate_gold=candidate["gold"],
            rubric_sha256=digest(rubric_new),
            original_execution=execution_ref(original_row),
            latest_execution=execution_ref(row),
            evaluation_version="owner-semantic-posthoc-1",
            evaluation_kind="POST_HOC_RESCORING",
            source_ranges=source_ranges(data, candidate),
            formal_human_gold_approval=None,
            formal_human_answer_score=None,
            latest_actual_record=row,
            candidate_task_matches_actual=(candidate["task"] == old["task"]),
            candidate_execution="NOT_RUN",
            owner_task_verdict=None,
        )
        if decision == "D3":
            entry["semantic_status"] = "GOLD_QUESTION_MISMATCH"
        if decision in {"R1", "R2", "R5"}:
            entry["owner_task_verdict"] = {"R1": "FAIL", "R2": "PARTIAL", "R5": "DEVELOPMENT_PASS"}[decision]
        if decision == "R1":
            entry["aspect_notes"] = dict(
                provenance="AI_POST_HOC_REVIEW_NOT_FORMAL_HUMAN_SCORE",
                stored="Body correctly states stored/default and new settings rules [E5][E6].",
                incompatible="Body correctly states forbidden incompatible reduction and H3_SETTINGS_ERROR [E14]-[E18].",
                layers="Body rejects ignoring HTTP conflict; opening/closing deny the supported conclusion.",
            )
        if decision == "R2":
            entry["aspect_notes"] = dict(
                provenance="AI_POST_HOC_REVIEW_NOT_FORMAL_HUMAN_SCORE",
                qualified="Addressed; actual cited support remains independently assessable.",
                bare="Addressed; subsequent unconditional general-rule application is a separate defect.",
                implementation="Missing; answer asserts supplied evidence lacks implementation disclosure.",
            )
        if decision == "R3":
            entry.update(
                first_aspect="PASS_UNDER_OWNER_CONFIRMED_BOUNDARY", overall_task="NOT_ADJUDICATED_BY_R3"
            )
        if decision == "R4":
            entry.update(
                main_task="PASS_UNDER_OWNER_CONFIRMED_PREMISES",
                overall_task="PENDING_SUPPLEMENTAL_SEVERITY",
                supplemental_attribution="E40 general-constant attribution needs separate support/severity review",
            )
        if decision in {"D1", "D3", "D5", "R3", "R4"}:
            entry["evidence_followup"] = dict(
                provenance="AI_FIXED_SOURCE_REVIEW_NOT_NEW_OWNER_ADJUDICATION",
                finding={
                    "D1": "Latest separates HEAD no-content and normal malformed-response rules. No explicit arbitrary-length unconditional legality claim observed; supplemental assertions still require separate review.",
                    "D3": "Original received STOP_SENDING and revised sent STOP_SENDING are distinct tasks; sender Gold cannot adjudicate original direction. Sender remains NOT_RUN.",
                    "D5": "E2-E4 support zero-quota QoS0/control handling; E6-E8 list PUBACK/PUBCOMP and error PUBREC replenishment; E14-E15 support reconnect reset. Latest still withholds a clear successful-PUBREC result despite these rules. No automatic task PASS.",
                    "R3": "Actual states first-frame H3_MISSING_SETTINGS [E5][E6] and control-DATA H3_FRAME_UNEXPECTED [E23][E24][E25], and separately second/close/credit. R3 authorizes first aspect; no Owner whole-task adjudication inferred.",
                    "R4": "Actual E40 quotes kPersistentCongestionThreshold = 3 on physical page22 in a worked example. That citation alone does not prove a universal parameter. User supplied3; main255ms/300ms calculation separately correct under R4. Misleading severity pending.",
                }[decision],
                formal_human_assessment=None,
            )
            if decision == "R4":
                material = next(m for m in data["materials"] if m["source"]["id"] == "primary-rfc9002")
                block = next(b for b in material["blocks"] if b["page"] == 22)
                entry["evidence_followup"]["fixed_example_context"] = dict(
                    source=material["source"],
                    block=block,
                    text_sha256=hashlib.sha256(block["text"].encode()).hexdigest(),
                    role="FIXED_REFERENCE_SOURCE_NOT_FULL_ACTUAL_CONTEXT",
                )
        decisions.append(entry)
    write(
        out / "decisions.json",
        dict(
            revision="owner-ten-decisions-3",
            status="OWNER_CASE_DECISIONS_CONFIRMED",
            formal_human_gold_approval="PENDING",
            receipts=decisions,
        ),
    )
    diff = []
    for objective, candidate in candidate_cases.items():
        before = next(
            (c for c in previous["cases"] if c["objective"] == objective), original_cases[objective]
        )
        diff.extend(
            difflib.unified_diff(
                json_lines(before),
                json_lines(candidate),
                fromfile=objective + "/previous",
                tofile=objective + "/candidate-3",
            )
        )
    diff.extend(
        difflib.unified_diff(
            json_lines(rubric_old),
            json_lines(rubric_new),
            fromfile="rubric/previous",
            tofile="rubric/semantic-closure-owner-3",
        )
    )
    rendered_diff = "".join(diff)
    if sum(line.startswith("--- ") for line in rendered_diff.splitlines()) != len(candidate_cases) + 1:
        raise ValueError("closure_diff_file_boundaries_invalid")
    (out / "gold-rubric.diff").write_text(rendered_diff, encoding="utf-8")
    final = copy.deepcopy(original)
    final.update(
        id="cw-semantic-closure-fixed33",
        version="semantic-closure-fixed33-1",
        source_commit=data["source_commit"],
    )
    # Seven revised original identities; new D3 sender is excluded from fixed33.
    same_task = {c["task"]["id"]: c for c in data["cases"] if c["task"]["id"] in latest}
    final["cases"] = [same_task.get(c["task"]["id"], c) for c in original["cases"]]
    fixed, _ = validate_preparation(final)
    write(out / "final-fixed33-dataset.json", fixed.model_dump(mode="json"))
    source_files = {
        p.relative_to(ROOT).as_posix(): sha(p)
        for folder in (ROOT / "src", ROOT / "prompts", ROOT / "scripts", ROOT / "tests")
        for p in folder.rglob("*")
        if p.is_file() and p.suffix in {".py", ".txt"}
    }
    source_files.update(
        {
            name: sha(ROOT / name)
            for name in (
                "pyproject.toml",
                "uv.lock",
                "contracts/openapi.json",
                "apps/web/package.json",
                "apps/web/pnpm-lock.yaml",
            )
        }
    )
    historical_manifest = load(HISTORY / "execution-03/manifest.json")
    write(
        out / "final-validation-plan.json",
        dict(
            revision="semantic-closure-fixed33-plan-1",
            status="BLOCKED_NEW_INDEPENDENT_PAID_AUTHORITY_REQUIRED",
            model="deepseek-flash",
            interpreter="relevance-v6_ALL_FRESH_NO_INTENT_REUSE",
            answer_prompt="answer-semantic-closure-v1",
            agent_tools="SemanticClosureTools",
            agent_prompt="agent-semantic-closure-v1",
            agent_limits=dict(
                max_decisions=4, max_tools=6, conservative_input_bytes=32000, output_tokens=2048
            ),
            arm_configuration=dict(pool=60, paragraph_completion=True, paragraph_budget_order=True),
            refusal_protocol="exact-v1",
            immutable_source_bindings=historical_manifest["bindings"],
            judge_template="EXACT_PLAN_METRIC_UNIT_SCHEMA_NOT_LIVE_VALIDATED",
            citation_presentation="observed-groups-v1_WITH_REQUIRED_AUDIT_SINK",
            source_files=source_files,
            source_base_commit=data["source_commit"],
            source_identity_policy="BASE_COMMIT_PLUS_EXACT_WORKTREE_BYTE_HASHES_NOT_A_CLEAN_COMMIT_CLAIM",
            candidate_dataset_sha256=sha(out / "final-fixed33-dataset.json"),
            rubric_sha256=sha(out / "rubric.json"),
            actual_provider_calls=0,
            old_authority_reused=False,
            fresh_grant=None,
            full33_actual_execution="NOT_RUN",
            retrieval_policy="Previous fixed recovery candidate only; no ranking search or default activation",
            historical_source_manifest_sha256=sha(HISTORY / "execution-03/manifest.json"),
            scope="Development only; not independent Test; no formal Human import or publication",
            planned=[
                dict(
                    case_id=c["task"]["id"],
                    task_sha256=digest(c["task"]),
                    gold_sha256=digest(c["gold"]),
                    status="NOT_RUN",
                    semantic_status="GOLD_QUESTION_MISMATCH"
                    if c["objective"] == "quic-reset-directions"
                    else "NOT_SCORED",
                )
                for c in final["cases"]
            ],
            additional_sender_task=dict(
                case_id="cw-primary-quic-reset-directions-sender-v2", status="NOT_RUN", included_in_33=False
            ),
        ),
    )
    replay_judge(out)
    md = [
        "# Ten Owner decisions — independent post-hoc development version\n",
        "No formal Human import, Provider call, revised runtime state or composite33 score.\n",
    ]
    for r in decisions:
        md += [
            f"\n## {r['decision']} — {r['latest_execution']['case_id']}\n",
            f"{r['rule']}\n\nEvaluation: {r['evaluation_version']} / POST_HOC_RESCORING.\n",
            f"\nLatest actual execution identity:\n```json\n{json.dumps(r['latest_execution'], indent=2)}\n```\n",
            "\nExact latest answer (not Gold):\n\n",
            text_of(r["latest_actual_record"]),
            "\n",
            "\nFull actual inputs/context/tool traces are retained verbatim in `decisions.json`'s latest_actual_record.\n",
            f"\nCandidate Gold: `{digest(r['candidate_gold'])}`; source ranges and exact fixed quotes in `decisions.json`.\n",
        ]
    (out / "decisions.md").write_text("".join(md), encoding="utf-8")
    changed = [name for name, expected in frozen.items() if sha(ROOT / name) != expected]
    write(out / "preservation-after.json", dict(files=len(frozen), changed=changed, passed=not changed))
    if changed:
        raise ValueError("closure_historical_bytes_changed")
    members = {p.name: sha(p) for p in out.iterdir() if p.is_file()}
    write(out / "manifest.json", dict(revision="semantic-closure-local-1", members=members))
    print(f"TEN_DECISIONS / EIGHT_CANDIDATES / FIXED33_NOT_RUN / JUDGE_REPLAY24_36 / PRESERVED{len(frozen)}")


if __name__ == "__main__":

    def forbid_network(*args, **kwargs):
        raise RuntimeError("semantic_closure_is_strictly_offline")

    socket.socket.connect = forbid_network
    socket.socket.connect_ex = forbid_network
    main()
