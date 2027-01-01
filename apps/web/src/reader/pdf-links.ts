import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";

export type SourceLink = { page: number; y: number };
export type FigurePage = {
  page: number;
  kind: "图" | "表" | "图与表";
  from: SourceLink;
};

// Only local named GoTo hints. A PDF name can be a counter shared with
// unrelated floats, so it is never a printed figure number or a caption.
function kindOf(name: string) {
  const match =
    /(?:^|[^\p{L}])(fig(?:ure)?|tab(?:le)?|tbl|图|表)(?!\p{L})/iu.exec(name);
  if (!match) return;
  return /^(fig|图)/iu.test(match[1]) ? "图" : "表";
}

function originOf(page: PDFPageProxy, rect: unknown): SourceLink | undefined {
  if (!Array.isArray(rect) || rect.length !== 4 || !rect.every(Number.isFinite))
    return;
  const viewport = page.getViewport({ scale: 1 });
  const [x1, y1] = viewport.convertToViewportPoint(rect[0], rect[1]);
  const [x2, y2] = viewport.convertToViewportPoint(rect[2], rect[3]);
  if (
    ![x1, y1, x2, y2, viewport.width, viewport.height].every(Number.isFinite) ||
    viewport.width <= 0 ||
    viewport.height <= 0 ||
    Math.min(x1, x2) < 0 ||
    Math.max(x1, x2) > viewport.width ||
    Math.min(y1, y2) < 0 ||
    Math.max(y1, y2) > viewport.height ||
    x1 === x2 ||
    y1 === y2
  )
    return;
  return {
    page: page.pageNumber,
    y: Math.round((5000 * (y1 + y2)) / viewport.height),
  };
}

async function resolvePage(
  pdf: PDFDocumentProxy,
  name: string | unknown[],
  signal: AbortSignal,
) {
  const destination =
    typeof name === "string" ? await pdf.getDestination(name) : name;
  signal.throwIfAborted();
  if (!Array.isArray(destination) || destination.length < 2) return;
  const [ref, view] = destination;
  if (
    !["XYZ", "Fit", "FitH", "FitV", "FitR", "FitB", "FitBH", "FitBV"].includes(
      view?.name,
    )
  )
    return;
  let n: number;
  if (Number.isSafeInteger(ref)) n = ref + 1;
  else {
    if (
      !ref ||
      !Number.isSafeInteger(ref.num) ||
      ref.num <= 0 ||
      !Number.isSafeInteger(ref.gen) ||
      ref.gen < 0
    )
      return;
    n = pdf.cachedPageNumber(ref) ?? (await pdf.getPageIndex(ref)) + 1;
  }
  signal.throwIfAborted();
  if (Number.isSafeInteger(n) && n > 0 && n <= pdf.numPages) return n;
}

// One page at a time after an explicit request. Do not fetch actions,
// attachments or text. Bound both fan-out and metadata for a single volume.
export async function figurePages(pdf: PDFDocumentProxy, signal: AbortSignal) {
  const found = new Map<number, FigurePage>();
  const resolved = new Map<string, number | undefined>();
  let examined = 0;
  let incomplete = false;
  if (
    !Number.isSafeInteger(pdf.numPages) ||
    pdf.numPages < 1 ||
    pdf.numPages > 600
  )
    throw Error("invalid_pdf_source");
  for (let i = 1; i <= pdf.numPages; i++) {
    signal.throwIfAborted();
    const page = await pdf.getPage(i);
    try {
      signal.throwIfAborted();
      const links: unknown[] = await page.getAnnotations({ intent: "display" });
      if (!Array.isArray(links) || page.pageNumber !== i)
        throw Error("invalid_page");
      examined += links.length;
      if (examined > 32768) throw Error("link_capacity");
      for (const link of links) {
        signal.throwIfAborted();
        if (!link || typeof link !== "object") continue;
        const l = link as Record<string, unknown>;
        const name = l.dest;
        if (
          l.subtype !== "Link" ||
          l.url ||
          l.unsafeUrl ||
          l.action ||
          l.actions ||
          l.attachment ||
          l.setOCGState ||
          (typeof l.annotationFlags === "number" && l.annotationFlags & 35) ||
          typeof name !== "string" ||
          name.length > 512 ||
          /[\p{Cc}\p{Cf}]/u.test(name)
        )
          continue;
        const kind = kindOf(name);
        if (!kind) continue;
        const from = originOf(page, l.rect);
        if (!from) {
          incomplete = true;
          continue;
        }
        if (!resolved.has(name)) {
          if (resolved.size >= 4096) throw Error("link_capacity");
          try {
            const n = await resolvePage(pdf, name, signal);
            signal.throwIfAborted();
            resolved.set(name, n);
          } catch {
            signal.throwIfAborted();
            // Some files include stale destinations. Keep independent
            // verified links, with an explicit incomplete indicator.
            resolved.set(name, undefined);
          }
        }
        const n = resolved.get(name);
        if (!n) {
          incomplete = true;
          continue;
        }
        const prior = found.get(n);
        found.set(n, {
          page: n,
          kind: prior && prior.kind !== kind ? "图与表" : kind,
          from:
            !prior || (prior.from.page === n && i !== n) ? from : prior.from,
        });
      }
    } finally {
      page.cleanup();
    }
  }
  signal.throwIfAborted();
  return {
    hits: [...found.values()].sort((a, b) => a.page - b.page),
    incomplete,
  };
}

export type Chapter = { title: string; page: number; depth: number };

type Item = {
  title?: unknown;
  dest?: unknown;
  url?: unknown;
  unsafeUrl?: unknown;
  action?: unknown;
  items?: unknown;
};

// Outline text is untrusted navigation metadata. Resolve only local PDF
// destinations. No fetch of URLs, launch actions, document text or attachments.
export async function localChapters(
  pdf: PDFDocumentProxy,
  signal: AbortSignal,
) {
  signal.throwIfAborted();
  const outline: unknown = await pdf.getOutline();
  signal.throwIfAborted();
  const chapters: Chapter[] = [];
  let left = 200;
  async function visit(nodes: unknown, depth: number): Promise<void> {
    if (!Array.isArray(nodes) || depth > 8) return;
    for (const item of nodes) {
      if (!left) return;
      left--;
      signal.throwIfAborted();
      if (!item || typeof item !== "object") continue;
      const node = item as Item;
      const { dest } = node;
      const title =
        typeof node.title === "string"
          ? node.title
              .slice(0, 200)
              .replace(/[\p{Cc}\p{Bidi_Control}]/gu, " ")
              .replace(/\s+/g, " ")
              .trim()
          : "";
      if (
        title &&
        !node.url &&
        !node.unsafeUrl &&
        !node.action &&
        ((typeof dest === "string" && dest.length > 0 && dest.length <= 512) ||
          (Array.isArray(dest) && dest.length <= 6))
      ) {
        try {
          const page = await resolvePage(pdf, dest, signal);
          if (page) chapters.push({ title, page, depth });
        } catch {
          // One dangling reference must not discard every other bookmark.
          signal.throwIfAborted();
        }
      }
      if (left && depth < 8) await visit(node.items, depth + 1);
    }
  }
  await visit(outline, 0);
  signal.throwIfAborted();
  return { chapters, limited: left === 0 };
}
