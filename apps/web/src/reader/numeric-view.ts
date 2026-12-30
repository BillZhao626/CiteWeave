import type { components } from "../generated/api";
import { paragraph, readingRows, type Quote } from "./research-data";
import { figureMatches, figures } from "./source-rows";

type Results = components["schemas"]["ExcerptResults"];
type Hit = { index: number; value: string };

// These are temporary string indices for display, never evidence offsets.
// Only group pieces the usual full-text view can already reassemble.
function plain(row: Quote[]) {
  if (row.some((q) => q.ref.cell || q.notation?.length)) return;
  if (row.length > 1) return paragraph(row);
  const q = row[0];
  if (
    q &&
    /^word\/document\.xml:\/document\/body\/p\[[1-9]\d*\]$/u.test(
      q.ref.block_id,
    )
  )
    return q.text;
}

function hitsIn(text: string, keys: Set<string>) {
  const hits: Hit[] = [];
  for (const m of figureMatches(text)) {
    if (keys.has(m[0])) hits.push({ index: m.index, value: m[0] });
  }
  return hits;
}

// Find the shortest consecutive sentence range that contains each spelling.
// The first window wins ties. Do not silently assert that this is the only
// experiment: show other paragraphs and signal occurrences outside the cut.
export function passage(
  text: string,
  keys: Set<string>,
  segmenter: Intl.Segmenter,
) {
  const hits = hitsIn(text, keys);
  if (keys.size < 2 || new Set(hits.map((h) => h.value)).size !== keys.size)
    return;
  const starts = Array.from(segmenter.segment(text), (s) => s.index);
  starts.push(text.length);
  let sentence = 0;
  const at = hits.map((h) => {
    while (starts[sentence + 1] <= h.index) sentence++;
    return sentence;
  });
  const seen = new Map<string, number>();
  let from = 0,
    first = 0,
    last = starts.length - 2;
  for (const [i, h] of hits.entries()) {
    seen.set(h.value, i);
    if (seen.size !== keys.size) continue;
    while (seen.get(hits[from].value)! > from) from++;
    if (
      starts[at[i] + 1] - starts[at[from]] <
      starts[last + 1] - starts[first]
    ) {
      first = at[from];
      last = at[i];
    }
  }
  const left = starts[Math.max(0, first - 1)],
    end = starts[last + 1];
  const gap = left > starts[1];
  const start = gap ? left : 0;
  const more = hits.some(
    (h) => h.index >= end || (h.index >= starts[1] && h.index < start),
  );
  return { text, hits, start, lead: gap ? starts[1] : 0, end, more };
}

export type Passage = NonNullable<ReturnType<typeof passage>>;

export function numericView(results: Results) {
  if (results.version.format !== "DOCX" || typeof Intl.Segmenter !== "function")
    return;
  // Search only the current query. Words from an older excerpt cannot
  // satisfy missing numbers or follow a switch to a different version.
  const keys = new Set(figures(results.request.query));
  if (keys.size < 2) return;
  const segmenter = new Intl.Segmenter("und", { granularity: "sentence" });
  const rows = new Map<Quote, Passage>();
  for (const { material } of results.candidates) {
    if (material.groups[0].role !== "passage") continue;
    for (const row of readingRows(material.originals, true)) {
      const text = plain(row);
      if (!text) continue;
      const match = passage(text, keys, segmenter);
      if (match) rows.set(row[0], match);
    }
  }
  return rows.size ? { keys, rows } : undefined;
}
