import { InvalidSheet, type LocalSheet } from "./local-sheet";
import { prefixPower } from "./reading-arithmetic";
import { exact, fixed, identity, scale } from "./paired-readings";

// One-based column numbers, zero only for roles the reader didn't select.
// Never infer a common clock, unit or source from similarly named fields.
export type Pair<T> = [T, T];
export type RunSpec = {
  value: Pair<number>;
  key: Pair<number>;
  extra: Pair<number>;
  guard: Pair<number>;
  paired: boolean;
  counts: boolean;
  si?: boolean;
};
export const separate: RunSpec = {
  value: [0, 0],
  key: [0, 0],
  extra: [0, 0],
  guard: [0, 0],
  paired: false,
  counts: false,
};
export const sides = [0, 1] as const;
export const letters = ["A", "B"];
function fail(reason: string): never {
  throw new InvalidSheet(reason);
}

export function checkSpec(s: RunSpec, width: Pair<number> = [64, 64]) {
  if (s.si && s.paired) fail("数量级换算仅用于分别统计。");
  if (!s.value.every(Boolean)) fail("请选择两表各自的读数。");
  if (s.paired && !s.key.every(Boolean))
    fail("请指定两侧的样本编号。如果没有对应依据，请分别统计。");
  if (
    !s.paired &&
    (s.counts || [...s.key, ...s.extra, ...s.guard].some((x) => x !== 0))
  )
    fail("分别统计时不能配对或合计。");
  for (const col of [s.extra, s.guard])
    if (!!col[0] !== !!col[1])
      fail("补充编号和核对条件都要在两侧对应，或同时留空。");
  for (const i of sides) {
    const roles = [s.value[i], s.key[i], s.extra[i], s.guard[i]].filter(
      (x) => x !== 0,
    );
    if (
      roles.some((n) => !Number.isSafeInteger(n) || n < 1 || n > width[i]) ||
      new Set(roles).size !== roles.length
    )
      fail(letters[i] + " 表请为读数、编号和条件选择各自不同的有效列。");
  }
}

type Reading = { row: number; number: bigint };
export type Distribution = {
  n: number;
  low: Reading;
  high: Reading;
  center: Reading[];
  median: string;
};
export type Found = {
  line: Pair<number | null>;
  delta?: bigint;
};
export type Matches = {
  guarded: boolean;
  matched: Found[];
  conflict: Found[];
  left: Found[];
  right: Found[];
  higher: number;
  equal: number;
  lower: number;
  sums?: Pair<bigint>;
};
export type Outcome =
  | { kind: "separate"; lists: Pair<Distribution> }
  | { kind: "paired"; pairs: Matches };

// Preserve the 37th decimal place in the mean of two adjacent 10⁻³⁶ units.
function half(sum: bigint) {
  if (sum % 2n === 0n) return exact(sum / 2n);
  const n = sum < 0n ? -sum : sum;
  const digits = (n * 5n).toString().padStart(38, "0");
  return (sum < 0n ? "-" : "") + digits.slice(0, -37) + "." + digits.slice(-37);
}

function measurement(value: string, where: string, si: boolean) {
  const suffix = value.slice(-1);
  const power = prefixPower(suffix);
  if (!power) return fixed(value, where);
  if (!si)
    fail(where + "带有后缀。请先确认原单位，再决定是否按十进制倍数换算。");
  const raw = value.slice(0, -1);
  if (/[eE]/.test(raw) || value.length > 64)
    fail(where + "请勿将指数与数量级后缀混用。");
  return fixed(raw + "e" + power, where);
}

function distribution(
  f: LocalSheet,
  col: number,
  side: string,
  si: boolean,
): Distribution {
  const sorted = f.rows
    .map((r, i) => ({
      row: i + 2,
      number: measurement(
        r[col - 1],
        side + " 表第 " + (i + 2) + " 行，读数",
        si,
      ),
    }))
    .sort((a, b) =>
      a.number < b.number ? -1 : a.number > b.number ? 1 : a.row - b.row,
    );
  const n = sorted.length;
  const center = sorted.slice(Math.floor((n - 1) / 2), Math.floor(n / 2) + 1);
  const median =
    center.length === 1
      ? exact(center[0].number)
      : half(center[0].number + center[1].number);
  return { n, low: sorted[0], high: sorted[n - 1], center, median };
}

function lookup(sheet: LocalSheet, s: RunSpec, i: 0 | 1) {
  const byId = new Map<string, Reading & { condition: string }>();
  sheet.rows.forEach((cells, n) => {
    const row = n + 2;
    const where = letters[i] + " 表第 " + row + " 行，";
    const field = (col: number, label: string) =>
      col ? identity(cells[col - 1], label, where) : "";
    const id = JSON.stringify([
      field(s.key[i], "编号"),
      field(s.extra[i], "补充编号"),
    ]);
    const old = byId.get(id);
    if (old)
      fail(
        where + "编号与第 " + old.row + " 行重复。请补充编号或改为分别统计。",
      );
    const condition = field(s.guard[i], "条件");
    const number = fixed(cells[s.value[i] - 1], where + "读数");
    if (s.counts && (number < 0n || number % scale !== 0n))
      fail(where + "合计只接受非负整数。请取消计数合计或检查原表。");
    byId.set(id, { row, number, condition });
  });
  return byId;
}

export function reconcile([a, b]: Pair<LocalSheet>, s: RunSpec): Outcome {
  if (a.digest === b.digest)
    fail("两份文件内容相同，不能当作两次独立实验。请核对来源。");
  checkSpec(s, [a.columns.length, b.columns.length]);
  if (!s.paired)
    return {
      kind: "separate",
      lists: [
        distribution(a, s.value[0], "A", !!s.si),
        distribution(b, s.value[1], "B", !!s.si),
      ],
    };

  // A full one-to-one join first. Never shrink the denominator on a condition
  // mismatch, fabricate a difference, or multiply rows for duplicate IDs.
  const left = lookup(a, s, 0),
    right = lookup(b, s, 1);
  const p: Matches = {
    guarded: !!s.guard[0],
    matched: [],
    conflict: [],
    left: [],
    right: [],
    higher: 0,
    equal: 0,
    lower: 0,
  };
  for (const [id, x] of left) {
    const y = right.get(id);
    if (!y) {
      p.left.push({ line: [x.row, null] });
      continue;
    }
    right.delete(id);
    const line: Pair<number> = [x.row, y.row];
    if (x.condition !== y.condition) {
      p.conflict.push({ line });
      continue;
    }
    const delta = x.number - y.number;
    p.matched.push({ line, delta });
    if (delta > 0n) p.higher++;
    else if (delta < 0n) p.lower++;
    else p.equal++;
    if (s.counts) {
      p.sums ??= [0n, 0n];
      p.sums[0] += x.number / scale;
      p.sums[1] += y.number / scale;
    }
  }
  for (const y of right.values()) p.right.push({ line: [null, y.row] });
  return { kind: "paired", pairs: p };
}
