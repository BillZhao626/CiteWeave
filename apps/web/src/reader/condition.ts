import type { Result } from "./service";

const labels = {
  inside: "数值在范围内",
  outside: "数值不在范围内",
  mixed: "需要具体数值",
  unit: "先核对单位",
  unresolved: "适用范围待核对",
} as const;

// These are offsets in Python Unicode code points in the re-read paragraph.
// Do not use UTF-16 slice on the source string or search another occurrence.
export function resolveCondition({ reading: b, excerpts }: Result) {
  const c = b.condition_check;
  if (!c) return;
  const { action, scope } = c;
  const label = scope.label;
  const ref = b.references.find((r) => r.label === label);
  const doc = b.documents.find((d) => d.source.version_id === ref?.version_id);
  const original = excerpts.find((e) => e.label === label);
  const characters = Array.from(original?.text ?? "");
  const permitted = (part: typeof scope) =>
    Number.isSafeInteger(part.start) &&
    Number.isSafeInteger(part.end) &&
    part.label === label &&
    part.start >= 0 &&
    part.end > part.start &&
    part.end <= characters.length;
  const point = doc?.points[0];
  if (
    c.revision !== "reading-condition-1" ||
    !Object.hasOwn(labels, c.outcome) ||
    !ref ||
    !doc ||
    !point ||
    b.focus.origin !== "continued" ||
    b.focus.purpose !== "find" ||
    !b.request.expected_head ||
    b.claims.length !== 1 ||
    b.documents.some((d) => d.points.length !== (d === doc ? 1 : 0)) ||
    point.category !== "decision" ||
    point.continuation[0] !== label ||
    !point.labels.every((k) => b.claims[0].labels.includes(k)) ||
    !permitted(action) ||
    !permitted(scope) ||
    !(action.end <= scope.start || scope.end <= action.start) ||
    !c.explanation.trim()
  )
    throw new Error("reading_identity_invalid");
  const extract = (m: typeof scope) =>
    characters.slice(m.start, m.end).join("");
  const range = extract(scope);
  if (
    c.terms?.some(
      (pair) =>
        pair.length !== 2 ||
        !pair[0] ||
        !pair[1] ||
        !b.request.question.toLowerCase().includes(pair[0].toLowerCase()) ||
        !range.includes(pair[1]),
    )
  )
    throw new Error("reading_identity_invalid");
  return {
    check: c,
    heading: labels[c.outcome],
    action: extract(action),
    range,
    label,
    where: ref.location,
    name: doc.source.label,
    group: b.claims[0].labels,
  };
}
