import type { components } from "../generated/api";
import { evidence, type Material, type Quote } from "./research-data";

export type Report = components["schemas"]["SourceTables"];
type Grid = components["schemas"]["SourceTable"];
type Column = Grid["rows"][number][number];

// An alphanumeric name is only a lookup clue. Never infer a device or
// edition from a substring of one and never extract its trailing digits.
const token = /[A-Za-z0-9_]+(?:-[A-Za-z0-9_]+)*/g;
function identifier(value: string) {
  return /^[A-Za-z]/.test(value) && /\d/.test(value);
}

function names(text: string) {
  return new Set((text.match(token) ?? []).filter(identifier));
}

// These are literal tokens, never quantities. Keep signs, precision and
// exponents. Don't infer a unit or equate a range with a point estimate.
export function figureMatches(text: string) {
  // Keep indices in the original JS string, including text after a device ID.
  return text
    .replace(token, (s) => (identifier(s) ? " ".repeat(s.length) : s))
    .matchAll(
      /(?<![\d.+−-])[+−-]?\d+(?:\.\d+)?(?:[Ee][+−-]?\d+)?(?!\d|\.\d)/gu,
    );
}

export function figures(text: string) {
  return Array.from(new Set(Array.from(figureMatches(text), (m) => m[0])));
}

function point(m: Material, c: Column, row: number) {
  if (c.held || c.labels.length !== 1) return;
  const p = evidence(m, c.labels[0]);
  const g = m.groups[0].source_table!;
  const { cell, block_id } = p.ref;
  if (
    !cell ||
    cell.row !== row ||
    cell.column !== c.column ||
    !block_id.startsWith(
      "word/document.xml:/document/body/tbl[" +
        g.number +
        "]/tr[" +
        row +
        "]/tc[" +
        c.column +
        "]/",
    )
  )
    throw Error("research_quote_changed");
  return p;
}

function indexText(q: Quote | undefined) {
  return q && q.text.trim() && !q.notation?.length ? q.text : undefined;
}

export function tableLines(m: Material, terms: string[]) {
  const grid = m.groups[0].source_table!;
  if (
    grid.rows.some(
      (row) =>
        row.length !== grid.width ||
        row.some((c) => c.rowspan !== 1 || c.colspan !== 1),
    )
  )
    return [];
  const heads = grid.rows[0].map((c) => point(m, c, 1));
  const stub = indexText(heads[0]);
  // The second physical row sometimes supplies context for the entire
  // column. Display it verbatim with its own address. Never cast it to a
  // unit or combine the two rows into a synthetic heading.
  const second = grid.rows[1]?.map((c) => point(m, c, 2));
  const context = second?.every((q) => {
    const text = indexText(q);
    return text && !/\p{Nd}/u.test(text);
  })
    ? second
    : undefined;
  return grid.rows.slice(1).map((line, i) => {
    const cells = line.map((c, j) => {
      const value = point(m, c, i + 2);
      const tokens = figures(indexText(value) ?? "");
      const hits = terms.filter((t) => tokens.includes(t));
      return {
        column: c.column,
        head: heads[j],
        second: i > 0 && heads[j] ? context?.[j] : undefined,
        value,
        hits,
        empty: !c.held && c.labels.length === 0,
      };
    });
    const name = indexText(cells[0]?.value);
    const key = stub && name ? JSON.stringify([stub, name]) : undefined;
    const hits = terms.filter((t) => cells.some((c) => c.hits.includes(t)));
    return { m, grid, number: grid.number, row: i + 2, key, cells, hits };
  });
}

export type Line = ReturnType<typeof tableLines>[number];

export function planRows(r: Report) {
  if (!r.row_hints) return;
  const terms = figures(r.question);
  if (!terms.length || !r.directory?.entries.length) return;
  const all = r.candidates.flatMap(({ material }) =>
    tableLines(material, terms),
  );
  if (!all.some((l) => l.hits.length)) return;
  // A literal can be present even though the heading was withheld. Use
  // the whole table here so that no filtered row stands in for its scope.
  const unlabelled = new Map<number, Material>();
  for (const line of all) {
    if (line.cells.some((c) => c.hits.length && !c.head?.text.trim()))
      unlabelled.set(line.number, line.m);
  }
  const lines = all.filter((l) => !unlabelled.has(l.number));
  const anchors = new Set(
    lines
      .filter((l) => l.key && l.hits.length)
      .map((l) => l.cells[0].value!.ref.label),
  );
  const wanted = new Set(
    r.row_hints
      .filter((h) => h.anchors.some((k) => anchors.has(k)))
      .map((h) => h.number),
  );
  const extra = r.directory.entries.filter((x) => wanted.has(x.number));
  if (
    extra.length !== wanted.size ||
    extra.length + r.candidates.length > 6 ||
    r.candidates.some((c) => wanted.has(c.choice.number))
  )
    throw Error("grid_invalid");
  const reopen = r.directory.entries.filter((x) => unlabelled.has(x.number));
  return {
    terms,
    names: [...names(r.question)],
    lines,
    unlabelled,
    found: terms.filter((t) => all.some((l) => l.hits.includes(t))),
    extra: [...reopen, ...extra].slice(0, 6 - r.candidates.length),
  };
}

