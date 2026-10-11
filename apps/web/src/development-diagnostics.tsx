import type { components } from "./generated/api";

type Diagnostic = components["schemas"]["DevelopmentDiagnosticView"];

export function DevelopmentDiagnostics({
  data,
  download,
}: {
  data: Diagnostic;
  download: (name: string, value: unknown) => void;
}) {
  const units = new Map<
    string,
    NonNullable<Diagnostic["ai_review"]>["labels"]
  >();
  for (const label of data.ai_review?.labels ?? []) {
    const rows = units.get(label.item_id) ?? [];
    rows.push(label);
    units.set(label.item_id, rows);
  }
  return (
    <section aria-label="Development diagnostics">
      <h3>Development Diagnostic · certification PENDING</h3>
      <p>
        源码 <code>{data.source_commit}</code> · {data.repair_candidate}
      </p>
      <p>
        配置 <code>{data.configuration.sha256}</code>
      </p>
      <p>
        实际产品结果 {data.result_kind ?? "MISSING"} · SCOPED_ABSTENTION{" "}
        {String(data.scoped_abstention)}
      </p>
      <h4>错误、根因与回归</h4>
      {data.root_causes.map((item) => (
        <p key={item}>{item}</p>
      ))}
      {data.regressions.map((item) => (
        <p key={item.sha256}>
          {item.id} · <code>{item.sha256}</code>
        </p>
      ))}
      <h4>实际上下文预算</h4>
      {data.context_budget.map((row, i) => (
        <pre key={i}>{JSON.stringify(row, null, 2)}</pre>
      ))}
      {!data.context_budget.length && <p>未产生预算观察；不推断通过。</p>}
      {data.blank_human_form_json && (
        <button
          onClick={() =>
            download(
              "development-human-form.json",
              JSON.parse(data.blank_human_form_json!),
            )
          }
        >
          下载绑定的空白 Human 表
        </button>
      )}
      {data.ai_review && (
        <details open>
          <summary>AI_PROVISIONAL_REVIEW · 非正式评分</summary>
          <p>
            审核计划 <code>{data.ai_review.plan.sha256}</code>
          </p>
          {[...units].map(([id, labels]) => (
            <details key={id}>
              <summary>
                {id} ·{" "}
                {labels
                  .map((label) => `${label.metric}: ${label.verdict}`)
                  .join(" / ")}
              </summary>
              {labels.map((label) => (
                <p key={label.metric}>
                  <strong>
                    {label.metric}: {label.verdict}
                  </strong>{" "}
                  · {label.rationale} · {label.evidence_ids.join(", ")}
                </p>
              ))}
            </details>
          ))}
          {data.ai_review.limitations.map((item) => (
            <p key={item}>{item}</p>
          ))}
          <button
            onClick={() =>
              download("development-ai-provisional.json", data.ai_review)
            }
          >
            下载 AI 暂定审核
          </button>
        </details>
      )}
      {data.judge && (
        <details open>
          <summary>
            探索性 Judge · UNCALIBRATED · {data.judge.result.status}
          </summary>
          <p>Human labels 0 · Precision / Recall / F1 NOT_MEASURED</p>
          <p>
            Transport {data.judge.transport} ·{" "}
            {data.judge.actual_models.join(", ")}
          </p>
          <p>
            输入 {data.judge.input_tokens ?? "MISSING"} / 输出{" "}
            {data.judge.output_tokens ?? "MISSING"} tokens · 估算{" "}
            {data.judge.estimated_cny ?? "MISSING"} CNY · 预留{" "}
            {data.judge.reserved_cny} CNY · 账单 UNAVAILABLE
          </p>
          <p>
            Judge plan <code>{data.judge.plan.sha256}</code>
          </p>
          <p>{data.judge.result.reason}</p>
          <details>
            <summary>原始 StructuredGrade 输出</summary>
            <pre>{data.judge.raw_output}</pre>
          </details>
          {data.judge.format_probe_json && (
            <details>
              <summary>确定性格式探针 · 保留原文与原始状态</summary>
              <pre>{data.judge.format_probe_json}</pre>
            </details>
          )}
          {data.judge.limitations.map((item) => (
            <p key={item}>{item}</p>
          ))}
          <button
            onClick={() =>
              download("development-uncalibrated-judge.json", data.judge)
            }
          >
            下载真实 Judge 输出
          </button>
          <button
            onClick={() =>
              download(
                "judge-matching-blank-human-form.json",
                JSON.parse(data.judge!.blank_human_form_json),
              )
            }
          >
            下载 Judge 同计划空白 Human 表
          </button>
        </details>
      )}
      {data.notes.map((item) => (
        <p key={item}>{item}</p>
      ))}
    </section>
  );
}
