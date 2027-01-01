import { fingerprint, type LocalSheet } from "./local-sheet";
import { exact } from "./paired-readings";
import {
  checkSpec,
  type Distribution,
  type Outcome,
  type Pair,
  type RunSpec,
} from "./run-comparison";

const mark = "两表核对〔1〕 ";
const split = " ｜ ";
const hex = /^[a-f0-9]{64}$/;

export type RunRecord = {
  line: string;
  summary: string;
  how: string;
  spec: RunSpec;
  hashes: Pair<string>;
};

function describe(s: RunSpec, tail: Pair<number>) {
  const pair = ([a, b]: Pair<number>) => "A" + a + "/B" + b;
  return (
    (s.paired ? "按编号" : "分别统计") +
    " 读数" +
    pair(s.value) +
    (s.paired ? " 编号" + pair(s.key) : "") +
    (s.extra[0] ? " 补充" + pair(s.extra) : "") +
    (s.guard[0] ? " 条件" + pair(s.guard) : "") +
    (s.counts ? " 计数" : "") +
    (s.si ? " SI十进制" : "") +
    (tail.some(Boolean) ? " 表尾空行" + pair(tail) : "")
  );
}
function individual(d: Distribution) {
  return (
    d.n +
    " 行，中位 " +
    d.median +
    "，范围 " +
    exact(d.low.number) +
    " 至 " +
    exact(d.high.number)
  );
}

export function summaryFor(result: Outcome) {
  if (result.kind === "separate")
    return (
      "A " +
      individual(result.lists[0]) +
      "。B " +
      individual(result.lists[1]) +
      "，未配对"
    );
  const p = result.pairs,
    n = p.matched.length,
    total = n + p.conflict.length;
  return (
    "A " +
    (total + p.left.length) +
    " 行，B " +
    (total + p.right.length) +
    " 行。计入 " +
    n +
    " 对，" +
    (p.guarded ? "条件不符 " + p.conflict.length : "未核条件") +
    "，仅 A " +
    p.left.length +
    "，仅 B " +
    p.right.length +
    (n
      ? "。A 较大 " + p.higher + "，相同 " + p.equal + "，B 较大 " + p.lower
      : "") +
    (p.sums
      ? "。合计 A " +
        p.sums[0] +
        "，B " +
        p.sums[1] +
        "，A−B " +
        (p.sums[0] - p.sums[1])
      : "")
  );
}

// Same sources in the same order, same roles, exact output and membership.
// Only the hashes, column numbers and aggregate readings leave the dialog.
export async function runLine(
  files: Pair<LocalSheet>,
  s: RunSpec,
  result: Outcome,
) {
  const rows =
    result.kind === "paired"
      ? [
          result.pairs.matched,
          result.pairs.conflict,
          result.pairs.left,
          result.pairs.right,
        ].map((group) => group.map((x) => x.line))
      : result.lists.map((x) => [
          x.low.row,
          x.center.map((c) => c.row),
          x.high.row,
        ]);
  const prefix = [
    mark + summaryFor(result),
    describe(s, [files[0].trailing ?? 0, files[1].trailing ?? 0]),
    "A " + files[0].digest,
    "B " + files[1].digest,
  ];
  const proof = await fingerprint(
    new TextEncoder().encode(JSON.stringify([prefix, rows])).buffer,
  );
  return [...prefix, "结果 " + proof].join(split);
}

// Personal notes are editable. Recognizing notation must never attest to it.
export function runRecord(line: string): RunRecord | undefined {
  if (!line.startsWith(mark) || line.length > 1800) return;
  const fields = line.split(split);
  if (fields.length !== 5) return;
  const [body, how, a, b, proof] = fields;
  const summary = body.slice(mark.length);
  const joined =
    /^A \d+ 行，B \d+ 行。计入 \d+ 对，(?:条件不符 \d+|未核条件)，仅 A \d+，仅 B \d+(?:。A 较大 \d+，相同 \d+，B 较大 \d+)?(?:。合计 A \d+，B \d+，A−B -?\d+)?$/u;
  const independent =
    /^A \d+ 行，中位 -?[\d.]+，范围 -?[\d.]+ 至 -?[\d.]+。B \d+ 行，中位 -?[\d.]+，范围 -?[\d.]+ 至 -?[\d.]+，未配对$/u;
  if (!(how.startsWith("按编号") ? joined : independent).test(summary)) return;
  const hashes: Pair<string> = [a.slice(2), b.slice(2)];
  if (
    !a.startsWith("A ") ||
    !b.startsWith("B ") ||
    !proof.startsWith("结果 ") ||
    ![...hashes, proof.slice(3)].every((x) => hex.test(x)) ||
    hashes[0] === hashes[1]
  )
    return;
  const nums = how.match(/[0-9]+/g)?.map(Number) ?? [];
  const take = (): Pair<number> => [nums.shift() ?? 0, nums.shift() ?? 0];
  const paired = how.startsWith("按编号");
  const spec: RunSpec = {
    value: take(),
    key: paired ? take() : [0, 0],
    extra: how.includes(" 补充") ? take() : [0, 0],
    guard: how.includes(" 条件") ? take() : [0, 0],
    paired,
    counts: how.includes(" 计数"),
    ...(how.includes(" SI十进制") ? { si: true } : {}),
  };
  const tail: Pair<number> = how.includes(" 表尾空行") ? take() : [0, 0];
  if (tail.some((x) => x > 25000) || how !== describe(spec, tail)) return;
  try {
    checkSpec(spec);
  } catch {
    return;
  }
  return { line, summary, how, spec, hashes };
}
