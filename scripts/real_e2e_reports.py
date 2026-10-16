"""Read-only descriptive reports from real receipts; no certification or dispatch."""

import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal

from real_e2e_delivery import collect, percentiles
from real_e2e_environment import RUN, load

from citeweave.costs import breakdown
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.settings import ROOT


def report(name, title, paragraphs):
    path = ROOT / "docs" / name
    path.write_text("# " + title + "\n\n" + "\n\n".join(paragraphs) + "\n", "utf8")


def main():
    packet = collect()
    rows = [r["actual"] for r in packet["records"]]
    baseline = [r for r in rows if r["arm"] == "pool20"]
    candidate = [r for r in rows if r["arm"] == "pool60"]
    states = dict(Counter(r["status"] for r in baseline))
    class_states = {
        kind: dict(Counter(r["status"] for r in baseline if r["input"]["execution_class"] == kind))
        for kind in sorted({r["input"]["execution_class"] for r in baseline})
    }
    main_quality = [r for r in baseline if r["input"]["execution_class"] != "SOURCE_VERSION_GOVERNANCE"]
    errors = Counter(
        (r.get("view", {}).get("error_code") if r.get("view") else r.get("turns", [{}])[-1].get("error_code"))
        or r.get("error_class")
        or r.get("reason")
        or "none"
        for r in baseline
        if not r.get("accepted")
    )
    refusals = sum(
        isinstance(r.get("actual_answer"), dict) and r["actual_answer"].get("text") == "证据不足，无法回答。"
        for r in baseline
    )
    root = RUN / "execution-01"
    budget = packet["budget"]
    phases = [p for row in rows for t in row.get("turns", []) for p in t["provider"]]
    agents = [p for row in rows if row.get("view") for p in row["view"]["provider"]]
    terminal = {r["call_id"]: r for r in budget["journal"]}
    usages = [v["usage"] for v in terminal.values() if v.get("usage")]
    known_estimate = Decimal(0)
    all_usage_estimate = Decimal(0)
    estimates_missing = 0
    for v in terminal.values():
        if v.get("usage"):
            all_usage_estimate += Decimal(
                str(breakdown(v["usage"], datetime.fromisoformat(v["at"]))["estimated_yuan"])
            )
        if v["kind"] == "COMPLETED" and v.get("usage"):
            cost = breakdown(v["usage"], datetime.fromisoformat(v["at"]))
            known_estimate += Decimal(str(cost["estimated_yuan"]))
        else:
            estimates_missing += 1
    timings = dict(
        product_runtime=percentiles(
            [t["product_runtime_elapsed_ms"] for r in rows for t in r.get("turns", []) if t["accepted"]]
        ),
        single_pool20_product_runtime=percentiles(
            [
                r["turns"][-1]["product_runtime_elapsed_ms"]
                for r in baseline
                if r["input"]["execution_class"] == "SINGLE_TURN_RETRIEVAL" and r.get("accepted")
            ]
        ),
        logical_outer=percentiles([r["elapsed_ms"] for r in rows if "elapsed_ms" in r]),
        provider=percentiles([p["elapsed_ms"] for p in phases if p["status"] == "COMPLETED"]),
        retrieval=percentiles(
            [
                c["retrieval_elapsed_ms"]
                for r in rows
                for t in r.get("turns", [])
                for c in t["component_traces"]
            ]
        ),
    )
    by_purpose = {
        purpose: percentiles(
            [p["elapsed_ms"] for p in phases if p["purpose"] == purpose and p["status"] == "COMPLETED"]
        )
        for purpose in sorted({p["purpose"] for p in phases})
    }
    dispatched = {r["call_id"]: r for r in budget["journal"] if r["kind"] == "DISPATCHED"}
    admitted = (
        {r["call_id"]: r for r in reservations}
        if (reservations := [r for r in budget["journal"] if r["kind"] == "RESERVED"])
        else {}
    )
    agent_case_ids = {r["arm"] + ":" + r["case_id"] for r in rows if r.get("view")}
    journal_durations = defaultdict(list)
    for cid, dispatched_row in dispatched.items():
        end = terminal[cid]
        if end["kind"] == "COMPLETED":
            group = (
                "judge"
                if admitted[cid]["judge"]
                else "agent"
                if admitted[cid]["task_id"] in agent_case_ids
                else "rag"
            )
            journal_durations[group].append(
                (
                    datetime.fromisoformat(end["at"]) - datetime.fromisoformat(dispatched_row["at"])
                ).total_seconds()
                * 1000
            )
    tool_events = [
        e for row in rows if row.get("view") for e in row["view"]["trace"] if e["kind"] == "tool_result"
    ]
    agent_summary = dict(
        planned=4,
        states=dict(
            Counter(r["status"] for r in baseline if r["input"]["execution_class"] == "AGENT_TOOL_TASK")
        ),
        actual_tools=len(tool_events),
        tool_states=dict(Counter(e["result"]["status"] for e in tool_events)),
        tool_names=dict(Counter(e["result"]["tool"] for e in tool_events)),
        tool_elapsed_ms=percentiles([e["elapsed_ms"] for e in tool_events]),
        task_success_human="NOT_MEASURED",
    )
    resource_rows = [json.loads(s) for s in (RUN / "resource-samples.jsonl").read_text().splitlines()]
    performance = dict(
        timings=timings,
        provider_purposes_ms=by_purpose,
        dispatched_to_completed_journal_ms={k: percentiles(v) for k, v in journal_durations.items()},
        journal_timing_boundary="Includes Provider body consumption, parsing and durable phase finalization; not a pure HTTP stopwatch",
        agent=agent_summary,
        reservations={
            **{k: v for k, v in budget["summary"].items() if k != "states"},
            "terminal_states": dict(Counter(budget["summary"]["states"].values())),
        },
        provider_observations=len(phases),
        agent_provider_phases=len(agents),
        usage_records=len(usages),
        input_tokens=sum(u.get("prompt_tokens", 0) for u in usages),
        output_tokens=sum(u.get("completion_tokens", 0) for u in usages),
        estimated_known_cny=str(known_estimate),
        estimated_reported_usage_all_states_cny=str(all_usage_estimate),
        cost_boundary="Completed-state estimate excludes unresolved Judge; all-reported-usage estimate includes its reported tokens without resolving UNKNOWN or releasing its reservation",
        unresolved_or_missing_cost_records=estimates_missing,
        actual_bill="UNAVAILABLE",
        ram_max_percent=max(r["memory"]["percent"] for r in resource_rows),
        cpu_max_percent=max(r["cpu_percent"] for r in resource_rows),
        sampling_n=len(resource_rows),
        production_slo=False,
    )
    (RUN / "latency-cost-summary.json").write_bytes(canonical(performance))
    judge_counts = dict(Counter(r["judge"]["status"] if r["judge"] else "NOT_RUN" for r in packet["records"]))
    dimension = defaultdict(Counter)
    ai_counts = dict(
        Counter(
            (r["ai_review"] or {}).get("verdict", "UNASSESSED")
            for r in packet["records"]
            if r["actual"]["arm"] == "pool20"
        )
    )
    for r in packet["records"]:
        if r["actual"]["arm"] == "pool20":
            for name, counts in r["provisional_judge_summary"].get("dimensions", {}).items():
                dimension[name].update(counts)
    dims = {k: dict(v) for k, v in dimension.items()}
    losses = [
        dict(
            case_id=r["actual"]["case_id"],
            arm=r["actual"]["arm"],
            execution=r["actual"]["status"],
            exact_pack=r["derivative_pack_coverage"],
            strict_pack=r["strict_pack_coverage"],
            ai=r["ai_review"],
            judge=r["provisional_judge_summary"],
        )
        for r in packet["records"]
    ]
    (RUN / "retrieval-answer-attribution.json").write_bytes(canonical(losses))
    pairs = []
    by = {(r["arm"], r["case_id"]): r for r in rows}
    for after in candidate:
        before = by["pool20", after["case_id"]]
        bodies = []
        for row in (before, after):
            p = next(
                (p for t in row.get("turns", []) for p in t["provider"] if p["purpose"] == "generation"), None
            )
            wire = root / row["arm"] / row["case_id"] / ("request-" + p["call_id"] + ".json") if p else None
            body = load(wire) if wire else None
            if body:
                body["messages"][1]["content"] = body["messages"][1]["content"].split("\n", 1)[0]
            bodies.append(body)
        comparable = all(bodies) and bodies[0] == bodies[1]
        records = {
            r["actual"]["arm"]: r for r in packet["records"] if r["actual"]["case_id"] == after["case_id"]
        }
        before_pack = records["pool20"]["derivative_pack_coverage"]
        after_pack = records["pool60"]["derivative_pack_coverage"]
        pair_latency = {}
        for row in (before, after):
            pair_latency[row["arm"]] = dict(
                generation_ms=[
                    p["elapsed_ms"]
                    for t in row.get("turns", [])
                    for p in t["provider"]
                    if p["purpose"] == "generation"
                ],
                retrieval_ms=[
                    c["retrieval_elapsed_ms"] for t in row.get("turns", []) for c in t["component_traces"]
                ],
                product_runtime_ms=[t["product_runtime_elapsed_ms"] for t in row.get("turns", [])],
                interpretation_reused=row["arm"] == "pool60",
            )
        pairs.append(
            dict(
                case_id=after["case_id"],
                before=before["status"],
                after=after["status"],
                identical_nonpack_generator_request=bool(comparable),
                before_answer=before.get("actual_answer"),
                after_answer=after.get("actual_answer"),
                before_pack=before_pack,
                after_pack=after_pack,
                added_pack_evidence=sorted(
                    set(after_pack.get("actual_evidence_ids", []))
                    - set(before_pack.get("actual_evidence_ids", []))
                ),
                removed_pack_evidence=sorted(
                    set(before_pack.get("actual_evidence_ids", []))
                    - set(after_pack.get("actual_evidence_ids", []))
                ),
                stage_latency=pair_latency,
                total_e2e_latency_comparison="NOT_COMPARABLE_INTERPRETATION_REUSED",
            )
        )
    (RUN / "controlled-pair-summary.json").write_bytes(canonical(pairs))
    state = dict(
        status="REAL_E2E_PILOT_EXECUTED / HUMAN_SCORING_PENDING / SCIENTIFIC_QUALITY_PENDING",
        baseline_planned=33,
        baseline_states=states,
        baseline_exact_evidence_insufficient=refusals,
        baseline_failure_errors=dict(errors),
        baseline_classes=class_states,
        main_quality_planned=32,
        main_quality_states=dict(Counter(r["status"] for r in main_quality)),
        main_task_success_execution_upper_bound=sum(r.get("accepted", False) for r in main_quality) / 32,
        main_quality_necessary_aspects=93,
        governance_planned=1,
        governance_necessary_aspects=3,
        candidate_planned=8,
        candidate_states=dict(Counter(r["status"] for r in candidate)),
        human_labels=0,
        paid_stop="Judge geometry-v2 llm_output_length UNKNOWN; unresolved-outcome guard, no automatic restart or resend",
        transport_terminal=dict(Counter(budget["summary"]["states"].values())),
        independent_test=0,
        judge_states=judge_counts,
        ai_provisional=ai_counts,
        judge_dimensions=dims,
        performance=performance,
        release_recommendation="NO-GO_FOR_FORMAL_QUALITY_RELEASE",
        review=".runtime/evaluation/real-e2e-20261016/review-02/review.html",
    )
    (ROOT / "docs/REAL_E2E_QUALITY_STATE.json").write_bytes(canonical(state))
    (ROOT / "docs/END_TO_END_TASK_MATRIX.json").write_bytes(
        canonical(
            dict(
                revision="end-to-end-task-matrix-v1",
                rows=[
                    dict(
                        case_id=r["case_id"],
                        arm=r["arm"],
                        execution_class=r["input"]["execution_class"],
                        status=r["status"],
                        accepted=r.get("accepted", False),
                        reason=r.get("reason"),
                        error_class=r.get("error_class"),
                        human="HUMAN_PENDING",
                        judge=next(
                            (
                                x["judge"]["status"] if x["judge"] else "NOT_RUN"
                                for x in packet["records"]
                                if x["actual"] == r
                            ),
                            "NOT_RUN",
                        ),
                    )
                    for r in rows
                ],
            )
        )
    )
    common = "所有语义结果均为暴露 Development 上的 AI_PROPOSED/PROVISIONAL；Human0、独立Test0。不得将 Accepted、精确引用或 Judge 评分当作正式质量批准。原始材料与五格式审核包仅在忽略目录保留，无发布授权。"
    report(
        "REAL_E2E_QUALITY_REPORT.md",
        "Real E2E quality pilot — 2026-10-16",
        [
            f"正式人工确认正确题数、完整题数及关键结论支持率：NOT_MEASURED（Human0/33）。实际基线状态：`{json.dumps(states)}`，计划33题；候选计划8题。开发级 AI 预审：`{json.dumps(ai_counts)}`，不能升级为正式成绩。",
            common,
            f"{sum(r.get('accepted', False) for r in baseline)}/33 Accepted是协议结果而非质量分数。基线精确固定证据不足回答{refusals}题；实际非接受错误计数：`{json.dumps(dict(errors))}`。Agent的两项generic tool_scope_denied经只读无Provider诊断重现为agent_context_serialization_bound；原状态不改。",
            f"主质量32题/93必要方面与来源治理1题/3方面独立保留。按执行类别状态：`{json.dumps(class_states)}`。正式Correctness、Completeness、Necessary Aspect Coverage、Evidence/Citation Semantic Support、Abstention Correctness均NOT_MEASURED；下面Judge计数仅为实际已评分输出的开发诊断，不能填补缺失任务/方面。",
            f"Judge完整分母：`{json.dumps(judge_counts)}`。基线实际分维度标签计数：\n\n```json\n{json.dumps(dims, indent=2)}\n```",
            "真实链路复用现有上传/原生Parser、隔离PG READY/PUBLISHED、Qdrant、本地E5/BGE、Conversation/AgentService、DeepSeek、引用接受和FastAPI读回。每项实际请求、响应、Pack、工具与失败都保留。未接受结果没有填入理想答案。",
            "摄取调用现有run_ingestion执行函数；本轮没有启动Redis/Celery broker-worker投递旅程。真实Provider/PG/API/React读回与已有单元、真实PG集成检查分别记录，不能据此认证未运行的队列恢复链路。",
            "MQTT独立评分侧版本只排除10范围内45个精确绑定的页边行号。原Gold与PDF未改；严格与派生支持覆盖均保留。其物理映射成功不是语义支持或Human审批。",
            "入口：`.runtime/evaluation/real-e2e-20261016/review-02/review.html`，同目录完整Markdown、JSON、hash manifest、portable ZIP及空白Human表。逐题原始运行见 `execution-01/<arm>/<case>/`。",
            "工程门禁与失败、资源清理分别见HANDOFF和本轮原始收据。历史数据库恢复仍PARTIALLY_VERIFIED。",
            "收据核验：81条SSE流均观察到DONE，原始已收字节hash与规范化文本一致；12条Agent原始JSON/决策/Observation链身份核验PASS。Provider在SSE DONE结束消费，HTTP迭代器EOF未观察到，不能称完整HTTP传输字节证明；未保留认证头或Provider错误body。",
        ],
    )
    report(
        "JUDGE_CALIBRATION_REPORT.md",
        "Judge diagnostic and calibration boundary",
        [
            f"实际Judge分母：`{json.dumps(judge_counts)}`；预算上限30请求，Owner上限44。沿用版本化predicate-v4与当前Core Rubric，原输入、raw输出、schema/plan绑定及INVALID均保存。",
            "Human标签0，实际配对0；AGREEMENT_NOT_MEASURED / CALIBRATION_INSUFFICIENT。Precision/Recall/F1、漏判率和正式准确率均不可计算。模型别名不能当作不可变模型快照。",
            "原始12项输入BLOCKED均未发送；独立v2只从实际excerpts省略boxes坐标，保留全部原文/版本/偏移及prompt_json，逐项可恢复等式验证。沿用原grant、账本、费用和截止时间，未重置任何额度。首个v2评分输出4096 Token触顶，INVALID且传输UNKNOWN；立即停止，其他11项仍BLOCKED。原始3个INVALID未重跑。",
            "有效评分集中在固定证据不足回答，不能据此评价其余实质答案。Judge有将source_reference和actual context混用的诊断风险；人审需逐项核对context_support/refusal_correctness，不能把Gold页面当作模型已见内容。",
            "每个必要方面、条件、角色、规范强度须逐项人审。特别检查上下文不足时遗漏条件却被Judge判PASS的历史风险。Judge分段为完整非空输出行，可能一行含多个事实；这是开发诊断局限，不能称完全原子主张标注。",
            "人工导入须绑定相同输出/证据/segmentation/rubric和实际reviewer声明，复用Core现有import_human与paired_calibration/calibration_statistics。空表不构成真实标签。",
        ],
    )
    report(
        "RETRIEVAL_TO_ANSWER_ATTRIBUTION.md",
        "Retrieval to actual answer attribution",
        [
            "逐题实际Pack的精确AND/OR覆盖和实际答案诊断已保存于忽略目录 `retrieval-answer-attribution.json`，包括严格Gold与页边标签派生两种口径。",
            "解释契约失败、模型最终输出错误、Pack缺必要方面和引用语义问题分别记录。未进入检索的任务不能归因于检索召回。Pack精确范围覆盖不足只能支持缺失位置诊断，不能独自证明最终语义错误。",
            "PTO实际基线回答算出应用数据85ms，并明确无法给出Initial/Handshake及首次PTO后果；这是真实部分回答。结合当前实际Pack与逐项Gold审核后才能判断缺失条件来自上游还是模型忽略。",
            "实际范围归因：PTO calculation、Initial key timing、MQTT replenish在初始BM25/Dense union已覆盖，在pool20 RRF pool被截掉；pool60分别恢复进入Pack，并出现对应实际答案增加。PTO loss/live-spaces初始union仍未完整覆盖，候选也没有答出。MQTT reconnect由Pack物理扩展新增。",
            "HTTP/3控制流first/second及RTT sample/minimum在初始union已覆盖但未进入pool20 RRF pool；随后实际答案出现错误码替代或自相矛盾/遗漏。另一方面cache-auth-stale的permission/stale两方面两组Pack均完整覆盖，模型仍固定拒答，说明上游缺证不能解释全部答案问题。上述为精确跨度与实际输出的开发级对应，不能代替逐项语义人审或统计因果。",
            common,
            "| Arm / case | Execution | Exact Pack aspects | Missing aspect IDs | AI provisional |\n|---|---|---:|---|---|\n"
            + "\n".join(
                f"| {r['actual']['arm']} / {r['actual']['case_id']} | {r['actual']['status']} | {len(r['derivative_pack_coverage'].get('satisfied_aspects', []))}/{r['derivative_pack_coverage'].get('required_aspect_count', 'NA')} | {','.join(r['derivative_pack_coverage'].get('missing_aspects', [])) or r['derivative_pack_coverage']['status']} | {(r['ai_review'] or {}).get('verdict', 'UNASSESSED')} |"
                for r in packet["records"]
            ),
            "以上为精确AND/OR完整范围覆盖，不能把0解释为无相关正文，也不能把全覆盖解释为结论语义正确。初始BM25/Dense union、RRF pool、BGE、Pack及generation-context各阶段的实际范围与缺失方面均保留在同批JSON。Blocked前缀上下文不冒充未执行目标的上下文；Agent单独依实际Observation分析。",
        ],
    )
    report(
        "CONTROLLED_E2E_COMPARISON.md",
        "Controlled pool20/pool60 E2E comparison",
        [
            f"预注册候选8题，实际状态：`{json.dumps(dict(Counter(r['status'] for r in candidate)))}`。精确相同非Pack生成请求的配对数：{sum(p['identical_nonpack_generator_request'] for p in pairs)}/8。未运行、基线未接受或意图不可复用均保留。",
            "候选通过已有reviewed_interpretation seam复用基线实际验证单轮意图；原问题、scope、Corpus/版本、模型、Prompt和生成参数必须相同。只变pool20→60；实际消息核验失败的配对不可作同口径质量比较。",
            "延迟边界：候选省去一次解释调用，因此两组产品Runtime总时长不具有完整E2E可比性，不声称端到端加速。逐对分别保留实际检索和生成耗时；这是严格意图复用下的检索→真实答案比较。",
            "逐对完整答案/状态与消息可比性见忽略目录 `controlled-pair-summary.json`。Human0，因此无正式人工质量收益；单次随机生成也不支持因果或统计胜出。候选仍default-off，未推广。",
            "5个实际可比单轮：必要方面精确Pack覆盖合计4/14→8/14，无方面覆盖回退。PTO新增60ms但仍PARTIAL；key-discard从错误/缺失触发条件变为暂定PASS；MQTT从拒答变为实质回答但按冻结Gold仍PARTIAL（QoS>0禁止项未显式回答）；H3 0-RTT与cache-auth仍拒答。3项预注册NOT_RUN未替换。",
            "建议KEEP_CANDIDATE / DEFAULT_OFF，理由仅为这5对的可复核证据与3项实际内容改善，继续有限验证，不构成默认启用依据。配对检索中位数1172→2273ms，生成中位数1432→2765ms（各n5）；单次串行样本，完整E2E因意图复用不可比。",
            common,
        ],
    )
    report(
        "E2E_LATENCY_COST_REPORT.md",
        "E2E latency, cost and resources",
        [
            "串行本机描述性结果，非并发容量认证或生产SLO。旧919ms为检索，不是完整答案。产品Runtime计时排除后续评测追踪导出；逻辑外层包含binding核验、收据写入及API读回。",
            "```json\n" + json.dumps(performance, ensure_ascii=False, indent=2) + "\n```",
            "当前官方价目在运行前重新核验；全部保守预留按高峰cache miss输入2/输出8 CNY每百万Token。实际账单UNAVAILABLE，estimate不等于账单。失败/UNKNOWN已占预留不退还为新额度，未使用额度不增加任务。",
            "固定运行前价目依据：[DeepSeek官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)，运行时HTML与hash保留；模型返回别名deepseek-flash，不是不可变后端模型快照。数据库/Worker队列等待未独立测量，不能以直接执行函数冒充队列SLO。",
            "GPU原始序列、RAM/CPU采样见 `resource-samples.jsonl`。未测冷启动/高并发，采样最大值不是全时段连续监控证明。",
        ],
    )
    report(
        "V030_RELEASE_QUALITY_DECISION.md",
        "v0.3.0 release quality decision",
        [
            "建议：NO-GO_FOR_FORMAL_QUALITY_RELEASE。已有真实调用与答案证据，但缺少新版实际Human评分、充分校准Judge和独立Test，不能证明预冻结80%完整任务、85%方面、90%支持/边界目标。",
            f"基线实际状态 `{json.dumps(states)}`。具体错误与缺失逐题保留，不能剔除难例后计算成功率。正式Release/Tag/Push/Merge均未授权、未执行。",
            f"执行必要条件给出的完整成功上限：{sum(r.get('accepted', False) for r in main_quality)}/32={sum(r.get('accepted', False) for r in main_quality) / 32:.1%}。未接受最终结果的主质量任务不能记完整成功；该上限已低于80%目标，且尚未扣除已接受答案中的语义错误/遗漏。这是上限证明，不是Human质量评分。",
            "最多可继续本地Development诊断或受限演示，明确标示质量待审；pool60、Agent及未开放运行能力继续default-off。不得称独立质量认证或RELEASE_READY。",
            "下一轮前三类优先事项：实际Interpreter格式/意图契约拒绝；检索Pack缺必要条件与正文跨度；Agent/最终回答协议与语义完成。按真实Bad Case进行有限修复，保持原失败冻结。",
            "正式发布最少缺证：Owner源文与必要方面批准；实际答案逐项Human评价与高严重性裁定；未曝光来源的独立Test保管/执行；修复后的有限新任务验证及完整工程/资源门禁。",
            "下一轮不开展普遍BM25/Dense失衡调参：当前已观察到RRF截断及初始union缺失两类不同问题。只对冻结Bad Case做有限归因，先确认语义Gold，再验证初始召回缺失的准确条件。独立Test由独立保管者从完整曝光清单之外选择新的协议子主题/来源家族和固定版本，覆盖角色、强度、跨章依赖、纠正、拒答及Agent收敛；先核查授权/曝光身份，不读取或重用当前受保护Test内容。",
        ],
    )
    report(
        "V040_START_READINESS.md",
        "v0.4.0 start readiness",
        [
            "范围移交，未实现：真实多轮生成SSE、token增量渲染、运行阶段与断线恢复、React组件边界、长会话性能、Markdown及必要公式渲染。",
            "启动前明确原子Acceptance边界：未验证流式草稿不能显示为最终答案；断线只读回已有Run，保持scope、版本、fence及Provider预算语义。",
            "v0.3.0语义阻断与必要人审优先，未来交互功能不改变本轮NO-GO判断。v0.5.0移交AgentOps/规模化验证。没有证据支持无限扩展RRF、Embedding、Reranker或QueryRewrite研究。",
        ],
    )
    print("REPORTS_WRITTEN", states, judge_counts)


if __name__ == "__main__":
    main()
