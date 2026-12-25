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
        unauthorized: "会话已过期，请重新登录。",
        no_ready_documents: "请等待至少一份文档处理完成。",
        source_external_model_not_authorized:
          "所选来源仅获本地处理授权；原文不会发送到外部模型。可在文档结构中核验片段与定位。",
        source_external_model_scope_invalid:
          "无法核验所选不可变来源的使用范围。",
        supported_document_size_required:
          "请选择 PDF（默认最大 10 MB，仅本地处理时最大 32 MB）或 DOCX / XLSX（最大 32 MB）。",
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
