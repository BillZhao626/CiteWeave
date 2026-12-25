import { api, unwrap } from "../api";
import type { components } from "../generated/api";
type Schemas = components["schemas"];
export type Brief = Schemas["Reading"];
export type Result = Schemas["ReadResult"];
export type Source = Schemas["SourceBrief"];
export type ReadRequest = Schemas["ReadRequest"];
export type Ref = Schemas["Reference"];
export type Point = Schemas["ReadPoint"];
export const primary = (point: Point) =>
  point.continuation[0] ?? point.labels[point.labels.length - 1];
export type Category = Point["category"];
export type Version = Schemas["Version"];
export type History = Schemas["ReadHistory"];

// A committed response is newer than the previous head observed by this tab.
// Do not regress a newer head if a delayed idempotent reply arrives.
export function withReceipt(
  data: History[] | undefined,
  b: Brief,
  onlyThread: boolean,
): History[] {
  const rows = data ?? [];
  const last = rows.find((x) => x.thread_id === b.thread_id);
  if (last && last.id !== b.request.expected_head && last.id !== b.id)
    return rows;
  const entry: History = {
    thread_id: b.thread_id,
    id: b.id,
    question: b.request.question,
    title: b.title,
    parent_id: b.request.expected_head ?? null,
    created_at: b.created_at,
    source_count: b.documents.length,
    version_ids: onlyThread ? (b.request.version_ids ?? null) : null,
  };
  return [
    entry,
    ...rows.filter((x) =>
      onlyThread ? x.id !== b.id : x.thread_id !== b.thread_id,
    ),
  ].slice(0, onlyThread ? 100 : 20);
}

const path = "/v1/knowledge-bases/{kb_id}/readings" as const;
const turnPath = "/v1/knowledge-bases/{kb_id}/readings/{turn_id}" as const;
const refPath =
  "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/references/{label}" as const;

export const recentKey = (kb: string) => ["reader", kb, "history"] as const;
export const threadKey = (kb: string, id: string | undefined) =>
  [...recentKey(kb), id] as const;
export const turnKey = (kb: string, id: string) =>
  ["reader", kb, "turn", id] as const;

export async function recents(kb_id: string, thread_id?: string) {
  return unwrap(
    await api.GET(path, {
      params: {
        path: { kb_id },
        query: thread_id ? { thread_id, limit: 100 } : { limit: 20 },
      },
    }),
  );
}
export async function submit(kb_id: string, body: ReadRequest, key: string) {
  return readResult(
    unwrap(
      await api.POST(path, {
        params: { path: { kb_id }, header: { "idempotency-key": key } },
        body,
      }),
    ),
  );
}
async function readWire(kb_id: string, turn_id: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET(turnPath, { params: { path: { kb_id, turn_id } }, signal }),
  );
}
// openapi-fetch widens tuples to arrays. Check the pair before using it as a count.
function readResult(wire: Awaited<ReturnType<typeof readWire>>): Result {
  const { reading } = wire;
  const documents = reading.documents.map((d) => ({
    ...d,
    found: d.found.map((items): Source["found"][number] => {
      const [kind, count] = items;
      if (
        items.length !== 2 ||
        typeof kind !== "string" ||
        typeof count !== "number" ||
        !Number.isSafeInteger(count) ||
        count < 0
      )
        throw new Error("reading_identity_invalid");
      return [kind, count];
    }),
  }));
  const { choice, request } = reading;
  const scope = choice?.version_id
    ? [choice.version_id]
    : choice?.state === "unclear"
      ? []
      : request.version_ids;
  if (
    choice &&
    (scope.some((id) => !request.version_ids.includes(id)) ||
      scope.length !== documents.length ||
      documents.some((d, i) => d.source.version_id !== scope[i]) ||
      reading.references.some((r) => !scope.includes(r.version_id)) ||
      !!choice.version_id !== ["continued", "named"].includes(choice.state))
  )
    throw new Error("reading_identity_invalid");
  const order = reading.record_order;
  if (order) {
    const identities = documents.map((d) => d.source.identity);
    const pair = [order.earlier, order.later];
    if (
      documents.length !== 2 ||
      new Set(pair).size !== 2 ||
      reading.focus.purpose !== "status" ||
      pair.some(
        (k) =>
          !identities.includes(k) || !wire.excerpts.some((e) => e.label === k),
      ) ||
      reading.claims.some(
        (c) =>
          c.quotes.length !== 1 ||
          !pair.includes(c.labels[0]) ||
          !documents.some(
            (d) =>
              d.source.identity === c.labels[0] &&
              d.points.some((p) => p.labels.at(-1) === c.quotes[0]),
          ),
      )
    )
      throw new Error("reading_identity_invalid");
  }
  const compared = (reading.compared ?? []).map(
    (row, i): Brief["compared"][number] => {
      const [a, b] = row.headings;
      if (
        row.headings.length !== 2 ||
        documents.length !== 2 ||
        !a ||
        !b ||
        a === b ||
        documents[0].chapters[i]?.label !== a ||
        documents[1].chapters[i]?.label !== b
      ) {
        throw new Error("reading_identity_invalid");
      }
      return { ...row, headings: [a, b] };
    },
  );
  return { ...wire, reading: { ...reading, documents, compared } };
}
export async function getTurn(kb: string, turn: string, signal?: AbortSignal) {
  return readResult(await readWire(kb, turn, signal));
}
export async function passage(
  b: Brief,
  label: string,
  center?: number,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET(refPath, {
      params: {
        path: { kb_id: b.kb_id, turn_id: b.id, label },
        query: { center },
      },
      signal,
    }),
  );
}
export type TextHit = Schemas["TextHit"];
export type SearchRequest = Schemas["FindRequest"];
export type ReaderWindow = Schemas["ReadWindow"];

