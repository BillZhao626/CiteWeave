// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { PdfAccess, type PdfOpener } from "../pdf-session";
import type { Brief } from "./service";
import * as areas from "./pdf-area-data";
import * as research from "./research-data";
import PdfWorkspace from "./pdf-workspace";

// Exercise the real editor, mutation observer and toolbar. Only the PDF
// surface and the server response are controlled.
const source = {
  format: "PDF",
  version_id: "version",
  source_sha256: "a".repeat(64),
  canonical_sha256: "b".repeat(64),
  review_pages: 6,
  filename: "paper.pdf",
};
const reading = {
  id: "turn",
  kb_id: "kb",
  thread_id: "thread",
  request: { question: "What was measured?" },
  documents: [{ source }],
} as unknown as Brief;

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const button = (name: string) => screen.getByRole("button", { name });
const input = () =>
  screen.getByRole<HTMLInputElement>("spinbutton", { name: "原件页码" });
function jump(page: number) {
  fireEvent.change(input(), { target: { value: String(page) } });
  fireEvent.click(button("跳转"));
}
async function select() {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(readonly notify: (a: unknown[]) => void) {}
      observe() {
        this.notify([{ contentRect: { width: 312 } }]);
      }
      disconnect() {}
    },
  );
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    getImageData: () => ({ data: [0, 0, 0, 255, 255, 255, 255, 255] }),
  } as unknown as CanvasRenderingContext2D);
  const open = vi.fn<PdfOpener>().mockResolvedValue({
    numPages: 6,
    async getPage() {
      return {
        getViewport: () => ({ width: 300, height: 450 }),
        render: () => ({ cancel: vi.fn(), promise: Promise.resolve() }),
      };
    },
  } as unknown as PDFDocumentProxy);
  vi.spyOn(areas, "previewArea").mockResolvedValue({
    evidence_digest: "digest",
    groups: [{ key: "area" }],
  } as unknown as research.Material);
  vi.spyOn(research, "listTopics").mockResolvedValue([]);
  let deliver!: (newer: boolean) => void;
  const write = vi.spyOn(research, "revise").mockImplementation(
    ({ topic, body }) =>
      new Promise((resolve) => {
        const change = body.change;
        if (change.kind !== "pdf_area") throw Error("expected_area");
        const entry = {
          id: body.operation_id,
          material: {
            reading_id: reading.id,
            kb_id: reading.kb_id,
            groups: [{ role: "pdf_area", source, area: change.area }],
          },
        };
        deliver = (newer) =>
          resolve({
            pdf_areas: true,
            topic_id: topic,
            revision_id: newer ? "different" : entry.id,
            entries: [entry],
          } as unknown as research.Topic);
      }),
  );
  const remember = vi.fn();
  const view = render(
    <QueryClientProvider client={new QueryClient()}>
      <PdfAccess.Provider value={open}>
        <PdfWorkspace reading={reading} remember={remember} writable />
      </PdfAccess.Provider>
    </QueryClientProvider>,
  );
  // jsdom has no layout. The browser exercises the actual scroll pane.
  view.container.querySelector<HTMLElement>(".pdf-scroll")!.scrollTo = vi.fn();
  fireEvent.click(button("框选依据"));
  fireEvent.click(await screen.findByRole("button", { name: "选整页" }));
  await waitFor(() =>
    expect(button("保存选区和问题").hasAttribute("disabled")).toBe(false),
  );
  return {
    remember,
    write,
    unmount: view.unmount,
    async save() {
      fireEvent.click(button("保存选区和问题"));
      await screen.findByRole("button", { name: "正在保存…" });
    },
    resolve: (newer = false) => deliver(newer),
  };
}
it("does not label the original with a declined or abandoned destination", async () => {
  const session = await select();
  vi.spyOn(window, "confirm").mockReturnValue(false);
  jump(5);
  expect(input().value).toBe("1");
  fireEvent.change(input(), { target: { value: "3" } });
  fireEvent.blur(input());
  expect(input().value).toBe("1");
  expect(session.write).not.toHaveBeenCalled();
  expect(button("保存选区和问题")).toBeTruthy();
});
it.each(["confirmed", "cancelled", "newer", "unmounted"])(
  "binds the last request to one save only (%s)",
  async (mode) => {
    const session = await select();
    await session.save();
    fireEvent.click(button("下一页"));
    expect(screen.getByText("保存后去第 2 页")).toBeTruthy();
    jump(4);
    expect(input().value).toBe("1");
    expect(screen.getByText("保存后去第 4 页")).toBeTruthy();
    if (mode === "cancelled") fireEvent.click(button("取消翻页"));
    if (mode === "unmounted") session.unmount();
    session.resolve(mode === "newer");
    if (mode !== "unmounted") {
      await screen.findByRole("button", { name: "回看标记与判断" });
      expect(input().value).toBe(mode === "confirmed" ? "4" : "1");
      expect(screen.queryByText("取消翻页")).toBeNull();
    }
    expect(session.write).toHaveBeenCalledTimes(1);
    expect(session.remember.mock.calls.map(([p]) => p.page)).toEqual(
      mode === "confirmed" ? [1, 4] : [1],
    );
  },
);
