import { containsDetail } from "../pdf-ink";
import { openPdf } from "../pdf-original";
import type { PdfOpener } from "../pdf-session";
import type { Topic } from "./research-data";
import {
  sameArea,
  unscale,
  validateSource,
  type Area,
  type Source,
} from "./pdf-area-data";

type Entry = Topic["entries"][number];
export type MarkedPage = {
  badge: string;
  area: Area;
  source: Source;
  entries: Entry[];
};
export const fileUrl = (source: Source) =>
  "/v1/document-versions/" + source.version_id + "/content";

export const compareLimit = 4;

export function regionLabel(n: number) {
  if (!Number.isSafeInteger(n) || n < 1 || n > 2147483647)
    throw Error("invalid_page_navigation");
  let text = "";
  do {
    n -= 1;
    text = String.fromCharCode(65 + (n % 26)) + text;
    n = Math.floor(n / 26);
  } while (n);
  return text;
}

export function retiredLabels(guide: Topic["page_navigation"]) {
  if (!guide) return "";
  const live = new Set(guide.labels.map((label) => label.number));
  const count = guide.issued - live.size;
  if (count < 1) return "";
  // At most 24 live positions. Never iterate an unbounded lifetime counter.
  if (count > compareLimit) return "已留空 " + count + " 个旧编号";
  const labels: string[] = [];
  for (let n = 1; n <= guide.issued; n += 1)
    if (!live.has(n)) labels.push(regionLabel(n));
  return "已留空 " + labels.join("、");
}

// Keep both questions when a reader used the same spot twice. Page number,
// digest, or filename alone is insufficient to identify a selection.
export function selections(
  entries: Entry[],
  navigation?: Topic["page_navigation"],
) {
  const groups: MarkedPage[] = [];
  for (const entry of entries) {
    const { source, area } = entry.material.groups[0];
    if (
      !area ||
      source.version_id !== area.version_id ||
      source.source_sha256 !== area.source_sha256 ||
      area.page > validateSource(source)
    )
      throw Error("source_mismatch");
    const same = groups.find((g) => sameArea(g.area, area));
    if (same) same.entries.push(entry);
    else
      groups.push({
        badge: regionLabel(
          navigation
            ? (navigation.labels.find((s) => s.pin_id === entry.id)?.number ??
                0)
            : groups.length + 1,
        ),
        area,
        source,
        entries: [entry],
      });
  }
  return groups;
}

export function edges(a: Area, width: number, height: number) {
  const left = Math.floor((a.left * width) / 10000);
  const top = Math.floor((a.top * height) / 10000);
  const right = Math.ceil((a.right * width) / 10000);
  const bottom = Math.ceil((a.bottom * height) / 10000);
  if (
    left < 0 ||
    top < 0 ||
    right > width ||
    bottom > height ||
    left >= right ||
    top >= bottom
  )
    throw Error("source_mismatch");
  return { left, top, width: right - left, height: bottom - top };
}

export type Strip<T = MarkedPage> = {
  mark: T;
  image: HTMLCanvasElement;
  density: number;
};

export async function paintSelections(
  marks: MarkedPage[],
  cssWidth: number,
  signal: AbortSignal,
  open: PdfOpener = openPdf,
) {
  return paintRegions(marks, cssWidth, signal, (m) => ({
    id: m.source.version_id,
    hash: m.source.source_sha256,
    pages: validateSource(m.source),
    open,
  }));
}

// The saved and unsaved views have different authorities. This renderer
// receives an opener tied to the current file, never a synthetic saved topic.
export async function paintRegions<T extends { area: Area }>(
  marks: T[],
  cssWidth: number,
  signal: AbortSignal,
  resolve: (m: T) => {
    id: string;
    hash: string;
    pages: number;
    open: PdfOpener;
  },
) {
  if (!marks.length || marks.length > compareLimit)
    throw Error("compare_capacity");
  signal.throwIfAborted();
  const grouped = new Map<
    string,
    ReturnType<typeof resolve> & { targets: T[] }
  >();
  for (const item of marks) {
    const { id, hash, pages, open } = resolve(item);
    const { area } = item;
    const group = grouped.get(id);
    if (
      id !== area.version_id ||
      hash !== area.source_sha256 ||
      (group && (group.hash !== hash || group.pages !== pages)) ||
      !Number.isSafeInteger(pages) ||
      pages < 1 ||
      pages > 600 ||
      !Number.isSafeInteger(area.page) ||
      area.page < 1 ||
      area.page > pages
    )
      throw Error("source_mismatch");
    if (group) group.targets.push(item);
    else grouped.set(id, { id, hash, pages, open, targets: [item] });
  }
  const density = Math.min(2, Math.max(1, window.devicePixelRatio || 1));
  const sheets = new Map<T, Strip<T>>();
  const budget = 4096 * 4096;
  let remaining = budget;
  // Match a fresh full-page view and release it before rendering the next.
  for (const { id, hash, pages, open, targets } of grouped.values()) {
    signal.throwIfAborted();
    const controller = new AbortController();
    const cancel = () => controller.abort();
    signal.addEventListener("abort", cancel, { once: true });
    try {
      const doc = await open(
        "/v1/document-versions/" + id + "/content",
        controller.signal,
        hash,
        pages,
      );
      signal.throwIfAborted();
      for (const pageNo of new Set(targets.map((m) => m.area.page))) {
        const page = await doc.getPage(pageNo);
        signal.throwIfAborted();
        const base = page.getViewport({ scale: 1 });
        const viewport = page.getViewport({ scale: cssWidth / base.width });
        const w = Math.floor(viewport.width * density),
          h = Math.floor(viewport.height * density);
        if (!(w > 0 && h > 0 && w <= 16384 && h <= 16384 && w * h <= budget))
          throw Error("compare_capacity");
        const scratch = document.createElement("canvas");
        try {
          scratch.width = w;
          scratch.height = h;
          const task = page.render({
            canvas: scratch,
            viewport,
            transform: [density, 0, 0, density, 0, 0],
          });
          const stop = () => task.cancel();
          signal.addEventListener("abort", stop, { once: true });
          try {
            await task.promise;
          } finally {
            signal.removeEventListener("abort", stop);
          }
          signal.throwIfAborted();
          const ctx = scratch.getContext("2d");
          if (!ctx) throw Error("drawing_failed");
          for (const mark of targets.filter((m) => m.area.page === pageNo)) {
            const box = edges(mark.area, w, h);
            remaining -= box.width * box.height;
            if (remaining < 0) throw Error("compare_capacity");
            if (
              !containsDetail(
                w,
                h,
                [unscale(mark.area)],
                (x, y, dx, dy) => ctx.getImageData(x, y, dx, dy).data,
              )
            )
              throw Error("selection_blank");
            const image = document.createElement("canvas");
            image.width = box.width;
            image.height = box.height;
            const context = image.getContext("2d");
            if (!context) throw Error("drawing_failed");
            context.drawImage(
              scratch,
              box.left,
              box.top,
              box.width,
              box.height,
              0,
              0,
              box.width,
              box.height,
            );
            image.style.width = box.width / density + "px";
            image.style.height = box.height / density + "px";
            image.setAttribute("aria-hidden", "true");
            sheets.set(mark, { image, mark, density });
          }
        } finally {
          scratch.width = scratch.height = 0;
          page.cleanup();
        }
      }
    } finally {
      signal.removeEventListener("abort", cancel);
      cancel();
    }
  }
  return marks.map((mark) => sheets.get(mark)!);
}
