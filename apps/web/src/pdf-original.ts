import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

// A caller owns the document until it aborts. No bytes or derived pixels are
// stored in a web cache, shared across credentials or reused across versions.
export async function openPdf(
  contentUrl: string,
  signal: AbortSignal,
  expectedHash?: string,
  expectedPages?: number,
  opened?: (version: string) => void,
) {
  const pdfjs = await import("pdfjs-dist");
  signal.throwIfAborted();
  pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
  const response = await fetch(contentUrl, { signal, cache: "no-store" });
  if (!response.ok) throw Error("source_unavailable");
  const data = await response.arrayBuffer();
  if (expectedHash) {
    const digest = await crypto.subtle.digest("SHA-256", data);
    const hex = Array.from(new Uint8Array(digest), (x) =>
      x.toString(16).padStart(2, "0"),
    ).join("");
    if (hex !== expectedHash) throw Error("source_mismatch");
  }
  signal.throwIfAborted();
  const task = pdfjs.getDocument({
    data: new Uint8Array(data),
    cMapUrl: "/pdfjs/cmaps/",
    cMapPacked: true,
    standardFontDataUrl: "/pdfjs/standard_fonts/",
    wasmUrl: "/pdfjs/wasm/",
  });
  const dispose = () => {
    void task.destroy();
  };
  signal.addEventListener("abort", dispose, { once: true });
  try {
    const doc = await task.promise;
    signal.throwIfAborted();
    if (expectedPages !== undefined && doc.numPages !== expectedPages)
      throw Error("source_mismatch");
    const version = response.headers.get("X-CiteWeave-Open-Page");
    if (opened && version && expectedHash && expectedPages) {
      if (
        response.redirected ||
        response.headers.get("X-Source-SHA256") !== expectedHash ||
        response.headers.get("Cache-Control") !== "no-store"
      )
        throw Error("source_mismatch");
      opened(version);
    }
    return doc;
  } catch (e) {
    if (!signal.aborted) {
      signal.removeEventListener("abort", dispose);
      dispose();
    }
    throw e;
  }
}

export function originalError(e: unknown) {
  return e instanceof Error && e.message === "source_mismatch"
    ? "文件内容与引用版本不一致，未显示原页。"
    : e instanceof Error && e.message === "source_unavailable"
      ? "无法读取授权文档"
      : "无法核验或打开当前版本的原始 PDF。";
}
