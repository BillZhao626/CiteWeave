// @vitest-environment jsdom
// Synthetic event and wire checks. Processing and readiness are verified on
// the real import route separately.
import { beforeEach, afterEach, it, expect, vi } from "vitest";
import {
  cleanup,
  render,
  screen,
  fireEvent,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, type Doc } from "../api";
import { ReaderUpload } from "./upload";
import { Printed } from "./printed";

const mock = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("../api", async (actual) => ({
  ...(await actual<typeof import("../api")>()),
  api: { GET: vi.fn(), POST: mock.post },
}));
const dialog = HTMLDialogElement.prototype.showModal;

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  vi.mocked(api.GET).mockResolvedValue({
    data: { word_ingestion_profile: "docx-structure-v2" },
    response: new Response("{}"),
  } as never);
  mock.post.mockImplementation(() => new Promise(() => {}));
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  HTMLDialogElement.prototype.showModal = dialog;
});
function open(docs: Doc[] = []) {
  const close = vi.fn();
  const useFiles = vi.fn();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <ReaderUpload
        docs={docs}
        close={close}
        kb="scope-A"
        useFiles={useFiles}
      />
    </QueryClientProvider>,
  );
  return { close, useFiles };
}
function choose(...names: string[]) {
  const files = names.map((name) => new File(["local example"], name));
  fireEvent.change(screen.getByLabelText("上传文档文件"), {
    target: { files },
  });
  return files;
}
const btn = (name: string) =>
  screen.getByRole("button", { name }) as HTMLButtonElement;
function allowPageMode() {
  vi.mocked(api.GET).mockResolvedValue({
    data: {
      word_ingestion_profile: "docx-structure-v2",
      reading_pdf_areas: true,
    },
    response: new Response("{}"),
  } as never);
}

function source(id = "base", kb = "scope-A") {
  const v = {
    id,
    document_id: "report-" + id,
    kb_id: kb,
    source_sha256: "abcd1234".repeat(8),
    filename: "same.pdf",
    sequence: 1,
    status: "READY",
    license: "local-review-only",
    profile: { document_profile: "local-review-pdf-pages-v1" },
  };
  return {
    id: v.document_id,
    kb_id: kb,
    active_version_id: id,
    versions: [{ version: v, job: { status: "READY" } }],
  } as unknown as Doc;
}

async function pageFile(enabled = true) {
  vi.mocked(api.GET).mockResolvedValue({
    data: {
      word_ingestion_profile: "docx-structure-v2",
      reading_pdf_areas: true,
      ...(enabled ? { reading_pdf_revisions: true } : {}),
    },
    response: new Response("{}"),
  } as never);
  const pending = source("waiting");
  pending.versions.unshift({
    version: { id: "next", status: "QUEUED" },
  } as unknown as Doc["versions"][number]);
  const off = source("regular");
  off.versions[0].version.profile = { document_profile: "local-review-pdf-v1" };
  const { useFiles } = open([
    source(),
    source("foreign", "scope-B"),
    pending,
    off,
  ]);
  choose("same.pdf");
  fireEvent.click(
    await screen.findByRole("checkbox", { name: /PDF 原页研究/ }),
  );
  return useFiles;
}

it.each([true, false])(
  "requires a positive choice to link even a same-name PDF, with update capability %s",
  async (enabled) => {
    await pageFile(enabled);
    const chooser = screen.queryByRole("combobox", {
      name: "修订哪份资料",
    }) as HTMLSelectElement | null;
    if (enabled) {
      expect(chooser?.value).toBe("");
      expect(Array.from(chooser!.options, (o) => o.value)).toEqual([
        "",
        "base",
        "waiting",
      ]);
      expect(chooser?.options[2].disabled).toBe(true);
    } else expect(chooser).toBeNull();
    fireEvent.click(btn("确认添加 1 份"));
    const req = mock.post.mock.calls[0][1];
    expect(req.params.query).not.toHaveProperty("document_id");
    expect(req.params.query).not.toHaveProperty("revision_of");
  },
);

it("freezes target and operation through a lost response, then resets on replacement", async () => {
  mock.post
    .mockRejectedValueOnce(new Error("disconnected"))
    .mockRejectedValueOnce(new Error("disconnected"));
  await pageFile();
  const selector = screen.getByLabelText("修订哪份资料") as HTMLSelectElement;
  fireEvent.change(selector, { target: { value: "base" } });
  expect(
    screen.getByRole("link", { name: "核对 v1 原件" }).getAttribute("href"),
  ).toBe("/v1/document-versions/base/content");
  fireEvent.click(btn("确认添加修订版"));
  fireEvent.click(
    await screen.findByRole("button", { name: "重试未完成的上传" }),
  );
  await screen.findByText("重试未完成的上传");
  expect(selector.disabled).toBe(true);
  expect(mock.post).toHaveBeenCalledTimes(2);
  const params = mock.post.mock.calls.map((call) => call[1].params);
  expect(params[0]).toEqual(params[1]);
  expect(params[0].query).toMatchObject({
    document_id: "report-base",
    revision_of: "base",
    ingestion_profile: "local-review-pdf-pages-v1",
  });
  choose("different.pdf");
  expect(screen.queryByLabelText("修订哪份资料")).toBeNull();
  fireEvent.click(
    await screen.findByRole("checkbox", { name: /PDF 原页研究/ }),
  );
  expect(
    (screen.getByLabelText("修订哪份资料") as HTMLSelectElement).value,
  ).toBe("");
});

