// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useState } from "react";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { FindInReading, type FindStart } from "./find";
import { Submissions } from "./submissions";
import type { Result } from "./service";

vi.mock("./proposal-browser", () => ({ ProposalBrowser: () => null }));
vi.mock("./use-list-only", () => ({ useListOnly: () => false }));
// Exercise the real query function and the version/turn identity on the wire.
const post = vi.hoisted(() =>
  vi.fn<(path: string, options: { body: unknown }) => Promise<unknown>>(),
);
vi.mock("../api", async (actual) => ({
  ...(await actual<typeof import("../api")>()),
  api: { POST: post },
}));

function reading() {
  const source = {
    version_id: "vC",
    identity: "E4",
    matched: 0,
    label: "公园管理处",
  };
  return {
    reading: {
      id: "past",
      kb_id: "here",
      request: {
        question: "园区开放时间有什么建议？",
        version_ids: ["vA", "vB", "vC"],
      },
      documents: [
        {
          source: {
            version_id: "vB",
            identity: "E2",
            matched: 1,
            label: "自治会",
          },
          points: [],
        },
        { source, points: [] },
      ],
      focus: {
        target: "submissions",
        topic: "开放",
        terms: [],
        aspects: [],
        facets: [{ name: "开放", alternatives: ["开放", "open"] }],
      },
      references: [
        { label: "E4", version_id: "vC" },
        { label: "E2", version_id: "vB" },
      ],
      claims: [{ text: "公园管理处 · 尚无建议", labels: ["E4"], quotes: [] }],
    },
    excerpts: [],
  } as unknown as Result;
}

function Compare({ result }: { result: Result }) {
  const [start, inspect] = useState<FindStart>();
  return (
    <>
      <Submissions
        result={result}
        show={vi.fn()}
        expanded={false}
        inspect={inspect}
      />
      {start && (
        <FindInReading
          b={result.reading}
          start={start}
          close={() => inspect(undefined)}
        />
      )}
    </>
  );
}
function show(result: Result) {
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <Compare result={result} />
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  post.mockResolvedValue({
    response: { ok: true },
    data: { total: 0, matched: 0, blocks: 7, gaps: 0, hits: [] },
  });
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});
afterEach(cleanup);
it("uses the actual issuer, not the column position, and never widens a check on its own", async () => {
  const r = reading();
  const snapshot = JSON.stringify(r);
  show(r);
  expect(post).not.toHaveBeenCalled();
  const action = screen.getByRole("button", {
    name: /在原文查「开放」 · 公园管理处/,
  });
  action.focus();
  fireEvent.click(action);
  await screen.findByText("可读文字中没有匹配");
  expect(post).toHaveBeenCalledWith(
    "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/find",
    expect.objectContaining({
      params: { path: { kb_id: r.reading.kb_id, turn_id: r.reading.id } },
      body: expect.objectContaining({ version_id: "vC", query: "开放", offset: 0 }),
      signal: expect.anything(),
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "open" }));
  await waitFor(() => expect(post).toHaveBeenCalledTimes(2));
  expect(post.mock.calls[1][1].body).toMatchObject({
    version_id: "vC",
    query: "open",
  });
  fireEvent.change(screen.getByLabelText("查找文件范围"), {
    target: { value: "" },
  });
  expect(screen.queryByRole("group", { name: /本轮检索词/ })).toBeNull();
  expect(post).toHaveBeenCalledTimes(2);
  const field = screen.getByLabelText("原文关键词");
  fireEvent.keyDown(field, { key: "Escape", isComposing: true });
  expect(screen.getByRole("dialog")).toBeTruthy();
  fireEvent.keyDown(field, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.activeElement).toBe(action);
  expect(JSON.stringify(r)).toBe(snapshot);
});

it("lets the reader choose an individual original spelling before a multi-condition lookup", async () => {
  const r = reading();
  r.reading.focus.facets!.push({
    name: "周末",
    alternatives: ["周末", "weekend"],
  });
  show(r);
  fireEvent.click(screen.getByRole("button", { name: /逐词核对原文/ }));
  expect(post).not.toHaveBeenCalled();
  expect(screen.getByText("在「公园管理处」里查找")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "weekend" }));
  await screen.findByText("可读文字中没有匹配");
  expect(post).toHaveBeenCalledTimes(1);
  expect(post.mock.calls[0][1].body).toMatchObject({
    version_id: "vC",
    query: "weekend",
  });
});

