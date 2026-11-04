import { useId, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, message, unwrap } from "./api";
import type { components } from "./generated/api";
import { QualityAnswer } from "./quality-answer";
import "./quality-workspace.css";

type Quality = NonNullable<
  components["schemas"]["WorkspaceSnapshot"]["quality"]
>;
type Batch = Quality["batches"][number];
type Task = Batch["tasks"][number];

const tabs = [
  ["answer", "真实答案 / 必要方面"],
  ["evidence", "质量 Evidence"],
  ["trace", "质量 Trace / 最早失败"],
  ["inputs", "实际输入 / Context"],
  ["identity", "评分身份 / Human"],
] as const;

function count(batch: Batch, status: string) {
  return batch.task_counts[status] ?? 0;
}

function scope(batch: Batch) {
  return batch.scope === "FULL_COHORT"
    ? "完整 Development / Regression 批次"
    : "局部实验 · 不并入完整批次";
}

function taskTitle(caseId: string) {
  const subjects: [RegExp, string][] = [
    [/goaway/, "HTTP/3 · GOAWAY 与重试"],
    [/persistent-congestion/, "QUIC · 持续拥塞"],
    [/pto/, "QUIC · PTO 与探测"],
    [/effective-mss/, "TCP · 有效 MSS"],
    [/version-source-identity/, "RFC · 版本与引用身份"],
    [/connect/, "HTTP/3 · CONNECT 连接语义"],
    [/ldpc/, "3GPP · LDPC 分块与公式"],
    [/polar/, "3GPP · Polar 编码规则"],
    [/ran1/, "RAN1 · 来源与共识状态"],
    [/cache/, "HTTP Cache · 缓存条件"],
    [/mqtt/, "MQTT · 消息交付与配额"],
    [/0rtt/, "QUIC / HTTP/3 · 0-RTT"],
    [/path-validation/, "QUIC · 路径验证"],
    [/rtt/, "QUIC · RTT 采样"],
    [/stream/, "流顺序与状态"],
    [/settings/, "HTTP/3 · SETTINGS"],
  ];
  return (
    subjects.find(([pattern]) => pattern.test(caseId))?.[1] ??
    caseId.replace(/^cw-(primary|transfer)-/, "").replaceAll("-", " ")
  );
}

function signed(value: number | null | undefined) {
  return value == null ? "MISSING" : value > 0 ? `+${value}` : String(value);
}

const comparisonReasons: Record<string, string> = {
  necessary_aspect_pass_regressed:
    "必要方面 PASS 退化，完整答案净增不能抵消必要规则的遗漏。",
  legal_terminal_regressed: "合法终态减少，执行稳定性退化。",
  previous_pass_tasks_lost_require_protection_review:
    "既有 PASS 丢失，需要保护性回归审核。",
  human_review_and_independent_test_pending:
    "真实 Human 评审及独立 Test 尚未完成。",
  configuration_changed_or_missing_no_isolated_code_causality:
    "运行配置不同或缺失，不能将结果变化归因为单一代码修改。",
  partial_experiment_cannot_replace_full_cohort:
    "局部实验不能替代完整批次，也不拼入完整批次分母。",
  explicit_matched_partial_instances_observation_only:
    "仅观察逐一绑定的局部实例变化；不构成完整批次可比性或晋级资格。",
  serious_error_assessment_missing: "缺少统一的严重错误裁定。",
  claim_support_not_comparable: "Claim Support 口径尚不可比较。",
  serious_errors_not_completely_assessed:
    "严重错误尚未完成统一裁定，缺失不记为零。",
  serious_errors_increased: "已评估的严重错误增加。",
  claim_support_not_comparably_assessed:
    "Claim Support 尚无同口径评估，不计算可比较的支持率。",
  no_complete_task_pass_net_gain: "完整任务 PASS 没有净收益。",
  necessary_aspect_denominator_changed:
    "必要方面分母变化，不能直接计算方面净收益。",
  planned_task_membership_changed: "计划任务身份变化，不作同题批次比较。",
  score_version_missing_or_changed: "评分版本缺失或发生变化，需要先统一口径。",
  model_identity_missing_or_changed: "模型身份缺失或发生变化，不能直接比较。",
  gold_identity_missing_or_changed:
    "Gold 身份缺失或发生变化，需要按同版重新评分。",
  dataset_identity_missing_or_changed:
    "数据集身份缺失或发生变化，不能直接比较。",
};

