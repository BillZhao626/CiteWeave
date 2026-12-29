import type { components } from "../generated/api";
import { api, unwrap } from "../api";
import { originalHash, type Brief } from "./service";
import {
  evidence,
  focusedRow,
  readingRows,
  type Topic,
  type Quote,
  type Entry,
  type Group,
} from "./research-data";

type Schema = components["schemas"];
export type Opening = Schema["DatedOpening"];
export type Finding = Schema["SavedFinding"];
export type Anchor = Schema["Anchor"];
export type Search = Schema["Seek"];
export type Reading = Pick<Brief, "id" | "kb_id" | "request" | "documents">;
export type EventLine = {
  origin: Anchor;
  entry: Entry;
  group: Group;
  note?: Finding;
  opening?: Opening;
  newer: boolean;
  related: boolean;
};
export const roles: Record<Finding["role"], string> = {
  proposal: "方案建议",
  record: "会议记录",
  observation: "观察",
  open: "待确认",
  condition: "适用条件",
  measurement: "测试结果",
  reading: "个人解读",
};
export const stamp = (o?: Opening) =>
  o
    ? o.start.replaceAll("-", ".") +
      (o.end === o.start ? "" : " – " + o.end.slice(8))
    : "材料日期未确认";
export function shortName(row: EventLine) {
  const m = row.opening?.lines
    .map((x) => x.text.trim())
    .find((s) => /^(?:source|submitted by|来源|提交单位)\s*[:：]/iu.test(s));
  return m
    ? m.replace(/^[^:：]+[:：]\s*/u, "") + " · " + row.group.source.filename
    : row.group.source.filename;
}
export function same(a?: Anchor, b?: Anchor) {
  return !!a && !!b && a.pin_id === b.pin_id && a.slot === b.slot;
}
export function keyOf(o: Anchor) {
  return o.pin_id + "/" + o.slot;
}
export function ordered(t: Topic): EventLine[] {
  const newer = new Set(
    t.entries.flatMap((e) =>
      e.material.groups
        .filter((g) =>
          e.updates.some((u) => u.version_id === g.source.version_id),
        )
        .map((g) => keyOf({ pin_id: e.id, slot: g.key })),
    ),
  );
  const items = t.entries.flatMap((entry) =>
    entry.material.groups.map((group) => {
      const origin = { pin_id: entry.id, slot: group.key };
      const note = t.findings?.find((f) => same(f.origin, origin));
      return {
        origin,
        entry,
        group,
        note,
        opening: entry.openings?.find(
          (o) => o.version_id === group.source.version_id,
        ),
        newer: newer.has(keyOf(origin)),
        related: !!note?.relates.some((a) => newer.has(keyOf(a))),
      };
    }),
  );
  // Stable ties. Equal and overlapping dates are not a revision relation.
  return items.sort((a, b) =>
    (a.opening?.start ?? "~") < (b.opening?.start ?? "~")
      ? -1
      : (a.opening?.start ?? "~") > (b.opening?.start ?? "~")
        ? 1
        : 0,
  );
}
export function visible(q: Pick<Quote, "text" | "notation">) {
  return q.notation?.length ? q.notation.map((n) => n.value).join("") : q.text;
}
export function preview(items: Quote[], terms: string[], passage = false) {
  const literals = terms.map((t) => t.toLowerCase());
  const hit = readingRows(items, passage)
    .map((row) => ({
      s: row.map(visible).join("").replace(/\s+/gu, " ").trim(),
    }))
    .map(({ s }) => ({
      s,
      score: literals.filter((t) => s.toLowerCase().includes(t)).length,
    }))
    .sort((a, b) => b.score - a.score)[0];
  return hit ? hit.s.slice(0, 200) + (hit.s.length > 200 ? "…" : "") : "";
}
export function compact(row: EventLine) {
  if (row.note?.text) return row.note.text;
  const focus = focusedRow(row.entry);
  if (!focus) return sourcePreview(row);
  const chars = Array.from(focus.map(visible).join("").trim());
  return chars.slice(0, 200).join("") + (chars.length > 200 ? "…" : "");
}

