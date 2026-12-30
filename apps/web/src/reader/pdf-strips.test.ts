import { afterEach, describe, expect, it, vi } from "vitest";
import { openPdf } from "../pdf-original";
import { startComparison } from "./pdf-compare";
import { edges, selections } from "./pdf-strips";
import type { Topic } from "./research-data";

const getDocument = vi.hoisted(() => vi.fn());
vi.mock("pdfjs-dist", () => ({ getDocument, GlobalWorkerOptions: {} }));

const hash = "a".repeat(64);
const source = {
  version_id: "one",
  filename: "results.pdf",
  format: "PDF",
  source_sha256: hash,
  canonical_sha256: "b".repeat(64),
  review_pages: 30,
};
const box = {
  version_id: "one",
  source_sha256: hash,
  page: 3,
  left: 100,
  top: 500,
  right: 3000,
  bottom: 6671,
};
function pin(id: string, patch: Partial<typeof box> = {}) {
  const area = { ...box, ...patch };
  return {
    id,
    material: {
      question: id,
      groups: [
        {
          source: {
            ...source,
            source_sha256: area.source_sha256,
            version_id: area.version_id,
          },
          area,
        },
      ],
    },
  } as unknown as Topic["entries"][number];
}
describe("Reviewing physical regions", () => {
  it("keeps every question and only collapses identical physical rectangles", () => {
    const rows = selections([
      pin("first"),
      pin("follow"),
      pin("next", { left: 101 }),
      pin("other", { version_id: "two" }),
      pin("page", { page: 4 }),
    ]);
    expect(rows.map((r) => r.entries.map((e) => e.id))).toEqual([
      ["first", "follow"],
      ["next"],
      ["other"],
      ["page"],
    ]);
    expect(startComparison(rows, "follow")).toEqual({
      mode: "compare",
      ids: ["first", "next", "other", "page"],
    });
  });
  it("asks the reader to select a subset above capacity, without omitting the current region", () => {
    const many = Array.from({ length: 6 }, (_, i) =>
      pin(String(i), { page: i + 1 }),
    );
    const rows = selections([...many, pin("later", { page: 6 })]);
    expect(startComparison(rows, "later")).toEqual({
      mode: "choose",
      ids: ["5"],
    });
  });
  it("does not present mismatched pages, versions or file digests", () => {
    const tamper = pin("a");
    tamper.material.groups[0].source.source_sha256 = "0".repeat(64);
    expect(() => selections([tamper])).toThrow("source_mismatch");
    const other = pin("b");
    other.material.groups[0].source.version_id = "two";
    expect(() => selections([other])).toThrow("source_mismatch");
    expect(() => selections([pin("c", { page: 31 })])).toThrow(
      "source_mismatch",
    );
  });
  it("rounds outward on both axes, including the last pixel", () => {
    expect(
      edges(
        { ...box, left: 9999, top: 0, right: 10000, bottom: 10000 },
        941,
        1201,
      ),
    ).toEqual({ left: 940, top: 0, width: 1, height: 1201 });
    expect(edges(box, 51, 100)).toEqual({
      left: 0,
      top: 5,
      width: 16,
      height: 62,
    });
    expect(() => edges({ ...box, right: 10001 }, 51, 100)).toThrow();
  });
});

describe("Original bytes", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetAllMocks();
  });
  it("does not decode private or stale bytes", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(new Response(null, { status: 403 }))
      .mockResolvedValueOnce(new Response("wrong"));
    vi.stubGlobal("fetch", fetcher);
    const { signal } = new AbortController();
    await expect(openPdf("local", signal, hash, 1)).rejects.toThrow(
      "source_unavailable",
    );
    await expect(openPdf("local", signal, hash, 1)).rejects.toThrow(
      "source_mismatch",
    );
    expect(fetcher).toHaveBeenCalledWith("local", {
      signal,
      cache: "no-store",
    });
    expect(getDocument).not.toHaveBeenCalled();
  });
  it("rejects inconsistent page counts and releases each file exactly once", async () => {
    vi.stubGlobal("fetch", async () => new Response("bytes"));
    const destroy = vi.fn();
    getDocument.mockReturnValue({
      promise: Promise.resolve({ numPages: 2 }),
      destroy,
    });
    const bad = new AbortController();
    await expect(openPdf("local", bad.signal, undefined, 1)).rejects.toThrow(
      "source_mismatch",
    );
    bad.abort();
    expect(destroy).toHaveBeenCalledTimes(1);
    const active = new AbortController();
    expect((await openPdf("local", active.signal, undefined, 2)).numPages).toBe(
      2,
    );
    active.abort();
    expect(destroy).toHaveBeenCalledTimes(2);
  });
  it("cancels a decode before it can paint the preceding document", async () => {
    vi.stubGlobal("fetch", async () => new Response("bytes"));
    const ctrl = new AbortController();
    const destroy = vi.fn();
    let resolve!: (value: { numPages: number }) => void;
    getDocument.mockReturnValue({
      promise: new Promise((r) => {
        resolve = r;
      }),
      destroy,
    });
    const loading = openPdf("local", ctrl.signal, undefined, 2);
    await vi.waitFor(() => expect(getDocument).toHaveBeenCalledOnce());
    ctrl.abort();
    resolve({ numPages: 2 });
    await expect(loading).rejects.toThrow();
    expect(destroy).toHaveBeenCalledOnce();
  });
});
