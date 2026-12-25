// @vitest-environment jsdom
// Original request-routing controls; no real document, answer or Provider.
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import { api, listDocs } from "./api";
import type { paths } from "./generated/api";
import { KnowledgeWorkspace } from "./workspace";

type UploadOptions = {
  params: paths["/v1/knowledge-bases/{kb_id}/documents"]["post"]["parameters"];
  headers: Record<string, string>;
  body: unknown;
  bodySerializer?: (body: unknown) => unknown;
};
const mocks = vi.hoisted(() => ({
  post: vi.fn<(path: string, options: UploadOptions) => Promise<never>>(),
}));

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: { GET: vi.fn(), POST: mocks.post },
  listDocs: vi.fn(),
}));
vi.mock("./conversation-panel", () => ({ ConversationPanel: () => null }));
vi.mock("./agent-panel", () => ({ AgentPanel: () => null }));
vi.mock("./pdf-evidence", () => ({ PdfEvidence: () => null }));

beforeEach(() => {
  vi.mocked(listDocs).mockResolvedValue([]);
  vi.mocked(api.GET).mockResolvedValue({
    data: { id: "fixture-kb", name: "Original fixture", description: "" },
    response: new Response("{}"),
  } as never);
  // Leave the request pending. These tests verify what is sent, never fabricate
  // upload completion, READY or final answers from a mocked adapter.
  mocks.post.mockImplementation(() => new Promise(() => {}));
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function show() {
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <MemoryRouter initialEntries={["/knowledge-bases/fixture-kb?ask=single"]}>
        <Routes>
          <Route path="/knowledge-bases/:id" element={<KnowledgeWorkspace />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function file(name: string, size = 24) {
  const value = new File(["original synthetic fixture"], name);
  Object.defineProperty(value, "size", { value: size });
  return value;
}

function chooseLicense(value: string) {
  fireEvent.change(screen.getByLabelText("文档使用许可"), {
    target: { value },
  });
}

function upload(value: File) {
  fireEvent.change(screen.getByLabelText("上传文档文件"), {
    target: { files: [value] },
  });
}

it("sends the explicit immutable local PDF profile for the local-only license", async () => {
  show();
  chooseLicense("local-review-only");
  expect(screen.getByText(/当前外部模型问答不会使用其正文/)).toBeTruthy();
  const original = file("original.PDF", 16 * 1024 * 1024);
  upload(original);
  await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(1));
  const [, options] = mocks.post.mock.calls[0];
  expect(options).toMatchObject({
    params: {
      path: { kb_id: "fixture-kb" },
      query: {
        filename: "original.PDF",
        license: "local-review-only",
        ingestion_profile: "local-review-pdf-v1",
      },
    },
    headers: { "Content-Type": "application/pdf" },
  });
  expect(options?.body).toBe(original);
  expect(options?.bodySerializer?.(original)).toBe(original);
});

it("keeps the original default PDF profile and ten MiB bound", async () => {
  show();
  upload(file("original.pdf", 11 * 1024 * 1024));
  await screen.findByRole("alert");
  expect(api.POST).not.toHaveBeenCalled();
  upload(file("original.pdf", 10 * 1024 * 1024));
  await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(1));
  const [, options] = mocks.post.mock.calls[0];
  expect(options?.params?.query).toMatchObject({ license: "original" });
  expect(options?.params?.query).not.toHaveProperty("ingestion_profile");
});

it("uploads a PDF for structural conversation retrieval when selected", async () => {
  show();
  fireEvent.click(
    screen.getByRole("checkbox", { name: /为 PDF 建立结构化会话索引/ }),
  );
  upload(file("reference.pdf", 11 * 1024 * 1024));
  await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(1));
  expect(mocks.post.mock.calls[0][1]?.params?.query).toMatchObject({
    license: "original",
    ingestion_profile: "general-text-pdf-v1",
  });
});

it("rejects local PDF larger than32 MiB before any API call", async () => {
  show();
  chooseLicense("local-review-only");
  upload(file("original.pdf", 32 * 1024 * 1024 + 1));
  await screen.findByRole("alert");
  expect(api.POST).not.toHaveBeenCalled();
  upload(file("original.pdf", 32 * 1024 * 1024));
  await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(1));
});

it.each([
  [
    "docx",
    "docx-structure-v2",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ],
  [
    "xlsx",
    "xlsx-structure-v1",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  ],
])(
  "preserves the native %s profile when local-only is selected",
  async (extension, profile, mime) => {
    show();
    chooseLicense("local-review-only");
    upload(file("original." + extension));
    await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(1));
    const [, options] = mocks.post.mock.calls[0];
    expect(options?.params?.query).toMatchObject({
      license: "local-review-only",
      ingestion_profile: profile,
    });
    expect(options?.headers).toEqual({ "Content-Type": mime });
  },
);

it("does not retain a local PDF profile after the user switches back to an owned-content license", async () => {
  show();
  chooseLicense("local-review-only");
  chooseLicense("original");
  upload(file("original.pdf"));
  await waitFor(() => expect(api.POST).toHaveBeenCalledTimes(1));
  const [, options] = mocks.post.mock.calls[0];
  expect(options?.params?.query).toMatchObject({ license: "original" });
  expect(options?.params?.query).not.toHaveProperty("ingestion_profile");
});

it("does not admit an unsupported container through the local-only selection", async () => {
  show();
  chooseLicense("local-review-only");
  upload(file("original.zip"));
  await screen.findByRole("alert");
  expect(api.POST).not.toHaveBeenCalled();
});

it("keeps uploads but disables the old composer for a direct reader-only link", async () => {
  vi.mocked(api.GET).mockResolvedValueOnce({
    data: {
      reader_only: true,
      conversation: "UNAVAILABLE",
      agent: "UNAVAILABLE",
    },
    response: new Response("{}"),
  } as never);
  vi.mocked(listDocs).mockResolvedValue([
    { active_version_id: "version", versions: [], id: "d", name: "fixture" },
  ] as never);
  show();
  await screen.findByText("去读资料");
  expect(
    (screen.getByLabelText("发送问题") as HTMLButtonElement).disabled,
  ).toBe(true);
  expect(
    (screen.getByLabelText("问答方式") as HTMLSelectElement).disabled,
  ).toBe(true);
  expect(
    (screen.getByLabelText("文档使用许可") as HTMLSelectElement).disabled,
  ).toBe(false);
  expect(mocks.post).not.toHaveBeenCalled();
});
