import type { components } from "../generated/api";
import type { Material } from "./research-data";
import { gridPositions } from "./source-grid";

// Input always comes through checkGrid. Only the origin of a span is
// addressable. Never forward-fill a blank, derive a value, or collapse
// headers from distinct merged cells just because their text is equal.
type Cell = { label: string; text: string };
type Column = { path: Cell[]; index: number };
type Row = { side: Cell[]; values: Cell[]; index: number };
export type Matrix = {
  axes: Cell[];
  columns: Column[];
  rows: Row[];
};
type OriginalTable = { number: number; digest: string };
export type TableSpot = OriginalTable & {
  value: string;
  labels: string[];
};

// A verified source may be readable even when we cannot infer column roles.
// Only a linked cell may be highlighted. Never invent a cell for a whole table.
export type TableTarget = (OriginalTable & { value: null }) | TableSpot;

export function matchesTarget(m: Material, target: TableTarget) {
  const group = m.groups[0];
  if (
    m.groups.length !== 1 ||
    group?.source_table?.number !== target.number ||
    target.digest !== m.evidence_digest
  )
    return false;
  return (
    target.value === null ||
    (group.labels.includes(target.value) &&
      target.labels.every((label) => group.labels.includes(label)))
  );
}

const scalar =
  /^[+\u2212-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\u2212-]?\d+)?(?:[ \u00a0]?[%‰])?$/u;
const compact = (cells: Cell[]) =>
  cells.filter((cell, j) => !j || cell !== cells[j - 1]);
const distinct = (paths: Cell[][]) =>
  new Set(paths.map((path) => JSON.stringify(path.map((c) => c.text)))).size ===
  paths.length;

export function readMatrix(material: Material): Matrix | undefined {
  const table = material.groups[0]?.source_table;
  if (!table?.caption || table.discussion?.status !== "single") return;
  gridPositions(table);
  const quotes = new Map(material.originals.map((o) => [o.ref.label, o]));
  // Require an explicit top-left header. Its height defines the complete
  // header band. The body must have a rectangular suffix of literal numbers.
  const first = table.rows[0][0];
  const h = first.rowspan;
  if (first.colspan !== 1 || table.rows.length < h + 2) return;
  const matrix: Cell[][] = table.rows.map(() => []);
  const { width } = table;
  for (const [i, row] of table.rows.entries())
    for (const cell of row) {
      const { labels, column, rowspan, colspan } = cell;
      const original = quotes.get(labels[0]);
      if (
        cell.held ||
        labels.length !== 1 ||
        !original ||
        original.notation?.length ||
        (i < h ? i + rowspan > h : colspan !== 1)
      )
        return;
      const text = original.text.trim();
      if (!text || /[\p{Cc}\p{Cf}]/u.test(text)) return;
      const point: Cell = { label: labels[0], text };
      for (let r = i; r < i + rowspan; r++)
        for (let c = column - 1; c < column - 1 + colspan; c++)
          matrix[r][c] = point;
    }
  const body = matrix.slice(h);
  const header = matrix.slice(0, h);
  const path = (c: number) => compact(header.map((row) => row[c]));
  let start = width;
  while (start > 1 && body.every((r) => scalar.test(r[start - 1].text)))
    start--;
  if (start === width) return;
  const axes = matrix[0].slice(0, start);
  // Reject a mixed text/number prefix or an ambiguous axis title.
  // Retain numeric IDs in the first column exactly as printed.
  if (
    !distinct(axes.map((cell) => [cell])) ||
    axes.some(
      (_, j) =>
        path(j).length !== 1 ||
        (j > 0 && body.some((row) => scalar.test(row[j].text))),
    )
  )
    return;
  const columns = matrix[0]
    .slice(start)
    .map((_, i) => ({ path: path(i + start), index: i }));
  const rows = body.map((row, index) => ({
    side: row.slice(0, start),
    values: row.slice(start),
    index: index + h + 1,
  }));
  const labels = rows.flatMap((r) => r.values.map((c) => c.label));
  if (
    !distinct(columns.map((c) => c.path)) ||
    !distinct(rows.map((r) => r.side)) ||
    new Set(labels).size !== labels.length
  )
    return;
  return { axes, columns, rows };
}

export function pinpoint(
  material: Material,
  matrix: Matrix,
  row: Row,
  column: Column,
): TableSpot {
  const grid = material.groups[0].source_table!;
  return {
    number: grid.number,
    digest: material.evidence_digest,
    value: row.values[column.index].label,
    labels: [
      ...grid.before,
      ...[...matrix.axes, ...row.side, ...column.path].map((c) => c.label),
    ],
  };
}

type Tables = components["schemas"]["SourceTables"];
type Listing = components["schemas"]["TableListing"];
const clean = (s: string) => s.normalize("NFKC").toLowerCase();
function captionIds(s: string) {
  return Array.from(
    clean(s).matchAll(/(?:\btable\s*|表\s*)(\d+)(?![a-z0-9]|[.-]\d)/gu),
    (m) => m[1],
  );
}

// A reference to a table is a locator only. An incidental numeric hit,
// directory order or inherited topic must never select a table by itself.
export function locate(
  tables: Tables,
): { entry: Listing; via: string } | undefined {
  const dir = tables.directory;
  if (!dir?.entries.length || dir.count !== dir.entries.length) return;
  const ids = new Set(captionIds(tables.question));
  if (ids.size) {
    if (ids.size !== 1) return;
    const matches = dir.entries.filter((e) => {
      const m = /^(?:table\s*|表\s*)(\d+)(?![a-z0-9]|[.-]\d)/u.exec(
        clean(e.caption.trim()),
      );
      return m && ids.has(m[1]);
    });
    if (matches.length === 1) return { entry: matches[0], via: "原问题注" };
    return;
  }
  if (tables.matched !== tables.candidates.length) return;
  const matched = tables.candidates.filter((x) =>
    x.in_cells.some((t) => /\p{L}/u.test(t)),
  );
  if (matched.length !== 1) return;
  const x = matched[0];
  const entry = dir.entries.find((e) => e.number === x.choice.number);
  if (entry)
    return {
      entry,
      via: "原表含 " + x.in_cells.filter((t) => /\p{L}/u.test(t)).join(" / "),
    };
}

