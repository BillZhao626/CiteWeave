import { it, expect } from "vitest";
import { readSheet } from "./local-sheet";
import { compare, emptySpec } from "./paired-readings";
import { makeLine, recordLine, heading } from "./paired-note";
import { locate } from "./paired-position";

const head = "site,seq,first,last\n";
const input = "North,01,6,4\nNorth,1,3,4\nEast,1,3,4\nEast,01,6,4\n";
const read = (s = input) =>
  readSheet(new TextEncoder().encode(head + s).buffer);
const spec = {
  ...emptySpec,
  key: 2,
  group: 1,
  by: 2,
  useKey: true,
  a: 3,
  b: 4,
  limits: "0,1",
  counts: true,
};
const target = { group: 2, band: 2 };

it("retains opaque IDs even when the numeric axis collates them", async () => {
  const sheet = await read();
  const result = compare(sheet, spec);
  const pick = locate(result, target);
  expect(pick.section.items.map((x) => x.index)).toEqual([2, 3]);
  expect(pick.parent).toBe(result.groups[1].total);
  const line = await makeLine(sheet, result, target);
  expect(line).not.toMatch(/North|East|site|seq/);
  const decoded = recordLine(line)!;
  expect(decoded.spec.useKey).toBe(true);
  expect(heading(decoded)).toEqual("第 2 组 · (0, 1]");
  expect(
    await makeLine(sheet, compare(sheet, decoded.spec), decoded.position),
  ).toBe(line);
  const changed = line.replace("组序2", "组序1");
  const earlier = recordLine(changed)!;
  expect(earlier.summary).toBe(decoded.summary);
  expect(await makeLine(sheet, result, earlier.position)).not.toBe(changed);
  expect(recordLine(line.replace("组序2", "组序33"))).toBeUndefined();
  expect(recordLine(line.replace("档序2", "档序4"))).toBeUndefined();
  expect(recordLine(line.replace("档序2", "档序02"))).toBeUndefined();
  expect(recordLine(line.replace("〔2〕", "〔1〕"))).toBeUndefined();
});
it("binds pooled and per-group scopes without changing the whole-file semantics", async () => {
  const sheet = await read();
  const result = compare(sheet, spec);
  const seen = new Set();
  for (const [group, band] of [
    [0, 0],
    [1, 0],
    [2, 0],
    [0, 2],
    [1, 2],
    [2, 2],
  ]) {
    const pos = { group, band };
    const line = await makeLine(sheet, result, pos);
    const rec = recordLine(line)!;
    expect(rec.position).toEqual(pos);
    expect(
      await makeLine(sheet, compare(sheet, rec.spec), rec.position),
    ).toEqual(line);
    expect(locate(result, pos).section.items).toHaveLength(group ? 2 : 4);
    seen.add(line.split("结果 ")[1]);
  }
  expect(seen.size).toBe(6);
  const single = compare(await read("A,2,0,2\nA,1,5,6\n"), spec);
  expect(() => locate(single, { group: 0, band: 2 })).toThrow();
  const plain = compare(await read("A,2,0,2\nA,1,5,6\n"), {
    ...spec,
    group: 0,
  });
  expect(locate(plain, { group: 0, band: 2 }).section.items[0].index).toBe(1);
});
it("fails on nonexistent members, invalid reuse, duplicate IDs and nonnumeric keys", async () => {
  const sheet = await read();
  const result = compare(sheet, spec);
  for (const [group, band] of [
    [3, 2],
    [1, 3],
    [1, 1],
    [0, 1],
    [-1, 2],
    [1, -1],
    [1, 1.5],
    [NaN, 0],
  ]) {
    await expect(makeLine(sheet, result, { group, band })).rejects.toThrow();
  }
  for (const override of [
    { key: 1 },
    { a: 2 },
    { by: 3 },
    { by: 0 },
    { group: 2 },
    { useKey: false },
  ]) {
    expect(() => compare(sheet, { ...spec, ...override })).toThrow();
  }
  const duplicate = await read("g,7,1,5\ng,7,2,1");
  expect(() => compare(duplicate, spec)).toThrow(/重复/);
  const named = await read("g,A01,1,5");
  expect(() => compare(named, spec)).toThrow(/十进制/);
});
it("retains selected scope for a non-count measurement and transformed units", async () => {
  const sheet = await read("ab,x,0.111,0.112\ncd,y,1.102,1.22");
  const s = {
    ...emptySpec,
    group: 0,
    key: 2,
    a: 3,
    b: 4,
    by: 1,
    absolute: true,
    percent: true,
    limits: "10,20",
  };
  const pairs = await read("-0.2,x,0.111,0.112\n0.3,y,1.102,1.22");
  const result = compare(pairs, s);
  const n = recordLine(await makeLine(pairs, result, { group: 0, band: 2 }))!;
  expect(heading(n)).toBe("(10%, 20%]");
  expect(n.summary).toBe("1 对，A 较大 0，相同 0，B 较大 1");
  expect(n.context).not.toMatch(/合计/);
  expect(() => compare(sheet, s)).toThrow();
  expect(recordLine(await makeLine(pairs, result))?.position).toBeUndefined();
});
