// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { a, b, example, note } from "./evolution.fixture";
import { ResearchBrief } from "./research-brief";
import type { Topic } from "./research-data";
afterEach(cleanup);

function topic(): Topic {
  const data = example();
  const last = { pin_id: "d", slot: "shared" },
    unsure = { pin_id: "none", slot: "shared" };
  return {
    ...data,
    note: {
      basis: ["d"],
      checked: true,
      text: "Outdated overview",
      comparison_hash: "0".repeat(64),
    },
    findings: [
      ...data.findings,
      { ...note(unsure), text: "Maybe", checked: false },
      { ...note(last), role: "open", text: "Decision pending" },
    ],
    brief: {
      marked_at: "2026-01-01T01:00:00Z",
      marked_here: false,
      removed: 1,
      sources_added: 0,
      sources_removed: 0,
      basis_changed: 0,
      items: [
        { origin: a, change: null, hold: "related" },
        { origin: b, change: null, hold: "version" },
        { origin: last, change: "added", hold: null },
        { origin: unsure, change: "edited", hold: "unchecked" },
      ],
    },
  };
}
function show(data: Topic) {
  const actions = {
    focus: vi.fn(),
    mark: vi.fn(),
    refresh: vi.fn(),
    examine: vi.fn(),
    busy: false,
  };
  render(<ResearchBrief topic={data} {...actions} />);
  return actions;
}
it("keeps an open question separate from review flags, a checked overview and a newer source", () => {
  const actions = show(topic());
  expect(screen.getByText("待确认")).toBeTruthy();
  expect(screen.getByText("Decision pending")).toBeTruthy();
  for (const text of ["Maybe", "Outdated overview", "interpretation"])
    expect(screen.queryByText(text)).toBeNull();
  fireEvent.click(screen.getByText(/关联原文有新版/));
  expect(actions.examine).toHaveBeenCalledWith(a);
  fireEvent.click(screen.getByText(/尚未核对/));
  expect(actions.examine).toHaveBeenLastCalledWith({
    pin_id: "none",
    slot: "shared",
  });
  fireEvent.click(screen.getByText("记下本次进度"));
  expect(actions.mark).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByText("d.docx"));
  fireEvent.click(screen.getByText("only version-d"));
  expect(actions.focus).toHaveBeenCalledWith({ pin_id: "d", label: "X1" });
});
it("a newer source must also suppress the linked finding when a status is missing or inconsistent", () => {
  const broken = topic();
  broken.brief!.items[0].hold = null;
  const actions = show(broken);
  expect(screen.getByRole("alert")).toBeTruthy();
  expect(screen.queryByText("interpretation")).toBeNull();
  expect(screen.queryByText("记下本次进度")).toBeNull();
  fireEvent.click(screen.getByText("重新读取"));
  expect(actions.refresh).toHaveBeenCalledOnce();
});
it("the change filter is optional and cannot hide a review warning", () => {
  const data = topic();
  const last = data.findings![2];
  last.checked = true;
  data.brief!.items[3].hold = null;
  data.brief!.items[3].change = null;
  show(data);
  expect(screen.getByText("Maybe")).toBeTruthy();
  fireEvent.click(screen.getByText("只看变动 1"));
  expect(screen.queryByText("Maybe")).toBeNull();
  expect(screen.getByText("Decision pending")).toBeTruthy();
  expect(screen.getByText(/关联原文有新版/)).toBeTruthy();
  fireEvent.click(screen.getByText("显示全部"));
  expect(screen.getByText("Maybe")).toBeTruthy();
});

it("reopens a table with a separate paragraph and routes to its own original", () => {
  const data = topic();
  const entry = data.entries.find((v) => v.id === "d")!;
  const m = entry.material,
    group = m.groups[0];
  group.role = "source_table";
  const texts = [
    "Table 8: Conditions",
    "Mode",
    "Input",
    "idle",
    "1.0 V",
    "🔎 See Table 8, supply only.",
  ];
  m.originals = texts.map((text, i) => ({
    text,
    ref: {
      ...m.originals[0].ref,
      label: "T" + i,
      ordinal: i,
      location: "block-" + i,
    },
  }));
  group.labels = m.originals.map((o) => o.ref.label);
  group.source_table = {
    number: 1,
    width: 2,
    caption: true,
    before: ["T0"],
    after: [],
    list_items: [],
    rows: [1, 3].map((n) =>
      [0, 1].map((c) => ({
        column: 1 + c,
        rowspan: 1,
        colspan: 1,
        labels: ["T" + (n + c)],
        held: false,
      })),
    ),
    discussion: {
      marker: "Table 8",
      status: "single",
      matches: 2,
      paragraphs: [{ labels: ["T5"], start: 6 }],
    },
  };
  const a = show(data);
  fireEvent.click(screen.getByText(/1 张表 · 1 段引文/));
  expect(screen.getByText("Table 8").tagName).toBe("MARK");
  expect(screen.getByText(/另有 1 段未列出/)).toBeTruthy();
  fireEvent.click(screen.getByText("Table 8"));
  expect(a.focus).toHaveBeenLastCalledWith({ pin_id: "d", label: "T5" });
  fireEvent.click(screen.getByText("1.0 V"));
  expect(a.focus).toHaveBeenLastCalledWith({ pin_id: "d", label: "T4" });
});
