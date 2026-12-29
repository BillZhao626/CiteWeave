import { describe, expect, it } from "vitest";
import type { Group } from "./research-data";
import { gridPositions } from "./source-grid";

function frame(): NonNullable<Group["source_table"]> {
  return {
    width: 3,
    number: 17,
    caption: true,
    before: ["T0"],
    after: ["T8"],
    list_items: ["T8"],
    rows: [
      [
        { column: 1, rowspan: 2, colspan: 1, labels: ["T1"], held: false },
        { column: 2, colspan: 2, rowspan: 1, labels: ["T2"], held: false },
      ],
      [
        {
          column: 2,
          colspan: 1,
          rowspan: 1,
          labels: ["T3", "T4"],
          held: false,
        },
        { column: 3, colspan: 1, rowspan: 1, labels: [], held: true },
      ],
      [
        { column: 1, rowspan: 1, colspan: 1, labels: [], held: false },
        { column: 2, colspan: 1, rowspan: 1, labels: ["T6"], held: false },
        { column: 3, colspan: 1, rowspan: 1, labels: ["T7"], held: false },
      ],
    ],
  };
}

describe("bindings for the physical grid and separately quoted context", () => {
  it("lists merged cells once in physical order, preserving blocked and empty positions", () => {
    expect(gridPositions(frame())).toEqual([
      "T0",
      "T1",
      "T2",
      "T3",
      "T4",
      "T6",
      "T7",
      "T8",
    ]);
  });
  it("rejects a missing position, unexpected overlap or off-grid span", () => {
    const tests = [frame(), frame(), frame(), frame(), frame()];
    tests[0].rows[2].shift();
    tests[1].rows[0][0].rowspan = 3;
    tests[2].rows[2][2].colspan = 2;
    tests[3].rows[0][0].rowspan = 1;
    tests[4].rows[1][0].column = 1;
    for (const t of tests) expect(() => gridPositions(t)).toThrow();
  });
  it("cannot turn a withheld value into a quote or reuse a neighbour as data", () => {
    const t = frame();
    t.rows[1][1].labels.push("T5");
    expect(() => gridPositions(t)).toThrow();
    const reused = frame();
    reused.before.push("T2");
    expect(() => gridPositions(reused)).toThrow();
    const bad = frame();
    bad.list_items.push("T1");
    expect(() => gridPositions(bad)).toThrow();
  });
});
