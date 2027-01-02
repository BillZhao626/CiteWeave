// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Topic } from "./research-data";
import { SavedLocations, SavedPages } from "./saved-locations";
import type { MarkedPage } from "./pdf-strips";

afterEach(cleanup);

function list(
  live: string[],
  basis?: string[],
  changed = true,
  compact = true,
) {
  const open = vi.fn();
  const topic = {
    changed,
    entries: live.map((id) => ({ id })),
    note: basis && { basis },
  } as unknown as Topic;
  render(
    <SavedLocations topic={topic} compact={compact}>
      {({ id }) => (
        <button key={id} onClick={() => open(id)}>
          Open {id}
        </button>
      )}
    </SavedLocations>,
  );
  return open;
}

it("keeps the saved set separate from later additions even for the same physical spot", () => {
  const open = list(["old", "second", "again"], ["old", "second"]);
  const kept = within(
    screen.getByRole("group", { name: "保存判断时收录 2 条" }),
  );
  const extra = within(screen.getByRole("group", { name: "后来加入 1 条" }));
  expect(kept.getAllByRole("button")).toHaveLength(2);
  expect(kept.queryByText("Open again")).toBeNull();
  fireEvent.click(extra.getByRole("button", { name: "Open again" }));
  expect(open).toHaveBeenCalledWith("again");
});

it("counts missing records without materializing a removed pin", () => {
  list(["left", "new"], ["left", "removed"], true, false);
  const kept = screen.getByRole("group", {
    name: "保存判断时收录 2 条，其中 1 条已移除",
  });
  expect(within(kept).getByRole("button").textContent).toBe("Open left");
  expect(screen.queryByText(/removed/)).toBeNull();
  expect(screen.getAllByRole("button")).toHaveLength(2);
});

it("preserves an empty original group after a remove and re-add", () => {
  list(["new"], ["old"]);
  const kept = screen.getByRole("group", {
    name: "保存判断时收录 1 条，其中 1 条已移除",
  });
  expect(within(kept).queryAllByRole("button")).toHaveLength(0);
  expect(screen.getByRole("button").textContent).toBe("Open new");
});

it("does not backdate fixed pages or count gaps retired before the note", () => {
  list(["a", "b", "d", "e"], ["a", "b", "d"]);
  const latest = screen.getByRole("group", { name: "后来加入 1 条" });
  expect(within(latest).getByRole("button").textContent).toBe("Open e");
  expect(screen.queryByText(/已移除/)).toBeNull();
});
it("retains the old navigation on unmodified records and comparisons with unchanged membership", () => {
  for (const changed of [false, true]) {
    list(["a", "b"], ["a", "b"], changed);
    expect(screen.queryAllByRole("group")).toHaveLength(0);
    expect(
      screen.getByRole("navigation", { name: "按问题回看标记" }).className,
    ).toBe("pc-locations");
    cleanup();
  }
});
it("falls back to the live list when membership is missing or malformed", () => {
  for (const basis of [
    undefined,
    [],
    [""],
    ["a", "a"],
    Array.from({ length: 25 }, (_, i) => String(i)),
  ]) {
    list(["a", "b"], basis);
    expect(screen.getAllByRole("button")).toHaveLength(2);
    expect(screen.queryAllByRole("group")).toHaveLength(0);
    cleanup();
  }
});

function shortcuts(basis?: string[], selected?: string, guide = true) {
  const topic = {
    note: { text: "A = 12 · 【D】 · see Z", basis },
    page_navigation: guide ? {} : undefined,
  } as unknown as Topic;
  const open = vi.fn();
  function mark(badge: string, sequence: number, ...pins: string[]) {
    return {
      badge,
      entries: pins.map((id) => ({ id })),
      source: { filename: "data.pdf", sequence },
      area: { page: 7 },
    } as unknown as MarkedPage;
  }
  const marks = [
    mark("A", 3, "later", "old", "other"),
    mark("D", 4, "newer"),
    mark("AB", 3, "return"),
  ];
  render(<SavedPages {...{ topic, marks, selected, open }} />);
  return open;
}

it("selects the retained pin at a shared spot, with original edition and page", () => {
  const open = shortcuts(["old", "return", "gone"], "later");
  const group = screen.getByRole("group", { name: "保存判断时收录的原页" });
  const list = within(group);
  expect(list.getAllByRole("button").map((b) => b.textContent)).toEqual([
    "A",
    "AB",
  ]);
  expect(list.queryByRole("button", { pressed: true })).toBeNull();
  fireEvent.click(
    list.getByRole("button", { name: "查看原页 A · data.pdf · 第 7 页 · v3" }),
  );
  fireEvent.click(list.getByText("AB"));
  expect(open.mock.calls).toEqual([["old"], ["return"]]);
});

it("keeps an already selected occurrence and distinguishes a newer edition", () => {
  const open = shortcuts(["newer", "old", "other"], "other");
  fireEvent.click(screen.getByRole("button", { pressed: true }));
  fireEvent.click(screen.getByRole("button", { name: /D .*v4$/ }));
  expect(open.mock.calls).toEqual([["other"], ["newer"]]);
});

it("counts removed pins separately from the number of live rectangles", () => {
  const open = vi.fn();
  const source = { filename: "revision.pdf", sequence: 3 };
  const entries = [{ id: "first" }, { id: "second" }];
  const topic = {
    changed: true,
    page_navigation: {},
    entries,
    note: { basis: ["first", "second", "gone"], text: "【X】" },
  } as unknown as Topic;
  const marks = [
    { badge: "A", source, area: { page: 2 }, entries },
  ] as unknown as MarkedPage[];
  const { rerender } = render(<SavedPages {...{ topic, marks, open }} />);
  expect(screen.getByText("原有标记中有 1 条已移除")).toBeTruthy();
  expect(screen.getAllByRole("button")).toHaveLength(1);
  rerender(
    <SavedPages
      topic={{ ...topic, note: { ...topic.note!, basis: ["gone", "old"] } }}
      marks={marks}
      open={open}
    />,
  );
  expect(screen.getByText("原有标记中有 2 条已移除")).toBeTruthy();
  expect(screen.queryAllByRole("button")).toHaveLength(0);
});

it("does not derive old links from text, removed pins, or invalid sets", () => {
  for (const ids of [
    undefined,
    [],
    ["gone"],
    ["old", "old"],
    ["old", ""],
    Array(25).fill("old"),
  ]) {
    shortcuts(ids);
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    cleanup();
  }
  shortcuts(["old", "return"], "old", false);
  expect(screen.queryAllByRole("button")).toHaveLength(0);
});
