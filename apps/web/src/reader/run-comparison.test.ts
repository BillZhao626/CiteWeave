import { describe, expect, it } from "vitest";
import { readSheet, type LocalSheet } from "./local-sheet";
import { scale } from "./paired-readings";
import { reconcile, separate, type Pair, type RunSpec } from "./run-comparison";
import { runLine, runRecord, summaryFor } from "./run-note";

const read = (text: string, lock?: string) =>
  readSheet(new TextEncoder().encode(text).buffer, lock, "runs");
const original = "set,id,mode,count\nx,1,a,2\nx,01,a,0\ny,1,b,5\nx,3,c,7";
const second = "id,passes,set,mode\n1,6,y,b\n1,1,x,a\n3,7,x,C\n9,12,z,b\n";
const grouped: RunSpec = {
  paired: true,
  key: [1, 3],
  extra: [2, 1],
  guard: [3, 4],
  value: [4, 2],
  counts: true,
};
const unpaired: RunSpec = { ...separate, value: [1, 1] };
async function files(a = original, b = second): Promise<Pair<LocalSheet>> {
  return [await read(a), await read(b)];
}

describe("Two local runs", () => {
  it("accounts for every row on both sides without using positions or collapsing IDs into numbers", async () => {
    const f = await files();
    const r = reconcile(f, grouped);
    expect(r).toEqual({
      kind: "paired",
      pairs: {
        guarded: true,
        matched: [
          { line: [2, 3], delta: scale },
          { line: [4, 2], delta: -scale },
        ],
        left: [{ line: [3, null] }],
        right: [{ line: [null, 5] }],
        conflict: [{ line: [5, 4] }],
        higher: 1,
        equal: 0,
        lower: 1,
        sums: [7n, 7n],
      },
    });
    expect(summaryFor(r)).toContain("合计 A 7，B 7，A−B 0");
    const reversed = reconcile([f[1], f[0]], {
      ...grouped,
      value: [2, 4],
      guard: [4, 3],
      key: [3, 1],
      extra: [1, 2],
    });
    expect(summaryFor(reversed)).toEqual(summaryFor(r));
  });
  it("has no sum or difference if every condition fails", async () => {
    const r = reconcile(await files("v,x,n,y\n1,q,A,0", "v,x,n,y\n1,q,B,0"), {
      ...grouped,
      key: [1, 1],
      extra: [0, 0],
      guard: [3, 3],
      value: [4, 4],
    });
    expect(r).toMatchObject({
      kind: "paired",
      pairs: { matched: [], conflict: [{ line: [2, 2] }] },
    });
    expect(summaryFor(r)).not.toMatch(/合计|相同/);
  });
  it("keeps ambiguous text tuples separate, retaining an out-of-order zero", async () => {
    const f = await files(
      "s,p,v\na|b,c,0\na,b|c,1",
      "s,p,v\na,b|c,3\na|b,c,0\n",
    );
    const spec: RunSpec = {
      ...grouped,
      key: [1, 1],
      extra: [2, 2],
      guard: [0, 0],
      value: [3, 3],
      counts: false,
    };
    const r = reconcile(f, spec);
    expect(r).toMatchObject({
      kind: "paired",
      pairs: {
        matched: [
          { line: [2, 3], delta: 0n },
          { line: [3, 2], delta: -2n * scale },
        ],
        equal: 1,
        lower: 1,
      },
    });
    expect(summaryFor(r)).not.toMatch(/条件不符|合计/);
  });
  it("blocks repeated and empty IDs, including unmatched rows, ambiguous roles, malformed readings and false counts", async () => {
    const f = await files();
    expect(() => reconcile([f[0], f[0]], grouped)).toThrow(/内容相同/);
    expect(() => reconcile(f, { ...grouped, extra: [0, 0] })).toThrow(
      /第 3 行.*第 2 行重复/,
    );
    expect(() => reconcile(f, { ...grouped, guard: [0, 4] })).toThrow(/两侧/);
    expect(() => reconcile(f, { ...grouped, extra: [4, 2] })).toThrow(/不同/);
    expect(() => reconcile(f, { ...grouped, key: [1, 99] })).toThrow(/B 表/);
    expect(() => reconcile(f, { ...grouped, paired: false })).toThrow(/分别/);
    for (const row of [
      "9,1,z,b",
      "10,1,,a",
      "10,1,z,",
      "10,,y,c",
      "10,-1,y,b",
      "10,.01,y,b",
      "9,0,z,c",
    ]) {
      const broken = await files(original, second + row);
      expect(() => reconcile(broken, grouped)).toThrow(/B 表第 6 行/);
    }
    expect(() => reconcile(f, { ...grouped, counts: false })).not.toThrow();
  });
  it("never infers a shared time axis from equal lengths or a name", async () => {
    const f = await files("snr\n-2.5\n0\n1\n2", "snr\n-2\n1\n6e-3");
    const r = reconcile(f, unpaired);
    expect(r).toMatchObject({
      kind: "separate",
      lists: [
        {
          n: 4,
          low: { row: 2 },
          high: { row: 5 },
          center: [{ row: 3 }, { row: 4 }],
          median: "0.5",
        },
        {
          n: 3,
          low: { row: 2 },
          high: { row: 3 },
          center: [{ row: 4 }],
          median: "0.006",
        },
      ],
    });
    const note = await runLine(f, unpaired, r);
    expect(runRecord(note)?.spec).toEqual(unpaired);
    expect(summaryFor(r)).toContain("未配对");
    await expect(
      readSheet(new TextEncoder().encode("snr\n1").buffer),
    ).rejects.toThrow(/至少/);
  });
  it("finds exact midpoints even across zero, and preserves the original order of ties", async () => {
    const r = reconcile(
      await files("x\n-1e-36\n-2e-36", "p\n2\n2\n2"),
      unpaired,
    );
    expect(r).toMatchObject({
      kind: "separate",
      lists: [
        { median: "-0." + "0".repeat(35) + "15" },
        { center: [{ row: 3 }] },
      ],
    });
  });
  it("commits both file identities, column roles and row membership, never raw labels, paths or IDs", async () => {
    const f = await files();
    const r = reconcile(f, grouped);
    const line = await runLine(f, grouped, r);
    const record = runRecord(line);
    expect(record).toMatchObject({
      spec: grouped,
      summary: summaryFor(r),
      hashes: f.map((x) => x.digest),
    });
    expect(line).not.toMatch(/passes|mode|count|set/);
    if (r.kind !== "paired") throw Error("fixture");
    r.pairs.matched.reverse();
    expect(await runLine(f, grouped, r)).not.toEqual(line);
    expect(runRecord(line.replace("A4", "A1"))).toBeUndefined();
    expect(runRecord(line + "!")).toBeUndefined();
    expect(runRecord(line.replace("A4", "A0"))).toBeUndefined();
    expect(runRecord(line.replace(f[1].digest, f[0].digest))).toBeUndefined();
    await expect(read(original + "\n", f[0].digest)).rejects.toThrow(
      /保存时不同/,
    );
    await expect(read(second, f[0].digest)).rejects.toThrow(/保存时不同/);
  });
});

