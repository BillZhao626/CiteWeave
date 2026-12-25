// @vitest-environment jsdom
// The transport is synthetic. Real ingestion and durable reads are exercised separately.
import { afterEach, beforeEach, it, vi, expect } from "vitest";
import {
  cleanup,
  render,
  screen,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { ResearchHome } from "../research-home";
import { firstPair } from "./examples";

const calls = vi.hoisted(() => ({
  list: vi.fn(),
  docs: vi.fn(),
  post: vi.fn(),
  get: vi.fn(),
  preview: vi.fn(),
}));
vi.mock("../api", async (actual) => ({
  ...(await actual<typeof import("../api")>()),
  listKBs: calls.list,
  listDocs: calls.docs,
  api: { GET: calls.get, POST: calls.post },
}));
vi.mock("./examples", async (actual) => ({
  ...(await actual<typeof import("./examples")>()),
  exampleFiles: calls.preview,
}));
const original = HTMLDialogElement.prototype.showModal;
const response = (data: unknown) => ({ data, response: new Response("{}") });
const library = { id: "dedicated", name: "河岸书房 · 试读" };
const originals = [1, 2].map((n) => ({
  file: new File([String(n)], "original" + n + ".docx"),
  sha: String(n).repeat(64),
}));
const ready = originals.map(({ file, sha }, index) => ({
  versions: [
    {
      version: {
        id: "v" + index,
        filename: file.name,
        source_sha256: sha,
        status: "READY",
        license: "local-review-only",
      },
      job: { status: "READY" },
    },
  ],
}));
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  calls.list.mockResolvedValue([]);
  calls.docs.mockResolvedValue([]);
  calls.preview.mockResolvedValue(originals);
  calls.get.mockImplementation(async (path) =>
    response(
      path === "/v1/runtime-capabilities"
        ? { word_ingestion_profile: "docx-structure-v2" }
        : [],
    ),
  );
  calls.post.mockImplementation(async () => response(library));
});
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  HTMLDialogElement.prototype.showModal = original;
});
function Target() {
  const { pathname, search, state } = useLocation();
  return (
    <div>
      <output>{pathname + search}</output>
      <span>{JSON.stringify(state)}</span>
    </div>
  );
}
function home() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Routes>
          <Route path="/" element={<ResearchHome />} />
          <Route path="/kb/:id" element={<Target />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
const click = async (name: string | RegExp) =>
  fireEvent.click(await screen.findByRole("button", { name }));
it("previews and cancels without creating a library or a reading", async () => {
  home();
  await screen.findByLabelText("新知识库名称");
  expect(calls.preview).not.toHaveBeenCalled();
  await click(/试读两份会议纪要/);
  await screen.findByText("original2.docx");
  expect(screen.queryByText("改用自己的文件")).toBeNull();
  await click("取消");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(calls.post).not.toHaveBeenCalled();
});
it("uses only the dedicated library and verified versions, even when a user library has its name", async () => {
  calls.list.mockResolvedValue([{ ...library, id: "private" }]);
  calls.docs.mockResolvedValue(ready);
  home();
  await screen.findByLabelText("选择知识库");
  await click(/试读两份会议纪要/);
  await click("确认使用示例库");
  await click("开始对读");
  expect((await screen.findByRole("status")).textContent).toBe(
    "/kb/dedicated?ask=read",
  );
  expect(screen.getByText(/exampleIds/).textContent).toContain('["v0","v1"]');
  expect(calls.docs).toHaveBeenCalledWith("dedicated");
  expect(calls.post).toHaveBeenCalledTimes(1);
  expect(calls.post.mock.calls[0][0]).toBe("/v1/knowledge-bases");
});
it("retries a failed destination lookup before sending any originals", async () => {
  calls.docs
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue(ready);
  home();
  await click(/试读两份会议纪要/);
  await click("确认使用示例库");
  await screen.findByRole("alert");
  expect(calls.post).toHaveBeenCalledTimes(1);
  await click("确认使用示例库");
  await screen.findByText("开始对读");
  expect(calls.post).toHaveBeenCalledTimes(2);
  expect(calls.post.mock.calls[0]).toEqual(calls.post.mock.calls[1]);
});
it("reuses a personal create key on uncertain response and scopes a new key to an edited name", async () => {
  calls.post
    .mockRejectedValueOnce(new Error("unknown1"))
    .mockRejectedValueOnce(new Error("unknown2"));
  home();
  const field = await screen.findByLabelText("新知识库名称");
  fireEvent.change(field, { target: { value: " 我的项目 " } });
  await click("创建并导读");
  await screen.findByText(/unknown1/);
  await click("创建并导读");
  await screen.findByText(/unknown2/);
  fireEvent.change(field, { target: { value: "修改名字" } });
  await click("创建并导读");
  await screen.findByText("/kb/dedicated?ask=read");
  const req = calls.post.mock.calls.map((x) => x[1]);
  expect(req[0].body.name).toBe("我的项目");
  expect(req[1]).toEqual(req[0]);
  expect(req[2].params.header).not.toEqual(req[1].params.header);
});
it("does not leak a recent question or draft through another library or a URL", async () => {
  calls.list.mockResolvedValue([
    { id: "p", name: "first" },
    { id: "q", name: "second" },
  ]);
  calls.get.mockImplementation(async (_path, options) =>
    response(
      options?.params.path.kb_id === "p"
        ? [
            {
              id: "t",
              question: "读过的内容",
              source_count: 2,
              created_at: "2026-01-01",
            },
          ]
        : [],
    ),
  );
  home();
  const link = await screen.findByRole("link", { name: /继续上次导读/ });
  expect(link.getAttribute("href")).toBe("/kb/p?ask=read&reading=t");
  fireEvent.change(screen.getByLabelText("选择知识库"), {
    target: { value: "q" },
  });
  await waitFor(() => expect(screen.queryByText("读过的内容")).toBeNull());
  fireEvent.change(screen.getByLabelText("你想研究什么？"), {
    target: { value: "尚未发送的问题" },
  });
  await click("进入研究工作区");
  expect((await screen.findByRole("status")).textContent).toBe("/kb/q");
  expect(screen.getByText(/draftKb/).textContent).toContain("尚未发送的问题");
  expect(calls.post).not.toHaveBeenCalled();
});
it("requires a distinct pair for this library", () => {
  const state = { exampleKb: "a", exampleIds: ["x", "y"] };
  expect(firstPair(state, "a")?.ids).toEqual(["x", "y"]);
  expect(firstPair(state, "b")).toBeNull();
  for (const exampleIds of [[], ["x"], ["x", "x"], ["x", 42], ["x", "y", "z"]])
    expect(firstPair({ ...state, exampleIds }, "a")).toBeNull();
});

it("keeps the reader available while the CPU profile hides generation", async () => {
  calls.list.mockResolvedValue([library]);
  calls.get.mockImplementation(async (path) =>
    response(
      path === "/v1/runtime-capabilities"
        ? {
            reader_only: true,
            word_ingestion_profile: "docx-structure-v2",
            agent: "UNAVAILABLE",
            conversation: "UNAVAILABLE",
          }
        : [],
    ),
  );
  home();
  await screen.findByText("本机导读 · CPU");
  await screen.findByLabelText("选择知识库");
  expect(screen.queryByText("会话问答")).toBeNull();
  await click(/试读两份会议纪要/);
  await screen.findByText("original2.docx");
  expect(
    calls.get.mock.calls.filter(([key]) => key === "/v1/runtime-capabilities"),
  ).toHaveLength(1);
  expect(calls.post).not.toHaveBeenCalled();
});
