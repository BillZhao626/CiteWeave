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
import { firstPair, practiceStep, trials } from "./examples";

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
it("links the last workspace visit without changing the library, reading its text, or keeping the hint after a choice", async () => {
  calls.list.mockResolvedValue([
    { id: "new", name: "新建资料" },
    { id: "old", name: "会议资料" },
  ]);
  calls.get.mockImplementation(async (path, options) => {
    if (path === "/v1/runtime-capabilities")
      return response({ reader_only: true });
    if (path === "/v1/reading-resume")
      return response({
        id: "latest",
        kb_id: "old",
        library: "会议资料",
        created_at: "2026-01-01T00:00:00Z",
      });
    const here = options.params.path.kb_id;
    return response([
      {
        id: "local",
        question: here === "old" ? "那份提案呢？" : "这份报告呢？",
        source_count: 1,
        created_at: "2025-01-01",
      },
    ]);
  });
  home();
  const link = await screen.findByRole("link", { name: /回到最近一次导读/ });
  expect(link.getAttribute("href")).toBe("/kb/old?ask=read&reading=latest");
  expect(link.textContent).toContain("会议资料");
  expect(screen.queryByText("那份提案呢？")).toBeNull();
  await screen.findByText("这份报告呢？");
  const picker = screen.getByLabelText("选择知识库") as HTMLSelectElement;
  expect(picker.value).toBe("new");
  const reads = calls.get.mock.calls.filter(([p]) => p.endsWith("/readings"));
  expect(reads).toHaveLength(1);
  expect(reads[0][1].params).toEqual({
    path: { kb_id: "new" },
    query: { limit: 1 },
  });
  fireEvent.change(picker, { target: { value: "old" } });
  await screen.findByText("那份提案呢？");
  fireEvent.change(picker, { target: { value: "new" } });
  await screen.findByText("这份报告呢？");
  expect(screen.queryByText("回到最近一次导读")).toBeNull();
  expect(calls.post).not.toHaveBeenCalled();
});

