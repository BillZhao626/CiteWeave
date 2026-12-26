import type { Citation } from "./api";

export function sourceLocation(citation: Pick<Citation, "span">) {
  const box = citation.span.boxes[0];
  const actual = citation.span.block_id.match(
    /^source\.(?:md|txt):\/line\[(\d+)\]$/u,
  );
  if (!box && actual) return "原文件第 " + actual[1] + " 行";
  return box
    ? `PDF 第 ${box.page_index + 1} 页`
    : `原生定位 · ${citation.span.block_id}`;
}

export function pageCountLabel(version: {
  page_count: number;
  profile: Record<string, unknown>;
}) {
  if (
    version.profile.source_format === "TEXT" ||
    version.profile.source_format === "MARKDOWN"
  )
    return "原文件行号 · UTF-8";
  return version.profile.source_format === "DOCX" ||
    version.profile.source_format === "XLSX"
    ? "原生文档 · 不适用 PDF 页码"
    : `${version.page_count || "—"} 页`;
}

export function structureLocation(node: {
  page_start: number;
  page_end: number;
  details: Record<string, unknown>;
}) {
  if (
    node.details.source_format === "TEXT" ||
    node.details.source_format === "MARKDOWN"
  )
    return "文本结构 · 无页码";
  return node.details.source_format === "DOCX" ||
    node.details.source_format === "XLSX"
    ? "原生结构 · 不适用 PDF 页码"
    : `p.${node.page_start + 1}–${node.page_end + 1}`;
}
