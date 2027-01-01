import { fingerprint, type LocalSheet } from "./local-sheet";
import type { PairSpec, Comparison, Section } from "./paired-readings";

import {
  isPart,
  locate,
  positionLabel,
  type Position,
} from "./paired-position";

// Optional notation in a private note. No file name, header, row, group value
// or persistent handle. Text can be edited, so recognition never verifies it.
const mark = "逐行核对〔1〕";
const scoped = "逐行核对〔2〕";
const split = " ｜ ";
const hex = /^[a-f0-9]{64}$/;
export type RecordLine = {
  line: string;
  summary: string;
  how: string;
  digest: string;
  spec: PairSpec;
  position?: Position;
  context?: string;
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

export async function makeLine(
  sheet: LocalSheet,
  result: Comparison,
  position?: Position,
) {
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
  const total = summarize(result.all);
  const { group, band } = position ?? { group: 0, band: 0 };
  const base: unknown[] = [sheet.digest, form, total, report];
  const prefix = [mark + " " + total];
  // Keep the old whole-table wire intact. Include the address AND membership
  // so two groups with equal counts cannot be interchanged.
  if (result.spec.useKey || isPart(position)) {
    const target = locate(result, { group, band });
    const local = summarize(target.section);
    const identity = scoped + " 组序" + group + " 档序" + band;
    prefix.splice(0, 1, identity, local, "全表 " + total);
    base.push(identity, snapshot(target.section));
  }
  const bytes = new TextEncoder().encode(JSON.stringify(base));
  return [
    ...prefix,
    form,
    "表 " + sheet.digest,
    "结果 " + (await fingerprint(bytes.buffer)),
  ].join(split);
}

const counts =
  /^\d+ 对，A 较大 \d+，相同 \d+，B 较大 \d+(?:，A 合计 \d+，B 合计 \d+，A−B -?\d+)?$/;

export function recordLine(line: string): RecordLine | undefined {
  if (line.length > 1200 || !line.startsWith("逐行核对〔")) return;
  const parts = line.split(split);
  let position: Position | undefined;
  let summary: string, total: string | undefined;
  if (parts.length === 6 && parts[0].startsWith(scoped + " ")) {
    const m = /^组序(0|[1-9]|[12]\d|3[0-2]) 档序([0-9])$/.exec(
      parts[0].slice(scoped.length + 1),
    );
    if (!m || !parts[2].startsWith("全表 ")) return;
    position = { group: +m[1], band: +m[2] };
    summary = parts[1];
    total = parts[2].slice(3);
    if (
      !counts.test(total) ||
      summary.includes("合计") !== total.includes("合计")
    )
      return;
  } else if (parts.length === 4 && parts[0].startsWith(mark + " ")) {
    summary = parts[0].slice(mark.length + 1);
  } else return;
  if (!counts.test(summary)) return;
  const [form, file, proof] = parts.slice(-3);
  if (!file.startsWith("表 ") || !proof.startsWith("结果 ")) return;
  const digest = file.slice(2);
  if (!hex.test(digest) || !hex.test(proof.slice(3))) return;
  const m =
    /^列号 编号(\d+) A(\d+) B(\d+)(?: 组(\d+))?(?: 条件(\d+)( 绝对值)?( ×100%)? 上界 ([-0-9.,]+))?$/.exec(
      form,
    );
  if (!m) return;
  const spec: PairSpec = {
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
  if (how(spec) !== form) return;
  if (spec.by && spec.key === spec.by) {
    if (!position) return;
    spec.useKey = true;
  }
  if (
    position &&
    ((position.group && !spec.group) ||
      (position.band &&
        (!spec.by || position.band > spec.limits.split(",").length + 1)) ||
      (!isPart(position) && (!spec.useKey || total !== summary)))
  )
    return;
  return {
    line,
    digest,
    spec,
    summary,
    how: form,
    position,
    context: isPart(position) ? total : undefined,
  };
}

export function heading(record: RecordLine) {
  return record.position && isPart(record.position)
    ? positionLabel(record.spec, record.position)
    : record.spec.group
      ? "所有组汇总"
      : "全表汇总";
}
