import { api, unwrap } from "./api";
import type { components } from "./generated/api";

type UploadIntent = {
  id: string;
  file: File;
  documentId?: string | null;
  license: string;
  structuredPdf?: boolean;
  wordProfile?: components["schemas"]["RuntimeCapabilities"]["word_ingestion_profile"];
  key: string;
};
// One profile decision and byte-preserving serializer for both user paths.
export async function uploadDocument({
  id,
  file,
  documentId,
  license,
  structuredPdf,
  wordProfile,
  key,
}: UploadIntent) {
  const extension = file.name.toLowerCase().split(".").pop();
  const native = extension === "docx" || extension === "xlsx";
  const localPdf = extension === "pdf" && license === "local-review-only";
  const generalPdf = extension === "pdf" && structuredPdf && !localPdf;
  if (
    (!native && extension !== "pdf") ||
    file.size > (native || localPdf || generalPdf ? 32 : 10) * 1024 * 1024
  )
    throw new Error("supported_document_size_required");
  const mime =
    extension === "docx"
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
        ...(native
          ? {
              ingestion_profile:
                extension === "docx"
                  ? (wordProfile ?? "docx-structure-v2")
                  : ("xlsx-structure-v1" as const),
            }
          : localPdf
            ? { ingestion_profile: "local-review-pdf-v1" }
            : generalPdf
              ? { ingestion_profile: "general-text-pdf-v1" }
              : {}),
        ...(documentId ? { document_id: documentId } : {}),
      },
      header: { "idempotency-key": key },
    },
    body: file as unknown as string,
    bodySerializer: () => file,
    headers: { "Content-Type": mime },
  });
  return unwrap(result);
}
