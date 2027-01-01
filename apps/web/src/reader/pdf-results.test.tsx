// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { PdfAccess, type PdfOpener } from "../pdf-session";
import type { Source } from "./pdf-area-data";
import PageResults, { type PageRun } from "./pdf-results";

import FigureGallery from "./pdf-figures";
import type { FigureRun } from "./pdf-results";

// The browser supplies layout, intersection and pixels in the real desk.
// Here both pages are on screen, but only the second receives a selection.
const source = {
  format: "PDF",
  version_id: "doc",
  source_sha256: "2".repeat(64),
  canonical_sha256: "3".repeat(64),
  review_pages: 8,
} as Source;
const run: PageRun = {
  word: "sample",
  hits: [
    { page: 2, centers: [1200, 6000] },
    { page: 7, centers: [8500] },
  ],
  target: 2,
};
const doc = {
  async getPage() {
    return {
      getViewport: () => ({ width: 310, height: 440 }),
      render: () => ({ cancel: vi.fn(), promise: Promise.resolve() }),
      cleanup: vi.fn(),
    };
  },
} as unknown as PDFDocumentProxy;
beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(readonly notify: (a: unknown[]) => void) {}
      observe() {
        this.notify([{ contentRect: { width: 318 } }]);
      }
      disconnect() {}
    },
  );
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(readonly notify: (a: unknown[]) => void) {}
      observe(target: Element) {
        this.notify([
          { target, isIntersecting: true, intersectionRect: { height: 210 } },
        ]);
      }
      disconnect() {}
    },
  );
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    getImageData: () => ({ data: [0, 0, 0, 255, 255, 255, 255, 255] }),
  } as unknown as CanvasRenderingContext2D);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
it("binds a selection to the painted sheet and locks navigation until resolved", async () => {
  const read = vi.fn<PdfOpener>().mockResolvedValue(doc);
  const visit = vi.fn(),
    exit = vi.fn(),
    select = vi.fn(),
    fail = vi.fn();
  const ui = (active: boolean) => (
    <PdfAccess.Provider value={read}>
      <PageResults
        source={source}
        run={run}
        visit={visit}
        exit={exit}
        capture={
          active
            ? (page) => ({
                active: true,
                locked: false,
                fail,
                select: (bounds) => select(page, bounds),
              })
            : undefined
        }
      />
    </PdfAccess.Provider>
  );
  const desk = render(ui(true));
  await screen.findAllByText("选整页");
  const later = screen.getByText("已略过 4 页").closest("article")!;
  const old = later.querySelector("canvas")!;
  const whole = await within(later).findByRole("button", { name: "选整页" });
  fireEvent.click(whole);
  expect(read).toHaveBeenCalledWith(
    "/v1/document-versions/doc/content",
    expect.any(AbortSignal),
    source.source_sha256,
    8,
  );
  expect(select).toHaveBeenCalledWith(7, {
    left: 0,
    top: 0,
    right: 10000,
    bottom: 10000,
  });
  expect(fail).not.toHaveBeenCalled();
  const button = screen.getByRole("button", { name: "回第 7 页核查" });
  fireEvent.click(button);
  fireEvent.keyDown(button, { key: "Escape" });
  expect(visit).not.toHaveBeenCalled();
  expect(exit).not.toHaveBeenCalled();
  desk.rerender(ui(false));
  expect(later.querySelector("canvas")).toBe(old);
  expect(read).toHaveBeenCalledTimes(1);
  fireEvent.click(button);
  expect(visit).toHaveBeenCalledWith(7, 8500);
  fireEvent.keyDown(button, { key: "Escape" });
  expect(exit).toHaveBeenCalledTimes(1);
});
it("does not show a page or offer capture on a rejected file", async () => {
  const read = vi.fn<PdfOpener>().mockRejectedValue(new Error("expired"));
  const desk = render(
    <PdfAccess.Provider value={read}>
      <PageResults
        source={source}
        run={run}
        capture={() => ({
          active: true,
          locked: false,
          select: vi.fn(),
          fail: vi.fn(),
        })}
        visit={vi.fn()}
        exit={vi.fn()}
      />
    </PdfAccess.Provider>,
  );
  await screen.findByRole("alert");
  expect(desk.container.querySelector("canvas")).toBeNull();
  expect(screen.queryByText("选整页")).toBeNull();
});

