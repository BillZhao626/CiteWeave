import type { Brief, Result } from "./service";
import type { Target } from "./quote";

type Finding = NonNullable<Brief["record_digest"]>["findings"][number];
type Source = Brief["documents"][number]["source"];
type Passage = Target & {
  location: string;
  text: string;
  listed: boolean;
  direct: boolean;
};

export type Side = { source: Source; passages: Passage[] };

// This is a reading projection, never a new claim. Resolve through labels in
// this turn only. Text equality, adjacent paragraphs and matching titles are
// insufficient to extend a finding's evidence.
function collect(
  { reading: b, excerpts }: Result,
  ordered: Source[],
  direct: string[],
  paths: Map<string, string[]>,
  roster: string[] = [],
): Side[] {
  const originals = new Map(excerpts.map((x) => [x.label, x.text]));
  const refs = new Map(b.references.map((r) => [r.label, r]));
  const columns = new Map(
    ordered.map((d) => [
      d.version_id,
      { source: d, passages: [] as Passage[] },
    ]),
  );
  if (
    refs.size !== b.references.length ||
    originals.size !== excerpts.length ||
    columns.size !== ordered.length ||
    new Set(direct).size !== direct.length ||
    new Set(roster).size !== roster.length
  )
    return [];
  // Preserve the server's display order, inserting a complete list at its
  // first cited item. Supplementary items keep their own parent chain.
  const present = new Set<string>();
  const items = direct.flatMap((k) => (roster.includes(k) ? roster : [k]));
  for (const label of items) {
    if (present.has(label)) continue;
    present.add(label);
    const ref = refs.get(label);
    const col = ref && columns.get(ref.version_id);
    const text = originals.get(label);
    const group = paths.get(label);
    if (!ref || !col || !text || !group?.includes(label)) return [];
    col.passages.push({
      label,
      text,
      group,
      location: ref.location,
      listed: roster.includes(label),
      direct: direct.includes(label),
    });
  }
  return [...columns.values()].filter((s) => s.passages.length);
}

export function findingSides(result: Result, fact: Finding): Side[] {
  const b = result.reading;
  const order = b.record_digest?.order;
  if (!order || order.some((i) => !b.documents[i])) return [];
  const ordered = order.map((i) => b.documents[i].source);
  const paths = new Map(fact.anchors.map((k) => [k, fact.anchors]));
  const lists = b.claims.filter((c) => c.options?.some((k) => paths.has(k)));
  if (lists.length > 1) return [];
  const list = lists[0];
  if (list?.options?.length) {
    // Only an explicit options array from a single bound point can supply
    // the rest of the list. A mention of the topic alone adds nothing.
    const owners = b.documents.filter((d) =>
      d.points.some(
        (p) =>
          p.labels.length === list.labels.length &&
          p.labels.every((k, i) => k === list.labels[i]) &&
          list.options.every((k) => p.continuation.includes(k)),
      ),
    );
    if (owners.length !== 1) return [];
    const id = owners[0].source.version_id;
    if (
      !list.labels.every((k) =>
        b.references.some((r) => r.label === k && r.version_id === id),
      )
    )
      return [];
    for (const k of list.options) if (!paths.has(k)) paths.set(k, list.labels);
  }
  const sides = collect(result, ordered, fact.anchors, paths, list?.options);
  return sides.length > 1 ||
    sides.some((s) => s.passages.some((p) => !p.direct))
    ? sides
    : [];
}

