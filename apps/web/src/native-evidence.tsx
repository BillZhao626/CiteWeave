import { useQuery } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { api, message, unwrap, type Citation } from "./api";
import { sourceLocation } from "./source-location";
import { SourceAuthority } from "./source-authority";
import "./native-evidence.css";

export function NativeEvidence({ citation }: { citation: Citation }) {
  const query = useQuery({
    queryKey: [
      "native-evidence",
      citation.document_version_id,
      citation.evidence_id,
    ],
    queryFn: async () =>
      unwrap(
        await api.GET(
          "/v1/document-versions/{version_id}/native-evidence/{evidence_id}",
          {
            params: {
              path: {
                version_id: citation.document_version_id,
                evidence_id: citation.evidence_id,
              },
            },
          },
        ),
      ),
  });
  return (
    <section className="native-evidence" aria-label="原生文档证据">
      <header>
        <FileText size={18} />
        <strong>{citation.filename}</strong>
      </header>
      <p>
        {citation.label} · {sourceLocation(citation)}
      </p>
      <blockquote>{citation.span.quote}</blockquote>
      <p className="version-meta">固定版本 {citation.document_version_id}</p>
      <p className="version-meta">
        字符 {citation.span.start_offset}–{citation.span.end_offset} · Evidence{" "}
        {citation.evidence_id}
      </p>
      <a href={citation.content_url} target="_blank" rel="noreferrer">
        下载原始文档 ↗
      </a>
      {query.isPending && <p role="status">正在核对原生位置与提取完整性…</p>}
      {query.error && <p role="alert">{message(query.error)}</p>}
      {query.data && (
        <>
          <SourceAuthority source={query.data.source_metadata} />
          <h4>来源位置</h4>
          <p>
            {query.data.source_format} · {query.data.native_locator.part}
          </p>
          <code>{query.data.native_locator.path}</code>
          <p>
            表示完整性：
            {query.data.representation_complete
              ? "此片段完整"
              : "存在未恢复内容"}
          </p>
          <p>
            源文件共登记 {query.data.source_gap_count}{" "}
            处提取缺口；当前片段完整不代表整份来源完整。
          </p>
          <p>原生文档使用逻辑段落、表格或单元格定位；不生成 PDF 页码。</p>
          {query.data.math_sources?.map((source) => (
            <details key={source.native_path}>
              <summary>查看同一版本的完整公式源结构</summary>
              <code>{source.native_path}</code>
              <p>
                {source.quote_covers_complete_expression
                  ? "当前引用覆盖此公式的完整源表达式。"
                  : "当前引用只覆盖公式片段；下面另行展示同一来源中的完整结构，不改变原引用范围。"}
              </p>
              <p>
                {source.representation === "EQUATION_NATIVE_MATHML_EXPRESSION_V1"
                  ? "这是原始嵌入公式对象经本地格式解码为 MathML 的源表示，保留分组和上下标角色。"
                  : "分子、分母、上下标及原字符按原结构保留；重复属性在此公式内定义并引用。"}
                源表示不代表已完成公式解释、计算或语义支持审核。
              </p>
              <pre className="native-math-source">
                {source.source_expression}
              </pre>
              <details>
                <summary>原始 Office 树与属性</summary>
                <pre>{JSON.stringify(source.source_tree, null, 2)}</pre>
              </details>
              {source.representation === "EQUATION_NATIVE_MATHML_EXPRESSION_V1" && (
                <details>
                  <summary>嵌入对象、转换方法与哈希</summary>
                  <pre>{JSON.stringify(source.conversion, null, 2)}</pre>
                </details>
              )}
              <p>源表达式 SHA256 {source.expression_sha256}</p>
              <p>完整树 SHA256 {source.tree_sha256}</p>
            </details>
          ))}
          {!query.data.representation_complete && (
            <p className="native-gap" role="status">
              未恢复的公式、对象或视觉内容不能作为完整语义支持。
            </p>
          )}
          <details>
            <summary>提取缺口（{query.data.coverage_gaps.length}）</summary>
            {query.data.coverage_gaps.map((gap, index) => (
              <p key={index}>
                {gap.code} · {gap.part} · {gap.locator}
              </p>
            ))}
          </details>
          <details>
            <summary>不可变来源与本地使用范围</summary>
            <p>来源 SHA256 {query.data.source_sha256}</p>
            <p>部件 SHA256 {query.data.native_locator.part_sha256}</p>
            <pre>{JSON.stringify(query.data.source_policy, null, 2)}</pre>
          </details>
        </>
      )}
    </section>
  );
}