export function sourceRows(row: EventLine) {
  const grid = row.group.source_table;
  const keys = grid
    ? grid.rows.flatMap((line) =>
        line.flatMap((cell) => (cell.held ? [] : cell.labels)),
      )
    : row.group.labels;
  return keys.map((l) => evidence(row.entry.material, l));
}

export function sourcePreview(row: EventLine) {
  const all = sourceRows(row);
  const body = readingRows(all, row.group.role === "passage")
    .filter((group) => group.map(visible).join("").trim().length >= 15)
    .flat();
  return preview(
    body.length ? body : all,
    row.entry.material.question.match(/[a-z0-9]+/gi) ?? [],
    row.group.role === "passage",
  );
}

export function canRecover(
  before: Topic,
  next: Topic,
  draft: Pick<Finding, "origin" | "relates">,
) {
  if (
    before.topic_id !== next.topic_id ||
    before.revision_id === next.revision_id
  )
    return false;
  // A previously withdrawn interpretation must not come back with a stale form.
  for (const point of [draft.origin, ...draft.relates]) {
    const get = (t: Topic) =>
      t.entries.find(
        (e) =>
          e.id === point.pin_id &&
          e.material.groups.some((g) => g.key === point.slot),
      );
    const a = get(before),
      b = get(next);
    if (
      !a ||
      !b ||
      a.material.kb_id !== b.material.kb_id ||
      a.material.reading_id !== b.material.reading_id ||
      a.material.evidence_digest !== b.material.evidence_digest
    )
      return false;
    if (
      before.findings?.some((f) => same(f.origin, point)) &&
      !next.findings?.some((f) => same(f.origin, point))
    )
      return false;
  }
  return true;
}

export async function findParts(r: Reading, body: Search, signal: AbortSignal) {
  const src = r.documents.find(
    (x) => x.source.version_id === body.version_id,
  )?.source;
  if (!src) throw Error("reading_version_missing");
  const b = unwrap(
    await api.POST(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/excerpts",
      {
        params: { path: { kb_id: r.kb_id, turn_id: r.id } },
        body,
        signal,
        cache: "no-store",
      },
    ),
  );
  if (
    b.version.version_id !== src.version_id ||
    b.version.source_sha256 !== src.source_sha256 ||
    b.version.canonical_sha256 !== src.canonical_sha256 ||
    b.request.query !== body.query ||
    b.request.version_id !== src.version_id ||
    b.request.follow?.topic_id !== body.follow?.topic_id ||
    b.request.follow?.revision_id !== body.follow?.revision_id ||
    (b.request.follow?.focus ?? null) !== (body.follow?.focus ?? null) ||
    Boolean(b.focus) !== (body.follow?.focus === "questions") ||
    (body.follow && !same(body.follow.source, b.request.follow?.source))
  )
    throw Error("research_query_changed");
  const borrowed = new Set([
    ...(b.focus?.earlier ?? []),
    ...(b.focus?.reading ?? []),
  ]);
  const missing = new Set(b.focus?.missing);
  if (Array.from(missing).some((t) => !borrowed.has(t)))
    throw Error("research_query_changed");
  for (const x of b.candidates) {
    if (x.shared?.some((t) => !borrowed.has(t) || missing.has(t)))
      throw Error("research_query_changed");
    const { material: m, span } = x;
    const g = m.groups[0];
    if (
      !g ||
      m.groups.length !== 1 ||
      m.reading_id !== r.id ||
      m.kb_id !== r.kb_id ||
      span.version_id !== src.version_id ||
      g.source.version_id !== src.version_id ||
      g.source.source_sha256 !== src.source_sha256 ||
      g.labels.length !== m.originals.length ||
      span.last - span.first + 1 !== m.originals.length
    )
      throw Error("research_scope_changed");
    await Promise.all(
      m.originals.map(async (q, i) => {
        if (
          q.ref.label !== g.labels[i] ||
          q.ref.ordinal !== span.first + i ||
          q.ref.version_id !== src.version_id ||
          q.ref.text_sha256 !== (await originalHash(q.text))
        )
          throw Error("research_quote_changed");
      }),
    );
  }
  return b;
}
