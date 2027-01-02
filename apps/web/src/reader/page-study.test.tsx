// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import * as originals from "../pdf-original";
import { PageStudy } from "./pdf-frame";
import ReadingMath from "./reading-math";
import type { Topic } from "./research-data";

vi.mock("../readerMode", () => ({
  useRuntimeCapabilities: () => ({
    data: { reading_pdf_pairs: true, reading_pdf_arithmetic: true },
  }),
}));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const source = {
  filename: "experiment.pdf",
  version_id: "version",
  sequence: 2,
  format: "PDF",
  source_sha256: "a".repeat(64),
  canonical_sha256: "b".repeat(64),
  review_pages: 6,
};

function entry(id: string, page: number) {
  const area = {
    version_id: source.version_id,
    source_sha256: source.source_sha256,
    page,
    left: 500,
    top: 800,
    right: 9000,
    bottom: 3300,
  };
  return {
    id,
    updates: [],
    material: { question: id, groups: [{ source, area }] },
  };
}

function study() {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(readonly notify: (a: unknown[]) => void) {}
      observe(node: HTMLElement) {
        node.scrollTo = vi.fn();
        this.notify([{ contentRect: { width: 312, height: 450 } }]);
      }
      disconnect() {}
    },
  );
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    getImageData: () => ({ data: [0, 0, 0, 255, 255, 255, 255, 255] }),
  } as unknown as CanvasRenderingContext2D);
  const open = vi
    .spyOn(originals, "openPdf")
    .mockImplementation(async (_url, _signal, _hash, _pages, allow) => {
      allow?.(source.version_id);
      return {
        numPages: 6,
        async getPage() {
          return {
            getViewport: () => ({ width: 300, height: 450 }),
            render: () => ({ cancel: vi.fn(), promise: Promise.resolve() }),
          };
        },
      } as unknown as PDFDocumentProxy;
    });
  const entries = [entry("first", 2), entry("second", 5)];
  const topic = {
    entries,
    marker: { pin_id: "first" },
    page_navigation: {
      comparison: [],
      issued: 2,
      labels: entries.map(({ id }, i) => ({ pin_id: id, number: i + 1 })),
    },
    note: { basis: ["first", "second"] },
    pins: 2,
    revision_id: "one",
  } as unknown as Topic;
  const onChange = vi.fn();
  function renderStudy(t: Topic) {
    return (
      <PageStudy topic={t} mutate={onChange} locked={false}>
        {(review, saved) => (
          <>
            {saved}
            <ReadingMath
              review={review!}
              saved
              text="试算〔A B〕 12 ms ÷ 2"
              basis={t.note!.basis}
              disabled={false}
              changed={false}
              update={onChange}
            />
          </>
        )}
      </PageStudy>
    );
  }
  const view = render(renderStudy(topic));
  return {
    open,
    onChange,
    nextRevision: () =>
      view.rerender(renderStudy({ ...topic, revision_id: "two" })),
  };
}

const button = (name: string) => screen.getByRole("button", { name });
const zoom = () => screen.getByLabelText<HTMLSelectElement>("PDF 缩放");
async function onPage(n: number, marked: boolean) {
  await waitFor(() => {
    const page = screen.getByLabelText<HTMLCanvasElement>(
      "原始 PDF 第 " + n + " 页",
    );
    expect(page.hidden).toBe(false);
    expect(
      screen.getByLabelText<HTMLInputElement>("原件页码").valueAsNumber,
    ).toBe(n);
    expect(!!page.parentElement?.querySelector(".evidence-highlight")).toBe(
      marked,
    );
  });
}

it("returns to the physical mark from any source link, preserving zoom without reloading or writing", async () => {
  const { open, onChange } = study();
  await onPage(2, true);
  fireEvent.change(zoom(), { target: { value: "1.5" } });
  await onPage(2, true);
  for (const link of [
    button("查看原页 A · experiment.pdf · 第 2 页 · v2"),
    button("A · 第 2 页 · v2"),
    within(screen.getByRole("navigation")).getByRole("button", {
      pressed: true,
    }),
  ]) {
    fireEvent.click(button("下一页"));
    await onPage(3, false);
    fireEvent.click(link);
    await onPage(2, true);
    expect(zoom().value).toBe("1.5");
  }
  expect(open).toHaveBeenCalledTimes(1);
  expect(onChange).not.toHaveBeenCalled();
});

it("can switch destinations, then reselect one without forcing a jump on a passive update", async () => {
  const { onChange, nextRevision } = study();
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response(null, {
          status: 200,
          headers: {
            "X-Source-SHA256": source.source_sha256,
            "X-CiteWeave-Open-Page": source.version_id,
            "Cache-Control": "no-store",
          },
        }),
    ),
  );
  await onPage(2, true);
  fireEvent.click(button("B · 第 5 页 · v2"));
  await onPage(5, true);
  fireEvent.click(button("上一页"));
  await onPage(4, false);
  nextRevision();
  await onPage(4, false);
  fireEvent.click(button("B · 第 5 页 · v2"));
  await onPage(5, true);
  expect(onChange).not.toHaveBeenCalled();
});
