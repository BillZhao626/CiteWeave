import { expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { paintResult, relativePoint, surfaceBudget } from "./pdf-result-pages";

it("keeps a click on its own physical page, including the edges", () => {
  expect(relativePoint(-245, 980, 0)).toBe(2500);
  expect(relativePoint(100, 200, 200)).toBe(5000);
  expect(relativePoint(100, 200, 99)).toBe(0);
  expect(relativePoint(100, 200, 301)).toBe(10000);
  for (const size of [0, -1, Infinity, NaN])
    expect(() => relativePoint(5, size, 10)).toThrow("invalid_page");
});

it("bounds all resident canvases, even if release is called twice", () => {
  const reserve = surfaceBudget();
  const release = reserve(4096, 2048);
  reserve(4096, 2048);
  expect(() => reserve(1, 1)).toThrow("result_capacity");
  release();
  release();
  reserve(4096, 2048);
  expect(() => reserve(1, 1)).toThrow("result_capacity");
  for (const size of [0, 16385, NaN, 1.1, -1])
    expect(() => surfaceBudget()(1, size)).toThrow("result_capacity");
});

function pageView(blank = false, delayed = false) {
  const getImageData = () => ({
    data: [0, 0, 0, 255, 0, 0, blank ? 0 : 255, 255],
  });
  const canvas = {
    width: 0,
    height: 0,
    getContext: () => ({ getImageData }),
  } as unknown as HTMLCanvasElement;
  let reject!: (reason: Error) => void;
  const job = new Promise<void>((_, fn) => {
    reject = fn;
  });
  const cancel = vi.fn(() => reject(Error("cancelled")));
  const page = {
    getViewport: ({ scale }: { scale: number }) => ({
      width: 500 * scale,
      height: 750 * scale,
    }),
    cleanup: vi.fn(),
    render: vi.fn(() => ({
      promise: delayed ? job : Promise.resolve(),
      cancel,
    })),
  };
  const pdf = {
    getPage: vi.fn(async () => page),
  } as unknown as PDFDocumentProxy;
  const ctrl = new AbortController();
  const budget = surfaceBudget();
  const start = () => paintResult(pdf, 11, 800, 2, canvas, budget, ctrl.signal);
  return { canvas, page, pdf, ctrl, cancel, budget, start };
}

it("only the requested page may occupy a surface and leaving releases its pixels", async () => {
  const { canvas, page, pdf, ctrl, budget, start } = pageView();
  expect(await start()).toBe(1.5);
  expect(pdf.getPage).toHaveBeenCalledWith(11);
  expect([canvas.width, canvas.height]).toEqual([1600, 2400]);
  expect(() => budget(4096, 4096)).toThrow("result_capacity");
  ctrl.abort();
  expect(canvas.width + canvas.height).toBe(0);
  expect(() => budget(4096, 4096)).not.toThrow();
  expect(page.cleanup).toHaveBeenCalledOnce();
});

it("does not present a blank page or keep its pixels", async () => {
  const { canvas, ctrl, budget, start } = pageView(true);
  await expect(start()).rejects.toThrow("result_blank");
  expect(canvas.width + canvas.height).toBe(0);
  ctrl.abort();
  budget(4096, 4096);
  expect(() => budget(1, 1)).toThrow("result_capacity");
});

it("rejects a late page after the reader changed the search", async () => {
  const { page, ctrl, budget, start } = pageView();
  const pending = start();
  ctrl.abort();
  await expect(pending).rejects.toThrow();
  expect(page.render).not.toHaveBeenCalled();
  expect(page.cleanup).toHaveBeenCalledOnce();
  budget(4096, 4096);
});

it("cancels an active draw and clears its surface", async () => {
  const { cancel, canvas, page, ctrl, budget, start } = pageView(false, true);
  const pending = start();
  await Promise.resolve();
  expect(page.render).toHaveBeenCalledOnce();
  ctrl.abort();
  expect(cancel).toHaveBeenCalledOnce();
  await expect(pending).rejects.toThrow("cancelled");
  expect(canvas.width + canvas.height).toBe(0);
  expect(page.cleanup).toHaveBeenCalledOnce();
  budget(4096, 4096);
});
