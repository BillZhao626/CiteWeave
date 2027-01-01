import { openPdf } from "../pdf-original";
import type { PdfOpener } from "../pdf-session";
import type { Version } from "./service";
import { isPageFile } from "./review-state";
import { locateCaptions } from "./page-passages";
import {
  requestedPair,
  requestedSpread,
  type Anchor,
  type PageHint,
} from "./page-anchors";

export type Originals = [Version, Version];

export type Selection = Originals | [Version];

function eligible(kb: string, v: Version) {
  return (
    v.kb_id === kb &&
    v.license === "local-review-only" &&
    v.status === "READY" &&
    isPageFile(v) &&
    Number.isSafeInteger(v.page_count) &&
    v.page_count >= 1 &&
    v.page_count <= 600 &&
    /^[a-f0-9]{64}$/.test(v.source_sha256)
  );
}

export function spreadFile(
  kb: string,
  ids: string[],
  versions: Version[],
): [Version] | undefined {
  if (ids.length !== 1) return;
  const file = versions.find((v) => v.id === ids[0]);
  if (file && eligible(kb, file)) return [file];
}
export function pageFiles(
  kb: string,
  ids: string[],
  versions: Version[],
): Originals | undefined {
  if (ids.length !== 2 || ids[0] === ids[1]) return;
  const [a, b] = ids.map((id) => versions.find((v) => v.id === id));
  if (a && b && eligible(kb, a) && eligible(kb, b)) return [a, b];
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
  refs: (Anchor | undefined)[],
  lifetime: AbortSignal,
  lookup: AbortSignal,
): Promise<Side[]> {
  const { id, source_sha256: hash, page_count: pages } = file;
  const url = "/v1/document-versions/" + id + "/content";
  const doc = await openPdf(url, lifetime, hash, pages, (version) => {
    if (version !== id) throw Error("source_mismatch");
  });
  // Both positions in this modal can use one authorized original. No
  // sharing with other modals, topics, sessions or logins.
  const open: PdfOpener = async (path, signal, digest, count) => {
    lifetime.throwIfAborted();
    signal.throwIfAborted();
    if (path !== url || digest !== hash || count !== pages)
      throw Error("source_mismatch");
    return doc;
  };
  const captions = refs.filter((r): r is Anchor => !!r && r.kind !== "page");
  let found: (PageHint | undefined)[] = [];
  if (captions.length && !lookup.aborted) {
    try {
      found = await locateCaptions(doc, captions, lookup);
    } catch {
      // Text lookup is optional. Both pages remain available for manual review.
      lifetime.throwIfAborted();
    }
  }
  lifetime.throwIfAborted();
  return refs.map((request) => {
    let hint: PageHint | undefined;
    if (request?.kind === "page") {
      if (request.number <= pages) hint = { page: request.number };
    } else if (request) hint = found[captions.indexOf(request)];
    return { file, url, open, hint, request };
  });
}

export async function openOriginals(
  files: Selection,
  question: string,
  owner: AbortController,
  lookup: AbortSignal,
  start?: number,
): Promise<[Side, Side]> {
  owner.signal.throwIfAborted();
  if (files.length === 1) {
    const file = files[0];
    if (
      start !== undefined &&
      (!Number.isInteger(start) || start < 1 || start > file.page_count)
    )
      throw Error("source_mismatch");
    const refs = requestedSpread(question);
    const [a, b] = await original(
      file,
      refs ?? [undefined, undefined],
      owner.signal,
      lookup,
    );
    owner.signal.throwIfAborted();
    if (start !== undefined && a.hint?.page !== start) {
      if (b.hint?.page === start) return [b, a];
      const here: Side = {
        ...a,
        request: { kind: "page", number: start },
        hint: { page: start },
      };
      // The page the reader is looking at wins over guessed locations.
      // If neither match, keep the second pane manual.
      return [here, { file, url: a.url, open: a.open }];
    }
    return [a, b];
  }
  if (start !== undefined || files[0].id === files[1].id)
    throw Error("source_mismatch");
  const requests = requestedPair(question, [
    files[0].filename,
    files[1].filename,
  ]);
  const [[a], [b]] = await Promise.all(
    files.map((f, i) => original(f, [requests?.[i]], owner.signal, lookup)),
  );
  owner.signal.throwIfAborted();
  return [a, b];
}
