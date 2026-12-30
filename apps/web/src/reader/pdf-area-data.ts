import type { components } from "../generated/api";
import { api, unwrap } from "../api";
import { originalHash, type Brief } from "./service";
import type { Material, Topic } from "./research-data";

export type Area = components["schemas"]["PdfArea"];
export type Bounds = Pick<Area, "left" | "top" | "right" | "bottom">;
export type Source = Brief["documents"][number]["source"];
const digest = /^[a-f0-9]{64}$/;
// This is a temporary viewport, never a source or evidence of a conclusion.
export type Place = {
  kb: string;
  thread: string;
  turn: string;
  version: string;
  file: string;
  page: number;
};
export function continuePage(b: Brief, p?: Place) {
  const s = b.documents[0].source;
  if (
    p &&
    p.kb === b.kb_id &&
    p.thread === b.thread_id &&
    p.turn === b.request.expected_head &&
    !b.request.reply_to &&
    p.version === s.version_id &&
    p.file === s.source_sha256 &&
    Number.isSafeInteger(p.page) &&
    p.page > 0 &&
    p.page <= validateSource(s)
  )
    return p.page;
  return 1;
}

export function validateSource(source: Source) {
  const pages = source.review_pages;
  if (
    source.format !== "PDF" ||
    !digest.test(source.source_sha256) ||
    !digest.test(source.canonical_sha256) ||
    !pages ||
    !Number.isSafeInteger(pages) ||
    pages < 1 ||
    pages > 600
  )
    throw Error("invalid_pdf_source");
  return pages;
}
export function boundsOf(x: number, y: number, u: number, v: number): Bounds {
  const clamp = (n: number) =>
    Math.max(0, Math.min(10000, Math.round(n * 10000)));
  return {
    left: clamp(Math.min(x, u)),
    top: clamp(Math.min(y, v)),
    right: clamp(Math.max(x, u)),
    bottom: clamp(Math.max(y, v)),
  };
}
export function unscale(area: Bounds) {
  return {
    left: area.left / 10000,
    top: area.top / 10000,
    right: area.right / 10000,
    bottom: area.bottom / 10000,
  };
}
// Mirrors the server's SHA over canonical JSON. The selection contains
// string keys, integral coordinates and identifiers, never floating points.
function canonical(value: unknown): string {
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (value && typeof value === "object") {
    const obj = value as Record<string, unknown>;
    return (
      "{" +
      Object.keys(obj)
        .sort()
        .map((k) => JSON.stringify(k) + ":" + canonical(obj[k]))
        .join(",") +
      "}"
    );
  }
  return JSON.stringify(value);
}
export const sameArea = (a?: Area | null, b?: Area | null) =>
  !!a && !!b && canonical(a) === canonical(b);

export async function verifyArea(m: Material) {
  const g = m.groups[0];
  const a = g?.area;
  if (
    !a ||
    m.groups.length !== 1 ||
    g.role !== "pdf_area" ||
    m.originals.length ||
    g.labels.length !== 1 ||
    g.labels[0] !== g.key ||
    g.source.version_id !== a.version_id ||
    g.source.source_sha256 !== a.source_sha256 ||
    ![a.page, a.left, a.top, a.right, a.bottom].every(Number.isSafeInteger) ||
    a.page < 1 ||
    a.page > validateSource(g.source) ||
    a.left < 0 ||
    a.left >= a.right ||
    a.right > 10000 ||
    a.top < 0 ||
    a.top >= a.bottom ||
    a.bottom > 10000 ||
    "area-" + (await originalHash(canonical(a))) !== g.key ||
    (await originalHash(canonical([m.reading_id, m.groups, []]))) !==
      m.evidence_digest
  )
    throw Error("invalid_pdf_area");
  return g;
}

export async function verifyAreaTopic(t: Topic) {
  if (!t.pdf_areas) {
    if (
      t.entries.some((e) =>
        e.material.groups.some((g) => g.role === "pdf_area" || g.area),
      )
    )
      throw Error("unexpected_pdf_area");
    return;
  }
  if (
    !t.entries.length ||
    t.pins !== t.entries.length ||
    t.findings?.length ||
    !t.entries.some(
      (e) =>
        e.id === t.marker.pin_id &&
        e.material.groups[0]?.key === t.marker.label,
    )
  )
    throw Error("invalid_pdf_topic");
  for (const e of t.entries) {
    await verifyArea(e.material);
    const source = e.material.groups[0].source;
    for (const u of e.updates) {
      if (
        u.version_id !== source.version_id ||
        u.sequence !== source.sequence ||
        !Number.isSafeInteger(u.latest_sequence) ||
        u.latest_sequence <= u.sequence
      )
        throw Error("invalid_pdf_update");
      if (
        u.selected_version_id &&
        !t.entries.some(
          ({ material: m }) =>
            m.kb_id === e.material.kb_id &&
            m.groups[0]?.source.version_id === u.selected_version_id &&
            m.groups[0].source.sequence === u.latest_sequence,
        )
      )
        throw Error("invalid_pdf_update");
    }
  }
}
const path = (b: Brief) => ({ kb_id: b.kb_id, turn_id: b.id });
export async function findPages(b: Brief, term: string, signal: AbortSignal) {
  const source = b.documents[0].source;
  const total = validateSource(source);
  const results = unwrap(
    await api.POST(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/pdf-pages",
      {
        cache: "no-store",
        params: { path: path(b) },
        body: { term, version_id: source.version_id },
        signal,
      },
    ),
  );
  if (
    results.version_id !== source.version_id ||
    results.pages.some(
      (p, i, list) =>
        !Number.isSafeInteger(p) ||
        p < 1 ||
        p > total ||
        (i > 0 && p <= list[i - 1]),
    )
  )
    throw Error("invalid_page_hits");
  return results.pages;
}
export async function previewArea(b: Brief, area: Area, signal: AbortSignal) {
  const m = unwrap(
    await api.POST(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/pdf-areas",
      {
        cache: "no-store",
        params: { path: path(b) },
        body: area,
        signal,
      },
    ),
  );
  const g = await verifyArea(m);
  const source = b.documents[0].source;
  if (
    m.kb_id !== b.kb_id ||
    m.reading_id !== b.id ||
    m.question !== b.request.question ||
    !sameArea(area, g.area) ||
    canonical(source) !== canonical(g.source)
  )
    throw Error("different_pdf_source");
  return m;
}