function BatchSummary({ batch }: { batch: Batch }) {
  // This identity is the explicitly frozen RFC governance task in the release
  // contract. It is displayed separately; archived cohort totals never change.
  const governance =
    batch.scope === "FULL_COHORT" && batch.planned === 33
      ? batch.tasks.find(
          (task) => task.case_id === "cw-primary-tcp-version-source-identity",
        )
      : undefined;
  const main = governance
    ? batch.tasks.filter((task) => task.id !== governance.id)
    : [];
  return (
    <article className="quality-batch-card" aria-label={`${batch.id} 批次摘要`}>
      <h3>{batch.id}</h3>
      <span className="quality-origin">
        {batch.assessment_origin} · {scope(batch)}
      </span>
      <p className="quality-scope">{scope(batch)}</p>
      {governance && (
        <p>
          发布合同口径：RFC 主任务{" "}
          {main.filter((task) => task.verdict === "PASS").length}/32 完整 PASS ·
          单列治理题 {governance.verdict}。下方保留原始33题归档分母。
        </p>
      )}
      <dl className="quality-counts">
        <div>
          <dt>完整答案 PASS</dt>
          <dd>
            {governance
              ? main.filter((item) => item.verdict === "PASS").length
              : count(batch, "PASS")}
            /{governance ? main.length : batch.planned}
          </dd>
        </div>
        <div>
          <dt>必要方面 PASS{governance ? " · 原归档口径" : ""}</dt>
          <dd>
            {batch.aspect_counts.PASS ?? 0}/{batch.aspect_denominator}
          </dd>
        </div>
        <div>
          <dt>Final 交付{governance ? " · 原归档口径" : ""}</dt>
          <dd>
            {batch.final_answers}/{batch.planned}
          </dd>
        </div>
        <div>
          <dt>正式 Claim Support</dt>
          <dd className="metric-unknown">
            {batch.claim_support.comparable
              ? "查看审核明细"
              : "未认证 / UNMEASURED"}
          </dd>
        </div>
        <div>
          <dt>AI 标记严重错误 · 未统一 Human 裁定</dt>
          <dd
            className={
              batch.serious_error_count == null ? "metric-unknown" : ""
            }
          >
            {batch.serious_error_count ?? "MISSING"}
          </dd>
        </div>
        <div>
          <dt>发布判定</dt>
          <dd className="metric-unknown">{batch.release}</dd>
        </div>
      </dl>
      <p className="quality-assurance">
        Human {batch.human_status} · Independent Test {batch.independent_test}
      </p>
      <details className="quality-archive-details">
        <summary>查看归档口径与评估明细</summary>
        <p>
          原归档完整 PASS {count(batch, "PASS")}/{batch.planned} · 合法终态{" "}
          {batch.legal_terminals}/{batch.planned} · PARTIAL{" "}
          {count(batch, "PARTIAL")} · FAIL {count(batch, "FAIL")} · UNSURE{" "}
          {count(batch, "UNSURE")} · 缺失评估 {batch.missing_assessments}
        </p>
        <p>
          实际最终答案 {batch.final_answers}/{batch.planned} ·
          未完成项保留在分母
        </p>
        <p>
          必要方面：
          {Object.entries(batch.aspect_counts)
            .map(([name, value]) => `${name} ${value}`)
            .join(" · ")}
        </p>
        <p>
          AI 已标记严重错误：{batch.serious_error_count ?? "MISSING"} · 未统一
          Human 裁定
        </p>
        <p>
          Human {batch.human_status} · Judge {batch.judge_status} · Test{" "}
          {batch.independent_test}
        </p>
        <p>Claim Support：{batch.claim_support.scope}</p>
        <p>
          {Object.entries(batch.claim_support.counts ?? {})
            .map(([name, value]) => `${name} ${value}`)
            .join(" · ") || "MISSING"}
          {" · 分母 "}
          {batch.claim_support.denominator ?? "MISSING"}
          {" · 不具备可比较的正式语义支持率"}
        </p>
      </details>
      <p className="quality-release">Release {batch.release}</p>
    </article>
  );
}