const linked: FigureRun = {
  linked: true,
  target: 2,
  incomplete: false,
  hits: [
    { page: 2, kind: "图", from: { page: 5, y: 4100 } },
    { page: 7, kind: "表", from: { page: 2, y: 6500 } },
  ],
};
it("keeps study controls locked until the selection is accounted for, then follows the source of the link", async () => {
  const read = vi.fn<PdfOpener>().mockResolvedValue(doc),
    index = vi.fn(),
    origin = vi.fn(),
    visit = vi.fn(),
    exit = vi.fn();
  const view = (lock: boolean) => (
    <PdfAccess.Provider value={read}>
      <PageResults
        source={source}
        run={linked}
        index={index}
        origin={origin}
        visit={visit}
        exit={exit}
        capture={
          lock
            ? () => ({
                active: true,
                locked: false,
                select: vi.fn(),
                fail: vi.fn(),
              })
            : undefined
        }
      />
    </PdfAccess.Provider>
  );
  const desk = render(view(true));
  const back = await screen.findByRole("button", { name: "查看第 5 页引用处" });
  const cards = screen.getByRole("button", { name: "图表缩览" });
  fireEvent.click(back);
  fireEvent.click(cards);
  fireEvent.keyDown(back, { key: "Escape" });
  expect(origin).not.toHaveBeenCalled();
  expect(index).not.toHaveBeenCalled();
  expect(exit).not.toHaveBeenCalled();
  expect(desk.container.querySelector(".pv-result-gutter")).toBeNull();
  desk.rerender(view(false));
  fireEvent.click(back);
  expect(origin).toHaveBeenCalledWith(linked.hits[0]);
  fireEvent.click(cards);
  expect(index).toHaveBeenCalledWith(7);
  expect(visit).not.toHaveBeenCalled();
});
const gallery = (open: PdfOpener, visit = vi.fn(), close = vi.fn()) => (
  <PdfAccess.Provider value={open}>
    <FigureGallery source={source} visit={visit} close={close} />
  </PdfAccess.Provider>
);
function fakeVolume(empty: boolean, numPages = 8) {
  return {
    ...doc,
    numPages,
    getDestination: async () => [1, { name: "Fit" }],
    getPage: async (n: number) => ({
      ...(await doc.getPage(n)),
      pageNumber: n,
      getAnnotations: async () =>
        !empty && n === 3
          ? [{ subtype: "Link", dest: "figure.123", rect: [40, 103, 90, 110] }]
          : [],
      getViewport: () => ({
        width: 310,
        height: 440,
        convertToViewportPoint: (x: number, y: number) => [x, 440 - y],
      }),
    }),
  } as unknown as PDFDocumentProxy;
}
it("resolves only the selected version, opens its page group and never treats the name as a printed label", async () => {
  const read = vi.fn<PdfOpener>().mockResolvedValue(fakeVolume(false)),
    visit = vi.fn(),
    close = vi.fn();
  const desk = render(gallery(read, visit, close));
  const card = await screen.findByRole("button", { name: "从第 2 页看图表" });
  expect(read).toHaveBeenCalledWith(
    "/v1/document-versions/doc/content",
    expect.any(AbortSignal),
    source.source_sha256,
    8,
  );
  expect(desk.container.textContent).not.toContain("123");
  expect(screen.queryByText("选整页")).toBeNull();
  fireEvent.click(card);
  expect(visit).toHaveBeenCalledWith({
    linked: true,
    target: 2,
    incomplete: false,
    hits: [{ page: 2, kind: "图", from: { page: 3, y: 7580 } }],
  });
  fireEvent.keyDown(card, { key: "Escape" });
  expect(close).toHaveBeenCalledTimes(1);
});
it("provides a manual fallback for files without usable links", async () => {
  const read = vi.fn<PdfOpener>().mockResolvedValue(fakeVolume(true));
  const desk = render(gallery(read));
  await screen.findByText(/仍可能有图表/);
  expect(screen.queryByText("连读图表页")).toBeNull();
  expect(desk.container.querySelector("canvas")).toBeNull();
});
it("does not start navigation when the checked page count changes", async () => {
  const read = vi.fn<PdfOpener>().mockResolvedValue(fakeVolume(true, 9));
  render(gallery(read));
  await screen.findByRole("alert");
  expect(screen.queryByText("连读图表页")).toBeNull();
});
it("invalidates a pending index on close even when the PDF opener ignores abort", async () => {
  let complete!: (pdf: PDFDocumentProxy) => void;
  const read = vi.fn<PdfOpener>().mockReturnValue(
      new Promise((r) => {
        complete = r;
      }),
    ),
    getPage = vi.fn();
  const desk = render(gallery(read));
  desk.unmount();
  expect(read.mock.calls[0][1].aborted).toBe(true);
  complete({ ...fakeVolume(false), getPage } as unknown as PDFDocumentProxy);
  await Promise.resolve();
  expect(getPage).not.toHaveBeenCalled();
});