it.each(["other", "matched", "extra", "quoted", "empty"])(
  "requires an unambiguous byline with no recommendation (%s)",
  (mode) => {
    const r = reading();
    const b = r.reading;
    if (mode === "other") b.references[0].version_id = "vB";
    if (mode === "matched") b.documents[1].source.matched = 1;
    if (mode === "extra") b.claims[0].labels.push("E5");
    if (mode === "quoted") b.claims[0].quotes.push("E4");
    if (mode === "empty") b.focus.facets = [];
    show(r);
    expect(
      screen.queryByRole("button", { name: /在原文查|逐词核对原文/ }),
    ).toBeNull();
    expect(post).not.toHaveBeenCalled();
  },
);

it("does not broaden a multi-condition check on source changes or typed queries", async () => {
  const r = reading();
  r.reading.focus.facets!.push({
    name: "周末",
    alternatives: ["周末", "weekend"],
  });
  show(r);
  fireEvent.click(screen.getByRole("button", { name: /逐词核对原文/ }));
  const group = screen.getByRole("button", { name: "同段查全部条件" });
  expect(post).not.toHaveBeenCalled();
  fireEvent.click(group);
  await screen.findByText("没有找到同时包含全部条件的段落");
  expect(post.mock.calls[0][1].body).toEqual({
    version_id: "vC",
    all_facets: true,
    offset: 0,
    not_excerpted: false,
  });
  expect(group.getAttribute("aria-pressed")).toEqual("true");
  fireEvent.click(screen.getByRole("button", { name: "weekend" }));
  await screen.findByText("可读文字中没有匹配");
  expect(post.mock.calls[1][1].body).toMatchObject({
    version_id: "vC",
    query: "weekend",
  });
  expect(group.getAttribute("aria-pressed")).toEqual("false");
  fireEvent.click(group);
  await screen.findByText("没有找到同时包含全部条件的段落");
  fireEvent.change(screen.getByLabelText("原文关键词"), {
    target: { value: "假日" },
  });
  expect(group.getAttribute("aria-pressed")).toEqual("false");
  fireEvent.click(screen.getByRole("button", { name: "查找" }));
  await screen.findByText("可读文字中没有匹配");
  expect(post.mock.calls[3][1].body).toMatchObject({
    version_id: "vC",
    query: "假日",
  });
  fireEvent.click(group);
  await screen.findByText("没有找到同时包含全部条件的段落");
  fireEvent.change(screen.getByLabelText("查找文件范围"), {
    target: { value: "vB" },
  });
  expect(screen.queryByRole("button", { name: "同段查全部条件" })).toBeNull();
  expect(post).toHaveBeenCalledTimes(5);
});

it("binds each additional quote to the correct paragraph under its signer", () => {
  const result = reading();
  const b = result.reading;
  b.revision = "signed-brief-2";
  b.documents[0].source.matched = 4;
  for (const [label, text, n] of [
    ["E7", "建议：先做现场登记。", 8],
    ["E8", "建议：仅周末延长一小时。", 11],
  ] as const) {
    const unit: (typeof b.documents)[number]["points"][number] = {
      labels: [label],
      continuation: [],
      category: "proposal",
      summary: "提议",
      qualifications: [],
      topics: [],
      matches: [],
    };
    b.references.push({
      label,
      version_id: "vB",
      location: "正文 ¶" + n,
    } as typeof b.references[number]);
    result.excerpts.push({ label, text });
    b.documents[0].points.push(unit);
    b.claims.push({ ...b.claims[0], text: "自治会 · 提议", labels: ["E2", label], quotes: [label] });
  }
  show(result);
  expect(screen.getByText("展示 2 处 · 匹配 4 处")).toBeTruthy();
  for (const item of result.excerpts) {
    const row = screen.getByText(item.text).closest(".rd-recommend");
    expect(row?.querySelector("button")?.dataset.ref).toEqual(item.label);
    expect(row?.parentElement?.closest(".rd-author")?.querySelector("header")?.textContent).toContain("E2");
  }
  expect(post).not.toHaveBeenCalled();
});