// A second entry point for parallel, signed annotations. Do not infer a
// binding for a paraphrase, or pair a translated snippet with a neighbour.
export function annotationSides(result: Result): Side[] {
  const { claims, documents, references } = result.reading;
  if (documents.length < 2 || documents.length !== claims.length) return [];
  const paths = new Map<string, string[]>();
  const order: Source[] = [];
  for (const c of claims) {
    const candidates = documents.flatMap((d) =>
      d.points
        .filter(
          (p) =>
            p.note &&
            c.text.endsWith(p.note.text) &&
            p.labels.every((k) => c.labels.includes(k)),
        )
        .map((point) => ({ source: d.source, point })),
    );
    if (candidates.length !== 1) return [];
    const { source, point } = candidates[0];
    if (
      !source.publisher ||
      !c.labels.every((k) =>
        references.some(
          (r) => r.label === k && r.version_id === source.version_id,
        ),
      )
    )
      return [];
    order.push(source);
    for (const k of point.labels.slice(-1 - point.continuation.length)) {
      if (paths.has(k)) return [];
      paths.set(k, c.labels);
    }
  }
  return collect(result, order, [...paths.keys()], paths);
}

// Mirror ReadPoint.quotation. A title or a nearby excerpt cannot establish
// ownership. The digest and ordered suffix have been checked by ReadResult.
// Fail closed locally if a projection cannot be joined unambiguously.
export type RecordSide = {
  source: Source;
  role: string;
  note?: string;
  evaluation: boolean;
  passages: Array<Passage & { method?: string }>;
};
export function recordSides(result: Result, fact: Finding): RecordSide[] {
  const b = result.reading;
  const digest = b.record_digest;
  if (fact.kind === "boundary" || !digest?.findings.includes(fact)) return [];
  const anchors = new Set(fact.anchors);
  const refs = new Map(b.references.map((r) => [r.label, r]));
  const details = new Map<string, Omit<RecordSide, "source" | "passages">>();
  const methods = new Map<string, string>();
  const sources: Source[] = [];
  const paths = new Map<string, string[]>();
  let hasTail = false;
  if (!anchors.size || anchors.size !== fact.anchors.length) return [];
  for (const index of digest.order) {
    const doc = b.documents[index];
    if (!doc || doc.source.kind !== "MEETING_RECORD") return [];
    const id = doc.source.version_id;
    const local = fact.anchors.filter((k) => refs.get(k)?.version_id === id);
    if (!local.length) continue;
    const candidates = doc.points.filter((p) =>
      local.includes(p.labels[p.labels.length - p.continuation.length - 1]),
    );
    if (candidates.length !== 1) return [];
    const point = candidates[0];
    const { labels, continuation, record_role: role, note } = point;
    const body = labels.slice(-1 - continuation.length);
    const matches = b.claims.filter(
      (c) =>
        c.labels.length === labels.length &&
        c.labels.every((k, i) => k === labels[i]),
    );
    if (
      !role ||
      point.category === "mention" ||
      matches.length !== 1 ||
      !local.every((k) => body.includes(k)) ||
      continuation.some((k, i) => k !== body[i + 1]) ||
      new Set(labels).size !== labels.length ||
      labels.some((k) => refs.get(k)?.version_id !== id) ||
      matches[0].options?.some((k) => !continuation.includes(k)) ||
      (note && note.text !== matches[0].text)
    )
      return [];
    for (const k of body) {
      if (paths.has(k)) return [];
      paths.set(k, labels);
    }
    // ReadResult binds each method translation to a specific original.
    // An equal-looking sentence elsewhere never inherits it.
    for (const [i, method] of (note?.methods ?? []).entries()) {
      const k = continuation[i];
      if (!k || method.text_sha256 !== refs.get(k)?.text_sha256) return [];
      methods.set(k, method.text);
    }
    sources.push(doc.source);
    details.set(id, {
      role,
      note: note?.text,
      evaluation: !!matches[0].options?.length,
    });
    if (continuation.length) hasTail = true;
  }
  if (!hasTail || fact.anchors.some((k) => !paths.has(k))) return [];
  return collect(result, sources, [...paths.keys()], paths).map((side) => ({
    source: side.source,
    ...details.get(side.source.version_id)!,
    passages: side.passages.map((p) => ({
      ...p,
      direct: anchors.has(p.label),
      method: methods.get(p.label),
    })),
  }));
}
