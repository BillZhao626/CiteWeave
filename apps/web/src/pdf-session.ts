import { createContext } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { openPdf } from "./pdf-original";

export type PdfOpener = (
  url: string,
  signal: AbortSignal,
  hash?: string,
  pages?: number,
) => Promise<PDFDocumentProxy>;
export const PdfAccess = createContext<PdfOpener>(openPdf);

// Only the active topic may own this single, already open document. A view
// still asks the server for current access before displaying it. No response,
// raw byte array or crop is saved in a cache.
export function openStudy(version: string, invalidated?: () => void) {
  let active:
    | {
        hash: string;
        pages: number;
        doc: PDFDocumentProxy;
        owner: AbortController;
      }
    | undefined;
  let pending: AbortController | undefined;
  const release = () => {
    pending?.abort();
    pending = undefined;
    const last = active;
    active = undefined;
    last?.owner.abort();
  };
  const read: PdfOpener = async (url, signal, hash, pages) => {
    signal.throwIfAborted();
    if (
      url !== "/v1/document-versions/" + version + "/content" ||
      !hash ||
      !pages
    ) {
      release();
      throw Error("source_mismatch");
    }
    const current = active;
    if (current) {
      try {
        if (current.hash !== hash || current.pages !== pages)
          throw Error("source_mismatch");
        const result = await fetch(url, {
          method: "HEAD",
          cache: "no-store",
          redirect: "error",
          signal,
        });
        signal.throwIfAborted();
        if (current !== active || result.status !== 200)
          throw Error("source_unavailable");
        if (
          result.headers.get("X-CiteWeave-Open-Page") !== version ||
          result.headers.get("X-Source-SHA256") !== hash ||
          result.headers.get("Cache-Control") !== "no-store"
        )
          throw Error("source_mismatch");
        return current.doc;
      } catch (error) {
        if (!signal.aborted && active === current) {
          release();
          invalidated?.();
        }
        throw error;
      }
    }
    // The child owns startup. Hand over only after the original, number
    // of pages and explicit server opt-in have all been verified.
    pending?.abort();
    const owner = new AbortController();
    pending = owner;
    const cancel = () => owner.abort();
    signal.addEventListener("abort", cancel, { once: true });
    try {
      let allowed = false;
      const doc = await openPdf(url, owner.signal, hash, pages, (id) => {
        if (id !== version) throw Error("source_mismatch");
        allowed = true;
      });
      signal.throwIfAborted();
      owner.signal.throwIfAborted();
      if (allowed && !active) {
        signal.removeEventListener("abort", cancel);
        active = { hash, pages, doc, owner };
      }
      return doc;
    } catch (error) {
      signal.removeEventListener("abort", cancel);
      cancel();
      throw error;
    } finally {
      if (pending === owner) pending = undefined;
    }
  };
  return { read, release };
}
