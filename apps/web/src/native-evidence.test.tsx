// @vitest-environment jsdom
// Original engineering fixture; no model output or 3GPP source body.
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Citation } from "./api";
import { api } from "./api";
import { PdfEvidence } from "./pdf-evidence";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: { GET: vi.fn() },
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const citation: Citation = {
  label: "E1",
  evidence_id: "synthetic-evidence",
  document_version_id: "synthetic-version",
  filename: "original-fixture.docx",
  content_url: "/v1/document-versions/synthetic-version/content",
  span: {
    id: "synthetic-evidence",
    scope: { workspace_id: "w", kb_id: "k", revision_id: "synthetic-version" },
    block_id: "word/document.xml#body/p1",
    source_sha256: "a".repeat(64),
    canonical_text_sha256: "b".repeat(64),
    normalizer_revision: "original-native-fixture-v1",
    start_offset: 0,
    end_offset: 25,
    quote: "Original fixture sentence",
    quote_sha256: "c".repeat(64),
    locator_kind: "paragraph",
    boxes: [],
    support_status: "not_assessed",
    table_cell: null,
  },
};

function show() {
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <PdfEvidence citation={citation} />
    </QueryClientProvider>,
  );
}

it("keeps a formula fragment quote distinct from its full immutable source structure", async () => {
  vi.mocked(api.GET).mockResolvedValue({
    data: {
      source_format: "DOCX",
      document_version_id: citation.document_version_id,
      evidence_id: citation.evidence_id,
      source_sha256: "a".repeat(64),
      source_policy: { external_model_body: false },
      quote: citation.span.quote,
      start_offset: 0,
      end_offset: 25,
      representation: "OMML_SOURCE_TREE_EXPRESSION_V1",
      representation_complete: true,
      source_gap_count: 0,
      native_locator: {
        part: "word/document.xml",
        path: "body/p1",
        part_sha256: "d".repeat(64),
        details: {},
      },
      coverage_gaps: [],
      math_sources: [
        {
          native_path: "body/p1/oMath[1]",
          source_expression:
            'm:oMath(m:f(m:num(m:t(#"original numerator"))m:den(m:t(#"original denominator"))))',
          source_tree: { tag: "original-oMath", children: [] },
          expression_sha256: "e".repeat(64),
          tree_sha256: "f".repeat(64),
          quote_covers_complete_expression: false,
        },
      ],
    },
    response: new Response("", { status: 200 }),
  } as never);
  show();
  expect(await screen.findByText(/当前引用只覆盖公式片段/)).toBeTruthy();
  expect(screen.getByText("Original fixture sentence")).toBeTruthy();
  expect(screen.getByText(/不改变原引用范围/)).toBeTruthy();
  expect(screen.getByText(/original numerator/)).toBeTruthy();
  expect(screen.getByText(/不代表已完成公式解释/)).toBeTruthy();
});

it("opens a native quote without PDF boxes and retains source-wide extraction gaps", async () => {
  vi.mocked(api.GET).mockResolvedValue({
    data: {
      source_format: "DOCX",
      document_version_id: citation.document_version_id,
      evidence_id: citation.evidence_id,
      source_sha256: "a".repeat(64),
      source_policy: { external_model_body: false },
      quote: citation.span.quote,
      start_offset: 0,
      end_offset: 25,
      representation: "LITERAL_NATIVE_SOURCE_TEXT",
      representation_complete: true,
      source_gap_count: 1,
      native_locator: {
        part: "word/document.xml",
        path: "body/p1",
        part_sha256: "d".repeat(64),
        details: {},
      },
      coverage_gaps: [
        {
          code: "OPAQUE_OBJECT",
          part: "word/document.xml",
          locator: "body/p2",
          details: {},
        },
      ],
    },
    response: new Response("", { status: 200 }),
  } as never);
  show();
  expect(await screen.findByText(/源文件共登记 1 处提取缺口/)).toBeTruthy();
  expect(screen.getByText("Original fixture sentence")).toBeTruthy();
  expect(screen.getByText(/不生成 PDF 页码/)).toBeTruthy();
  expect(api.GET).toHaveBeenCalledWith(
    "/v1/document-versions/{version_id}/native-evidence/{evidence_id}",
    {
      params: {
        path: {
          version_id: "synthetic-version",
          evidence_id: "synthetic-evidence",
        },
      },
    },
  );
});

it("preserves the exact visible quote when the authorized native endpoint is unavailable", async () => {
  vi.mocked(api.GET).mockResolvedValue({
    error: { error: { code: "unauthorized" } },
    response: new Response("", { status: 401 }),
  } as never);
  show();
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(screen.getByText(citation.span.quote)).toBeTruthy();
});
