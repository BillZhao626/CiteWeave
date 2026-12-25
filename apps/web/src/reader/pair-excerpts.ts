// Navigation only. Select two original paragraphs, never sentences spliced
// across blocks. No direction, approval, or topic equivalence is inferred.
type Excerpt = { label: string; text: string };
type Pair = [Excerpt, Excerpt];

function starts(rows: Excerpt[]) {
  // Repeated starts (boilerplate, lists, competing numbers) have no
  // unique counterpart. Count even those too long for a compact preview.
  const entries = new Map<string, { row: Excerpt; line: string } | null>();
  for (const row of rows) {
    for (const raw of row.text.split(/(?<=[。！？])|(?<=[.!?])\s+|\n/u)) {
      const line = raw.trim();
      const key = line.match(
        /^(?:\p{Script=Han}{4}|[a-zA-Z]{2,}\s+[a-zA-Z]{2,}\b)/u,
      )?.[0];
      if (key) entries.set(key, entries.has(key) ? null : { row, line });
    }
  }
  return entries;
}

export function matchedParagraphs(
  a: Excerpt[],
  b: Excerpt[],
): Pair | undefined {
  const left = starts(a);
  const right = starts(b);
  const matches = new Map<string, Pair>();
  for (const [key, first] of left) {
    const last = right.get(key);
    if (!first || !last || first.line === last.line) continue;
    const pair: Pair = [first.row, last.row];
    matches.set(JSON.stringify(pair.map((v) => v.label)), pair);
  }
  if (matches.size !== 1) return;
  const [pair] = matches.values();
  if (pair.every((p) => p.text.length <= 100)) return pair;
}
