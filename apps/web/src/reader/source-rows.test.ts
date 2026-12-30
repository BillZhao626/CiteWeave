import { describe, expect, it } from "vitest";
import type { Material } from "./research-data";
import {
  figures,
  planRows,
  reviewRows,
  checkSupplement,
  tableLines,
  type Report,
} from "./source-rows";

function make(number: number, values: string[][]) {
  const originals: Material["originals"] = [];
  const rows = values.map((line, i) =>
    line.map((text, j) => {
      const label = "T" + (number * 100 + 10 * i + j);
      const row = i + 1,
        column = j + 1;
      originals.push({
        text,
        ref: {
          label,
          cell: { row, column },
          block_id:
            "word/document.xml:/document/body/tbl[" +
            number +
            "]/tr[" +
            row +
            "]/tc[" +
            column +
            "]/p[1]",
        },
      } as Material["originals"][number]);
      return { column, labels: [label], held: false, rowspan: 1, colspan: 1 };
    }),
  );
  return {
    originals,
    groups: [{ source_table: { number, rows, width: values[0].length } }],
  } as Material;
}
const base = () =>
  make(1, [
    ["Site", "Time (s)"],
    ["East", "8.30"],
    ["West", "7.25"],
  ]);
const report = (m: Material) =>
  ({
    question: "8.30 秒是哪组？",
    directory: { entries: [{ number: 1 }, { number: 2 }] },
    candidates: [{ material: m, choice: { number: 1 } }],
    row_hints: [{ number: 2, anchors: ["T110"] }],
  }) as Report;

describe("reading reported measurements", () => {
  it("keeps sign and displayed precision without treating digits inside decimals as separate values", () => {
    expect(figures("−3.10, -3.1, +3.100, -3.1, 1e-6")).toEqual([
      "−3.10",
      "-3.1",
      "+3.100",
      "1e-6",
    ]);
    expect(figures("2.4–3.9 dB")).toEqual(["2.4", "3.9"]);
    expect(figures("值 0.125")).not.toContain("125");
    expect(planRows({ ...report(base()), question: "8.3" })).toBeUndefined();
    expect(
      planRows({ ...report(base()), row_hints: undefined }),
    ).toBeUndefined();
  });
  it("does not read a part number as a measurement", () => {
    expect(figures("AX41G9 在第 12 位。A-8 9.1ms -8.4 1E-6 P(64, 7)")).toEqual([
      "12",
      "9.1",
      "-8.4",
      "1E-6",
      "64",
      "7",
    ]);
    expect(planRows({ ...report(base()), question: "RX8.30" })).toBeUndefined();
  });
  it("keeps the separate non-numeric second row with its own address", () => {
    const x = make(1, [
      ["Probe", "Rate"],
      ["[–]", "[MHz]"],
      ["Bench", "8.30"],
    ]);
    const actual = reviewRows(planRows(report(x))!, [])[0][0].cells[1];
    expect(actual.head?.text).toBe("Rate");
    expect(actual.value?.text).toBe("8.30");
    expect(actual.second?.ref.label).toBe("T111");
    expect(actual.second?.text).toBe("[MHz]");
    x.groups[0].source_table!.rows[1][0].held = true;
    expect(tableLines(x, [])[1].cells[1].second).toBeUndefined();
    expect(tableLines(base(), [])[1].cells[1].second).toBeUndefined();
  });
  it("separates a same-index reading in captions that do not repeat the requested identifier", () => {
    const observed = (number: number, heading: string) => {
      const x = make(number, [
        ["Sample", "Output"],
        ["East", "8.30"],
      ]);
      const caption = { ...x.originals[0], text: heading };
      caption.ref = { ...caption.ref, label: "T" + number + "9" };
      x.originals.push(caption);
      const g = x.groups[0].source_table!;
      g.before = [caption.ref.label];
      g.caption = true;
      return {
        material: x,
        choice: { number, version_id: "local", layout: "context-v1" as const },
        in_cells: [],
        above: [],
      };
    };
    const x = {
      ...report(base()),
      question: "AX41G9 的 8.30",
      row_hints: [],
      candidates: [
        observed(1, "Rate of AX41G99"),
        observed(2, "Rate of AX41G9"),
        observed(3, "Test: AX41G9"),
      ],
    };
    const result = reviewRows(planRows(x)!, []);
    expect(result.map((group) => group.map((l) => l.number))).toEqual([
      [2, 3],
      [1],
    ]);
    expect(result.map((group) => group[0].captionMatch)).toEqual([
      "AX41G9",
      "",
    ]);
  });
  it("links the physical row without picking the first repeated name or following new hits", () => {
    const m = make(2, [
      ["Site", "Temperature"],
      ["West", "8.30"],
      ["East", "10"],
      ["East", "12"],
    ]);
    const p = planRows(report(base()))!;
    expect(p.extra).toEqual([{ number: 2 }]);
    const groups = reviewRows(p, [m]);
    expect(groups.map((g) => g.map((l) => [l.number, l.row]))).toEqual([
      [
        [1, 2],
        [2, 3],
        [2, 4],
      ],
    ]);
    for (const name of ["East (old)", "east", " East"])
      expect(
        reviewRows(p, [
          make(2, [
            ["Site", "Temp"],
            [name, "12"],
          ]),
        ])[0],
      ).toHaveLength(1);
    expect(
      reviewRows(p, [
        make(2, [
          ["Mode", "Temp"],
          ["East", "12"],
        ]),
      ])[0],
    ).toHaveLength(1);
  });
  it("ignores unrelated suggestions and rejects an address outside the verified directory", () => {
    const x = report(base());
    expect(
      planRows({ ...x, row_hints: [{ number: 2, anchors: ["T120"] }] })?.extra,
    ).toHaveLength(0);
    for (const number of [1, 3])
      expect(() =>
        planRows({ ...x, row_hints: [{ number, anchors: ["T110"] }] }),
      ).toThrow("grid_invalid");
  });
  it("shows groups covering both numbers first without deleting the other reading", () => {
    const a = make(1, [
      ["Batch", "Time"],
      ["Early", "8.30"],
      ["Late", "8.30"],
    ]);
    const b = make(2, [
      ["Batch", "Size"],
      ["Late", "16"],
    ]);
    const c = report(a);
    c.question = "8.30 / 16";
    const groups = reviewRows(planRows(c)!, [b]);
    expect(groups.map((g) => g.map((l) => [l.number, l.row]))).toEqual([
      [
        [1, 3],
        [2, 2],
      ],
      [[1, 2]],
    ]);
  });
  it("never shifts or reuses a held, merged or moved cell", () => {
    const x = base(),
      g = x.groups[0].source_table!;
    const value = g.rows[1][1];
    value.held = true;
    expect(planRows(report(x))).toBeUndefined();
    value.held = false;
    g.rows[0][1].held = true;
    const plan = planRows(report(x))!;
    expect(plan.unlabelled.get(1)).toBe(x);
    expect(plan.lines).toHaveLength(0);
    expect(plan.extra.map((c) => c.number)).toEqual([1]);
    expect(() => checkSupplement(plan, base())).not.toThrow();
    const altered = base();
    altered.originals[3].text = "8.35";
    expect(() => checkSupplement(plan, altered)).toThrow(
      "research_quote_changed",
    );
    g.rows[0][1].held = false;
    value.rowspan = 2;
    expect(tableLines(x, ["8.30"])).toHaveLength(0);
    value.rowspan = 1;
    x.originals[3].ref.cell!.column = 1;
    expect(() => tableLines(x, ["8.30"])).toThrow("research_quote_changed");
  });
});
