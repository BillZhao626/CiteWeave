import type { PDFPageProxy } from "pdfjs-dist";
import type { Anchor, PageHint } from "./page-anchors";

// Coordinates are in ten-thousandths of the rotated physical page.
// No extracted sentence, screenshot or inferred conclusion is persisted.
export type Band = {
  page: number;
  left: number;
  top: number;
  right: number;
  bottom: number;
};
type Row = {
  text: string;
  page: number;
  x: number;
  r: number;
  y: number;
  h: number;
  face: string;
};
const family = (s: string) => (/^(图|fig)/i.test(s) ? "figure" : "table");
const prefix =
  /^(图|表|fig(?:ure)?\.?|table)\s*(\d{1,4})(?=\s*(?:[。:]|\.(?=\s|$|[\u3400-\u9fff])|[–—](?=\s)))/i;
const solitary = /^(图|表|fig(?:ure)?\.?|table)\s*(\d{1,4})$/i;
const prose =
  /(?<![a-z0-9_])(图|表|fig(?:ure)?\.?|table)\s*(\d{1,4})(?:[a-z])?(?![\w]|[.-]\d)/gi;
const matches = (m: RegExpMatchArray, ref: Anchor) =>
  family(m[1]) === ref.kind && Number(m[2]) === ref.number;
const normalize = (s: string) => s.normalize("NFKC").trim();

export function captionLine(line: string, ref: Anchor) {
  const m = prefix.exec(normalize(line));
  return !!m && matches(m, ref);
}

type TextItems = Awaited<ReturnType<PDFPageProxy["getTextContent"]>>["items"];
function rowsOf(
  page: number,
  v: ReturnType<PDFPageProxy["getViewport"]>,
  items: TextItems,
) {
  const rows: Row[] = [];
  let line: Row | undefined;
  const finish = () => {
    if (line) {
      line.text = normalize(line.text);
      if (line.text && line.y >= 0 && line.y <= 10000) rows.push(line);
    }
    line = undefined;
  };
  for (const item of items) {
    if (!("str" in item)) continue;
    const [l, baseline] = v.convertToViewportPoint(
      item.transform[4],
      item.transform[5],
    );
    const y = (10000 * baseline) / v.height;
    if (line && Math.abs(line.y - y) > 20) finish();
    const x = (10000 * l) / v.width,
      r = x + (10000 * item.width) / v.width;
    if (!line && item.str.trim())
      line = { page, x, r, y, h: 0, text: "", face: item.fontName };
    if (line) {
      line.h = Math.max(line.h, (item.height / v.height) * 10000);
      line.x = Math.min(line.x, x);
      line.r = Math.max(line.r, r);
      if (line.text.length < 320)
        line.text += item.str.slice(0, 320 - line.text.length);
    }
    if (item.hasEOL) finish();
  }
  finish();
  return rows;
}

// A tagged layer and a second text layer can overprint the same caption,
// with different word wrapping. Never merge distinct columns or pages.
function overprint(a: Row, b: Row) {
  if (
    a.page !== b.page ||
    !(a.h && b.h) ||
    Math.abs(a.y - b.y) > Math.min(a.h, b.h) / 4
  )
    return false;
  const span = Math.min(a.r - a.x, b.r - b.x);
  if (span <= 0 || Math.min(a.r, b.r) - Math.max(a.x, b.x) < 0.8 * span)
    return false;
  const clean = (s: string) => s.toLowerCase().replace(/[\s\p{P}]/gu, "");
  const x = clean(a.text),
    y = clean(b.text);
  return (
    x === y ||
    (Math.min(x.length, y.length) >= 12 && (x.startsWith(y) || y.startsWith(x)))
  );
}

