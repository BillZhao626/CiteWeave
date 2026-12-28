import { useEffect, useRef, useState } from "react";
import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import { preview } from "./preview";
import { canInspect } from "./reading-headings";
import type { Version } from "./service";

export type FileCover = components["schemas"]["CoverPreview"];
type Page = Map<string, FileCover | null>;

export function verifyCovers(files: Version[], rows: FileCover[]): Page {
  if (!files.length || files.length > 4 || !Array.isArray(rows))
    throw new Error("reading_identity_invalid");
  const found: Page = new Map();
  for (const file of files) {
    if (!canInspect(file) || file.readingTag || found.has(file.id))
      throw new Error("reading_identity_invalid");
    found.set(file.id, null);
  }
  let cursor = 0;
  for (const row of rows) {
    // Gaps (no supported opening) are legal. Duplicates and substitutions are not.
    const i = files.findIndex((f) => f.id === row.version_id);
    if (
      i < cursor ||
      files[i].source_sha256 !== row.source_sha256 ||
      !/^[0-9a-f]{64}$/.test(row.source_sha256) ||
      [row.title, row.byline, row.purpose].some(
        (line) =>
          !line?.text?.trim() ||
          line.text.length > 280 ||
          !line.location?.trim(),
      )
    )
      throw new Error("reading_identity_invalid");
    found.set(row.version_id, row);
    cursor = i + 1;
  }
  return found;
}

export function fieldValue(line: FileCover["title"]) {
  return line.text.replace(/^[^:：]+[:：]\s*/u, "").trim();
}

type Batch = {
  identity: string;
  items: Page;
  pending?: boolean;
  failed?: boolean;
};

// Browsing is a local display preference. Never put these fields in a
// DocumentVersion, a saved reading group or a request for an answer.
export function useFileCovers(
  kb: string,
  versions: Version[],
  enabled: boolean,
) {
  const [batch, setBatch] = useState<Batch>();
  const inflight = useRef<AbortController | null>(null);
  const identity = enabled
    ? JSON.stringify([
        kb,
        versions.map((v) => [
          v.id,
          v.source_sha256,
          v.sequence,
          v.filename,
          canInspect(v),
          v.readingTag?.digest,
        ]),
      ])
    : "";
  // Drop even completed responses when leaving a library. Switching back
  // must not resurrect a previous authorization or a pending request.
  if (batch && batch.identity !== identity) setBatch(undefined);
  const current = identity && batch?.identity === identity ? batch : undefined;
  useEffect(
    () => () => {
      inflight.current?.abort();
      inflight.current = null;
    },
    [identity],
  );

  function clear() {
    inflight.current?.abort();
    inflight.current = null;
    setBatch(undefined);
  }
  async function open(files: Version[]) {
    if (
      !enabled ||
      inflight.current ||
      !files.length ||
      files.length > 4 ||
      !files.every(
        (v) => versions.includes(v) && canInspect(v) && !v.readingTag,
      )
    )
      return;
    const controller = new AbortController();
    inflight.current = controller;
    const items: Page = current?.items ?? new Map();
    setBatch({ identity, items, pending: true });
    try {
      const rows = unwrap(
        await preview(controller.signal, () =>
          api.POST("/v1/knowledge-bases/{kb_id}/readings/covers", {
            params: { path: { kb_id: kb } },
            body: { version_ids: files.map((v) => v.id) },
          }),
        ),
      );
      const page = verifyCovers(files, rows);
      if (!controller.signal.aborted)
        setBatch({ identity, items: new Map([...items, ...page]) });
    } catch {
      if (!controller.signal.aborted)
        setBatch({ identity, items: new Map(), failed: true });
    } finally {
      if (inflight.current === controller) inflight.current = null;
    }
  }
  return { enabled, current, open, clear };
}
export type CoverShelf = ReturnType<typeof useFileCovers>;
