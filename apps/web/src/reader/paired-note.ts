import { fingerprint, type LocalSheet } from "./local-sheet";
import type { PairSpec, Comparison, Section } from "./paired-readings";

// Optional notation in a private note. No file name, header, row, group value
// or persistent handle. Text can be edited, so recognition never verifies it.
const mark = "逐行核对〔1〕";
const split = " ｜ ";
const hex = /^[a-f0-9]{64}$/;
export type RecordLine = {
  line: string;
  summary: string;
  how: string;
  digest: string;
  spec: PairSpec;
};

function how(s: PairSpec) {
  const group = s.group ? " 组" + s.group : "";
  const by = s.by
    ? " 条件" +
      s.by +
      (s.absolute ? " 绝对值" : "") +
      (s.percent ? " ×100%" : "") +
      " 上界 " +
      s.limits
    : "";
  return "列号 编号" + s.key + " A" + s.a + " B" + s.b + group + by;
}

export function summarize(s: Section) {
  const totals = s.sums
    ? "，A 合计 " +
      s.sums.a +
      "，B 合计 " +
      s.sums.b +
      "，A−B " +
      (s.sums.a - s.sums.b)
    : "";
  return (
    s.items.length +
    " 对，A 较大 " +
    s.higher +
    "，相同 " +
    s.equal +
    "，B 较大 " +
    s.lower +
    totals
  );
}

export async function makeLine(sheet: LocalSheet, result: Comparison) {
  const snapshot = (s: Section) => [
    s.label,
    summarize(s),
    s.items.map((x) => x.index),
  ];
  const report = result.groups.map((g) => [
    g.name,
    snapshot(g.total),
    g.bands.map(snapshot),
  ]);
  const form = how(result.spec);
  const summary = summarize(result.all);
  const bytes = new TextEncoder().encode(
    JSON.stringify([sheet.digest, form, summary, report]),
  );
  return [
    mark + " " + summary,
    form,
    "表 " + sheet.digest,
    "结果 " + (await fingerprint(bytes.buffer)),
  ].join(split);
}

export function recordLine(line: string): RecordLine | undefined {
  if (!line.startsWith(mark + " ") || line.length > 1200) return;
  const parts = line.split(split);
  if (
    parts.length !== 4 ||
    !parts[2].startsWith("表 ") ||
    !parts[3].startsWith("结果 ")
  )
    return;
  const digest = parts[2].slice(2);
  if (!hex.test(digest) || !hex.test(parts[3].slice(3))) return;
  const summary = parts[0].slice(mark.length + 1);
  if (
    !/^\d+ 对，A 较大 \d+，相同 \d+，B 较大 \d+(?:，A 合计 \d+，B 合计 \d+，A−B -?\d+)?$/.test(
      summary,
    )
  )
    return;
  const m =
    /^列号 编号(\d+) A(\d+) B(\d+)(?: 组(\d+))?(?: 条件(\d+)( 绝对值)?( ×100%)? 上界 ([-0-9.,]+))?$/.exec(
      parts[1],
    );
  if (!m) return;
  const spec = {
    key: +m[1],
    a: +m[2],
    b: +m[3],
    group: +(m[4] || 0),
    by: +(m[5] || 0),
    absolute: !!m[6],
    percent: !!m[7],
    limits: m[8] || "",
    counts: summary.includes("合计"),
  };
  if (how(spec) !== parts[1]) return;
  return { line, digest, spec, summary, how: parts[1] };
}
