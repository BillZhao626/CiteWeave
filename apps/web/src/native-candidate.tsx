import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, message, unwrap } from "./api";
import { QualityAnswer } from "./quality-answer";
import "./native-candidate.css";

type Selection = { origin: "conversation" | "agent"; runId: string };

function CandidateReader({ origin, runId }: Selection) {
  const receipt = useQuery({
    queryKey: ["native-candidate", origin, runId],
    queryFn: async () =>
      unwrap(
        await api.GET("/v1/native-candidates/{origin}/{run_id}", {
          params: { path: { origin, run_id: runId } },
        }),
      ),
    retry: false,
  });
  if (receipt.isPending || receipt.isFetching)
    return <p role="status">正在核对候选记录与来源权限…</p>;
  if (receipt.error) return <p role="alert">{message(receipt.error)}</p>;
  const data = receipt.data;
  const value = data?.candidate;
  if (
    data?.origin !== origin ||
    data?.run_id !== runId ||
    (value &&
      (value.origin !== origin ||
        value.run_id !== runId ||
        value.publication !== "DIAGNOSTIC_ONLY_NOT_FINAL" ||
        value.semantic_support !== "NOT_ASSESSED"))
  )
    return <p role="alert">候选身份与当前 Run 不一致，无法显示。</p>;
  if (!value)
    return <p>此 Run 没有持久候选记录；未从最终答案或历史附件补造。</p>;
  return (
    <section aria-label="原生候选诊断">
      <p>
        <strong>原生草稿 · 非最终答案</strong>
      </p>
      <p>
        可能存在事实或完整性错误，语义支持尚未评估。读取时运行状态：
        {data.run_status}。
      </p>
      <p>
        {value.citation_status === "BOUND_LABELS_ONLY"
          ? "引用身份已绑定，仍不代表结论受来源支持。"
          : value.citation_status === "INVALID_LABELS"
            ? "引用标签未通过校验。"
            : "没有文档引用标签。"}
      </p>
      <QualityAnswer
        detailKey={value.id}
        answer={value.text}
        evidence={value.citations.map((c) => ({
          label: c.label,
          evidence_id: c.evidence_id,
          document_version_id: c.document_version_id,
          filename: c.filename,
          block_id: c.span.block_id,
          start: c.span.start_offset,
          end: c.span.end_offset,
          quote: c.span.quote,
          sha256: c.span.quote_sha256,
        }))}
      />
      {(value.validations ?? []).map((check) => (
        <details key={check.revision}>
          <summary>
            有限校验：{check.eligible ? "符合已声明检查" : "存在阻断问题"}
          </summary>
          <p>这不是语义正确认证；模型复核仅提供建议，没有改文或发布权限。</p>
          <ul>
            {check.checks.map((item) => (
              <li key={item.name}>
                {item.name} · {item.status} · {item.detail}
              </li>
            ))}
          </ul>
          {check.issues.map((item, index) => (
            <p key={index}>
              {item.code} · {item.excerpt} · {item.basis}
            </p>
          ))}
          {check.corrections.length > 0 && (
            <>
              <p>
                受控修正候选 ·
                非最终答案。原生文本保持不变，仅修正可确定计算的结果字面值。
              </p>
              <pre>{check.text}</pre>
            </>
          )}
        </details>
      ))}
      <details>
        <summary>候选定位与校验信息</summary>
        <dl>
          <dt>Candidate</dt>
          <dd>{value.id}</dd>
          <dt>原生调用</dt>
          <dd>{value.provider_phase_id}</dd>
          <dt>输入 SHA</dt>
          <dd>{value.request_sha256}</dd>
          <dt>输出 SHA</dt>
          <dd>{value.raw_output_sha256}</dd>
          <dt>候选 SHA</dt>
          <dd>{value.candidate_sha256}</dd>
        </dl>
      </details>
    </section>
  );
}

function CandidateDisclosure(props: Selection) {
  const [open, setOpen] = useState(false);
  return (
    <details
      className="native-candidate"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>查看原生候选（仅诊断）</summary>
      {open && <CandidateReader {...props} />}
    </details>
  );
}

export function NativeCandidateInspector(props: Selection) {
  return (
    <CandidateDisclosure key={`${props.origin}:${props.runId}`} {...props} />
  );
}
