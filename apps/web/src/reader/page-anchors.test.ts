import { describe, expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { requestedPair, requestedSpread } from "./page-anchors";
import { captionLine, locateCaption, locateCaptions } from "./page-passages";

const figure = { kind: "figure", number: 6 } as const;
const page = { kind: "page", number: 21 } as const;
const table = { kind: "table", number: 8 } as const;
const files: [string, string] = ["antenna.pdf", "RX-6 - run.pdf"];
describe("two explicitly referenced originals", () => {
  it("binds by file, not the order of the request", () => {
    for (const q of [
      "对照 RX-6 第二十一页和论文图 6",
      "左侧图６，右边第21页",
      "A 的图6 与 B 的第 21 页",
      "RX-6 p. 21 and Fig. 6",
      "antenna.pdf 的 Figure 6 和 page 21",
    ]) {
      expect(requestedPair(q, files), q).toEqual([figure, page]);
    }
    expect(
      requestedPair("能看一下图6和 RX-6 第21页吗？", [files[1], files[0]]),
    ).toEqual([page, figure]);
    expect(requestedPair("B 的表 8 和 A 的图 6", files)).toEqual([
      figure,
      table,
    ]);
  });
  it("keeps unclear, duplicate, partial and invalid instructions manual", () => {
    for (const q of [
      "这两份试验能比吗",
      "A 的第2页图6",
      "图6和第 21 页",
      "A 图6与A 第2页",
      "A 图6和B 第0页",
      "A 图6a和B 第2页",
      "图 6.1 和 RX-6 第2页",
      "图 6（a） 和 RX-6 第2页",
      "A 图6和B 第2页，以及表 8",
      "图6 和 TRX-6 第2页",
      "A 第 1-2 页，B 第 3 页",
      "A 第 12345 页，B 第 1 页",
    ])
      expect(requestedPair(q, files), q).toBeUndefined();
    expect(
      requestedPair("图6和 RX-6 第21页", ["RX-6 - old.pdf", "RX-6 - new.pdf"]),
    ).toBeUndefined();
  });
  it("distinguishes printed identifiers from mentions and prefixes", () => {
    for (const line of ["Figure 6. Comparison", " 图 ６：结果", "Fig. 6."])
      expect(captionLine(line, figure)).toBe(true);
    for (const line of [
      "Figure 6 shows",
      "in Fig. 6.",
      "Table 6:",
      "图60：",
      "Figure 6a. Detail",
      "图6.1",
      "Figure 6-1. Curve",
      "Figure 6 (a).",
    ])
      expect(captionLine(line, figure), line).toBe(false);
  });
});

function volume(pages: string[][]) {
  return {
    numPages: pages.length,
    getPage: async (p: number) => ({
      getViewport: () => ({
        height: 100,
        width: 100,
        convertToViewportPoint: (x: number, y: number) => [x, y],
      }),
      getTextContent: async () => ({
        items: pages[p - 1].map((str, i) => ({
          str,
          height: 1,
          width: 1,
          fontName: "text",
          transform: [1, 0, 0, 1, i, 20 + p],
          hasEOL: false,
        })),
      }),
      cleanup: () => {},
    }),
  } as unknown as PDFDocumentProxy;
}
it("only offers a unique candidate in the entire document", async () => {
  const c = new AbortController();
  const match = ["Fig", "ure 6", ". Example"];
  const scan = (lines: string[][]) =>
    locateCaption(volume(lines), figure, c.signal);
  expect(await scan([["see Figure 6."], match])).toMatchObject({
    page: 2,
    y: 2200,
    related: { page: 1 },
  });
  expect(await scan([["Figure 6b. A panel"]])).toBeUndefined();
  expect(await scan([["see Figure 6a"], ["then Figure 6b"], match])).toEqual({
    page: 3,
    y: 2300,
  });
  expect(await scan([["see Figure 60"], match])).toEqual({ page: 2, y: 2200 });
  expect(await scan([["Figure 6"]])).toBeUndefined();
  expect(await scan([["Figure 6"], ["Figure 7"]])).toEqual({
    page: 1,
    y: 2100,
  });
  expect(await scan([["Figure 60. Example"]])).toBeUndefined();
  expect(await scan([match, match])).toBeUndefined();
  c.abort();
  await expect(scan([match])).rejects.toThrow();
});

it("does not collapse a repeated number across columns or different charts", async () => {
  function index(x: number, y: number, s: string) {
    const d = volume([[]]);
    const get = d.getPage;
    return locateCaption(
      {
        numPages: 1,
        getPage: async () => {
          const p = await get(1);
          return {
            ...p,
            getTextContent: async () => ({
              items: [
                ["Fig 6. Effect of load on the two con-", 1, 41],
                [s, x, y],
              ].map(([str, u, b]) => ({
                str,
                width: 42,
                height: 1,
                fontName: "t",
                transform: [1, 0, 0, 1, u, b],
                hasEOL: true,
              })),
            }),
          };
        },
      } as unknown as PDFDocumentProxy,
      figure,
      new AbortController().signal,
    );
  }
  const caption = "Fig 6. Effect of load on the two configurations.";
  expect(await index(3, 41.02, caption)).toEqual({ page: 1, y: 4100 });
  expect(await index(49, 41, caption)).toBeUndefined();
  expect(await index(1, 70, caption)).toBeUndefined();
  expect(
    await index(1, 41, "Fig 6. Alternative axis definition"),
  ).toBeUndefined();
});
it("does not attach more distant alternatives as one rectangular passage", async () => {
  const d = volume([["see Figure 6b"], ["Figure 6. Convergence"]]);
  const get = d.getPage;
  const p = await get(1);
  const gap = {
    ...d,
    getPage: async (n: number) =>
      n === 2
        ? get(n)
        : {
            ...p,
            getTextContent: async () => ({
              items: [20, 83].map((y) => ({
                str: "Note Figure 6b",
                width: 42,
                height: 1,
                fontName: "t",
                transform: [1, 0, 0, 1, 1, y],
                hasEOL: true,
              })),
            }),
          },
  };
  expect(
    await locateCaption(
      gap as unknown as PDFDocumentProxy,
      figure,
      new AbortController().signal,
    ),
  ).toEqual({ page: 2, y: 2200 });
});

it("allows two locations in one explicit file without assuming a two-file binding", () => {
  const q = "对照第 21 页和图 6";
  expect(requestedSpread(q)).toEqual([page, figure]);
  expect(requestedPair(q, files)).toBeUndefined();
  expect(requestedSpread("Figure 6 and Table 8")).toEqual([figure, table]);
  for (const x of [
    "图6",
    "表8和表8",
    "表8与图6和第21页",
    "A 的表8和 B 的图6",
    "Figure 6a and table 8",
  ])
    expect(requestedSpread(x)).toBeUndefined();
});
it("reads each page once and leaves an ambiguous item manual independently", async () => {
  const doc = volume([
    ["Figure 6. Alpha"],
    ["Figure 6. Beta"],
    ["Table 8. Accuracy"],
  ]);
  const get = vi.spyOn(doc, "getPage");
  const signal = new AbortController().signal;
  const pair = await locateCaptions(doc, [figure, table], signal);
  expect(get).toHaveBeenCalledTimes(3);
  expect(pair[0]).toBeUndefined();
  expect(pair[1]?.page).toBe(3);
  await expect(
    locateCaptions(doc, [figure, table, page], signal),
  ).resolves.toEqual([]);
  expect(get).toHaveBeenCalledTimes(3);
});
