import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, message, unwrap } from "./api";
import type { components } from "./generated/api";
import "./evaluation-workspace.css";

type Task = components["schemas"]["TaskView"];

export function EvaluationWorkspace() {
  const query = useQuery({
    queryKey: ["evaluation-workspace"],
    queryFn: async () => unwrap(await api.GET("/v1/evaluation-workspace")),
  });
  const [kind, setKind] = useState("ALL");
  const [status, setStatus] = useState("ALL");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState("e2-normative-must");
  const [tab, setTab] = useState("metrics");
  if (query.isPending)
    return <section className="eval-workspace">正在读取冻结评测投影…</section>;
  if (query.error)
    return (
      <section className="eval-workspace">
        <h1>Evaluation Workspace</h1>
        <p role="alert">{message(query.error)}</p>
        <p>请配置已验证的本地评测投影。</p>
        <button onClick={() => void query.refetch()}>重新读取</button>
      </section>
    );
  const data = query.data;
  const tasks = data.tasks.filter(
    (task) =>
      (kind === "ALL" || task.kind === kind) &&
      (status === "ALL" || task.execution_status === status) &&
      `${task.id} ${task.question} ${task.dimensions.join(" ")}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const task = data.tasks.find((item) => item.id === selected);
  const calibration = data.calibration;
  function choose(item: Task) {
    setSelected(item.id);
    setTab("metrics");
  }
  return (
    <section className="eval-workspace">
      <p className="eyebrow">EVALUATION CORE · v1.0 FREEZE CANDIDATE</p>
      <h1>Evaluation Workspace</h1>
      <p className="muted">
        冻结执行、逐层评分与失败归因。规则结果和语义审核分别记录。
      </p>
      <div className="eval-banner">
        {data.scientific_status} · Human Gold {calibration.human_gold} · Judge{" "}
        {calibration.status} · Benchmark certification PENDING
      </div>
      <div className="eval-stat-grid" aria-label="真实 E2 运行状态">
        <div>
          <strong>{data.real_planned}</strong>
          <span>E2 计划回合 · {data.real_families} 任务族</span>
        </div>
        {Object.entries(data.real_statuses).map(([name, count]) => (
          <div key={name}>
            <strong>{count}</strong>
            <span>{name}</span>
          </div>
        ))}
      </div>
      <div className="eval-summary-grid">
        <article>
          <h2>版本对比</h2>
          {data.comparisons.map((comparison) => (
            <details key={comparison.id}>
              <summary>
                {comparison.id} · {comparison.measured_pairs} 可测配对
              </summary>
              <p>
                完整计划 {comparison.planned} · 共同任务 {comparison.common} ·
                同口径 {comparison.compatible}
              </p>
              <p>
                {comparison.id === "changed-rubric"
                  ? "Rubric / Metric 变化：不可直接比较；需同版重评分。"
                  : "同版离线重评分：相同 E2 执行，无系统优化或质量提升结论。"}
              </p>
              <p>{comparison.reason}</p>
            </details>
          ))}
        </article>
        <article>
          <h2>人工审核与校准</h2>
          <p>
            Human Gold {calibration.human_gold} · Human assessment{" "}
            {calibration.human_assessments} · Judge calls{" "}
            {calibration.judge_calls ?? "MISSING"} · Imported results{" "}
            {calibration.judge_results.length}
          </p>
          <p>
            Precision {calibration.precision ?? "NOT_MEASURED"} · Recall{" "}
            {calibration.recall ?? "NOT_MEASURED"} · F1{" "}
            {calibration.f1 ?? "NOT_MEASURED"} · Critical Miss{" "}
            {calibration.critical_miss_rate ?? "NOT_MEASURED"} · Human Agreement{" "}
            {calibration.human_agreement ?? "NOT_MEASURED"}
          </p>
          <details>
            <summary>候选盲审待办（{calibration.blind_queue.length}）</summary>
            {calibration.blind_queue.map((id) => (
              <button
                key={id}
                className="eval-review-link"
                onClick={() => {
                  setSelected(id);
                  setTab("review");
                }}
              >
                {id}
              </button>
            ))}
          </details>
        </article>
      </div>
      <div className="eval-filters">
        <label>
          任务形态
          <select
            aria-label="任务形态"
            value={kind}
            onChange={(e) => setKind(e.target.value)}
          >
            <option value="ALL">全部</option>
            <option value="RAG">RAG · 真实 E2 / Gold 待审</option>
            <option value="AGENT">Agent · Synthetic 工程控制</option>
          </select>
        </label>
        <label>
          执行状态
          <select
            aria-label="执行状态"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="ALL">全部</option>
            {[...new Set(data.tasks.map((item) => item.execution_status))]
              .sort()
              .map((s) => (
                <option key={s}>{s}</option>
              ))}
          </select>
        </label>
        <label>
          任务 / 能力搜索
          <input
            aria-label="任务搜索"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
      </div>
      <div className="eval-columns">
        <aside aria-label="评测任务">
          <h2>{tasks.length} 个匹配任务</h2>
          <div className="eval-task-list">
            {tasks.map((item) => (
              <button
                className={item.id === selected ? "selected" : ""}
                key={item.id}
                onClick={() => choose(item)}
              >
                <strong>{item.id}</strong>
                <span>
                  {item.execution_status} · {item.evidence_level}
                </span>
                <small>{item.dimensions.join(" / ")}</small>
              </button>
            ))}
          </div>
        </aside>
        <article aria-label="任务详情">
          {task && (
            <>
              <p className="eyebrow">
                {task.kind} · {task.evidence_level}
              </p>
              <h2>{task.id}</h2>
              <p>{task.question}</p>
              <p>
                任务族 {task.family} · {task.difficulty} ·{" "}
                {task.execution_status}
              </p>
              <p>能力：{task.dimensions.join(" / ")}</p>
              <div className="eval-tabs" role="tablist">
                {[
                  ["metrics", "分层指标"],
                  ["trace", "Trace / 失败"],
                  ["evidence", "Evidence"],
                  ["review", "Human Review"],
                  ["versions", "版本身份"],
                ].map(([key, name]) => (
                  <button
                    key={key}
                    role="tab"
                    aria-selected={tab === key}
                    onClick={() => setTab(key)}
                  >
                    {name}
                  </button>
                ))}
              </div>
              <div role="tabpanel">
                {tab === "metrics" && (
                  <>
                    <p>
                      R5 Runtime：{task.elapsed_ms ?? "MISSING"} ms · 历史估算{" "}
                      {task.estimated_cny ?? "MISSING"} CNY · 历史 Provider
                      calls {task.provider_calls ?? "MISSING"} · 本轮调用 0
                    </p>
                    {task.provisional.map((item) => (
                      <p key={item.metric}>
                        PROVISIONAL_AI_REVIEW · {item.metric}: {item.numerator}/
                        {item.denominator} · 不是正式语义评分
                      </p>
                    ))}
                    <p>
                      每项保留单位、分母、状态和方法。没有单一综合分。物理引用有效不代表语义支持。
                    </p>
                    <div className="eval-table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Metric</th>
                            <th>状态 / 方法</th>
                            <th>值</th>
                            <th>分母 / 单位</th>
                          </tr>
                        </thead>
                        <tbody>
                          {task.scores.map((score) => (
                            <tr key={`${score.metric_id}@${score.revision}`}>
                              <td>
                                <small>
                                  {data.metrics.find(
                                    (definition) =>
                                      definition.id === score.metric_id,
                                  )?.layer ?? "MISSING"}
                                </small>
                                <strong>
                                  {score.metric_id}@{score.revision}
                                </strong>
                                <small>{score.reason}</small>
                                <details>
                                  <summary>计算口径</summary>
                                  {data.metrics.find(
                                    (definition) =>
                                      definition.id === score.metric_id,
                                  )?.denominator ?? "MISSING"}
                                </details>
                              </td>
                              <td>
                                {score.status}
                                <small>{score.method}</small>
                              </td>
                              <td>
                                {score.value === null ||
                                score.value === undefined
                                  ? "—"
                                  : score.value.toFixed(4)}
                              </td>
                              <td>
                                {score.denominator ?? "MISSING"}
                                <small>{score.unit}</small>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
                {tab === "trace" && (
                  <>
                    <h3>失败类别</h3>
                    <p>{task.failure_categories.join(" / ") || "无观察记录"}</p>
                    {task.execution_status === "UNKNOWN" &&
                      task.failure_categories.includes(
                        "HISTORY_INTERPRETATION",
                      ) && (
                        <p>
                          KNOWN_RESULT_NOT_ACCEPTED · Interpretation provenance
                          被拒绝；无 Generation / Acceptance，不自动重试。
                        </p>
                      )}
                    {task.trace.map((stage, i) => (
                      <details key={`${stage.stage}-${i}`} open>
                        <summary>
                          {stage.stage} ·{" "}
                          {stage.complete ? "COMPLETE" : "UNKNOWN"} ·{" "}
                          {stage.candidate_count} candidates
                        </summary>
                        <p>
                          必要支持组：
                          {stage.necessary_groups.join(", ") || "无完整支持组"}
                        </p>
                        <p>
                          本阶段丢失：
                          {stage.lost_groups.join(", ") || "无已知丢失组"}
                        </p>
                        <code>{stage.trace_sha256}</code>
                      </details>
                    ))}
                    {!task.trace.length && (
                      <p>
                        实际阶段 Trace 未产生 / 不适用。NOT_RUN 不作为通过。
                      </p>
                    )}
                  </>
                )}
                {tab === "evidence" && (
                  <>
                    <p>
                      只读来源版本与精确范围身份。原文审核使用本地授权审核包。
                    </p>
                    {task.evidence.map((e, i) => (
                      <details key={`${e.sha256}-${i}`} open>
                        <summary>
                          {e.source_id} · {e.source_version}
                        </summary>
                        <p>
                          {e.block_id} [{e.start}:{e.end}]
                        </p>
                        <p>
                          DocumentVersion <code>{e.document_version_id}</code>
                        </p>
                        <code>{e.sha256}</code>
                      </details>
                    ))}
                    {!task.evidence.length && (
                      <p>没有可公开投影的实际 Evidence 记录。</p>
                    )}
                  </>
                )}
                {tab === "review" && (
                  <>
                    <h3>{task.review_status}</h3>
                    <p>
                      Gold：{task.gold_status} · 实际输出：
                      {task.output_available ? "AVAILABLE" : "MISSING"}
                    </p>
                    <p>
                      {task.output_available
                        ? "分别审核原子 Claim 的事实正确、实际 Context Support、Cited-span Support 与必要 Aspect。"
                        : "只能进行 Gold 审核；不能构造真实 Human/Judge 输出评分对。"}
                    </p>
                    <p>
                      独立盲审、分歧与第三人仲裁通过绑定版本的本地 import
                      工作流保存。校准状态 {calibration.status}；认证仍为
                      PENDING。
                    </p>
                  </>
                )}
                {tab === "versions" && (
                  <>
                    {[
                      ["Dataset", data.dataset],
                      ["Task", task.task],
                      ["Gold (current review)", task.gold],
                      ["Gold (score input)", task.score_gold],
                      ["Experiment", data.experiment],
                      ["Execution", task.execution],
                      ["ScoreRevision", task.score_revision],
                      ["Rubric", task.rubric],
                      ["Calibration Protocol", calibration.protocol],
                    ].map(([name, ref]) => (
                      <div key={String(name)}>
                        <h3>{String(name)}</h3>
                        {ref && typeof ref !== "string" ? (
                          <p>
                            {ref.id}@{ref.version}
                            <br />
                            <code>{ref.sha256}</code>
                          </p>
                        ) : (
                          <p>MISSING</p>
                        )}
                      </div>
                    ))}
                    <p>来源关联：{task.source_clusters.join(" / ")}</p>
                    <p>
                      审核导入：
                      {task.review_imports
                        .map(
                          (item) => `${item.id}@${item.version} ${item.sha256}`,
                        )
                        .join(" / ") || "MISSING"}
                    </p>
                  </>
                )}
              </div>
            </>
          )}
        </article>
      </div>
    </section>
  );
}
