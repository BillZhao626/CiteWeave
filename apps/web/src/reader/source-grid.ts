import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import type { Reading } from "./evolution-data";
import { originalHash } from "./service";

type Grid = components["schemas"]["SourceTable"];

// Never silently move a cell when a neighbouring span is absent. A held
// position is a hole with coordinates, distinct from an authored empty cell.
export function gridPositions(g: Grid) {
  const occupied = new Map<number, number>();
  const positions: string[] = [];
  const w = g.width;
  if (
    !Number.isInteger(w) ||
    w < 2 ||
    g.rows.length < 2 ||
    w * g.rows.length > 160
  )
    throw Error("grid_invalid");
  for (const [i, row] of g.rows.entries()) {
    let next = 1;
    for (const cell of row) {
      while ((occupied.get(next) ?? 0) > i) next++;
      const { column: c, colspan: a, rowspan: b, labels } = cell;
      if (
        c !== next ||
        !Number.isInteger(a) ||
        !Number.isInteger(b) ||
        a < 1 ||
        b < 1 ||
        c + a > w + 1 ||
        b + i > g.rows.length ||
        (cell.held && labels.length)
      )
        throw Error("grid_invalid");
      for (; next < c + a; next++) {
        if ((occupied.get(next) ?? 0) > i) throw Error("grid_invalid");
        occupied.set(next, i + b);
      }
      positions.push(...labels);
    }
    for (let col = 1; col <= w; col++) {
      if ((occupied.get(col) ?? 0) <= i) throw Error("grid_invalid");
    }
  }
  const neighbours = [...g.before, ...g.after];
  const keys = [...g.before, ...positions, ...g.after];
  if (
    !positions.length ||
    new Set(keys).size !== keys.length ||
    g.list_items.some((k) => !neighbours.includes(k)) ||
    (g.caption && !g.before.length)
  )
    throw Error("grid_invalid");
  return keys;
}

export async function findTables(r: Reading, signal: AbortSignal) {
  const src = r.documents[0]?.source;
  if (
    !src ||
    src.format !== "DOCX" ||
    r.documents.length !== 1 ||
    r.request.version_ids.length !== 1 ||
    r.request.version_ids[0] !== src.version_id
  )
    throw Error("reading_version_missing");
  const report = unwrap(
    await api.GET(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/tables",
      {
        params: { path: { kb_id: r.kb_id, turn_id: r.id } },
        signal,
        cache: "no-store",
      },
    ),
  );
  const same = (s: typeof report.version) =>
    s.version_id === src.version_id &&
    s.source_sha256 === src.source_sha256 &&
    s.canonical_sha256 === src.canonical_sha256 &&
    s.sequence === src.sequence;
  if (!same(report.version) || r.request.question !== report.question)
    throw Error("research_query_changed");
  for (const { choice, material: m } of report.candidates) {
    const group = m.groups[0],
      g = group?.source_table;
    if (
      m.kb_id !== r.kb_id ||
      m.reading_id !== r.id ||
      m.question !== report.question ||
      choice.version_id !== src.version_id ||
      choice.layout !== "context-v1" ||
      m.groups.length !== 1 ||
      !g ||
      group.role !== "source_table" ||
      !same(group.source) ||
      choice.number !== g.number ||
      group.labels.length !== m.originals.length
    )
      throw Error("research_scope_changed");
    const order = gridPositions(g);
    if (order.length !== m.originals.length) throw Error("grid_invalid");
    await Promise.all(
      m.originals.map(async (q, i) => {
        if (
          q.ref.version_id !== src.version_id ||
          q.ref.label !== order[i] ||
          q.ref.label !== group.labels[i] ||
          q.ref.label !== "T" + q.ref.ordinal ||
          q.ref.text_sha256 !== (await originalHash(q.text))
        )
          throw Error("research_quote_changed");
      }),
    );
  }
  return report;
}