it("cancels an unneeded workspace hint when the reader has picked a different library", async () => {
  calls.list.mockResolvedValue([
    { id: "p", name: "前面" },
    { id: "q", name: "后来" },
  ]);
  let signal: AbortSignal | undefined;
  calls.get.mockImplementation(async (path, options) => {
    if (path === "/v1/reading-resume") {
      signal = options.signal;
      return new Promise((resolve) =>
        signal?.addEventListener("abort", () => resolve(response(null)), {
          once: true,
        }),
      );
    }
    return response(
      path === "/v1/runtime-capabilities" ? { reader_only: true } : [],
    );
  });
  home();
  await waitFor(() => expect(signal?.aborted).toBe(false));
  fireEvent.change(screen.getByLabelText("选择知识库"), {
    target: { value: "q" },
  });
  await waitFor(() => expect(signal?.aborted).toBe(true));
  expect(screen.queryByText("回到最近一次导读")).toBeNull();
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

function packet(count = 4, guided = false, covers = false) {
  const fresh = [1, 2, 3, 4].slice(0, count).map((n) => ({
    file: new File([String(n)], "draft " + n + ".docx"),
    sha: String(n).repeat(64),
  }));
  const libraryDocs = fresh.map(({ file, sha }, i) => ({
    versions: [
      {
        version: {
          id: "p" + i,
          filename: file.name,
          source_sha256: sha,
          status: "READY",
          license: "local-review-only",
        },
        job: { status: "READY" },
      },
    ],
  }));
  calls.preview.mockResolvedValue(fresh);
  calls.get.mockImplementation(async (path) =>
    response(
      path === "/v1/runtime-capabilities"
        ? {
            reader_only: true,
            reading_headers: true,
            reading_scoped_guides: guided,
            reading_cover_previews: covers,
            word_ingestion_profile: "docx-structure-v2",
          }
        : [],
    ),
  );
  return libraryDocs;
}
it("opens a distinct four-file example without an automatic question or mixed versions", async () => {
  const originals = packet();
  const sameName = {
    versions: [
      {
        ...originals[0].versions[0],
        version: {
          ...originals[0].versions[0].version,
          id: "private",
          source_sha256: "b".repeat(64),
        },
      },
    ],
  };
  calls.docs.mockResolvedValue([sameName, ...originals]);
  home();
  await click(/试读报告与提案/);
  await screen.findByText("draft 4.docx");
  expect(calls.post).not.toHaveBeenCalled();
  await click("确认使用示例库");
  await click("开始对读");
  await screen.findByText("/kb/dedicated?ask=read");
  const state = JSON.parse(screen.getByText(/exampleIds/).textContent!);
  expect(firstPair(state, "dedicated")?.ids).toEqual(["p0", "p1", "p2", "p3"]);
  expect(
    firstPair({ ...state, exampleIds: ["p0", "p1", "p2", "p2"] }, "dedicated"),
  ).toBeNull();
  expect(
    firstPair({ ...state, exampleSet: "library" }, "dedicated"),
  ).toBeNull();
  expect(
    firstPair({ ...state, exampleSet: "elsewhere" }, "dedicated"),
  ).toBeNull();
  expect(firstPair(state, "another")).toBeNull();
  expect(calls.post).toHaveBeenCalledTimes(1);
  const [url, opt] = calls.post.mock.calls[0];
  expect(url).toBe("/v1/knowledge-bases");
  expect(opt.body.name).toBe("岛站通信 · 试读");
  expect(JSON.stringify(opt.params.header)).toContain(
    "reading-original-project-1",
  );
});
it("keeps the full collection pending when a fourth original is still being indexed", async () => {
  const originals = packet();
  originals[3].versions[0].job.status = "INDEXING";
  calls.docs.mockResolvedValue(originals);
  home();
  await click(/试读报告与提案/);
  await click("确认使用示例库");
  const partial = await screen.findByRole("button", {
    name: /正在处理 3 \/ 4/,
  });
  expect(partial.hasAttribute("disabled")).toBe(true);
  expect(screen.queryByText("开始对读")).toBeNull();
  expect(calls.post).toHaveBeenCalledTimes(1);
});

function partialImport() {
  const group = packet();
  const first = group[0].versions[0];
  const failed = {
    version: {
      ...first.version,
      document_id: "one",
      kb_id: "dedicated",
      sequence: 1,
      status: "FAILED_FINAL",
      profile: { provider_outbound: false },
    },
    job: {
      status: "FAILED_FINAL",
      kind: "ingest",
      document_version_id: "p0",
      attempt: 3,
    },
  };
  const replacement = {
    version: { ...failed.version, id: "p0-new", sequence: 2, status: "READY" },
    job: { ...failed.job, status: "READY", document_version_id: "p0-new" },
  };
  const other = group.slice(1);
  return { failed, replacement, other };
}
it("asks before retrying a failed original and does not upload the other three", async () => {
  const { failed, replacement, other } = partialImport();
  calls.docs.mockResolvedValue([{ versions: [failed] }, ...other]);
  calls.post.mockImplementation(async (path) => {
    if (path === "/v1/knowledge-bases") return response(library);
    calls.docs.mockResolvedValue([
      { versions: [replacement, failed] },
      ...other,
    ]);
    return response(replacement);
  });
  home();
  await click(/试读报告与提案/);
  await click("确认使用示例库");
  await screen.findByText(/次处理未成功/);
  expect(calls.post).toHaveBeenCalledTimes(1);
  expect(screen.queryByText("开始对读")).toBeNull();
  await click(/重新处理 draft 1/);
  await click("开始对读");
  await screen.findByText("/kb/dedicated?ask=read");
  expect(calls.post).toHaveBeenCalledTimes(2);
  expect(calls.post.mock.calls[1]).toEqual([
    "/v1/knowledge-bases/{kb_id}/document-versions/{version_id}/retry",
    { params: { path: { kb_id: "dedicated", version_id: "p0" } } },
  ]);
  const state = JSON.parse(screen.getByText(/exampleIds/).textContent!);
  expect(firstPair(state, "dedicated")?.ids).toEqual([
    "p0-new",
    "p1",
    "p2",
    "p3",
  ]);
});
it("keeps a lost response bound to the exact failure and rejects a different source", async () => {
  const { failed, replacement, other } = partialImport();
  calls.docs.mockResolvedValue([{ versions: [failed] }, ...other]);
  calls.post
    .mockResolvedValueOnce(response(library))
    .mockRejectedValueOnce(new TypeError("transport"))
    .mockResolvedValue(
      response({
        ...replacement,
        version: { ...replacement.version, source_sha256: "9".repeat(64) },
      }),
    );
  home();
  await click(/试读报告与提案/);
  await click("确认使用示例库");
  await click(/重新处理 draft 1/);
  await screen.findByText(/尚未确认处理结果/);
  await click(/重新处理 draft 1/);
  await screen.findByText(/尚未确认处理结果/);
  expect(calls.post).toHaveBeenCalledTimes(3);
  expect(calls.post.mock.calls[1]).toEqual(calls.post.mock.calls[2]);
  expect(screen.queryByText("开始对读")).toBeNull();
});
it("selects a completed retry over an older failure without another request", async () => {
  const { failed, replacement, other } = partialImport();
  calls.docs.mockResolvedValue([{ versions: [replacement, failed] }, ...other]);
  home();
  await click(/试读报告与提案/);
  await click("确认使用示例库");
  await screen.findByText("开始对读");
  expect(calls.post).toHaveBeenCalledTimes(1);
  expect(screen.queryByText(/次处理未成功/)).toBeNull();
});
it("leaves a newer different file and the original failure alone", async () => {
  const { failed, replacement, other } = partialImport();
  const different = {
    ...replacement,
    version: { ...replacement.version, source_sha256: "8".repeat(64) },
  };
  calls.docs.mockResolvedValue([{ versions: [different, failed] }, ...other]);
  home();
  await click(/试读报告与提案/);
  await click("确认使用示例库");
  await screen.findByText("处理失败");
  expect(screen.queryByText("开始对读")).toBeNull();
  expect(screen.queryByRole("button", { name: /重新处理/ })).toBeNull();
  expect(calls.post).toHaveBeenCalledTimes(1);
});

it("keeps the three-author collection distinct and waits for an explicit submit", async () => {
  const fresh = packet(3);
  calls.docs.mockResolvedValue(fresh);
  home();
  await click(/试读三份署名提案/);
  await screen.findByText("draft 3.docx");
  expect(calls.preview.mock.calls[0][1]).toBe("forum");
  expect(calls.post).not.toHaveBeenCalled();
  expect(screen.getByText("这几家分别提了什么建议？")).toBeTruthy();
  await click("确认使用示例库");
  await click("开始对读");
  await screen.findByText("/kb/dedicated?ask=read");
  const state = JSON.parse(screen.getByText(/exampleIds/).textContent!);
  expect(firstPair(state, "dedicated")?.ids).toEqual(["p0", "p1", "p2"]);
  expect(state.exampleSet).toBe("forum");
  for (const exampleSet of ["library", "project", "constructor", "__proto__"]) {
    expect(firstPair({ ...state, exampleSet }, "dedicated")).toBeNull();
  }
  expect(calls.post).toHaveBeenCalledTimes(1);
  const [url, opt] = calls.post.mock.calls[0];
  expect(url).toBe("/v1/knowledge-bases");
  expect(opt.body.name).toBe("夜读提案 · 试读");
  expect(JSON.stringify(opt.params.header)).toContain(
    "reading-original-forum-1",
  );
});

it.each([
  ["reports", /读两次会议/, ["p0"]],
  ["positions", /看两方意见/, ["p0", "p1"]],
] as const)(
  "keeps %s navigation separate from submitting a reading",
  async (collection, link, ids) => {
    calls.docs.mockResolvedValue(packet(2, true));
    home();
    await click(link);
    expect(calls.preview.mock.calls[0][1]).toBe(collection);
    expect(calls.post).not.toHaveBeenCalled();
    await click("确认使用示例库");
    await click("开始对读");
    await screen.findByText("/kb/dedicated?ask=read");
    const state = JSON.parse(screen.getByText(/exampleIds/).textContent!);
    expect(firstPair(state, "dedicated")?.ids).toEqual(ids);
    const start = practiceStep(state, "dedicated", "");
    expect(start?.item).toBeNull();
    const prompt = trials[collection].question;
    expect(start?.after("q", ["p1"], prompt)).toBeUndefined();
    expect(start?.after("q", [...ids], "查一下日期")).toBeUndefined();
    const saved = start?.after("q", [...ids], prompt);
    expect(practiceStep(saved, "other", "q")).toBeNull();
    expect(practiceStep(saved, "dedicated", "other")).toBeNull();
    expect(practiceStep(saved, "dedicated", "")).toBeNull();
    const second = practiceStep(saved, "dedicated", "q");
    expect(second?.ids).toEqual(["p0"]);
    expect(second?.item?.question).toContain(
      collection === "positions" ? "为什么" : "ACK",
    );
    expect(second?.after("q2", ["p0"], "换个问题")).toBeUndefined();
    const third = practiceStep(
      second?.after("q2", ["p0"], second.item!.question),
      "dedicated",
      "q2",
    );
    expect(third?.ids).toEqual(["p0", "p1"]);
    expect(
      third?.after("q3", ["p0", "p1"], third.item!.question),
    ).toBeUndefined();
    expect(calls.post).toHaveBeenCalledTimes(1);
  },
);
it("does not advertise guided steps on a legacy reader", async () => {
  calls.docs.mockResolvedValue(packet(2));
  home();
  await screen.findByText("试读三份署名提案");
  expect(screen.queryByText("读两次会议")).toBeNull();
  expect(screen.queryByText("看两方意见")).toBeNull();
  expect(screen.queryByText("一起读四份原稿")).toBeNull();
});

it("keeps a four-source briefing in one library, bound to each explicit turn", async () => {
  calls.docs.mockResolvedValue(packet(4, true, true));
  home();
  await click("一起读四份原稿");
  expect(calls.preview.mock.calls[0][1]).toBe("briefing");
  expect(calls.post).not.toHaveBeenCalled();
  await click("确认使用示例库");
  await click("开始对读");
  await screen.findByText("/kb/dedicated?ask=read");
  let state: unknown = JSON.parse(screen.getByText(/exampleIds/).textContent!);
  expect(firstPair(state, "dedicated")?.collection).toBe("briefing");
  expect(practiceStep(state, "personal", "")).toBeNull();
  const path = [["p0", "p1", "p2", "p3"], ["p2", "p3"], ["p2"], ["p0"]];
  let turn = "";
  for (const [index, files] of path.entries()) {
    const step = practiceStep(state, "dedicated", turn)!;
    expect(step.ids).toEqual(files);
    const question = step.item?.question ?? trials.briefing.question;
    const next = "saved-" + index;
    expect(step.after(next, files, question + "改")).toBeUndefined();
    expect(step.after(next, [...files, "added"], question)).toBeUndefined();
    expect(step.after(turn, files, question)).toBeUndefined();
    if (files.length > 1)
      expect(step.after(next, [...files].reverse(), question)).toBeUndefined();
    state = step.after(next, files, question);
    turn = next;
    expect(practiceStep(state, "dedicated", "different")).toBeNull();
  }
  expect(state).toBeUndefined();
  expect(calls.post).toHaveBeenCalledTimes(1);
  const [url, opt] = calls.post.mock.calls[0];
  expect(url).toBe("/v1/knowledge-bases");
  expect(opt.body.name).toBe(trials.briefing.name);
  expect(JSON.stringify(opt.params.header)).toContain(trials.briefing.key);
});

it("only offers the joined reading when covers are available", async () => {
  calls.docs.mockResolvedValue(packet(4, true, false));
  home();
  await screen.findByText("读两次会议");
  expect(screen.queryByText("一起读四份原稿")).toBeNull();
});

it("rejects invalid steps and missing, duplicated or wrongly scoped file IDs", () => {
  const state = {
    exampleKb: "k",
    exampleSet: "briefing",
    exampleIds: ["a", "b", "c", "d"],
    practiceTurn: "t",
  };
  for (const practiceIndex of [
    null,
    true,
    "2",
    1.5,
    -1,
    4,
    Number.NaN,
    Number.POSITIVE_INFINITY,
  ])
    expect(practiceStep({ ...state, practiceIndex }, "k", "t")).toBeNull();
  for (const exampleIds of [
    ["a", "b", "c"],
    ["a", "b", "c", "c"],
    ["a", "b", "c", null],
  ])
    expect(practiceStep({ ...state, exampleIds }, "k", "")).toBeNull();
  expect(practiceStep({ ...state, exampleKb: "old" }, "k", "")).toBeNull();
  expect(
    practiceStep(
      {
        ...state,
        exampleSet: "positions",
        exampleIds: ["p1", "p2"],
        practiceIndex: 3,
      },
      "k",
      "t",
    ),
  ).toBeNull();
});
