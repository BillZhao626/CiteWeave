import { describe, it, expect } from "vitest";
import {
  paragraph,
  tableReading,
  type Entry,
  type Group,
  type Quote,
} from "./research-data";
function piece(n: number, start: number, end: number, t: string): Quote {
  return {
    ref: {
      ordinal: n,
      version_id: "version",
      block_id: "p1#representation[" + start + ":" + end + "]",
      location: "page1",
      cell: null,
      label: "P" + n,
      evidence_ids: ["id"],
      text_sha256: "a".repeat(64),
      section: "",
    },
    text: t,
  };
}
describe("source-led research notes", () => {
  const a = piece(1, 0, 3, "𠀀左中"),
    b = piece(2, 3, 4, "右");
  it("reads adjacent verified representation offsets as code points", () => {
    expect(paragraph([a, b])).toBe("𠀀左中右");
  });
  it("never silently joins a hole, order change, other version, table or parent", () => {
    const wrong = [
      { ordinal: 1 },
      { version_id: "other" },
      { location: "page2" },
      { cell: { frame: "table", row: 1, column: 3 } },
      { block_id: "other#representation[3:4]" },
      { block_id: "p1#representation[4:5]" },
    ];
    for (const diff of wrong)
      expect(
        paragraph([a, { ...b, ref: { ...b.ref, ...diff } }]),
      ).toBeUndefined();
    expect(paragraph([b])).toBeUndefined();
    expect(paragraph([a, { ...b, text: "long" }])).toBeUndefined();
  });
  const grid = {
    cells: [
      [null, "P1", "P2"],
      ["P3", "P4", "P5"],
      ["P6", "P7", "P8"],
    ],
  } as Group;
  const entry = {
    material: {
      originals: [
        "one",
        "two",
        "process",
        "15nm",
        "15 nm",
        "cost",
        "3",
        "9",
      ].map((s, i) => piece(i + 1, 0, s.length, s)),
    },
    roles: [
      { label: "P3", kind: "condition" },
      { label: "P6", kind: "metric" },
    ],
  } as Entry;
  it("keeps differences literal and conditions separate from measurements", () => {
    const view = tableReading(entry, grid);
    expect(view.warning).toContain("process");
    expect(view.warning).not.toContain("cost");
    expect(view.metrics[0].name).toBe("cost");
    expect(tableReading({ ...entry, roles: [] }, grid).warning).toContain(
      "无法判断优劣",
    );
  });
  it("equal text does not prove equal experimental methods", () => {
    expect(
      tableReading(entry, {
        ...grid,
        cells: [grid.cells[0], ["P3", "P4", "P4"]],
      }).warning,
    ).toContain("仍需核实");
  });
});
