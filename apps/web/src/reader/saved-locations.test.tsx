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
import { SavedLocations } from "./saved-locations";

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
