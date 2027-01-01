import { beforeEach, expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { openPdf } from "../pdf-original";
import {
  pageFiles,
  openOriginals,
  spreadFile,
  type Originals,
} from "./page-originals";
import type { Version } from "./service";

vi.mock("../pdf-original", () => ({ openPdf: vi.fn() }));
const fetchPDF = vi.mocked(openPdf);
const make = (id: string): Version =>
  ({
    id,
    filename: id + ".pdf",
    kb_id: "desk",
    page_count: 4,
    source_sha256: id.repeat(64),
    license: "local-review-only",
    status: "READY",
    profile: { document_profile: "local-review-pdf-pages-v1" },
  }) as unknown as Version;
const files: Originals = [make("a"), make("b")];
beforeEach(() => {
  fetchPDF
    .mockReset()
    .mockImplementation(async (url, _signal, _digest, _pages, bound) => {
      bound?.(url.split("/")[3]);
      return { getPage: vi.fn() } as unknown as PDFDocumentProxy;
    });
});
it("checks both identities without opening anything or extending a selection", () => {
  for (const ids of [[], ["a"], ["a", "a"], ["a", "c"], ["a", "b", "c"]]) {
    expect(pageFiles("desk", ids, files)).toBeUndefined();
  }
  expect(pageFiles("other", ["a", "b"], files)).toBeUndefined();
  for (const invalid of [
    { kb_id: "other" },
    { status: "PENDING" },
    { license: "unknown" },
    { page_count: 0 },
    { page_count: 601 },
    { source_sha256: "" },
    { profile: {} },
  ]) {
    const second = { ...files[1], ...invalid } as Version;
    expect(pageFiles("desk", ["a", "b"], [files[0], second])).toBeUndefined();
  }
  expect(pageFiles("desk", ["b", "a"], files)).toEqual([files[1], files[0]]);
  expect(fetchPDF).not.toHaveBeenCalled();
});
it("can read before posing a question, without looking up pages, and only during this view", async () => {
  const owner = new AbortController();
  const pair = await openOriginals(
    files,
    "",
    owner,
    new AbortController().signal,
  );
  for (const [i, side] of pair.entries()) {
    expect(side.file).toBe(files[i]);
    expect(side.request).toBeUndefined();
    expect(side.hint).toBeUndefined();
    const args = [side.url, owner.signal, side.file.source_sha256, 4] as const;
    const doc = await side.open(...args);
    expect(doc.getPage).not.toHaveBeenCalled();
    expect(await side.open(...args)).toBe(doc);
    await expect(
      side.open(pair[1 - i].url, owner.signal, side.file.source_sha256, 4),
    ).rejects.toThrow("source_mismatch");
    await expect(
      side.open(side.url, owner.signal, side.file.source_sha256, 3),
    ).rejects.toThrow("source_mismatch");
  }
  expect(fetchPDF).toHaveBeenCalledTimes(2);
  owner.abort();
  const first = pair[0];
  await expect(
    first.open(
      first.url,
      new AbortController().signal,
      first.file.source_sha256,
      4,
    ),
  ).rejects.toMatchObject({ name: "AbortError" });
});
it("never yields one side when a reply identifies the wrong version", async () => {
  fetchPDF.mockImplementationOnce(
    async (_url, _signal, _digest, _count, opened) => {
      opened?.("other");
      return {} as PDFDocumentProxy;
    },
  );
  await expect(
    openOriginals(
      files,
      "",
      new AbortController(),
      new AbortController().signal,
    ),
  ).rejects.toThrow("source_mismatch");
});

it("owns one PDF for two positions until close and respects the active page", async () => {
  expect(spreadFile("desk", ["a", "a"], files)).toBeUndefined();
  expect(spreadFile("other", ["a"], files)).toBeUndefined();
  const single = spreadFile("desk", ["a"], files)!;
  const owner = new AbortController();
  const [a, b] = await openOriginals(
    single,
    "page 1 and page 3",
    owner,
    owner.signal,
    3,
  );
  expect(fetchPDF).toHaveBeenCalledTimes(1);
  expect(a.open).toBe(b.open);
  expect(a.hint).toEqual({ page: 3 });
  expect(b.hint).toEqual({ page: 1 });
  owner.abort();
  await expect(
    b.open(b.url, new AbortController().signal, b.file.source_sha256, 4),
  ).rejects.toThrow();
});
it("does not rebind a reading to a new position, second document or invalid page", async () => {
  const ctrl = new AbortController();
  const single = spreadFile("desk", ["a"], files)!;
  await expect(openOriginals(single, "", ctrl, ctrl.signal, 5)).rejects.toThrow(
    "source_mismatch",
  );
  await expect(openOriginals(files, "", ctrl, ctrl.signal, 2)).rejects.toThrow(
    "source_mismatch",
  );
  await expect(
    openOriginals([files[0], files[0]], "", ctrl, ctrl.signal),
  ).rejects.toThrow("source_mismatch");
  expect(fetchPDF).not.toHaveBeenCalled();
  const [a, b] = await openOriginals(
    single,
    "page 1 and page 3",
    ctrl,
    ctrl.signal,
    2,
  );
  expect(a.hint).toEqual({ page: 2 });
  expect(b.hint).toBeUndefined();
  expect(a.open).toBe(b.open);
});