const findPath = "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/find" as const;
const openPath =
  "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/find/open" as const;

export async function originalHash(text: string) {
  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(text),
  );
  const hex = Array.from(new Uint8Array(digest), (n) =>
    n.toString(16).padStart(2, "0"),
  ).join("");
  return hex;
}

export function samePosition(left: Ref, right: Ref) {
  return (
    left.block_id === right.block_id &&
    left.version_id === right.version_id &&
    left.ordinal === right.ordinal &&
    left.text_sha256 === right.text_sha256 &&
    left.location === right.location &&
    left.section === right.section &&
    left.cell?.frame === right.cell?.frame &&
    left.cell?.row === right.cell?.row &&
    left.cell?.column === right.cell?.column &&
    left.evidence_ids.length === right.evidence_ids.length &&
    left.evidence_ids.length > 0 &&
    left.evidence_ids.every((v, i) => right.evidence_ids[i] === v)
  );
}

export async function findText(
  b: Brief,
  body: SearchRequest,
  signal?: AbortSignal,
) {
  const data = unwrap(
    await api.POST(findPath, {
      params: { path: { kb_id: b.kb_id, turn_id: b.id } },
      body,
      signal,
    }),
  );
  const pool = [...b.references, ...(b.excluded ?? [])];
  const shown = new Set(b.claims.flatMap((c) => c.quotes));
  for (const d of b.documents)
    if (d.grid) {
      for (const k of [...d.grid.headers, ...d.grid.rows.flat()])
        if (k) shown.add(k);
    }
  const seen = new Set<string>();
  for (const hit of data.hits) {
    const { location: l, source: r, label } = hit;
    const prior = pool.find(
      (v) => v.version_id === l.version_id && v.ordinal === l.ordinal,
    );
    if (
      !b.documents.some((d) => d.source.version_id === l.version_id) ||
      (body.version_id && l.version_id !== body.version_id) ||
      l.version_id !== r.version_id ||
      l.text_sha256 !== r.text_sha256 ||
      l.ordinal !== r.ordinal ||
      l.start < 0 ||
      l.end <= l.start ||
      Array.from(hit.match).length !== Math.min(l.end - l.start, 120) ||
      (prior?.label ?? null) !== label ||
      (prior && !samePosition(r, prior)) ||
      hit.excerpted !== !!(label && shown.has(label)) ||
      (body.not_excerpted && hit.excerpted) ||
      seen.has(r.label) ||
      !r.evidence_ids.length ||
      r.label !==
        `F${b.request.version_ids.indexOf(l.version_id) + 1}-${l.ordinal + 1}`
    )
      throw new Error("reading_identity_invalid");
    seen.add(r.label);
  }
  return data;
}

export async function openText(
  b: Brief,
  request: SearchRequest,
  hit: TextHit,
  center?: number,
  signal?: AbortSignal,
) {
  const { query, match_case, ignore_spaces } = request;
  const { location } = hit;
  const data = unwrap(
    await api.POST(openPath, {
      params: { path: { kb_id: b.kb_id, turn_id: b.id } },
      body: { query, match_case, ignore_spaces, location, center },
      signal,
    }),
  );
  if (
    !samePosition(data.reference, hit.source) ||
    data.reference.label !== hit.source.label
  )
    throw new Error("reading_identity_invalid");
  const rows = data.blocks.filter((x) => x.selected);
  if (!rows.length && center !== undefined) return data;
  if (rows.length !== 1 || rows[0].ordinal !== location.ordinal)
    throw new Error("reading_identity_invalid");
  const { text } = rows[0];
  const hex = await originalHash(text);
  const chars = Array.from(text);
  if (
    hex !== location.text_sha256 ||
    location.end > chars.length ||
    chars
      .slice(location.start, Math.min(location.start + 120, location.end))
      .join("") !== hit.match ||
    chars.slice(Math.max(0, location.start - 34), location.start).join("") !==
      hit.before ||
    chars.slice(location.end, location.end + 42).join("") !== hit.after
  )
    throw new Error("reading_identity_invalid");
  return data;
}

