// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { PDFDocumentProxy } from "pdfjs-dist";
import type { Area } from "./pdf-area-data";
import type { Side } from "./page-originals";
import { paintRegions } from "./pdf-strips";
import { ReviewPositions } from "./review-positions";

vi.mock("./pdf-strips", () => ({ paintRegions: vi.fn() }));
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const paper: Side = {
  file: {
    id: "test",
    source_sha256: "c".repeat(64),
    page_count: 2,
    filename: "Fixture.pdf",
    sequence: 1,
    document_id: "fixture",
    kb_id: "desk",
    license: "local-review-only",
    status: "READY",
    chunk_count: 0,
    profile: { document_profile: "local-review-pdf-pages-v1" },
    source_metadata: { kind: "UNCLASSIFIED", registration: "UNCLASSIFIED" },
    index_collection: null,
    created_at: "2026-01-01T00:00:00Z",
    source_format: "PDF",
    physical_pages_applicable: true,
  },
  url: "local",
  open: async () =>
    ({
      getPage: async () => ({
        getViewport: () => ({ width: 300, height: 400 }),
      }),
    }) as unknown as PDFDocumentProxy,
};
const region: Area = {
  left: 100,
  top: 200,
  right: 9400,
  bottom: 3600,
  page: 1,
  version_id: paper.file.id,
  source_sha256: paper.file.source_sha256,
};
const pair = {
  a: paper,
  b: paper,
  left: region,
  right: { ...region, page: 2 },
};

it("can enlarge the same two crops without re-reading or changing the selection", async () => {
  const verified = vi.fn();
  vi.mocked(paintRegions).mockImplementation(async (marks) =>
    marks.map((mark) => ({
      mark,
      image: document.createElement("canvas"),
      density: 1,
    })),
  );
  const { unmount, container } = render(
    <ReviewPositions {...pair} verified={verified} />,
  );
  const larger = await screen.findByRole("button", { name: "展开细看" });
  expect(verified).toHaveBeenCalledWith(true);
  expect(container.querySelectorAll("canvas")).toHaveLength(2);
  const first = container.querySelector("canvas");
  fireEvent.click(larger);
  expect(larger.getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "适应屏宽" }));
  expect(larger.getAttribute("aria-pressed")).toBe("false");
  expect(container.querySelector("canvas")).toBe(first);
  expect(paintRegions).toHaveBeenCalledTimes(1);
  unmount();
  expect(verified).toHaveBeenLastCalledWith(false);
});

it("keeps saving locked if the visible selection is blank", async () => {
  const verified = vi.fn();
  vi.mocked(paintRegions).mockRejectedValueOnce(new Error("selection_blank"));
  render(<ReviewPositions {...pair} verified={verified} />);
  expect((await screen.findByRole("alert")).textContent).toContain("调整选区");
  expect(verified).not.toHaveBeenCalledWith(true);
  expect(screen.queryByRole("button", { name: "展开细看" })).toBeNull();
});
