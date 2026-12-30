import { afterEach, expect, it, vi } from "vitest";
import { openPdf } from "./pdf-original";
import { openStudy } from "./pdf-session";
import type { PDFDocumentProxy } from "pdfjs-dist";

vi.mock("./pdf-original", () => ({ openPdf: vi.fn() }));
const source = "/v1/document-versions/sample/content";
const digest = "a".repeat(64);
const headers = {
  "Cache-Control": "no-store",
  "X-CiteWeave-Open-Page": "sample",
  "X-Source-SHA256": digest,
};
const doc = { numPages: 9 } as PDFDocumentProxy;
const transport = vi.fn();
function setup(version = "sample", invalidated?: () => void) {
  vi.stubGlobal(
    "fetch",
    transport.mockResolvedValue(new Response(null, { headers })),
  );
  const signals: AbortSignal[] = [];
  vi.mocked(openPdf).mockImplementation(
    async (_, signal, _h, _n, registered) => {
      signals.push(signal);
      if (version) registered?.(version);
      return doc;
    },
  );
  return { signals, session: openStudy("sample", invalidated) };
}
const view = () => new AbortController();
afterEach(() => {
  vi.resetAllMocks();
  vi.unstubAllGlobals();
});
it("can leave the current page for a strip, but rechecks access before rendering", async () => {
  const { signals, session } = setup();
  const page = view();
  expect(await session.read(source, page.signal, digest, 9)).toBe(doc);
  page.abort();
  expect(signals[0].aborted).toBe(false);
  const next = view();
  expect(await session.read(source, next.signal, digest, 9)).toBe(doc);
  expect(transport).toHaveBeenCalledWith(source, {
    method: "HEAD",
    signal: next.signal,
    cache: "no-store",
    redirect: "error",
  });
  expect(openPdf).toHaveBeenCalledTimes(1);
  session.release();
  expect(signals[0].aborted).toBe(true);
  expect(await session.read(source, view().signal, digest, 9)).toBe(doc);
  expect(openPdf).toHaveBeenCalledTimes(2);
  session.release();
});
it("does not retain a document from a server without the capability", async () => {
  const { signals, session } = setup("");
  const page = view();
  await session.read(source, page.signal, digest, 9);
  page.abort();
  expect(signals[0].aborted).toBe(true);
  await session.read(source, view().signal, digest, 9);
  expect(openPdf).toHaveBeenCalledTimes(2);
  expect(transport).not.toHaveBeenCalled();
});
it.each([
  [403, headers],
  [404, headers],
  [200, {}],
  [200, { ...headers, "X-Source-SHA256": "b".repeat(64) }],
  [200, { ...headers, "X-CiteWeave-Open-Page": "renamed" }],
  [200, { ...headers, "Cache-Control": "public" }],
] as const)(
  "closes the displayed document if proof fails (%d)",
  async (status, fields) => {
    const { signals, session } = setup();
    await session.read(source, view().signal, digest, 9);
    transport.mockResolvedValueOnce(
      new Response(null, { status, headers: fields }),
    );
    await expect(
      session.read(source, view().signal, digest, 9),
    ).rejects.toThrow(/source_/);
    expect(signals[0].aborted).toBe(true);
    expect(openPdf).toHaveBeenCalledTimes(1);
    await session.read(source, view().signal, digest, 9);
    expect(openPdf).toHaveBeenCalledTimes(2);
    session.release();
  },
);
it.each([
  [source, digest, 10],
  [source, "c".repeat(64), 9],
  [source + "?edition=B", digest, 9],
] as const)(
  "refuses a change in the frozen identity",
  async (url, sha, pages) => {
    const { signals, session } = setup();
    await session.read(source, view().signal, digest, 9);
    await expect(session.read(url, view().signal, sha, pages)).rejects.toThrow(
      "source_mismatch",
    );
    expect(signals[0].aborted).toBe(true);
    expect(transport).not.toHaveBeenCalled();
  },
);
it("a late load after the topic has closed cannot be adopted", async () => {
  const { signals, session } = setup();
  const load = session.read(source, view().signal, digest, 9);
  session.release();
  await expect(load).rejects.toThrow();
  expect(signals[0].aborted).toBe(true);
  await session.read(source, view().signal, digest, 9);
  expect(openPdf).toHaveBeenCalledTimes(2);
  session.release();
});
it("an obsolete view cannot use a successful check that arrived after close", async () => {
  const { signals, session } = setup();
  await session.read(source, view().signal, digest, 9);
  const next = session.read(source, view().signal, digest, 9);
  session.release();
  await expect(next).rejects.toThrow("source_unavailable");
  expect(signals[0].aborted).toBe(true);
});
it("alerts a simultaneous viewer when a second check denies the grant", async () => {
  const invalidated = vi.fn();
  const { signals, session } = setup("sample", invalidated);
  await session.read(source, view().signal, digest, 9);
  transport.mockResolvedValueOnce(new Response(null, { status: 403 }));
  await expect(
    session.read(source, view().signal, digest, 9),
  ).rejects.toThrow();
  expect(invalidated).toHaveBeenCalledTimes(1);
  expect(signals[0].aborted).toBe(true);
  session.release();
  expect(invalidated).toHaveBeenCalledTimes(1);
});
it("a failed request invalidates access and never shows the last good source", async () => {
  const { signals, session } = setup();
  await session.read(source, view().signal, digest, 9);
  transport.mockRejectedValueOnce(new Error("offline"));
  await expect(session.read(source, view().signal, digest, 9)).rejects.toThrow(
    "offline",
  );
  expect(signals[0].aborted).toBe(true);
  expect(openPdf).toHaveBeenCalledTimes(1);
});