export function QualityWorkspace({ data }: { data: Quality }) {
  const initialComparison = data.comparisons.at(-1);
  const materialId = useId();
  const [batchId, setBatchId] = useState(
    initialComparison?.baseline_id ?? data.batches[0]?.id ?? "",
  );
  const [taskId, setTaskId] = useState("");
  const [comparisonId, setComparisonId] = useState(
    initialComparison?.id ?? "",
  );
  const [verdict, setVerdict] = useState("ALL");
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<(typeof tabs)[number][0]>("answer");
  const batch =
    data.batches.find((item) => item.id === batchId) ?? data.batches[0];
  const task =
    batch?.tasks.find((item) => item.id === taskId) ?? batch?.tasks[0];
  const comparison =
    data.comparisons.find((item) => item.id === comparisonId) ??
    data.comparisons[0];
  const baseline = data.batches.find(
    (item) => item.id === comparison?.baseline_id,
  );
  const candidate = data.batches.find(
    (item) => item.id === comparison?.candidate_id,
  );
  const detail = useQuery({
    queryKey: [
      "evaluation-quality-task",
      batch?.id,
      task?.id,
      task?.detail.sha256,
    ],
    enabled: Boolean(batch && task),
    queryFn: async () =>
      unwrap(
        await api.GET(
          "/v1/evaluation-workspace/quality-batches/{batch_id}/tasks/{task_id}",
          {
            params: { path: { batch_id: batch!.id, task_id: task!.id } },
          },
        ),
      ),
  });
  const observations = useQuery({
    queryKey: [
      "quality-stage-observations",
      batch?.id,
      task?.id,
      task?.detail.sha256,
    ],
    enabled: Boolean(batch && task && tab === "trace"),
    queryFn: async () =>
      unwrap(
        await api.GET(
          "/v1/evaluation-workspace/quality-batches/{batch_id}/tasks/{task_id}/stage-observations",
          { params: { path: { batch_id: batch!.id, task_id: task!.id } } },
        ),
      ),
    retry: false,
  });
  const filtered =
    batch?.tasks.filter(
      (item) =>
        (verdict === "ALL" || item.verdict === verdict) &&
        `${item.id} ${item.case_id} ${taskTitle(item.case_id)}`
          .toLowerCase()
          .includes(search.toLowerCase()),
    ) ?? [];

  function choose(selectedBatch: Batch, selectedTask: Task) {
    setBatchId(selectedBatch.id);
    setTaskId(selectedTask.id);
    setTab("answer");
    setVerdict("ALL");
    setSearch("");
  }

  function caseLinks(caseId: string) {
    const pair = comparison?.matched_tasks?.find(
      (item) =>
        task?.case_id === caseId &&
        ((batch?.id === baseline?.id && task.id === item.baseline_task_id) ||
          (batch?.id === candidate?.id && task.id === item.candidate_task_id)),
    );
    if (pair) return matchedLinks(pair);
    return [baseline, candidate].map((member) => {
      const item = member?.tasks.find((row) => row.case_id === caseId);
      return member && item ? (
        <button key={member.id} onClick={() => choose(member, item)}>
          {member.id} · {item.verdict} · {caseId}
        </button>
      ) : null;
    });
  }

  const matchedPairs =
    comparison?.task_pass_delta != null ? (comparison.matched_tasks ?? []) : [];
  const gainedPairs = matchedPairs.filter(
    (pair) =>
      baseline?.tasks.find((item) => item.id === pair.baseline_task_id)
        ?.verdict !== "PASS" &&
      candidate?.tasks.find((item) => item.id === pair.candidate_task_id)
        ?.verdict === "PASS",
  );
  const lostPairs = matchedPairs.filter(
    (pair) =>
      baseline?.tasks.find((item) => item.id === pair.baseline_task_id)
        ?.verdict === "PASS" &&
      candidate?.tasks.find((item) => item.id === pair.candidate_task_id)
        ?.verdict !== "PASS",
  );

  function matchedLinks(pair: components["schemas"]["QualityTaskPair"]) {
    return [
      { member: baseline, id: pair.baseline_task_id },
      { member: candidate, id: pair.candidate_task_id },
    ].map(({ member, id }) => {
      const item = member?.tasks.find((row) => row.id === id);
      return member && item ? (
        <button key={member.id + id} onClick={() => choose(member, item)}>
          {member.id} · 实例 {item.instance ?? item.id} · {item.verdict} ·{" "}
          {item.case_id}
        </button>
      ) : null;
    });
  }

  if (!batch) return <p>未导入真实质量批次；没有构造评测结果。</p>;

  return (
    <section className="quality-workspace" aria-label="真实质量闭环">
      <header>
        <p className="eyebrow">SAVED PRODUCT RUNS · DEVELOPMENT / REGRESSION</p>
        <h2>真实答案质量与候选对比</h2>
        <p>
          原始 Run 与历史评分只读。AI_PROVISIONAL 为非盲开发预审；单例 Owner
          决定单独显示，未补全 Human 或独立 Test。
        </p>
      </header>
      <div className="quality-filters">
        <label>
          质量评测批次
          <select
            aria-label="质量评测批次"
            value={batch.id}
            onChange={(event) => {
              setBatchId(event.target.value);
              setTaskId("");
              setVerdict("ALL");
              setSearch("");
              setTab("answer");
            }}
          >
            {data.batches.map((item) => (
              <option key={item.id} value={item.id}>
                {item.id} · {scope(item)}
              </option>
            ))}
          </select>
        </label>
        <label>
          保存的候选对比
          <select
            aria-label="保存的候选对比"
            value={comparison?.id ?? ""}
            onChange={(event) => setComparisonId(event.target.value)}
          >
            {data.comparisons.map((item) => (
              <option key={item.id} value={item.id}>
                {item.baseline_id} vs {item.candidate_id}
              </option>
            ))}
          </select>
        </label>
      </div>
      <BatchSummary batch={batch} />
      {comparison && (
        <details className="quality-comparison-disclosure">
          <summary>
            版本变化与同题对比 · {comparison.baseline_id} →{" "}
            {comparison.candidate_id}
          </summary>
          <article className="quality-comparison" aria-label="质量候选对比">
            <h3>
              {comparison.baseline_id} vs {comparison.candidate_id}
            </h3>
            <p>
              {comparison.comparison_kind} · 完整批次可比{" "}
              {String(comparison.comparable)} · 因果可比{" "}
              {String(comparison.causal_comparable)}
            </p>
            <div className="quality-comparison-cards">
              {baseline && <BatchSummary batch={baseline} />}
              {candidate && <BatchSummary batch={candidate} />}
            </div>
            <p>
              原始归档分母的变化（治理题保留在原归档中）：完整 PASS 变化{" "}
              {signed(comparison.task_pass_delta)} · 必要方面 PASS 变化{" "}
              {signed(comparison.aspect_pass_delta)} · 合法终态变化{" "}
              {signed(comparison.legal_terminal_delta)}
            </p>
            <p className="quality-decision">晋级决定：{comparison.decision}</p>
            {comparison.decision === "REJECTED" && (
              <p>本次拒绝晋级，保留 {comparison.baseline_id} 基线。</p>
            )}
            <ul>
              {comparison.reasons.map((reason, index) => (
                <li key={index}>
                  {comparisonReasons[reason] ?? reason}
                  <small className="quality-reason-code">
                    {comparisonReasons[reason] ? reason : ""}
                  </small>
                </li>
              ))}
            </ul>
            <div className="quality-delta-grid">
              <section aria-label="新增 PASS 任务">
                <h4>新增 PASS（{comparison.new_pass.length}）</h4>
                {matchedPairs.length
                  ? gainedPairs.map((pair) => (
                      <div
                        className="quality-case-links"
                        key={pair.baseline_task_id}
                      >
                        {matchedLinks(pair)}
                      </div>
                    ))
                  : comparison.new_pass.map((id) => (
                      <div className="quality-case-links" key={id}>
                        {caseLinks(id)}
                      </div>
                    ))}
                {!comparison.new_pass.length && <p>无已记录新增 PASS。</p>}
              </section>
              <section aria-label="失去 PASS 任务">
                <h4>失去 PASS（{comparison.lost_pass.length}）</h4>
                {matchedPairs.length
                  ? lostPairs.map((pair) => (
                      <div
                        className="quality-case-links"
                        key={pair.baseline_task_id}
                      >
                        {matchedLinks(pair)}
                      </div>
                    ))
                  : comparison.lost_pass.map((id) => (
                      <div className="quality-case-links" key={id}>
                        {caseLinks(id)}
                      </div>
                    ))}
                {!comparison.lost_pass.length && <p>无已记录失去 PASS。</p>}
              </section>
            </div>
          </article>
        </details>
      )}
      <div className="quality-filters">
        <label>
          完整任务判定
          <select
            aria-label="完整任务判定"
            value={verdict}
            onChange={(event) => setVerdict(event.target.value)}
          >
            {["ALL", "PASS", "PARTIAL", "FAIL", "UNSURE", "NOT_ASSESSED"].map(
              (value) => (
                <option key={value} value={value}>
                  {value === "ALL" ? "全部判定" : value}
                </option>
              ),
            )}
          </select>
        </label>
        <label>
          质量任务搜索
          <input
            aria-label="质量任务搜索"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索任务主题或身份"
          />
        </label>
      </div>
      <div className="quality-columns">
        <aside aria-label="质量任务列表">
          <h3>
            {batch.id} · {filtered.length}/{batch.planned} 项
          </h3>
          <div className="quality-task-list">
            {filtered.map((item) => (
              <button
                key={item.id}
                className={task?.id === item.id ? "selected" : ""}
                onClick={() => choose(batch, item)}
              >
                <strong>{taskTitle(item.case_id)}</strong>
                <small className="quality-case-identity">{item.case_id}</small>
                {item.instance && <small>实例 {item.instance}</small>}
                <span>
                  {item.verdict} · {item.runtime_status}
                </span>
                <small>合法终态 {item.legal_terminal ? "YES" : "NO"}</small>
              </button>
            ))}
          </div>
          {!filtered.length && <p>当前筛选无任务；完整批次分母不变。</p>}
        </aside>
        <article aria-label="质量任务详情">
          {task && (
            <>
              <p className="eyebrow">
                {batch.id} · {task.instance ? `实例 ${task.instance} · ` : ""}
                {task.verdict} · {task.runtime_status}
              </p>
              <h3>{task.case_id}</h3>
            </>
          )}
          {detail.isPending && <p>正在读取绑定的真实答案与 Trace…</p>}
          {detail.error && (
            <p role="alert">
              {message(detail.error)}；没有用其他 Run 的内容替代。
            </p>
          )}
          {detail.data && (
            <>
              <p>{detail.data.question}</p>
              <div
                className="quality-tabs"
                role="tablist"
                aria-label="质量任务材料"
              >
                {tabs.map(([key, label]) => (
                  <button
                    key={key}
                    role="tab"
                    id={`${materialId}-${key}`}
                    aria-controls={materialId}
                    tabIndex={tab === key ? 0 : -1}
                    aria-selected={tab === key}
                    onClick={() => setTab(key)}
                    onKeyDown={event => {
                      const position = tabs.findIndex(([item]) => item === key);
                      const next = event.key === "ArrowRight" ? (position + 1) % tabs.length : event.key === "ArrowLeft" ? (position + tabs.length - 1) % tabs.length : event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : -1;
                      if(next < 0) return;
                      event.preventDefault(); setTab(tabs[next][0]);
                      document.getElementById(`${materialId}-${tabs[next][0]}`)?.focus();
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div id={materialId} role="tabpanel" aria-labelledby={`${materialId}-${tab}`}>
                {tab === "answer" && (
                  <>
                    <h4>实际最终答案</h4>
                    <QualityAnswer
                      detailKey={`${batch.id}/${task?.id}/${task?.detail.sha256}`}
                      answer={detail.data.actual_answer}
                      evidence={detail.data.evidence}
                    />
                    <h4>必要方面</h4>
                    {detail.data.aspects.map((aspect) => (
                      <section className="quality-aspect" key={aspect.id}>
                        <p>
                          <strong>
                            {aspect.id} · {aspect.status}
                          </strong>
                        </p>
                        <p>{aspect.text}</p>
                        <p>{aspect.reason}</p>
                      </section>
                    ))}
                    {!detail.data.aspects.length && (
                      <p>必要方面评估 MISSING。</p>
                    )}
                    <p>{detail.data.reason}</p>
                    {task && (
                      <div
                        className="quality-case-links"
                        aria-label="同题两版实际答案"
                      >
                        {caseLinks(task.case_id)}
                      </div>
                    )}
                  </>
                )}
                {tab === "evidence" && (
                  <>
                    <p>
                      实际 Generation Context /
                      引用材料保留不可变版本和精确范围；引用有效不代表语义支持。
                    </p>
                    {detail.data.evidence.map((item, index) => (
                      <details
                        key={`${item.label}-${item.evidence_id}-${index}`}
                        open
                      >
                        <summary>
                          {item.label} ·{" "}
                          {item.filename ?? item.source_version ?? "MISSING"}
                        </summary>
                        <p>
                          Evidence <code>{item.evidence_id}</code>
                        </p>
                        <p>
                          DocumentVersion{" "}
                          <code>{item.document_version_id}</code> · Source{" "}
                          {item.source_version ?? "MISSING"}
                        </p>
                        <p>
                          {item.block_id} [{item.start}:{item.end}]
                        </p>
                        <pre>{item.quote}</pre>
                        <code>{item.sha256}</code>
                      </details>
                    ))}
                    {!detail.data.evidence.length && (
                      <p>没有可用的实际 Evidence；保留缺失。</p>
                    )}
                  </>
                )}
                {tab === "trace" && (
                  <>
                    <h4>历史归因记录（AI 暂定，非人工认证）</h4>
                    <p>
                      {detail.data.earliest_failure ??
                        "MISSING · 未形成逐阶段责任判定"}
                    </p>
                    <p>{detail.data.reason}</p>
                    {observations.data &&
                      observations.data.batch_id === batch.id &&
                      observations.data.task_id === task?.id && (
                        <section aria-label="实际阶段观察">
                          <h4>实际 Trace 中可直接核对的状态</h4>
                          <p>
                            最终答案：
                            {observations.data.has_final_answer ? "有" : "无"} ·
                            取得原子：
                            {observations.data.observed_atom_count ??
                              "UNKNOWN"}{" "}
                            · 最终可见：
                            {observations.data.final_visible_atom_count ??
                              "UNKNOWN"}{" "}
                            · 已取得但未保留：
                            {observations.data.observed_not_retained_count ??
                              "UNKNOWN"}
                          </p>
                          <p>
                            这些是实际工具与工作集观察；是否缺少必要规则、模型是否误解及语义错误责任仍需对照原文判定。
                          </p>
                          <p>
                            复核草稿与已交付正文：
                            {observations.data
                              .review_draft_matches_actual_final == null
                              ? "UNKNOWN"
                              : observations.data
                                    .review_draft_matches_actual_final
                                ? "相同"
                                : "不同（不能仅凭变化判断对错）"}
                          </p>
                        </section>
                      )}
                    {observations.error && (
                      <p>阶段观察不可用，保留原始 Trace 供核对。</p>
                    )}
                    {detail.data.trace.map((stage, index) => (
                      <details key={`${stage.stage}-${index}`}>
                        <summary>{stage.stage}</summary>
                        <pre>{stage.payload_json}</pre>
                        <code>{stage.sha256}</code>
                      </details>
                    ))}
                    {!detail.data.trace.length && (
                      <p>关键 Trace MISSING；没有补造工具或检索轨迹。</p>
                    )}
                  </>
                )}
                {tab === "inputs" && (
                  <>
                    <h4>实际产品输入</h4>
                    <pre>{detail.data.actual_input_json}</pre>
                    <h4>实际 Generation Context</h4>
                    <pre>{detail.data.actual_context_json}</pre>
                    <h4>实际历史</h4>
                    <pre>{detail.data.history_json}</pre>
                  </>
                )}
                {tab === "identity" && (
                  <>
                    <p>
                      Human {batch.human_status} · Judge {batch.judge_status} ·
                      独立 Test {batch.independent_test} · Release{" "}
                      {batch.release}
                    </p>
                    <dl className="quality-identities">
                      <dt>评分版本</dt>
                      <dd>{batch.score_version ?? "MISSING"}</dd>
                      <dt>源码</dt>
                      <dd>{batch.source_heads.join(" / ") || "MISSING"}</dd>
                      <dt>模型</dt>
                      <dd>{batch.model_identity ?? "MISSING"}</dd>
                      <dt>运行配置</dt>
                      <dd>{batch.configuration_identity ?? "MISSING"}</dd>
                      <dt>Gold</dt>
                      <dd>{batch.gold_identity ?? "MISSING"}</dd>
                      <dt>Dataset</dt>
                      <dd>{batch.dataset_identity ?? "MISSING"}</dd>
                      <dt>原始评估</dt>
                      <dd>
                        {batch.assessment.id}@{batch.assessment.version} ·{" "}
                        {batch.assessment.sha256}
                      </dd>
                      <dt>当前详情</dt>
                      <dd>
                        {task?.detail.id}@{task?.detail.version} ·{" "}
                        {task?.detail.sha256}
                      </dd>
                      <dt>Core ScoreRevision</dt>
                      <dd>
                        {detail.data.core_score
                          ? `${detail.data.core_score.id}@${detail.data.core_score.version} · ${detail.data.core_score.sha256}`
                          : "MISSING"}
                      </dd>
                    </dl>
                    <h4>Evaluation Core 评分向量</h4>
                    <p>
                      规则计分与人工语义计分分别保留；Human MISSING
                      不提升为正式答案认证。
                    </p>
                    <div className="eval-table-wrap">
                      <table aria-label="Core 评分向量">
                        <thead>
                          <tr>
                            <th>Metric / Revision</th>
                            <th>状态</th>
                            <th>值</th>
                            <th>分母</th>
                            <th>方法</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(detail.data.core_scores ?? []).map((score) => (
                            <tr key={`${score.metric_id}@${score.revision}`}>
                              <td>
                                {score.metric_id}@{score.revision}
                                <small>{score.reason}</small>
                              </td>
                              <td>{score.status}</td>
                              <td>{score.value ?? "MISSING"}</td>
                              <td>{score.denominator ?? "MISSING"}</td>
                              <td>{score.method}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    {!detail.data.core_scores?.length && (
                      <p>Core 评分向量 MISSING。</p>
                    )}
                    <h4>单例 Owner 决定 · 与原 AI 评分分开保存</h4>
                    <pre>
                      {detail.data.owner_decisions_json ??
                        "无本任务实际 Owner 决定；Human PENDING"}
                    </pre>
                  </>
                )}
              </div>
              <h4>评估限制与缺失</h4>
              <ul>
                {detail.data.limitations.map((limitation, index) => (
                  <li key={index}>{limitation}</li>
                ))}
              </ul>
            </>
          )}
        </article>
      </div>
    </section>
  );
}
