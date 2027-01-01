import type { Band } from "./page-passages";

export type Anchor = { kind: "page" | "figure" | "table"; number: number };
export type PageHint = { page: number; y?: number; related?: Band };

const digits = "零一二三四五六七八九";
// A page number always counts physical pages from the beginning of the file.
// Accept simple written ordinals without treating e.g. chapter numbers as pages.
function positive(s: string) {
  if (/^\d+$/.test(s)) return Number(s);
  if (/^[一二三四五六七八九]?十[一二三四五六七八九]?$/.test(s)) {
    const [a, b] = s.split("十");
    return 10 * (a ? digits.indexOf(a) : 1) + digits.indexOf(b);
  }
  return s.length === 1 ? digits.indexOf(s) : 0;
}
const kindOf = (s: string) => (/^(?:图|fig)/i.test(s) ? "figure" : "table");

function refersTo(prefix: string, filename: string, side: number) {
  const text = prefix.trimEnd().replace(/的$/, "").trimEnd();
  if (
    (side === 0
      ? /(?:左(?:边|侧)?|第一份|(?<![\w-])A)$/
      : /(?:右(?:边|侧)?|第二份|(?<![\w-])B)$/
    ).test(text)
  )
    return true;
  if (!filename) return false;
  const stem = filename
    .normalize("NFKC")
    .toLowerCase()
    .replace(/\.pdf$/, "");
  const code = stem.split(/\s/)[0];
  return [stem, stem + ".pdf", code].some(
    (name) =>
      name.length >= 3 &&
      text.toLowerCase().endsWith(name) &&
      !/[\w-]/.test(text.at(-1 - name.length) ?? ""),
  );
}

function positionsIn(question: string, names: readonly [string, string]) {
  const text = question.normalize("NFKC");
  const positions =
    /第?\s*(\d{1,4}|[一二三四五六七八九十]{1,3})\s*页|(?<![a-z0-9_])(?:(p(?:age)?\.?)|(图|表|fig(?:ure)?\.?|table))\s*(\d{1,4})(?![\w]|[.-]\d|\s*\([a-z]\))/gi;
  const refs: { anchor: Anchor; side?: number }[] = [];
  let end = 0;
  for (const m of text.matchAll(positions)) {
    const prefix = text.slice(end, m.index);
    if (
      refs.length &&
      !/[与和及跟、,，;；/&]|对比|(?:\band\b|\bvs\.?\b)/i.test(prefix)
    )
      return;
    if (/[.\d-]$/.test(prefix) && m[1] && !m[0].startsWith("第")) return;
    const hits = names.map((f, i) => refersTo(prefix, f, i));
    if (hits.every(Boolean)) return;
    const number = positive(m[1] ?? m[4]);
    if (number <= 0) return;
    refs.push({
      anchor: { kind: m[3] ? kindOf(m[3]) : "page", number },
      side: hits[0] ? 0 : hits[1] ? 1 : undefined,
    });
    end = (m.index ?? 0) + m[0].length;
  }
  if (refs.length !== 2) return;
  return refs;
}

// When a reader explicitly opened one file, both locations belong to that
// version. File-side labels are ambiguous in that context. Never carry the
// assumption over to two documents.
export function requestedSpread(
  question: string,
): [Anchor, Anchor] | undefined {
  const refs = positionsIn(question, ["", ""]);
  if (!refs || refs.some((r) => r.side !== undefined)) return;
  const [a, b] = refs;
  if (a.anchor.kind === b.anchor.kind && a.anchor.number === b.anchor.number)
    return;
  return [a.anchor, b.anchor];
}

// Associate two independently named positions with the displayed files.
// The order of mention, range of page counts and presence of a matching word
// in a document are not in themselves evidence of which file the user meant.
export function requestedPair(
  question: string,
  names: readonly [string, string],
): [Anchor, Anchor] | undefined {
  const refs = positionsIn(question, names);
  if (!refs) return;
  const [a, b] = refs;
  if (a.side === b.side) return;
  return a.side === 0 || b.side === 1
    ? [a.anchor, b.anchor]
    : [b.anchor, a.anchor];
}