export function explain(err: unknown) {
  const details: Record<string, string> = {
    reading_match_changed: "查找位置已变化，请重新查找并核对当前版本。",
    reading_match_not_found: "该段落不在本轮可查的原文中。请重新选择资料。",
    reading_stale_head:
      "另一个窗口已加入新问题。请先打开最新一轮，再确定是否继续。",
    reading_scope_too_large: "选中的资料超过本机单次阅读容量。请减少资料数量。",
    reading_source_not_ready: "资料仍在处理，准备完成后再试。",
    reading_key_conflict: "此提交编号对应另一条请求。请先核对最近的阅读记录。",
    reading_not_found: "无法读取这条记录，可能不在当前资料库。",
    reading_version_changed: "来源版本已发生变化，请重新确认。",
    unauthorized: "登录已失效，请重新登录。",
    version_not_found: "当前工作区无法读取这个版本。",
    reading_identity_invalid: "原文或版本无法核实，未显示内容。",
  };
  return (
    (err instanceof Error && details[err.message]) ||
    "读取未完成。请检查当前来源和本地服务。"
  );
}
export const kindName = (k: string | undefined) => {
  const kinds: Record<string, string> = {
    VENDOR_CONTRIBUTION: "公司提案",
    MEETING_RECORD: "会议报告",
    FORMAL_STANDARD: "正式标准",
    MEETING_CONCLUSION: "会议结论",
    RESEARCH_PROPOSAL: "研究提案",
  };
  return kinds[k || ""] || "文档";
};
export const categories: Record<Category, string> = {
  identity: "来源",
  decision: "共识条目",
  open: "仍待明确",
  unapproved: "未获批准",
  proposal: "提案",
  observation: "观察",
  finding: "结论",
  summary: "摘要",
  mention: "相关表述",
};
export const names = (version: Version) => {
  const meta = version.source_metadata;
  const prefix = meta?.version_label;
  const name = version.filename.replace(/\.(pdf|docx|xlsx)$/i, "");
  return (
    (prefix && name.startsWith(prefix)
      ? name.slice(prefix.length).replace(/^[·\s_-]+/, "")
      : name) || name
  );
};

type Choice = {
  label: string;
  detail: string;
  ids: string[];
  source: "registered" | "history";
};

// Keep the list stable during an individual check/uncheck. Reorder only
// on an accepted answer or an explicit batch choice, following A/B/... .
export function inReadingOrder(versions: Version[], accepted: string[] = []) {
  const rank = new Map(accepted.map((id, i) => [id, i]));
  if (rank.size < 2) return versions;
  return [...versions].sort(
    (a, b) => (rank.get(a.id) ?? rank.size) - (rank.get(b.id) ?? rank.size),
  );
}

// Ordered, complete sets only. No titles, filenames, upload timestamps or text
// are used to infer a source role, relationship, or which version supersedes one.
export function readingSets(
  versions: Version[],
  trail: History[],
  thread?: string,
) {
  const ready = new Map(
    versions.filter((v) => v.status === "READY").map((v) => [v.id, v]),
  );
  const families = new Map<string, Version[]>();
  for (const v of ready.values()) {
    const m = v.source_metadata;
    if (
      !m?.kind ||
      m.kind === "UNCLASSIFIED" ||
      m.registration !== "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD"
    )
      continue;
    const bucket = families.get(m.kind) ?? [];
    bucket.push(v);
    families.set(m.kind, bucket);
  }
  const sets: Choice[] = [];
  function add(rows: Version[], label: string, source: Choice["source"]) {
    const ids = rows.map((r) => r.id);
    if (
      ids.length < 2 ||
      ids.length > 4 ||
      new Set(ids).size !== ids.length ||
      sets.some((x) => x.ids.join(",") === ids.join(","))
    )
      return;
    const detail = rows
      .map(
        (v, i) =>
          String.fromCharCode(65 + i) + "  " + names(v) + " · v" + v.sequence,
      )
      .join("\n");
    sets.push({ label, ids, detail, source });
  }
  for (const [kind, rows] of families) {
    if (new Set(rows.map((v) => v.document_id)).size !== rows.length) continue;
    // Sort only for reproducible A/B labels. Chronology is never inferred.
    const sorted = rows.sort(
      (a, b) =>
        (a.source_metadata?.version_label ?? "").localeCompare(
          b.source_metadata?.version_label ?? "",
          "en",
          { numeric: true },
        ) || a.id.localeCompare(b.id),
    );
    add(sorted, kindName(kind), "registered");
  }
  if (thread)
    for (const entry of trail) {
      const ids = entry.version_ids;
      if (
        !ids ||
        ids.length < 2 ||
        ids.length !== entry.source_count ||
        entry.thread_id !== thread ||
        !ids.every((id) => ready.has(id))
      )
        continue;
      const rows = ids.map((id) => ready.get(id)!);
      add(rows, entry.question, "history");
    }
  return sets;
}