export type Plan = NonNullable<ReturnType<typeof planRows>>;

// Never replace a search grid with a more readable version if that
// would move a known value or change its source.
export function checkSupplement(plan: Plan, m: Material) {
  const g = m.groups[0].source_table!;
  const old = plan.unlabelled.get(g.number);
  if (!old) {
    tableLines(m, plan.terms);
    return;
  }
  const saved = old.groups[0].source_table!;
  if (saved.width !== g.width || saved.rows.length !== g.rows.length)
    throw Error("grid_invalid");
  for (const [i, line] of saved.rows.entries()) {
    for (const [j, cell] of line.entries()) {
      const now = g.rows[i][j];
      if (
        !now ||
        now.column !== cell.column ||
        now.rowspan !== cell.rowspan ||
        now.colspan !== cell.colspan
      )
        throw Error("grid_invalid");
      if (cell.held) continue;
      if (now.held || now.labels.length !== cell.labels.length)
        throw Error("research_quote_changed");
      for (const [at, label] of cell.labels.entries()) {
        const a = evidence(old, label),
          b = evidence(m, label);
        if (
          now.labels[at] !== label ||
          a.ref.block_id !== b.ref.block_id ||
          a.ref.version_id !== b.ref.version_id ||
          a.text !== b.text ||
          a.ref.cell?.frame !== b.ref.cell?.frame ||
          a.ref.cell?.row !== b.ref.cell?.row ||
          a.ref.cell?.column !== b.ref.cell?.column
        )
          throw Error("research_quote_changed");
      }
    }
  }
}

export function reviewRows(plan: Plan, extra: Material[]) {
  // Only direct hits in the original result set can bring in another row.
  // Recheck both literals in the actual opened grid. Never join transitively.
  const direct = plan.lines.filter((l) => l.hits.length);

  const other = extra
    .filter((m) => !plan.unlabelled.has(m.groups[0].source_table!.number))
    .flatMap((m) => tableLines(m, plan.terms));
  const groups = new Map<string, Line[]>();
  for (const l of direct) {
    const key = l.key ?? JSON.stringify([l.number, l.row]);
    const list = groups.get(key) ?? [];
    list.push(l);
    groups.set(key, list);
  }
  for (const l of [...plan.lines.filter((l) => !l.hits.length), ...other]) {
    if (l.key) groups.get(l.key)?.push(l);
  }
  const hitOrder = (l: Line) =>
    l.hits.length ? plan.terms.indexOf(l.hits[0]) : plan.terms.length;
  const coverage = (ls: Line[]) => new Set(ls.flatMap((l) => l.hits)).size;
  // A common index is not evidence of identity. If a caption repeats a
  // name from the question, keep unconfirmed rows in their own group.
  const labels = new Map<number, string[]>();
  for (const ls of groups.values()) {
    for (const l of ls) {
      if (labels.has(l.number) || !l.grid.caption || !plan.names.length)
        continue;
      const caption = names(
        l.grid.before.map((k) => evidence(l.m, k).text).join(" "),
      );
      labels.set(
        l.number,
        plan.names.filter((n) => caption.has(n)),
      );
    }
  }
  const relevant = [...labels.values()].some((v) => v.length);
  return [...groups.values()]
    .flatMap((lines) => {
      const buckets = new Map<string, Line[]>();
      for (const l of lines) {
        const tag = labels.get(l.number)?.join(" · ") ?? "";
        const rows = buckets.get(tag) ?? [];
        rows.push(l);
        buckets.set(tag, rows);
      }
      return [...buckets].map(([tag, rows]) =>
        rows
          .sort((a, b) => hitOrder(a) - hitOrder(b))
          .map((l) => ({
            ...l,
            captionMatch: relevant ? tag : undefined,
          })),
      );
    })
    .sort(
      (a, b) =>
        Number(!!b[0].captionMatch) - Number(!!a[0].captionMatch) ||
        coverage(b) - coverage(a) ||
        hitOrder(a[0]) - hitOrder(b[0]),
    );
}