describe("Interpretation of local runs", () => {
  it("requires explicit decimal prefixes, preserves physical values and proves how the reader got there", async () => {
    const f = await files(
      "power,test\n.005M,r\n8k,s\n9,t\n",
      "power,id\n1.5m,g\n48u,o\n\n\n",
    );
    expect(f[1].trailing).toBe(2);
    expect(f[1].rows[1]).toEqual(["48u", "o"]);
    expect(() => reconcile(f, unpaired)).toThrow(/后缀/);
    const spec = { ...unpaired, si: true };
    const r = reconcile(f, spec);
    expect(r).toMatchObject({
      kind: "separate",
      lists: [
        { median: "5000", center: [{ row: 2 }] },
        { median: "0.000774", n: 2 },
      ],
    });
    const line = await runLine(f, spec, r);
    expect(line).toContain(" SI十进制 表尾空行A0/B2");
    expect(runRecord(line)?.spec).toEqual(spec);
    expect(runRecord(line.replace("A0/B2", "A00/B2"))).toBeUndefined();
    await expect(
      read("power,id\n1.5m,g\n48u,o\n", f[1].digest),
    ).rejects.toThrow(/内容/);
    expect(() => reconcile(f, { ...grouped, si: true })).toThrow(/分别统计/);
  });
  it("does not remove empty, invalid or ambiguous data", async () => {
    for (const s of [
      "v\n2\n\n",
      "a,b\n\n",
      "a,b\n2,3\n\n3,4",
      "a,b\n1,2\n \n",
    ]) {
      await expect(read(s)).rejects.toThrow(/空/);
    }
    const data = new TextEncoder().encode("a,b,c\n0,1,1\n\n").buffer;
    await expect(readSheet(data)).rejects.toThrow(/空/);
    await expect(
      read("a,b\n" + "1,1\n".repeat(25000) + "\n2,2\n"),
    ).rejects.toThrow(/25,000/);
    for (const cell of [
      "1.2K",
      "1Mbit",
      "2e3k",
      "1e-40",
      "1mm",
      "10Ki",
      "",
      "10k ",
      "1Gm",
      "K",
      "1mV",
    ]) {
      const f = await files("x,y\n1,1\n" + cell + ",y\n", "x,y\n0,x");
      expect(() => reconcile(f, { ...unpaired, si: true })).toThrow(/第 3 行/);
    }
  });
});
