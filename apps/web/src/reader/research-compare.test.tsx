// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { example } from "./evolution.fixture";
import { CompareSources } from "./research-compare";
import type { Entry, Topic } from "./research-data";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function selection(ordinal: number, version = "one"): Entry {
  const x: Entry = example().entries[0];
  x.id = version + "-" + ordinal;
  x.focus_label = "X1";
  const m = x.material;
  const q = m.originals[0];
  q.text = "Only in " + version + " at " + ordinal;
  Object.assign(q.ref, {
    section: "Scope " + ordinal,
    location: "¶" + ordinal,
    version_id: version,
    ordinal,
  });
  const g = m.groups[0];
  g.source.version_id = version;
  g.source.label = "shared title";
  return x;
}

function show(entries: Entry[], browse = true) {
  const props = {
    focus: vi.fn(),
    busy: false,
    mutate: vi.fn(),
    leave: () => true,
    browse,
  };
  const view = (entries: Entry[], topic_id = "x") => {
    const topic: Topic = { ...example(), entries, topic_id };
    return <CompareSources {...props} topic={topic} />;
  };
  const { rerender } = render(view(entries));
  return {
    ...props,
    rerender: (next: Entry[], id?: string) => rerender(view(next, id)),
  };
}

it("checks two native positions in one version without writing a claim or changing the bookmark", () => {
  const actions = show([selection(3), selection(55)]);
  const parts = screen.getAllByRole("button", { name: "原文与上下文" });
  expect(parts).toHaveLength(2);
  fireEvent.click(parts[1]);
  expect(actions.focus).toHaveBeenCalledWith({ pin_id: "one-55", label: "X1" });
  expect(screen.getByText("Scope 3")).toBeTruthy();
  fireEvent.click(screen.getByText("Only in one at 3"));
  expect(actions.focus).toHaveBeenLastCalledWith({
    pin_id: "one-3",
    label: "X1",
  });
  expect(actions.mutate).not.toHaveBeenCalled();
});

it("keeps the passage choice opt-in and never pairs the same version and ordinal with itself", () => {
  const other = selection(3);
  other.id = "second-reading";
  const a = show([selection(3), other]);
  expect(screen.queryByText("原文与上下文")).toBeNull();
  a.rerender([selection(3), { ...selection(23), focus_label: null }]);
  expect(screen.queryByText("原文与上下文")).toBeNull();
  cleanup();
  show([selection(3), selection(55)], false);
  expect(screen.queryByText("原文与上下文")).toBeNull();
});

it("does not merge versions with matching names, section, location and local label", () => {
  const first = selection(3),
    other = selection(3, "two");
  first.material.originals.unshift({
    text: "Associated limitation",
    ref: {
      ...first.material.originals[0].ref,
      label: "X0",
      ordinal: 2,
      location: "¶2",
    },
  });
  first.material.groups[0].labels.unshift("X0");
  const a = show([first, other]);
  fireEvent.click(screen.getByText("Only in two at 3"));
  expect(a.focus).toHaveBeenCalledWith({ pin_id: "two-3", label: "X1" });
  fireEvent.click(screen.getByText("按文档"));
  expect(screen.getByText("Associated limitation")).toBeTruthy();
  fireEvent.click(screen.getByText("按选段"));
  expect(screen.queryByText("Associated limitation")).toBeNull();
  expect(screen.getByText(/核对前提和例外/)).toBeTruthy();
  a.rerender([first, other, { ...selection(4), focus_label: null }]);
  expect(screen.getByText("Associated limitation")).toBeTruthy();
});

it("waits for an explicit pair, retains order, and forgets the comparison if the scope changes", () => {
  const scroll = vi.fn();
  const original = HTMLElement.prototype.scrollIntoView;
  HTMLElement.prototype.scrollIntoView = scroll;
  try {
    const entries = [selection(33), selection(2), selection(66)];
    const a = show(entries);
    expect(screen.queryByText("原文与上下文")).toBeNull();
    const pick = (n: number) => fireEvent.click(screen.getByText("¶" + n));
    pick(66);
    pick(66);
    pick(2);
    pick(33);
    const board = screen.getByRole("region", { name: "核对依据" });
    expect(document.activeElement).toBe(board);
    expect(
      within(board)
        .getAllByRole("region")
        .map((r) => r.getAttribute("aria-label")),
    ).toEqual(["¶2", "¶33"]);
    fireEvent.click(screen.getByText("重新选择"));
    pick(33);
    pick(66);
    a.rerender(entries, "different");
    expect(screen.queryByText("原文与上下文")).toBeNull();
    expect(a.mutate).not.toHaveBeenCalled();
  } finally {
    HTMLElement.prototype.scrollIntoView = original;
  }
});

it("preserves the exact fragment that opened the source and does not invent a common heading", () => {
  const a = selection(3),
    m = a.material;
  const q = m.originals[0];
  q.text = "Long ";
  const parent = "word/document.xml:/document/body/p[3]#representation";
  q.ref.block_id = parent + "[0:5]";
  m.originals.push(
    {
      text: "title",
      ref: { ...q.ref, label: "X2", ordinal: 4, block_id: parent + "[5:10]" },
    },
    {
      text: "elsewhere",
      ref: {
        ...q.ref,
        section: "Foreign",
        label: "X3",
        ordinal: 5,
        location: "¶4",
        block_id: "else",
      },
    },
  );
  m.groups[0].labels.push("X2", "X3");
  const actions = show([a, selection(99)]);
  expect(screen.queryByText("Scope 3")).toBeNull();
  expect(screen.queryByText("Foreign")).toBeNull();
  expect(screen.getByText("title").parentElement?.textContent).toBe(
    "Long title",
  );
  fireEvent.click(screen.getByText("title"));
  expect(actions.focus).toHaveBeenCalledWith({ pin_id: a.id, label: "X2" });
});