export function options(m: Matrix) {
  const values = m.axes.map((_, i) => [
    ...new Set(m.rows.map((r) => r.side[i].text)),
  ]);
  // Repeating leaf headings give the same field across column groups.
  const leaves = new Set(m.columns.map((c) => c.path.at(-1)!.text));
  return { values, leaves: [...leaves] };
}
export type Selection = { side: (string | undefined)[]; field?: string };
export function restrict(m: Matrix, s: Selection) {
  const rows = m.rows.filter((r) =>
    s.side.every((v, i) => v === undefined || r.side[i].text === v),
  );
  const columns = m.columns.filter(
    (c) => !s.field || c.path.at(-1)!.text === s.field,
  );
  return { rows, columns };
}

// A literal, case-sensitive header match is a reversible starting view, not
// intent classification. Never carry an earlier filter or match a data value.
export function sameLabel(matrix: Matrix, question: string): Selection {
  const all = { side: [] };
  const words = new Set(question.match(/[A-Za-z0-9_.-]+/gu));
  const optionsByAxis = options(matrix).values;
  const labels = optionsByAxis.flatMap((choices, i) =>
    choices.flatMap((value) =>
      choices.length > 1 &&
      /[a-zA-Z].*[a-zA-Z]/u.test(value) &&
      words.has(value)
        ? [{ i, value }]
        : [],
    ),
  );
  if (labels.length !== 1) return all;
  const [{ i, value }] = labels;
  if (
    matrix.columns.some((c) => c.path.some((h) => h.text === value)) ||
    matrix.axes.some((h) => h.text === value)
  )
    return all;
  return { side: matrix.axes.map((_, n) => (i === n ? value : undefined)) };
}

// Navigation aid only: a row and a paragraph mentioning this table share
// literal decimals. Keep the complete paragraph, its order and its location.
// No rounding, unit conversion, attribution, or equality assertion.
export function alongside(
  material: Material,
  matrix: Matrix,
  view: Pick<Matrix, "rows" | "columns">,
) {
  const g = material.groups[0].source_table!;
  const seen = new Set<string>(),
    duplicates = new Set<string>();
  for (const r of matrix.rows)
    for (const c of r.values) {
      if (seen.has(c.text)) duplicates.add(c.text);
      seen.add(c.text);
    }
  const original = new Map(material.originals.map((o) => [o.ref.label, o]));
  const links = [];
  for (const p of g.discussion?.paragraphs ?? []) {
    const parts = p.labels.map((k) => original.get(k)!);
    if (parts.some((o) => o.notation?.length)) continue;
    const text = parts.map((o) => o.text).join("");
    // Integers are often caption numbers. Include the sign and percent
    // suffix in the match. Never match within a range or a longer number.
    const decimals = new Set(
      Array.from(
        text.matchAll(
          /(?<![\p{L}\p{N}_,.+−–-])[+\u2212-]?\d+\.\d+(?:[ \u00a0]?[%‰])?(?![\p{L}\p{N}_%‰+−–-]|[,.]\d|\s*[%‰])/gu,
        ),
        (x) => x[0],
      ),
    );
    for (const row of view.rows) {
      const pairs = view.columns.filter((c) => {
        const value = row.values[c.index].text;
        return decimals.has(value) && !duplicates.has(value);
      });
      if (pairs.length >= 2)
        links.push({ row, pairs, text, origin: parts[0].ref });
    }
  }
  return links;
}

type Focused = Pick<components["schemas"]["Reading"], "focus" | "request">;

export function automatic(reading: Focused) {
  // An unresolved task can use the explicit chooser. It does not need a
  // background directory scan just to ask the user to clarify something.
  return reading.focus.purpose === "find" && reading.focus.terms.length > 0;
}

export function inherited(
  reading: Focused,
  tables: Tables,
): { entry: Listing; term: string } | undefined {
  const { focus, request } = reading;
  const dir = tables.directory;
  if (
    !automatic(reading) ||
    !dir ||
    dir.entries.length !== dir.count ||
    focus.origin !== "continued" ||
    !focus.turn_id ||
    focus.terms.length !== 1 ||
    focus.turn_id !== (request.reply_to ?? request.expected_head) ||
    request.version_ids.length !== 1 ||
    request.version_ids[0] !== tables.version.version_id ||
    request.question !== tables.question ||
    captionIds(request.question).length ||
    tables.matched !== tables.candidates.length
  )
    return;
  const term = focus.terms[0];
  // Current matches have already been scope- and hash-checked. Never
  // recover a whole prior grid, old numbers, or a local user filter.
  const matching = tables.candidates.filter(({ in_cells, material: m }) => {
    if (!in_cells.length || m.groups.length !== 1) return false;
    const g = m.groups[0].source_table;
    const words = new Map(m.originals.map((o) => [o.ref.label, o]));
    return g?.rows.some((row) =>
      row.some((cell) => {
        const o = words.get(cell.labels[0]);
        return (
          !cell.held &&
          cell.labels.length === 1 &&
          o &&
          !o.notation?.length &&
          o.text.trim() === term
        );
      }),
    );
  });
  if (matching.length !== 1) return;
  const entry = dir.entries.find((e) => e.number === matching[0].choice.number);
  if (entry) return { entry, term };
}
