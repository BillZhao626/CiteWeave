// @vitest-environment jsdom
import { afterEach, beforeEach, it, expect, vi } from "vitest";
import {
  render,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { PastButton } from "./past-questions";
import { literalRange, pastQuestions } from "./service";

const post = vi.hoisted(() => vi.fn());
vi.mock("../api", async (actual) => ({
  ...(await actual<typeof import("../api")>()),
  api: { POST: post },
}));
beforeEach(() => {
  post.mockReset();
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});
afterEach(cleanup);
function show() {
  render(
    <MemoryRouter>
      <PastButton kb="library" turn="current" thread="book" />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole("button", { name: "搜索提问" }));
  const el = screen.getByRole("textbox", { name: "过去问过的内容" });
  expect(document.activeElement).toBe(el);
  return el;
}
const term = "3D";
function ask(el: HTMLElement, q = term) {
  fireEvent.change(el, { target: { value: q } });
  fireEvent.click(screen.getByRole("button", { name: "搜索" }));
}
const sample = {
  id: "first",
  thread_id: "book",
  created_at: "2026-01-08T00:00:01Z",
  question: "怎么使用 3 D 打印？",
  previous: "这个学期哪些社团开放？",
  sources: ["课程 · v1"],
};
const payload = {
  kb_id: "library",
  before: null,
  items: [sample],
  more: false,
};
const response = (data: unknown) => ({ data, response: new Response() });
it("preserves literal identifiers, punctuation, line breaks and original offsets", () => {
  expect(literalRange("😀3　d detail", term)).toEqual([2, 5]);
  expect(literalRange("p\n\t2\u00a0D", "p 2d")).toEqual([0, 6]);
  expect(literalRange("500+ ABC", "%_")).toBeNull();
  expect(literalRange("率 %_ / 100", "%_")).toEqual([2, 4]);
  expect(literalRange("很多内容", " \n")).toBeNull();
});
it("opens the exact turn in its own tab and keeps the parent next to the match", async () => {
  post.mockResolvedValueOnce(response(payload));
  const el = show();
  expect(post).not.toHaveBeenCalled();
  ask(el);
  const a = await screen.findByRole("link");
  expect(a.getAttribute("href")).toBe("/kb/library?ask=read&reading=first");
  expect(a.getAttribute("target")).toBe("_blank");
  expect(a.textContent).toContain(sample.previous);
  expect(within(a).getByText("3 D").tagName).toBe("MARK");
  expect(post.mock.calls[0][1].body).toEqual({ text: term, before: null });
  expect(post).toHaveBeenCalledTimes(1);
});
it("keeps one page at a time, blocks missing sources and resets on a new search", async () => {
  post
    .mockResolvedValueOnce(response({ ...payload, more: true }))
    .mockResolvedValueOnce(
      response({
        ...payload,
        before: "first",
        items: [{ ...sample, id: "old", sources: null }],
      }),
    )
    .mockResolvedValueOnce(response({ ...payload, items: [] }));
  const el = show();
  ask(el);
  fireEvent.click(await screen.findByRole("button", { name: "下一页" }));
  await screen.findByText(/原件暂不可用/);
  expect(screen.queryByRole("link")).toBeNull();
  expect(post.mock.calls[1][1].body.before).toBe("first");
  ask(el, "水彩");
  await screen.findByText(/没有匹配/);
  expect(post.mock.calls[2][1].body.before).toBeNull();
});
it("never reuses a reply after editing or closing the dialog", async () => {
  let late!: (r: unknown) => void;
  post.mockImplementationOnce(
    () =>
      new Promise((r) => {
        late = r;
      }),
  );
  const el = show();
  ask(el);
  fireEvent.change(el, { target: { value: "新内容" } });
  expect(post.mock.calls[0][1].signal.aborted).toBe(true);
  late(response(payload));
  await waitFor(() => expect(screen.queryByRole("link")).toBeNull());
  fireEvent.click(screen.getByRole("button", { name: "关闭提问搜索" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});
it.each([
  { ...payload, kb_id: "elsewhere" },
  { ...payload, before: "first" },
  { ...payload, items: [], more: true },
  { ...payload, items: [sample, sample] },
  { ...payload, items: [{ ...sample, question: "没有命中" }] },
])("rejects a substituted reply", async (data) => {
  post.mockResolvedValueOnce(response(data));
  await expect(
    pastQuestions("library", term, null, new AbortController().signal),
  ).rejects.toThrow("reading_identity_invalid");
});

it("reopens an unresolved clarification with no selected sources", async () => {
  post.mockResolvedValueOnce(
    response({ ...payload, items: [{ ...sample, sources: [] }] }),
  );
  ask(show());
  const link = await screen.findByRole("link");
  expect(link.textContent).toContain("需要澄清");
  expect(link.textContent).not.toContain("原件暂不可用");
});

it("keeps separate links to repeated replies and never folds an active thread", async () => {
  const older = {
    ...sample,
    thread_id: "old",
    id: "second",
    repeated_display: true,
  };
  post.mockResolvedValueOnce(
    response({
      ...payload,
      items: [
        sample,
        older,
        { ...sample, id: "third", repeated_display: true },
      ],
    }),
  );
  ask(show());
  const toggle = await screen.findByText("同一问答还有 1 条记录");
  const hidden = toggle.parentElement!;
  expect(hidden.querySelectorAll("a")).toHaveLength(1);
  expect(hidden.querySelector("a")?.getAttribute("href")).toContain(
    "reading=second",
  );
  expect(
    screen
      .getByText("同一问答还有 1 条记录")
      .closest("dialog")
      ?.querySelectorAll("a"),
  ).toHaveLength(3);
  const modal = screen.getByRole("dialog");
  fireEvent(modal, new Event("cancel"));
  expect(document.activeElement?.getAttribute("aria-label")).toBe("搜索提问");
});
