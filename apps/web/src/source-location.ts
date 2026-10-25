import type { Citation } from "./api";

export function sourceLocation(citation: Pick<Citation, "span">) {
  const box = citation.span.boxes[0];
  return box
    ? `PDF 第 ${box.page_index + 1} 页`
    : `原生定位 · ${citation.span.block_id}`;
}

export function pageCountLabel(version: {
  page_count: number;
  profile: Record<string, unknown>;
}) {
  return version.profile.source_format === "DOCX" ||
    version.profile.source_format === "XLSX"
    ? "原生文档 · 不适用 PDF 页码"
    : `${version.page_count || "—"} 页`;
}
