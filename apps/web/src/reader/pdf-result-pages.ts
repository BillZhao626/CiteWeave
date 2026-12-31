import type { PDFDocumentProxy } from "pdfjs-dist";
import { containsDetail } from "../pdf-ink";

// The allowance covers live page canvases together, not each hit.
// Returning to a page still goes through the ordinary full-page reader.
export function surfaceBudget() {
  let remaining = 4096 * 4096;
  return (width: number, height: number) => {
    const pixels = width * height;
    if (
      !Number.isSafeInteger(width) ||
      !Number.isSafeInteger(height) ||
      width <= 0 ||
      height <= 0 ||
      width > 16384 ||
      height > 16384 ||
      pixels > remaining
    )
      throw Error("result_capacity");
    remaining -= pixels;
    let held = true;
    return () => {
      if (held) remaining += pixels;
      held = false;
    };
  };
}

export type Surface = ReturnType<typeof surfaceBudget>;

export function relativePoint(top: number, height: number, clientY: number) {
  if (![top, height, clientY].every(Number.isFinite) || height <= 0)
    throw Error("invalid_page");
  return Math.max(
    0,
    Math.min(10000, Math.round((10000 * (clientY - top)) / height)),
  );
}

export async function paintResult(
  pdf: PDFDocumentProxy,
  n: number,
  width: number,
  pixelRatio: number,
  canvas: HTMLCanvasElement,
  reserve: Surface,
  signal: AbortSignal,
) {
  signal.throwIfAborted();
  const page = await pdf.getPage(n);
  try {
    signal.throwIfAborted();
    const original = page.getViewport({ scale: 1 });
    const viewport = page.getViewport({ scale: width / original.width });
    const dpr = Math.min(2, Math.max(1, pixelRatio));
    const w = Math.floor(viewport.width * dpr),
      h = Math.floor(viewport.height * dpr);
    const release = reserve(w, h);
    const dispose = () => {
      canvas.width = canvas.height = 0;
      release();
    };
    signal.addEventListener("abort", dispose, { once: true });
    try {
      canvas.width = w;
      canvas.height = h;
      const task = page.render({
        canvas,
        viewport,
        transform: [dpr, 0, 0, dpr, 0, 0],
      });
      const cancel = () => task.cancel();
      signal.addEventListener("abort", cancel, { once: true });
      try {
        await task.promise;
      } finally {
        signal.removeEventListener("abort", cancel);
      }
      signal.throwIfAborted();
      const ctx = canvas.getContext("2d");
      if (
        !ctx ||
        !containsDetail(
          w,
          h,
          [{ left: 0, right: 1, top: 0, bottom: 1 }],
          (x, y, dx, dy) => ctx.getImageData(x, y, dx, dy).data,
        )
      )
        throw Error("result_blank");
      return viewport.height / viewport.width;
    } catch (err) {
      signal.removeEventListener("abort", dispose);
      dispose();
      throw err;
    }
  } finally {
    page.cleanup();
  }
}
