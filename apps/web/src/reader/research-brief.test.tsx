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

const originD = { pin_id: "d", slot: "shared" };
const condition = { pin_id: "none", slot: "shared" };
function associated(): Topic {
  const data = topic();
  const ref = data.findings!.find((x) => x.origin.pin_id === originD.pin_id)!;
  ref.relates = [condition];
  return data;
}
it("follows an explicit link to its original even if the other interpretation is held", () => {
  const actions = show(associated());
  expect(screen.getByText(/涉及 2 个原文版本/)).toBeTruthy();
  const pick = screen.getByRole("button", { name: /^对照依据 .*none\.docx/ });
  fireEvent.click(pick);
  expect(pick.getAttribute("aria-pressed")).toBe("true");
  expect(screen.queryByText("Maybe")).toBeNull();
  expect(screen.getByText(/关联处的个人判断暂未列入/)).toBeTruthy();
  for (const pin_id of ["none", "d"]) {
    fireEvent.click(screen.getByText("only version-" + pin_id));
    expect(actions.focus).toHaveBeenLastCalledWith({ pin_id, label: "X1" });
  }
  expect(actions.mark).not.toHaveBeenCalled();
  fireEvent.click(pick);
  expect(screen.queryByText("only version-none")).toBeNull();
});
it("moves focus inside the chosen passage without following the same label on the other side", () => {
  const data = associated();
  for (const id of ["none", "d"]) {
    const m = data.entries.find((e) => e.id === id)!.material;
    m.originals.push({
      ...m.originals[0],
      text: "second " + id,
      ref: {
        ...m.originals[0].ref,
        block_id: "next",
        label: "X2",
        ordinal: 2,
        location: "2",
      },
    });
    m.groups[0].labels.push("X2");
  }
  const actions = show(data);
  fireEvent.click(
    screen.getByRole("button", { name: /^对照依据 .*none\.docx/ }),
  );
  const jump = screen.getByLabelText("关联原文内跳至段落");
  fireEvent.change(jump, { target: { value: "X2" } });
  const sentence = screen.getByText("second none").closest("button")!;
  expect(document.activeElement).toBe(sentence);
  expect(actions.focus).not.toHaveBeenCalled();
  fireEvent.click(sentence);
  expect(actions.focus).toHaveBeenCalledExactlyOnceWith({
    pin_id: "none",
    label: "X2",
  });
  expect(actions.examine).not.toHaveBeenCalled();
  expect(actions.mark).not.toHaveBeenCalled();
});
it("does not walk backwards, invent transitive support, or count another slot twice", () => {
  const data = associated();
  const m = data.entries.find((e) => e.id === "d")!.material;
  m.groups.push({ ...m.groups[0], key: "second" });
  const d = data.findings!.find((x) => x.origin.pin_id === originD.pin_id)!;
  d.relates.push({ pin_id: "d", slot: "second" });
  const linked = data.findings!.find(
    (x) => x.origin.pin_id === condition.pin_id,
  )!;
  linked.relates = [a];
  const rev = data.findings!.find((x) => x.origin.pin_id === "a")!;
  rev.relates.push(originD);
  show(data);
  expect(screen.getByText(/涉及 2 个原文版本/)).toBeTruthy();
  const links = screen
    .getByRole("group", { name: "和我关联的原文对照" })
    .querySelectorAll("button");
  expect(links).toHaveLength(2);
  expect(links[0].textContent).toContain("none.docx");
  expect(links[1].textContent).toContain("d.docx");
  fireEvent.click(links[0]);
  expect(screen.queryByText("only version-a")).toBeNull();
  fireEvent.click(links[1]);
  expect(screen.queryByText("only version-none")).toBeNull();
  expect(screen.getAllByText("only version-d")).toHaveLength(2);
});
it.each([
  { label: "missing", items: [{ ...condition, slot: "unknown" }] },
  { label: "self", items: [originD] },
  { label: "repeated", items: [condition, condition] },
])(
  "withholds a broken $label relation rather than silently omitting it",
  ({ items }) => {
    const data = associated();
    data.findings!.find((x) => x.origin.pin_id === "d")!.relates = items;
    show(data);
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.queryByText("Decision pending")).toBeNull();
  },
);
it("withholds a claim on a changed linked version even when the primary is unchanged", () => {
  const data = associated();
  const other = data.entries.find((e) => e.id === "none")!;
  other.updates = [
    { version_id: "version-none", latest_sequence: 2, sequence: 1 },
  ];
  for (const item of data.brief!.items) {
    if (item.origin.pin_id === "none") item.hold = "version";
    if (item.origin.pin_id === "d") item.hold = "related";
  }
  show(data);
  expect(screen.queryByText("Decision pending")).toBeNull();
  expect(screen.queryByText(/涉及 [12] 个原文版本/)).toBeNull();
  expect(screen.getAllByText(/关联原文有新版/).length).toBeGreaterThan(0);
});
