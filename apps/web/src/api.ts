import createClient from "openapi-fetch";
import type { components, paths } from "./generated/api";

export type KB = components["schemas"]["KnowledgeBase"];
export type Doc = components["schemas"]["Document"];
export type Citation = components["schemas"]["Citation"];
export type Answer = components["schemas"]["Answer"];
export type Event = components["schemas"]["StreamEvent"];
export const api = createClient<paths>({
  baseUrl: "",
  credentials: "same-origin",
});

export class ApiError extends Error {
  constructor(
    public status: number,
    code: string,
  ) {
    super(code);
  }
}
export function unwrap<T>(result: {
  data?: T;
  error?: unknown;
  response: Response;
}): T {
  if (!result.response.ok || result.data === undefined) {
    const error = result.error as { error?: { code?: string } } | undefined;
    throw new ApiError(
      result.response.status,
      error?.error?.code ?? "request_failed",
    );
  }
  return result.data;
}
export const listKBs = async () => unwrap(await api.GET("/v1/knowledge-bases"));
export const listDocs = async (id: string) =>
  unwrap(
    await api.GET("/v1/knowledge-bases/{kb_id}/documents", {
      params: { path: { kb_id: id } },
    }),
  );
export function message(error: unknown): string {
  const code = error instanceof Error ? error.message : "request_failed";
  return (
    (
      {
        pdf_revision_receipt:
          "未能确认修订结果。请用本次请求重试，或在资料库核实版本。",
        pdf_revision_stale:
          "资料已有变化。请重新打开资料库，确认要修订的版本。",
        pdf_revision_unchanged:
          "这与当前版本的原件完全相同。可直接打开已有版本。",
        pdf_revision_pending:
          "同一份资料还有版本正在处理。完成后请核对最新原件。",
        pdf_revision_ineligible:
          "无法把它作为所选原件的修订版。请核对版本和阅读方式。",
        pdf_revision_target_required: "请确认要修订的原页资料。",
        local_retry_ineligible:
          "本次失败不适合直接重试。请核对文档状态和处理授权。",
        local_retry_superseded:
          "已有更新的文档版本。请重新打开资料，核对最新版本。",
        local_retry_source_invalid:
          "原件或解析配置未能通过核验。请检查原文件并重新上传。",
        unauthorized: "会话已过期，请重新登录。",
        no_ready_documents: "请等待至少一份文档处理完成。",
        source_external_model_not_authorized:
          "所选来源仅获本地处理授权；原文不会发送到外部模型。可在文档结构中核验片段与定位。",
        source_external_model_scope_invalid:
          "无法核验所选不可变来源的使用范围。",
        supported_document_size_required:
          "请选择 PDF（默认最大 10 MB，仅本地处理时最大 32 MB）、DOCX 或 XLSX（最大 32 MB）、UTF-8 的 TXT 或 Markdown（最大 4 MB）。",
        text_size_limit: "文本文件请控制在 4 MB 以内。",
        text_mime_required: "请选择原始 TXT 或 Markdown 文件。",
        text_control_invalid: "文件含无法可靠定位的控制字符。请检查原始文件。",
        text_utf8_required: "仅支持 UTF-8 编码。请将文本另存为 UTF-8 后添加。",
        text_block_limit: "文本段落过多。请分成较短的文件。",
        text_line_limit: "文件超过 10 万行。请按章节拆分。",
        text_source_invalid: "未能读取原始文本。请检查文件格式。",
        text_no_complete_prose:
          "未找到可读的完整正文行。请检查空文件、标记区块或超长行。",
        single_query_capacity: "正在处理另一个问题，请稍后重试。",
        llm_key_missing: "尚未配置 DeepSeek API Key。",
        query_timeout: "本次回答超时，请查看记录后重试。",
        reader_ingestion_only: "当前仅启用本机导读。请打开文档导读与比较。",
        model_gateway_unavailable: "本地模型服务暂不可用。",
        monthly_budget_reserved: "本月预算已用完或被未完成请求预留。",
        invalid_or_missing_citation: "回答的引用未通过校验，请重新提问。",
        origin_mismatch: "页面来源验证失败，请从本地入口打开。",
      } as Record<string, string>
    )[code] ?? `操作未完成：${code}`
  );
}