it("does not open a returned version on a different document", async () => {
  const useFiles = await pageFile();
  mock.post.mockResolvedValueOnce({
    data: {
      version: {
        kb_id: "scope-A",
        document_id: "wrong",
        sequence: 2,
        id: "surprise",
      },
    },
    response: new Response("{}", { status: 202 }),
  });
  fireEvent.change(screen.getByLabelText("修订哪份资料"), {
    target: { value: "base" },
  });
  fireEvent.click(btn("确认添加修订版"));
  await screen.findByText("重试未完成的上传");
  expect(screen.queryByRole("button", { name: "打开修订版" })).toBeNull();
  expect(useFiles).not.toHaveBeenCalled();
});

function readyFiles() {
  return ["one", "two"].map((id) => {
    mock.post.mockResolvedValueOnce({
      data: { version: { id } },
      response: new Response("{}", { status: 202 }),
    });
    return {
      versions: [
        { version: { id, status: "READY" }, job: { status: "READY" } },
      ],
    } as unknown as Doc;
  });
}

it("opens only the chosen ready version after a local PDF page batch", async () => {
  allowPageMode();
  const { useFiles } = open(readyFiles());
  choose("first.pdf", "second.PDF");
  fireEvent.click(
    await screen.findByRole("checkbox", { name: /PDF 原页研究/ }),
  );
  expect(screen.queryByText(/总结或比较/)).toBeNull();
  fireEvent.click(btn("确认添加 2 份"));
  const next = await screen.findByRole("button", { name: "打开 second.PDF" });
  for (const [, req] of mock.post.mock.calls) {
    expect(req.params.query).toMatchObject({
      license: "local-review-only",
      ingestion_profile: "local-review-pdf-pages-v1",
    });
  }
  expect(mock.post).toHaveBeenCalledTimes(2);
  expect(screen.queryByText("使用已就绪的 2 份")).toBeNull();
  expect(useFiles).not.toHaveBeenCalled();
  fireEvent.click(next);
  expect(useFiles).toHaveBeenCalledWith(["two"]);
});
it("preserves multi-source use on the regular route after replacing a page batch", async () => {
  allowPageMode();
  const { useFiles } = open(readyFiles());
  choose("early.pdf");
  fireEvent.click(
    await screen.findByRole("checkbox", { name: /PDF 原页研究/ }),
  );
  choose("wrong.exe");
  expect(screen.queryByText(/总结或比较/)).toBeTruthy();
  choose("first.pdf", "second.pdf");
  fireEvent.click(btn("确认添加 2 份"));
  fireEvent.click(
    await screen.findByRole("button", { name: /使用已就绪的 2 份/ }),
  );
  expect(mock.post.mock.calls[0][1].params.query.ingestion_profile).toBe(
    "local-review-pdf-v1",
  );
  expect(useFiles).toHaveBeenCalledWith(["one", "two"], undefined);
});
it("does not send an earlier queue when the next choice is invalid", async () => {
  open();
  choose("old.pdf");
  expect(btn("确认添加 1 份")).toBeTruthy();
  choose("wrong.exe");
  expect(screen.getByRole("alert").textContent).toContain("PDF");
  expect(screen.queryByText("old.pdf")).toBeNull();
  choose("a.docx", "b.pdf", "c.docx", "d.pdf", "e.docx");
  expect(screen.getByRole("alert").textContent).toContain("最多选择");
  expect(screen.queryByText(/确认添加/)).toBeNull();
  expect(mock.post).not.toHaveBeenCalled();
});
it("sends only an explicitly confirmed batch, scoped to local review and locked while sending", async () => {
  const { close, useFiles } = open();
  const [f] = choose("local.docx", "other.pdf");
  const send = btn("确认添加 2 份");
  await waitFor(() => expect(send.disabled).toBe(false));
  expect(mock.post).not.toHaveBeenCalled();
  fireEvent.click(send);
  fireEvent.click(btn("正在添加…"));
  fireEvent.click(btn("关闭添加资料"));
  expect(mock.post).toHaveBeenCalledTimes(1);
  const [path, req] = mock.post.mock.calls[0];
  expect(path).toBe("/v1/knowledge-bases/{kb_id}/documents");
  expect(req.params.path.kb_id).toBe("scope-A");
  expect(req.params.query).toMatchObject({
    filename: "local.docx",
    license: "local-review-only",
    ingestion_profile: "docx-structure-v2",
  });
  expect(req.bodySerializer()).toBe(f);
  expect(close).not.toHaveBeenCalled();
  expect(useFiles).not.toHaveBeenCalled();
});
it("retries an uncertain file with its original idempotency key and exact bytes", async () => {
  mock.post.mockRejectedValueOnce(new Error("network"));
  open();
  const [f] = choose("policy.pdf");
  const send = btn("确认添加 1 份");
  await waitFor(() => expect(send.disabled).toBe(false));
  fireEvent.click(send);
  await screen.findByText("重试未完成的上传");
  fireEvent.click(btn("重试未完成的上传"));
  expect(mock.post).toHaveBeenCalledTimes(2);
  const calls = mock.post.mock.calls.map((x) => x[1]);
  expect(calls[0].params.header["idempotency-key"]).toBeTruthy();
  expect(calls[1].params).toEqual(calls[0].params);
  expect(calls[1].params.query.ingestion_profile).toBe("local-review-pdf-v1");
  expect(calls[1].bodySerializer()).toBe(f);
});
it("leaves exact wording and quantities unchanged when marking the two periods", () => {
  const sample = "第一期 12 人中有 7 位通过，占 58.3%。第二期在 8:30 截止。";
  const { container } = render(<Printed target="study" text={sample} />);
  expect(container.textContent).toEqual(sample);
  expect(
    [...container.querySelectorAll("mark")].map((m) => m.textContent),
  ).toEqual(["12 人", "7 位", "58.3%", "8:30"]);
});