// Only one spatially compact discussion per preview. Boundaries use local
// type size, line gaps, paragraph indentation and column overlap. Return
// the original rectangular neighborhood, including subscripts and margins.
function paragraph(rows: Row[], ref: Anchor, aspect: number): Band | undefined {
  const citations = rows.filter(
    (l) =>
      l.h > 0 &&
      !prefix.test(l.text) &&
      !solitary.test(l.text) &&
      [...l.text.matchAll(prose)].some((m) => matches(m, ref)),
  );
  if (!citations.length) return;
  citations.sort((a, b) => a.y - b.y);
  const { page, h } = citations[0];
  const width = h * aspect;
  if (!(h > 0 && width > 0)) return;
  // Merge baseline fragments split by superscripts; no text is rebuilt for display.
  const lines: Row[] = [];
  for (const row of rows
    .filter((l) => l.h >= 0.8 * h && l.h <= 1.25 * h)
    .sort((a, b) => a.y - b.y || a.x - b.x)) {
    const last = lines.at(-1);
    if (last && Math.abs(last.y - row.y) < h / 3) {
      if (row.x > last.r + 3 * width) continue;
      last.r = Math.max(last.r, row.r);
      last.x = Math.min(last.x, row.x);
      last.text = (last.text + row.text).slice(-320);
    } else lines.push({ ...row });
  }
  let i = lines.findIndex((row) => Math.abs(row.y - citations[0].y) < h / 3);
  let j = lines.findIndex(
    (row) => Math.abs(row.y - citations[citations.length - 1].y) < h / 3,
  );
  if (i < 0 || j < i) return;
  // Ordered scan rather than a cross product on pages with many text items.
  let cursor = i;
  for (const c of citations) {
    while (cursor < j && lines[cursor].y <= c.y - h / 3) cursor++;
    const row = lines[cursor];
    if (Math.abs(c.y - row.y) >= h / 3 || c.x < row.x - 1 || c.r > row.r + 1)
      return;
  }
  const adjacent = (a: Row, b: Row) =>
    b.y - a.y <= 2 * h && Math.min(a.r, b.r) > Math.max(a.x, b.x);
  for (let k = i; k < j; k++) if (!adjacent(lines[k], lines[k + 1])) return;
  const flows = (a: Row, b: Row) =>
    adjacent(a, b) &&
    !(b.x > a.x + width / 2 && /[.!?。？！]$/.test(a.text)) &&
    !prefix.test(b.text);
  while (i > 0 && flows(lines[i - 1], lines[i])) i--;
  while (j + 1 < lines.length && flows(lines[j], lines[j + 1])) j++;
  // Retain the immediately preceding line for context if it fits.
  if (i > 0 && adjacent(lines[i - 1], lines[i])) i--;
  if (lines[j].y - lines[i].y > 10000 / 3) return;
  // A preview serves a short passage. Extremely dense layouts stay manual.
  if (j - i >= 80) return;
  const linesHere = lines.slice(i, j + 1);
  const left = Math.max(
    0,
    Math.floor(Math.min(...linesHere.map((l) => l.x)) - 1.5 * width),
  );
  const right = Math.min(
    10000,
    Math.ceil(Math.max(...linesHere.map((l) => l.r)) + 1.5 * width),
  );
  const top = Math.max(0, Math.floor(lines[i].y - 1.15 * h));
  const bottom = Math.min(10000, Math.ceil(lines[j].y + 0.55 * h));
  if (right <= left || bottom <= top) return;
  return { page, left, right, top, bottom };
}

export async function locateCaption(
  doc: import("pdfjs-dist").PDFDocumentProxy,
  ref: Anchor,
  signal: AbortSignal,
): Promise<PageHint | undefined> {
  return (await locateCaptions(doc, [ref], signal))[0];
}

// Keep a single item budget per original even for two requested positions.
// Release each page once both queries have seen its rows.
export async function locateCaptions(
  doc: import("pdfjs-dist").PDFDocumentProxy,
  refs: readonly Anchor[],
  signal: AbortSignal,
): Promise<(PageHint | undefined)[]> {
  if (!refs.length || refs.length > 2) return [];
  const slots = refs.map((ref) => ({
    ref,
    found: [] as Row[],
    references: [] as Band[],
  }));
  const labels: Row[] = [];
  let chunks = 0;
  for (let page = 1; page <= doc.numPages; page++) {
    signal.throwIfAborted();
    const p = await doc.getPage(page);
    try {
      const v = p.getViewport({ scale: 1 });
      const { items } = await p.getTextContent();
      signal.throwIfAborted();
      chunks += items.length;
      if (chunks > 250000) return [];
      const rows = rowsOf(page, v, items);
      for (const l of rows) {
        if (solitary.test(l.text)) labels.push(l);
        if (labels.length > 1000) return [];
        for (const { ref, found } of slots) {
          if (
            found.length < 2 &&
            captionLine(l.text, ref) &&
            !found.some((other) => overprint(l, other))
          )
            found.push(l);
        }
        if (slots.every((s) => s.found.length > 1)) return [];
      }
      for (const { ref, found, references } of slots) {
        if (found.length > 1) continue;
        const passage = paragraph(rows, ref, v.height / v.width);
        if (passage) references.push(passage);
      }
    } finally {
      p.cleanup();
    }
  }
  return slots.map(({ ref, found, references }): PageHint | undefined => {
    if (found.length > 1) return;
    // An isolated identifier may be part of a sentence broken across lines.
    // Require another number using the same label style in the document.
    for (const label of labels) {
      const m = solitary.exec(label.text)!;
      if (
        label.h &&
        label.face &&
        matches(m, ref) &&
        labels.some((l) => {
          const n = solitary.exec(l.text)!;
          return (
            n[1] === m[1] &&
            Number(n[2]) !== ref.number &&
            l.face === label.face &&
            Math.abs(l.h - label.h) < label.h / 8
          );
        }) &&
        !found.some((l) => overprint(l, label))
      )
        found.push(label);
      if (found.length > 1) return;
    }
    if (found.length !== 1) return;
    const { page, y } = found[0];
    const elsewhere = references.filter((r) => r.page !== page);
    return {
      page,
      y: Math.round(y),
      ...(elsewhere.length === 1 ? { related: elsewhere[0] } : {}),
    };
  });
}
