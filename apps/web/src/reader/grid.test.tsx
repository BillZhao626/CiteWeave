// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { citationFor, cellName, groupAt, TableWindow } from "./grid";
import type { Ref, Source } from "./service";

const layout: NonNullable<Source["grid"]> = {
  headers: ["E1", "E2"],
  rows: [
    ["E3", null],
    ["E4", "E5"],
  ],
  selected: true,
  available_columns: 5,
  available_rows: 3,
};
const item = {
  label: "E5",
  location: "明细 · D4",
  cell: { row: 4, column: 4, frame: "frame" },
} as Ref;
const doc = { filename: "预约.xlsx", sequence: 3 } as Source["source"];
const values = ["场所", "空席（个）", "大厅", "工作区", "0"].map((text, i) => ({
  label: "E" + (i + 1),
  text,
}));

it("keeps a zero bound to the correct row and physical address in a copy", () => {
  expect(groupAt(layout, "E5")).toEqual(["E1", "E4", "E2", "E5"]);
  expect(cellName(item)).toBe("D4");
  expect(citationFor(layout, item, doc, values)).toBe(
    "「场所」 · 「工作区」 · 「空席（个）」 · 「0」\n预约.xlsx v3 · 明细 · D4",
  );
  expect(() => citationFor(layout, item, doc, values.slice(0, -1))).toThrow();
});
it("retains source row/column jumps, including column names beyond Z", () => {
  const row = (r: number, c: number, text: string) => ({
    cell: { row: r, column: c, frame: "frame" },
    text,
    ordinal: r * 100 + c,
    heading: r === 2,
    selected: r === 4 && c === 27,
    location: "明细",
  });
  render(
    <TableWindow
      excel
      refItem={{ ...item, cell: { row: 4, column: 27, frame: "frame" } }}
      rows={[
        row(2, 1, "名称"),
        row(2, 27, "空位"),
        row(3, 1, "展厅"),
        row(4, 1, "工作区"),
        row(4, 27, "0"),
      ]}
    />,
  );
  expect(screen.getByRole("columnheader", { name: "AA" })).toBeTruthy();
  expect(screen.getAllByRole("rowheader")).toHaveLength(3);
  expect(screen.getByText("0").closest("mark")).toBeTruthy();
  expect(screen.getByLabelText("未展示")).toBeTruthy();
});
