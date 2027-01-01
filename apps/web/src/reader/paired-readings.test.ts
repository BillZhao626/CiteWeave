import { describe, expect, it } from "vitest";
import { readSheet } from "./local-sheet";
import { compare, emptySpec, exact, ranked } from "./paired-readings";
import { makeLine, recordLine } from "./paired-note";
const read = (s: string, expect?: string) =>
  readSheet(new TextEncoder().encode(s).buffer, expect);
const header = "batch,unit,timing,left,right\n";
const spec = {
  ...emptySpec,
  group: 1,
  key: 2,
  by: 3,
  a: 4,
  b: 5,
  absolute: true,
  percent: true,
  limits: "0.5, 1",
  counts: true,
};
const table =
  header +
  "p,1,-5e-3,7,10\np,2,0.00500000000000000001,9,4\np,3,0,2,2\nq,1,0.01,0,1\n";
describe("Local same-sample comparison", () => {
  it("assigns by original decimal, includes right edges and keeps empty tails", async () => {
    const { groups, all, pooled } = compare(await read(table), spec);
    expect(pooled.map((row) => row.items.length)).toEqual([2, 2, 0]);
    expect(pooled[1].sums).toEqual({ a: 9n, b: 5n });
    expect(groups.map((v) => v.bands.map((s) => s.items.length))).toEqual([
      [2, 1, 0],
      [0, 1, 0],
    ]);
    expect(all).toMatchObject({
      higher: 1,
      equal: 1,
      lower: 2,
      sums: { a: 18n, b: 17n },
    });
    expect(ranked(all).map((x) => x.index)).toEqual([1, 0, 3, 2]);
    expect(ranked(all, "lower").map((x) => x.index)).toEqual([0, 3]);
    expect(exact(ranked(all)[1].delta)).toBe("-3");
  });
  it("leaves readings unsummed and orders differences without a float conversion", async () => {
    const s = await read(
      "id,x,y\nx,-0.08,0.1\ny,2.010,2.000\nz,1.99999999999999999999,2\n",
    );
    const { all } = compare(s, { ...emptySpec, key: 1, a: 2, b: 3 });
    expect(all.sums).toBeUndefined();
    expect(ranked(all).map((x) => exact(x.delta))).toEqual([
      "-0.18",
      "0.01",
      "-0.00000000000000000001",
    ]);
    expect(() =>
      compare(s, { ...emptySpec, key: 1, a: 2, b: 3, counts: true }),
    ).toThrow(/非负整数/);
  });
  it("keeps quoted commas, quotes, BOM and Unicode as values without evaluating cells", async () => {
    const s = await read(
      '\uFEFF"id","值, a","b""1",ignore\r\n"one,a",2,4,=1+5\r\n',
    );
    expect(s.columns).toEqual(["id", "值, a", 'b"1', "ignore"]);
    expect(s.rows).toEqual([["one,a", "2", "4", "=1+5"]]);
    expect(compare(s, { ...emptySpec, key: 1, a: 2, b: 3 }).all.lower).toBe(1);
  });
  it.each([
    "a,b\n1,2",
    "a,b,B\n1,2,3",
    "a,b,ｂ\n1,2,3",
    "a, b,c\n1,2,3",
    "a,b,c\n",
    "a,b,c\n1,2",
    "a,b,c\n1,2,3,4",
    "a,b,c\n\n1,2,3",
    'a,b,c\n1,2,"x',
    'a,b,c\n"1" ,2,3',
    'a,b,c\n1,2,"a\nb"',
    "a,b,c\n1,2,3\u200d",
    "a,b,c\n1,2,3\r4,5,6",
    "a,b,c\n" + "1,2,3\n".repeat(25001),
  ])("rejects unsupported tables %# in full", async (input) => {
    await expect(read(input)).rejects.toThrow();
  });
  it.each([
    "x,3,0,1,",
    "x,3,0,?,0",
    "x,1,0,=4,0",
    "x,1,0,7%,0",
    "x,2,0,9e999,1",
    "x,2,0,1e-45,2",
    "x,,0,1,2",
    ",3,0,1,2",
    "x, 3,0,1,2",
    "x,3,0,0,2\nx,3,0,2,3",
  ])("never drops bad or duplicate rows %#", async (line) => {
    const s = await read(header + line);
    expect(() => compare(s, spec)).toThrow(/行/);
  });
  it("guards duplicate columns, ambiguous units, unordered bounds and group limits", async () => {
    const s = await read(table);
    for (const change of [
      { by: 2 },
      { key: 0 },
      { b: 4 },
      { group: 6 },
      { a: 22 },
      { limits: "2,1" },
      { limits: "1,,2" },
      { limits: "1e-35 2e-35 3e-35 4e-35 5e-35" },
      { limits: "1.5 1.50" },
      { limits: "-1,1" },
      { limits: "0.5%" },
      { limits: "" },
    ])
      expect(() => compare(s, { ...spec, ...change })).toThrow();
    const many = await read(
      header + Array.from({ length: 33 }, (_, i) => i + ",1,0,2,3").join("\n"),
    );
    expect(() => compare(many, spec)).toThrow(/32/);
  });
  it("refuses oversized or non-UTF-8 local reads", async () => {
    const sheet = await read(table);
    expect(compare(sheet, { ...spec, limits: ".5， 1" }).spec.limits).toBe(
      "0.5,1",
    );
    await expect(
      readSheet(new ArrayBuffer(4 * 1024 * 1024 + 1)),
    ).rejects.toThrow(/4 MiB/);
    await expect(
      readSheet(new Uint8Array([0xc0, 0xfd, 0xf4]).buffer),
    ).rejects.toThrow(/UTF-8/);
  });
  it("recomputes from the exact attachment and exposes neither row nor header in the note", async () => {
    const sheet = await read(table);
    const note = await makeLine(sheet, compare(sheet, spec));
    expect(note).not.toContain("batch");
    expect(note).not.toContain("-5e-3");
    const n = recordLine(note)!;
    expect(n.digest).toMatch(/^[a-f0-9]{64}$/);
    expect(n.spec.limits).toEqual("0.5,1");
    await expect(
      read(table.replace("0.01", "0.010"), n.digest),
    ).rejects.toThrow(/文件内容/);
    expect(await makeLine(sheet, compare(sheet, n.spec))).toBe(note);
    const edit = recordLine(note.replace("A 合计 18", "A 合计 19"))!;
    expect(await makeLine(sheet, compare(sheet, edit.spec))).not.toBe(
      edit.line,
    );
    expect(recordLine(note.replace("〔1〕", "〔2〕"))).toBeUndefined();
    expect(recordLine(note.slice(0, -1))).toBeUndefined();
    expect(recordLine("旧记录\n" + note)).toBeUndefined();
  });
});