it("does not select or upload examples with corrupted bytes", async () => {
  const defs = [1, 2].map((n) => ({
    filename: "example" + n + ".docx",
    source_sha256: String(n).repeat(64),
    content_base64: btoa("not the same file"),
  }));
  const get = vi.mocked(api.GET);
  get.mockImplementation(
    async (path) =>
      ({
        response: new Response("{}"),
        data:
          path === "/v1/reading-examples"
            ? defs
            : { word_ingestion_profile: "docx-structure-v2" },
      }) as never,
  );
  open();
  expect(
    get.mock.calls.filter((c) => c[0] === "/v1/reading-examples"),
  ).toHaveLength(0);
  fireEvent.click(btn("试读两份会议纪要"));
  expect((await screen.findByRole("alert")).textContent).toContain("核对示例");
  expect(screen.queryByText(/确认添加/)).toBeNull();
  expect(mock.post).not.toHaveBeenCalled();
  fireEvent.click(btn("改用自己的文件"));
  choose("user.docx");
  expect(btn("确认添加 1 份")).toBeTruthy();
});

it("preserves the preview intent on a retry and never sends an example as a conversation", async () => {
  const defs = [1, 2].map((n) => ({
    filename: "example" + n + ".docx",
    source_sha256: ("0" + n).repeat(32),
    content_base64: btoa(String.fromCharCode(n)),
  }));
  const get = vi.mocked(api.GET);
  get.mockImplementation(
    async (path) =>
      ({
        response: new Response("{}"),
        data:
          path === "/v1/reading-examples"
            ? defs
            : { word_ingestion_profile: "docx-structure-v2" },
      }) as never,
  );
  vi.stubGlobal("crypto", {
    subtle: {
      digest: async (_: string, data: Uint8Array) =>
        new Uint8Array(32).fill(data[0]).buffer,
    },
  });
  try {
    open();
    fireEvent.click(btn("试读两份会议纪要"));
    mock.post
      .mockRejectedValueOnce(new Error("disconnected"))
      .mockRejectedValueOnce(new Error("disconnected"));
    const send = await screen.findByRole("button", { name: "确认添加 2 份" });
    expect(mock.post).not.toHaveBeenCalled();
    fireEvent.click(send);
    await screen.findByText("重试未完成的上传");
    fireEvent.click(btn("重试未完成的上传"));
    expect(mock.post).toHaveBeenCalledTimes(3);
    for (const [path, request] of mock.post.mock.calls) {
      expect(path).toBe("/v1/knowledge-bases/{kb_id}/documents");
      expect(request.params.query.license).toBe("local-review-only");
    }
    expect(mock.post.mock.calls[0][1].params.header).toEqual(
      mock.post.mock.calls[2][1].params.header,
    );
  } finally {
    vi.unstubAllGlobals();
  }
});

it.each([
  ["notes.md", "markdown-lines-v1", "text/markdown"],
  ["notes.TXT", "text-lines-v1", "text/plain"],
])(
  "posts the unchanged %s file to its own local profile",
  async (file, profile, mime) => {
    open();
    const [f] = choose(file);
    const send = btn("确认添加 1 份");
    await waitFor(() => expect(send.disabled).toBe(false));
    expect(mock.post).not.toHaveBeenCalled();
    fireEvent.click(send);
    const [, req] = mock.post.mock.calls[0];
    expect(req.params.query).toMatchObject({
      license: "local-review-only",
      ingestion_profile: profile,
    });
    expect(req.bodySerializer()).toBe(f);
    expect(req.headers["Content-Type"]).toBe(mime);
  },
);
