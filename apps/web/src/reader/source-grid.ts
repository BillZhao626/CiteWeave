import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import type { Reading } from "./evolution-data";
import { paragraph } from "./source-paragraph";
import type { Material, Topic } from "./research-data";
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
  const d = g.discussion;
  if (
    d &&
    (g.after.length ||
      g.list_items.length ||
      !Number.isInteger(d.matches) ||
      d.matches < d.paragraphs.length ||
      d.paragraphs.length > 6 ||
      d.paragraphs.some(
        (p) => !p.labels.length || !Number.isInteger(p.start) || p.start < 0,
      ) ||
      !["single", "ambiguous", "unlabelled"].includes(d.status) ||
      (d.status !== "single" && d.matches !== 0) ||
      (d.status === "unlabelled" ? d.marker !== null : !g.caption || !d.marker))
  )
    throw Error("grid_invalid");
  const keys = [
    ...g.before,
    ...positions,
    ...g.after,
    ...(d?.paragraphs.flatMap((p) => p.labels) ?? []),
  ];
  if (
    !positions.length ||
    keys.length > 160 ||
    new Set(keys).size !== keys.length ||
    g.list_items.some((k) => !neighbours.includes(k)) ||
    (g.caption && !g.before.length)
  )
    throw Error("grid_invalid");
  return keys;
}

function original(r: Reading) {
  const src = r.documents[0]?.source;
  if (
    !src ||
    src.format !== "DOCX" ||
    r.documents.length !== 1 ||
    r.request.version_ids.length !== 1 ||
    r.request.version_ids[0] !== src.version_id
  )
    throw Error("reading_version_missing");
  return src;
}

function same(src: components["schemas"]["ReadSource"], s: typeof src) {
  return (
    s.version_id === src.version_id &&
    s.source_sha256 === src.source_sha256 &&
    s.canonical_sha256 === src.canonical_sha256 &&
    s.sequence === src.sequence
  );
}

export async function checkGrid(
  m: Material,
  number: number,
  guided: boolean,
  r?: Reading,
) {
  const group = m.groups[0],
    g = group?.source_table;
  if (
    !g ||
    m.groups.length !== 1 ||
    group.role !== "source_table" ||
    Boolean(g.discussion) !== guided ||
    g.number !== number ||
    group.labels.length !== m.originals.length ||
    (r &&
      (m.kb_id !== r.kb_id ||
        m.reading_id !== r.id ||
        m.question !== r.request.question ||
        !same(original(r), group.source)))
  )
    throw Error("research_scope_changed");
  const order = gridPositions(g);
  if (order.length !== m.originals.length) throw Error("grid_invalid");
  await Promise.all(
    m.originals.map(async (q, i) => {
      if (
        q.ref.version_id !== group.source.version_id ||
        q.ref.label !== order[i] ||
        q.ref.label !== group.labels[i] ||
        q.ref.label !== "T" + q.ref.ordinal ||
        q.ref.text_sha256 !== (await originalHash(q.text))
      )
        throw Error("research_quote_changed");
    }),
  );
  const d = g.discussion;
  if (!d) return;
  if (
    group.key !==
    "table-discussion-v1-" + group.source.version_id + "-" + g.number
  )
    throw Error("research_scope_changed");
  const map = new Map(m.originals.map((o) => [o.ref.label, o]));
  if (d.marker && !map.get(g.before[0])?.text.trimStart().startsWith(d.marker))
    throw Error("research_quote_changed");
  for (const { labels, start } of d.paragraphs) {
    const parts = labels.map((k) => map.get(k)!);
    const text = parts.length > 1 ? paragraph(parts) : parts[0].text;
    if (
      !text ||
      parts.some(
        (o) =>
          o.ref.cell ||
          o.notation?.length ||
          !/^word\/document\.xml:\/document\/body\/p\[\d+\](?:#representation\[\d+:\d+\])?$/u.test(
            o.ref.block_id,
          ) ||
          (parts.length === 1 && o.ref.block_id.includes("#representation")),
      ) ||
      !d.marker ||
      Array.from(text)
        .slice(start, start + Array.from(d.marker).length)
        .join("") !== d.marker
    )
      throw Error("research_quote_changed");
  }
}

export async function checkDiscussions(t: Topic) {
  for (const { material: m } of t.entries) {
    const grid = m.groups[0]?.source_table;
    if (
      m.groups.some(
        (g) =>
          g.source_table?.discussion ||
          g.key.startsWith("table-discussion-v1-"),
      )
    ) {
      if (!grid) throw Error("grid_invalid");
      await checkGrid(m, grid.number, true);
    }
  }
  return t;
}

export async function openTable(
  r: Reading,
  item: components["schemas"]["TableListing"],
  signal: AbortSignal,
) {
  original(r);
  const material = unwrap(
    await api.GET(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/tables/{number}",
      {
        params: {
          path: { kb_id: r.kb_id, turn_id: r.id, number: item.number },
        },
        signal,
        cache: "no-store",
      },
    ),
  );
  await checkGrid(material, item.number, true, r);
  const g = material.groups[0].source_table!;
  if (
    g.width !== item.width ||
    g.rows.length !== item.height ||
    g.before.map((_, i) => material.originals[i].text.trim()).join(" ") !==
      item.caption
  )
    throw Error("research_quote_changed");
  return material;
}

export async function findTables(r: Reading, signal: AbortSignal) {
  const src = original(r);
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
  if (!same(src, report.version) || r.request.question !== report.question)
    throw Error("research_query_changed");
  const dir = report.directory;
  if (
    dir &&
    (dir.count > report.available ||
      dir.count < dir.entries.length ||
      dir.entries.some(
        (v, i) =>
          !Number.isInteger(v.number) ||
          v.number < 1 ||
          v.number > report.total ||
          (i > 0 && v.number <= dir.entries[i - 1].number) ||
          v.width < 2 ||
          v.height < 2 ||
          v.width * v.height > 160,
      ))
  )
    throw Error("grid_invalid");
  for (const { choice, material } of report.candidates) {
    if (choice.version_id !== src.version_id || choice.layout !== "context-v1")
      throw Error("research_scope_changed");
    await checkGrid(material, choice.number, false, r);
  }
  return report;
}
