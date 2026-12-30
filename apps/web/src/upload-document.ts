import { api, unwrap } from "./api";
import type { components } from "./generated/api";

type UploadIntent = {
  id: string;
  file: File;
  documentId?: string | null;
  revisionOf?: string;
  license: string;
  structuredPdf?: boolean;
  reviewPages?: boolean;
  wordProfile?: components["schemas"]["RuntimeCapabilities"]["word_ingestion_profile"];
  key: string;
};
export const supportedExtensions = ".pdf,.docx,.xlsx,.md,.markdown,.txt";
export const isTextFile = (name: string) =>
  /\.(?:md|markdown|txt)$/iu.test(name);

export function fitsUpload(file: File, extendedPdf: boolean) {
  if (
    !file.size ||
    !supportedExtensions
      .split(",")
      .some((s) => file.name.toLowerCase().endsWith(s))
  )
    return false;
  const mib = isTextFile(file.name)
    ? 4
    : !extendedPdf && /\.pdf$/i.test(file.name)
      ? 10
      : 32;
  return file.size <= mib * 1024 * 1024;
}

// One profile decision and byte-preserving serializer for both user paths.
export async function uploadDocument({
  id,
  file,
  documentId,
  revisionOf,
  license,
  structuredPdf,
  reviewPages,
  wordProfile,
  key,
}: UploadIntent) {
  const extension = file.name.toLowerCase().split(".").pop();
  const text = isTextFile(file.name);
  const native = extension === "docx" || extension === "xlsx";
  const localPdf = extension === "pdf" && license === "local-review-only";
  const generalPdf = extension === "pdf" && structuredPdf && !localPdf;
  if (!fitsUpload(file, !!(localPdf || generalPdf)))
    throw new Error("supported_document_size_required");
  const mime = text
    ? extension === "txt"
      ? "text/plain"
      : "text/markdown"
    : extension === "docx"
      ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      : extension === "xlsx"
        ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        : "application/pdf";
  const result = await api.POST("/v1/knowledge-bases/{kb_id}/documents", {
    params: {
      path: { kb_id: id },
      query: {
        filename: file.name,
        license,
        ...(text
          ? {
              ingestion_profile:
                extension === "txt" ? "text-lines-v1" : "markdown-lines-v1",
            }
          : native
            ? {
                ingestion_profile:
                  extension === "docx"
                    ? (wordProfile ?? "docx-structure-v2")
                    : ("xlsx-structure-v1" as const),
              }
            : localPdf
              ? {
                  ingestion_profile: reviewPages
                    ? "local-review-pdf-pages-v1"
                    : "local-review-pdf-v1",
                }
              : generalPdf
                ? { ingestion_profile: "general-text-pdf-v1" }
                : {}),
        ...(documentId ? { document_id: documentId } : {}),
        ...(revisionOf ? { revision_of: revisionOf } : {}),
      },
      header: { "idempotency-key": key },
    },
    body: file as unknown as string,
    bodySerializer: () => file,
    headers: { "Content-Type": mime },
  });
  return unwrap(result);
}
