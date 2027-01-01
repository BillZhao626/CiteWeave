import { openPdf } from "../pdf-original";
import type { PdfOpener } from "../pdf-session";
import type { Version } from "./service";
import { isPageFile } from "./review-state";
import { locateCaption } from "./page-passages";
import { requestedPair, type Anchor, type PageHint } from "./page-anchors";

export type Originals = [Version, Version];
export function pageFiles(
  kb: string,
  ids: string[],
  versions: Version[],
): Originals | undefined {
  if (ids.length !== 2 || ids[0] === ids[1]) return;
  const [a, b] = ids.map((id) => versions.find((v) => v.id === id));
  if (
    a &&
    b &&
    [a, b].every(
      (v) =>
        v.kb_id === kb &&
        v.license === "local-review-only" &&
        v.status === "READY" &&
        isPageFile(v) &&
        Number.isSafeInteger(v.page_count) &&
        v.page_count >= 1 &&
        v.page_count <= 600 &&
        /^[a-f0-9]{64}$/.test(v.source_sha256),
    )
  )
    return [a, b];
}

export type Side = {
  file: Version;
  url: string;
  open: PdfOpener;
  hint?: PageHint;
  request?: Anchor;
};

async function original(
  file: Version,
  request: Anchor | undefined,
  lifetime: AbortSignal,
  lookup: AbortSignal,
): Promise<Side> {
  const { id, source_sha256: hash, page_count: pages } = file;
  const url = "/v1/document-versions/" + id + "/content";
  const doc = await openPdf(url, lifetime, hash, pages, (version) => {
    if (version !== id) throw Error("source_mismatch");
  });
  // A single mounted viewer owns this document and its optional text search.
  // Never lend a document to another viewer, topic or login.
  const open: PdfOpener = async (path, signal, digest, count) => {
    lifetime.throwIfAborted();
    signal.throwIfAborted();
    if (path !== url || digest !== hash || count !== pages)
      throw Error("source_mismatch");
    return doc;
  };
  let hint: PageHint | undefined;
  if (request?.kind === "page") {
    if (request.number <= pages) hint = { page: request.number };
  } else if (request && !lookup.aborted) {
    try {
      hint = await locateCaption(doc, request, lookup);
    } catch {
      // Text extraction is optional. The verified original remains pageable.
      lifetime.throwIfAborted();
    }
  }
  lifetime.throwIfAborted();
  return { file, url, open, hint, request };
}

export async function openOriginals(
  files: Originals,
  question: string,
  owner: AbortController,
  lookup: AbortSignal,
) {
  const requests = requestedPair(question, [
    files[0].filename,
    files[1].filename,
  ]);
  const abort = () => owner.signal.throwIfAborted();
  abort();
  const pair = await Promise.all([
    original(files[0], requests?.[0], owner.signal, lookup),
    original(files[1], requests?.[1], owner.signal, lookup),
  ]);
  abort();
  return pair;
}
