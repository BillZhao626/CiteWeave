// @vitest-environment jsdom
import { afterEach, beforeEach, it, expect, vi } from "vitest";
import { render, cleanup, fireEvent, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ExcerptPicker } from "./evolution-search";
import { example } from "./evolution.fixture";
import type { Reading } from "./evolution-data";

const find = vi.hoisted(() => vi.fn());
vi.mock("./evolution-data", async (actual) => ({
  ...(await actual<typeof import("./evolution-data")>()),
  findParts: find,
}));

const topic = example();
const m = topic.entries[0].material;
const version = m.groups[0].source;
const query = "比较 12 和 36 的两组结果";
const reading = {
  id: m.reading_id,
  kb_id: m.kb_id,
  documents: [{ source: version }],
  request: { question: query },
} as Reading;
const originals = [3, 4].map((i) => ({
  text: "Run " + i + ". Rate at 12 and 36 dB.",
  ref: {
    ...m.originals[0].ref,
    location: "正文 ¶" + i,
    label: "X" + i,
    ordinal: i,
    block_id: "word/document.xml:/document/body/p[" + i + "]",
  },
}));
const span = { version_id: version.version_id, start: 3, end: 4 };
const material = {
  ...m,
  originals,
  groups: [{ ...m.groups[0], labels: ["X3", "X4"] }],
};
beforeEach(() => {
  find.mockReset().mockResolvedValue({
    version,
    request: { query, version_id: version.version_id },
    matched: 1,
    omitted: 0,
    paragraphs: 4,
    missing_literals: [],
    candidates: [{ material, span, terms: [], from_source: [] }],
  });
});
afterEach(cleanup);
async function open({
  allowFocus = true,
  title = " Run ",
  duplicate = false,
  busy = false,
} = {}) {
  const save = vi.fn();
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <ExcerptPicker
        reading={reading}
        initial
        allowFocus={allowFocus}
        title={title}
        topic={duplicate ? topic : undefined}
        busy={busy}
        save={save}
      />
    </QueryClientProvider>,
  );
  expect(screen.queryByRole("group", { name: /重开位置/ })).toBeNull();
  fireEvent.click(await screen.findByRole("button", { name: "看数字原句" }));
  return save;
}

it("collects only the chosen position while preserving the full group", async () => {
  const save = await open();
  const [first, second] = screen.getAllByRole("button", {
    name: /收录整组并定位/,
  });
  expect(first.getAttribute("aria-label")).toBe("收录整组并定位 正文 ¶3");
  expect(second.getAttribute("aria-label")).toBe("收录整组并定位 正文 ¶4");
  expect(save).not.toHaveBeenCalled();
  fireEvent.click(second);
  expect(save.mock.calls).toEqual([
    [
      {
        kind: "excerpt",
        reading_id: m.reading_id,
        kb_id: m.kb_id,
        slots: ["shared"],
        title: "Run",
        focus_label: "X4",
        evidence_digest: m.evidence_digest,
        span,
      },
    ],
  ]);
  expect(find).toHaveBeenCalledTimes(1);
});
it("can still collect the original whole group without a position", async () => {
  const save = await open();
  fireEvent.click(screen.getByRole("button", { name: "返回段首预览" }));
  expect(screen.queryByRole("group", { name: /重开位置/ })).toBeNull();
  fireEvent.click(screen.getByText("收录这一组"));
  const [change] = save.mock.calls[0];
  expect(change).not.toHaveProperty("focus_label");
  expect(change.span).toEqual(span);
  expect(find).toHaveBeenCalledTimes(1);
});
it("offers the view with no new write controls when focus is off", async () => {
  await open({ allowFocus: false });
  expect(screen.getByText("返回段首预览")).toBeTruthy();
  expect(screen.queryByRole("group", { name: /重开位置/ })).toBeNull();
});
it("removes positions immediately when the search changes", async () => {
  await open();
  expect(screen.getByRole("group", { name: /重开位置/ })).toBeTruthy();
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "different" },
  });
  expect(screen.queryByRole("group", { name: /重开位置/ })).toBeNull();
  expect(screen.queryByText("返回段首预览")).toBeNull();
});
it("does not re-collect the same entry", async () => {
  await open({ duplicate: true });
  expect(screen.queryByRole("group", { name: /重开位置/ })).toBeNull();
  expect(screen.getByText("已收录")).toBeTruthy();
});
it.each([{ title: "   " }, { busy: true }])(
  "keeps normal write safeguards for %j",
  async (opts) => {
    const save = await open(opts);
    for (const button of screen.getAllByRole("button", {
      name: /收录整组并定位/,
    })) {
      expect(button.hasAttribute("disabled")).toBe(true);
      fireEvent.click(button);
    }
    expect(save).not.toHaveBeenCalled();
  },
);
