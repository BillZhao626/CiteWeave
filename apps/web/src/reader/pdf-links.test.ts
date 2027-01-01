import { expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { figurePages, localChapters } from "./pdf-links";

const link = (name: string, rect = [50, 300, 70, 320]) => ({
  subtype: "Link",
  dest: name,
  rect,
});
const resolve = (n: number) => [
  { num: n, gen: 0 },
  { name: "XYZ" },
  0,
  0,
  null,
];

function volume(pages: unknown[][]) {
  const destination = vi.fn(async (name: string): Promise<unknown[] | null> =>
    name === "bad" ? null : resolve(2),
  );
  const drop = vi.fn();
  const get = vi.fn(async (i: number) => ({
    pageNumber: i,
    getAnnotations: async () => pages[i - 1],
    cleanup: drop,
    getViewport: () => ({
      width: 500,
      height: 700,
      convertToViewportPoint: (x: number, y: number) => [x, 700 - y],
    }),
  }));
  const doc = {
    numPages: pages.length,
    getPage: get,
    getDestination: destination,
    cachedPageNumber: vi.fn(() => null),
    getPageIndex: vi.fn(async (r: { num: number }) => r.num - 1),
  };
  return {
    asDoc: doc as unknown as PDFDocumentProxy,
    doc,
    destination,
    drop,
    get,
  };
}

it("reads only explicit local destinations and reports actual source and target pages, never the counter", async () => {
  const { asDoc, drop, destination, doc } = volume([
    [link("fig-49"), link("fig-49"), link("table.102")],
    [link("paper:Fig3"), link("file_table3")],
    [link("图.2")],
  ]);
  destination.mockImplementation(async (s) =>
    s === "图.2" ? [0, { name: "Fit" }] : resolve(2),
  );
  const found = await figurePages(asDoc, new AbortController().signal);
  expect(found).toEqual({
    incomplete: false,
    hits: [
      { page: 1, kind: "图", from: { page: 3, y: 5571 } },
      { page: 2, kind: "图与表", from: { page: 1, y: 5571 } },
    ],
  });
  expect(drop).toHaveBeenCalledTimes(3);
  expect(destination).toHaveBeenCalledTimes(5);
  expect(doc.getPageIndex).toHaveBeenCalledTimes(4);
});

it("prefers a referring page outside the figure over an earlier same-page link", async () => {
  const { asDoc } = volume([
    [],
    [link("Fig.9")],
    [link("Fig.9", [3, 1, 20, 13])],
  ]);
  const found = await figurePages(asDoc, new AbortController().signal);
  expect(found.hits).toEqual([
    { page: 2, kind: "图", from: { page: 3, y: 9900 } },
  ]);
});

it("ignores unrelated, non-link and actionable annotations", async () => {
  const internal = link("table.12");
  const { asDoc, destination } = volume([
    [
      { ...internal, url: "https://example.org/" },
      { ...internal, unsafeUrl: "unconfirmed" },
      { ...internal, action: "NextPage" },
      { ...internal, actions: {} },
      { ...internal, attachment: {} },
      { ...internal, setOCGState: {} },
      { ...internal, annotationFlags: 32 },
      { ...internal, subtype: "Widget" },
      { ...internal, dest: resolve(1) },
      link("ListOfTables"),
      link("configuration"),
      link("figurehead"),
      link("stable.1"),
      link("tabular"),
      link("fig" + "1".repeat(512)),
      null,
      "",
    ],
  ]);
  await expect(
    figurePages(asDoc, new AbortController().signal),
  ).resolves.toEqual({ hits: [], incomplete: false });
  expect(destination).not.toHaveBeenCalled();
});

it("keeps a verified target but warns about stale indices or missing rectangles", async () => {
  const { asDoc, destination } = volume([
    [
      link("Fig.01"),
      link("tab.2"),
      link("Fig.3"),
      link("tab.4"),
      link("tbl.5", [-1, 4, 0, 4]),
      link("图7"),
      link("表.12"),
    ],
    [],
  ]);
  destination
    .mockResolvedValueOnce(resolve(7))
    .mockResolvedValueOnce([0, { name: "unrelated" }])
    .mockRejectedValueOnce(Error("gone"))
    .mockResolvedValueOnce(null)
    .mockResolvedValueOnce([0.5, { name: "Fit" }])
    .mockResolvedValueOnce(resolve(2));
  const found = await figurePages(asDoc, new AbortController().signal);
  expect(found).toEqual({
    incomplete: true,
    hits: [{ page: 2, kind: "表", from: { page: 1, y: 5571 } }],
  });
});

it("does not commit an old location or start the next page when the reader changes files", async () => {
  const { asDoc, get, drop, destination } = volume([[link("fig:1")], []]);
  const c = new AbortController();
  destination.mockImplementationOnce(async () => {
    c.abort();
    return resolve(2);
  });
  await expect(figurePages(asDoc, c.signal)).rejects.toMatchObject({
    name: "AbortError",
  });
  expect(drop).toHaveBeenCalledTimes(1);
  expect(get).toHaveBeenCalledTimes(1);
});

it("ends when the link load exceeds its work limit", async () => {
  const { asDoc, drop, destination } = volume([
    Array(32769).fill(link("Figure1")),
  ]);
  await expect(
    figurePages(asDoc, new AbortController().signal),
  ).rejects.toThrow("link_capacity");
  expect(drop).toHaveBeenCalledOnce();
  expect(destination).not.toHaveBeenCalled();
});

it("uses only local page destinations for the outline and skips broken bookmarks", async () => {
  const { asDoc, doc, destination, get } = volume([[], [], []]);
  const outline = [
    {
      title: "\u202eTest\nsetup",
      dest: "good",
      items: [{ title: "Detail", dest: [0, { name: "Fit" }] }],
    },
    { title: "Action", dest: "not-used", action: "NextPage" },
    { title: "URL", dest: "not-used", url: "https://example.org/" },
    { title: "Invalid", dest: resolve(50) },
    { title: "Broken", dest: "bad" },
    { title: "Empty", dest: [] },
    { title: "Appendix", dest: resolve(3) },
  ];
  Object.assign(doc, { getOutline: async () => outline });
  const result = await localChapters(asDoc, new AbortController().signal);
  expect(result.chapters).toEqual([
    { title: "Test setup", page: 2, depth: 0 },
    { title: "Detail", page: 1, depth: 1 },
    { title: "Appendix", page: 3, depth: 0 },
  ]);
  expect(destination.mock.calls).toEqual([["good"], ["bad"]]);
  expect(get).not.toHaveBeenCalled();
});
it("stops outline traversal on cancellation and respects a finite entry budget", async () => {
  const { asDoc, doc, destination } = volume([[], []]);
  Object.assign(doc, {
    getOutline: async () => Array(500).fill({ title: "More", dest: "x" }),
  });
  const abort = new AbortController();
  const bounded = await localChapters(asDoc, abort.signal);
  expect(bounded.limited).toBe(true);
  expect(destination).toHaveBeenCalledTimes(200);
  destination.mockImplementationOnce(async () => {
    abort.abort();
    return resolve(1);
  });
  await expect(localChapters(asDoc, abort.signal)).rejects.toMatchObject({
    name: "AbortError",
  });
  expect(destination).toHaveBeenCalledTimes(201);
});
