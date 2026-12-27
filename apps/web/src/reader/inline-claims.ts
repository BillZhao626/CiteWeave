import { primary, type Brief, type Point, type Result } from "./service";

type Claim = Brief["claims"][number];
export type InlineClaims = ReadonlyMap<Point, Claim>;

// Only co-locate a complete *presentation*. Never infer support from matching
// strings or renumber labels. A second claim or source can use the same text.
export function inlineClaims({
  reading,
  excerpts,
}: Result): InlineClaims | undefined {
  const { claims, documents, references } = reading;
  if (
    !claims.length ||
    reading.focus.target ||
    reading.calculation ||
    reading.schedule ||
    reading.record_order ||
    reading.compared?.length ||
    reading.excluded?.length
  )
    return;
  const originals = new Map(excerpts.map((e) => [e.label, e.text]));
  const versions = new Map(references.map((r) => [r.label, r.version_id]));
  if (versions.size !== references.length || originals.size !== excerpts.length)
    return;

  const byQuote = new Map<string, Claim>();
  for (const claim of claims) {
    const [label] = claim.quotes;
    if (
      claim.quotes.length !== 1 ||
      byQuote.has(label) ||
      !claim.labels.includes(label) ||
      claim.axis ||
      claim.marks.length ||
      claim.assignments.length ||
      claim.options.length
    )
      return;
    byQuote.set(label, claim);
  }

  const categories = [
    ...new Set(documents.flatMap((d) => d.points.map((p) => p.category))),
  ];
  const found = new Map<Point, Claim>();
  for (const { source, points, grid } of documents) {
    if (grid || !source.identity) return;
    for (const category of categories) {
      let heading: string | undefined;
      for (const p of points.filter((item) => item.category === category)) {
        const label = primary(p);
        const claim = byQuote.get(label);
        if (!claim) continue;
        if (
          p.note ||
          p.marker ||
          p.record_role ||
          p.continuation.length ||
          !p.summary ||
          p.summary !== originals.get(label) ||
          !claim.text.startsWith(source.label + " · ") ||
          !claim.labels.includes(source.identity) ||
          !p.labels.every((k) => claim.labels.includes(k)) ||
          !claim.labels.every(
            (k) => versions.get(k) === source.version_id && originals.has(k),
          )
        )
          return;
        if (heading && claim.text !== heading) return;
        heading = claim.text;
        found.set(p, claim);
      }
    }
  }
  // Do not drop, duplicate or reorder primary statements on a partial match.
  if (
    found.size !== claims.length ||
    [...found.values()].some((c, i) => c !== claims[i])
  )
    return;
  return found;
}
