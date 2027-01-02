import { useLayoutEffect, useRef, useState } from "react";
import type { Brief } from "./service";

export type ReadingSpot = { page: number; y: number };
type Stop = ReadingSpot & { scope: string };
const storageKey = "cw-spot:v1";
const keep = 12; // A bounded stack of browser entries, not a document history.
const scopePattern =
  /^[\w-]{1,64}(?:\/[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}){3}$/;

function valid(value: unknown): value is Stop {
  if (!value || typeof value !== "object") return false;
  const a = value as Stop;
  return (
    typeof a.scope === "string" &&
    scopePattern.test(a.scope) &&
    Number.isSafeInteger(a.page) &&
    a.page >= 1 &&
    Number.isSafeInteger(a.y) &&
    a.y >= 0 &&
    a.y <= 10000
  );
}

function previous(): Stop[] {
  try {
    const raw = window.sessionStorage.getItem(storageKey);
    if (!raw || raw.length > 4096) return [];
    const rows: unknown = JSON.parse(raw);
    if (Array.isArray(rows) && rows.length <= keep && rows.every(valid))
      return rows.map(({ scope, page, y }) => ({ scope, page, y }));
  } catch {
    // Storage may be disallowed, cleared or corrupt. Never depend on it to read.
  }
  return [];
}

export function lastSpot(scope: string, pages: number) {
  return previous().find((p) => p.scope === scope && p.page <= pages);
}

export function storeSpot(scope: string, spot: ReadingSpot) {
  const item = { scope, page: spot.page, y: spot.y };
  if (!valid(item)) return;
  const rows = previous().filter((p) => p.scope !== scope);
  if (spot.page !== 1 || spot.y !== 0) rows.unshift(item);
  try {
    if (rows.length)
      window.sessionStorage.setItem(
        storageKey,
        JSON.stringify(rows.slice(0, keep)),
      );
    else window.sessionStorage.removeItem(storageKey);
  } catch {
    // A failed convenience write must not block navigation or a business write.
  }
}

export function visibleSpot(pane: HTMLElement): ReadingSpot | undefined {
  // A continuous view may have several pages in memory. Use the largest
  // painted slice actually on screen, never the overscan or the pinned overlay.
  const view = pane.getBoundingClientRect();
  // In a stacked reader, the surrounding study can also clip the canvas.
  const reader = pane.closest<HTMLElement>(".pv-reading");
  const frame = reader?.getBoundingClientRect();
  const top = Math.max(0, view.top + pane.clientTop, frame?.top ?? 0);
  const bottom = Math.min(
    window.innerHeight,
    view.top + pane.clientTop + pane.clientHeight,
    frame?.bottom ?? Infinity,
  );
  if (bottom <= top) return;
  let best: ReadingSpot | undefined;
  let seen = 0;
  for (const canvas of pane.querySelectorAll<HTMLCanvasElement>(
    "canvas:not([hidden])",
  )) {
    const leaf = canvas.closest<HTMLElement>(
      "[data-page-index],[data-result-page]",
    );
    if (!leaf || !canvas.width || !canvas.height) continue;
    const r = canvas.getBoundingClientRect();
    const lo = Math.max(r.top, top),
      hi = Math.min(r.bottom, bottom);
    if (hi - lo <= seen || r.width <= 0 || r.height <= 0) continue;
    const single = leaf.dataset.pageIndex !== undefined;
    const page = single
      ? Number(leaf.dataset.pageIndex) + 1
      : Number(leaf.dataset.resultPage);
    // Retain a literal page start even if the next window is shorter.
    const y =
      single && pane.scrollTop === 0 && !reader?.scrollTop
        ? 0
        : Math.round((10000 * ((hi + lo) / 2 - r.top)) / r.height);
    best = { page, y };
    seen = hi - lo;
  }
  return best;
}

export function useReadingSpot(b: Brief, key?: string) {
  const pane = useRef<HTMLDivElement>(null);
  const s = b.documents[0].source;
  const pages = s.review_pages ?? 0;
  const scope =
    key &&
    b.documents.length === 1 &&
    b.request.version_ids.length === 1 &&
    b.request.version_ids[0] === s.version_id
      ? [key, b.kb_id, b.id, s.version_id].join("/")
      : "";
  const [initial] = useState(() =>
    scope ? lastSpot(scope, pages) : undefined,
  );
  useLayoutEffect(() => {
    const root = pane.current;
    if (!root || !scope || !pages) return;
    const remember = () => {
      const view = root.querySelector<HTMLElement>(
        ".pv-paper .pdf-scroll, .pv-result-list:not([hidden])",
      );
      const spot = view && visibleSpot(view);
      if (spot && spot.page <= pages) storeSpot(scope, spot);
    };
    // Scroll events need no storage or layout work. The old DOM is still in
    // place at both pagehide (reload) and layout cleanup (in-app navigation).
    window.addEventListener("pagehide", remember);
    return () => {
      window.removeEventListener("pagehide", remember);
      remember();
    };
  }, [scope, pages]);
  return {
    pane,
    spot:
      initial?.scope === scope && initial.page <= pages ? initial : undefined,
  };
}
