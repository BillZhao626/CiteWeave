import { InvalidSheet, type LocalSheet } from "./local-sheet";

// Column numbers are one-based. Zero means an unselected column.
export type PairSpec = {
  key: number;
  a: number;
  b: number;
  group: number;
  by: number;
  // Explicit numeric axis. The same value remains an opaque text ID for uniqueness.
  useKey?: boolean;
  absolute: boolean;
  percent: boolean;
  limits: string;
  counts: boolean;
};
export const emptySpec: PairSpec = {
  key: 0,
  a: 0,
  b: 0,
  group: 0,
  by: 0,
  absolute: false,
  percent: false,
  limits: "",
  counts: false,
};
export type Direction = "higher" | "equal" | "lower";
export type Item = { index: number; delta: bigint; direction: Direction };
export type Section = {
  label: string;
  items: Item[];
  higher: number;
  equal: number;
  lower: number;
  sums?: { a: bigint; b: bigint };
};
export type Slice = { name: string; total: Section; bands: Section[] };
export type Comparison = {
  all: Section;
  groups: Slice[];
  pooled: Section[];
  spec: PairSpec;
};

export const scale = 10n ** 36n;
const abs = (v: bigint) => (v < 0n ? -v : v);
function fail(reason: string): never {
  throw new InvalidSheet(reason);
}

// Do not let a displayed rounded decimal determine which side of an edge a
// measurement belongs to. Only finite, bounded decimal literals are supported.
export function fixed(token: string, where: string) {
  const bad = () =>
    fail(where + "需要十进制数，可用科学记数。请检查空值、单位和精度。");
  if (token.length > 64) return bad();
  const normalized = token.replace(
    /^([+-]?)\./,
    (_, sign: string) => sign + "0.",
  );
  const match = /^([+-]?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d{1,3}))?$/.exec(
    normalized,
  );
  if (!match) return bad();
  const [, sign, whole, fraction = "", exponent = "0"] = match;
  const digits = (whole + fraction).replace(/^0+/, "");
  const power = 36 + Number(exponent) - fraction.length;
  if (digits.length > 36 || power < 0 || power + digits.length > 60)
    return bad();
  return (sign === "-" ? -1n : 1n) * BigInt(digits || 0) * 10n ** BigInt(power);
}

export function exact(v: bigint) {
  const n = abs(v),
    decimals = (n % scale).toString().padStart(36, "0").replace(/0+$/, "");
  return (
    (v < 0n ? "-" : "") +
    (n / scale).toString() +
    (decimals ? "." + decimals : "")
  );
}

function boundaries(spec: PairSpec) {
  if (!spec.by) return [];
  const tokens = spec.limits.trim().split(/\s*[,，]\s*|\s+/u);
  if (!spec.limits.trim() || spec.limits.length > 180 || tokens.length > 8)
    fail("请按从小到大的顺序填入 1 至 8 个分界值。");
  const limits = tokens.map((t) => fixed(t, "分界值"));
  if (
    limits.some(
      (x, i) => (i > 0 && x <= limits[i - 1]) || (spec.absolute && x < 0n),
    )
  )
    fail("分界值必须依次增大，绝对值模式不能有负分界。");
  if (limits.map(exact).join(",").length > 180)
    fail("分界值展开后过长，请减少分档或小数位。");
  return limits;
}

function section(label: string, counts: boolean): Section {
  return {
    label,
    items: [],
    higher: 0,
    equal: 0,
    lower: 0,
    ...(counts ? { sums: { a: 0n, b: 0n } } : {}),
  };
}

function append(s: Section, item: Item, a: bigint, b: bigint) {
  s.items.push(item);
  s[item.direction]++;
  if (s.sums) {
    s.sums.a += a / scale;
    s.sums.b += b / scale;
  }
}

export function identity(text: string, name: string, where: string) {
  if (!text.trim() || text !== text.trim() || text.length > 120)
    fail(where + name + "缺失、过长或有首尾空格。");
  return text.normalize("NFC");
}

export function bandNames(values: string[], percent: boolean) {
  const cuts = values.map((x) => x + (percent ? "%" : ""));
  return cuts.length
    ? [
        "≤ " + cuts[0],
        ...cuts.slice(1).map((v, i) => "(" + cuts[i] + ", " + v + "]"),
        "> " + cuts.at(-1),
      ]
    : [];
}

export function compare(sheet: LocalSheet, spec: PairSpec): Comparison {
  const { key, a, b, group, by, counts } = spec;
  if (!key || !a || !b) fail("请选择样本编号、A 和 B 两列。");
  if (spec.useKey && by !== key) fail("按编号分档时，编号列必须与分档列相同。");
  const roles = [key, a, b, group, spec.useKey ? 0 : by].filter((n) => n !== 0);
  if (
    roles.some(
      (n) => !Number.isSafeInteger(n) || n < 1 || n > sheet.columns.length,
    ) ||
    new Set(roles).size !== roles.length
  )
    fail("除编号可兼作分档列外，请为不同用途选择不同的列。");
  const limits = boundaries(spec);
  const labels = bandNames(limits.map(exact), spec.percent);
  const all = section("全部记录", counts);
  const pooled = labels.map((label) => section(label, counts));
  const groups = new Map<string, Slice>();
  const pairs = new Map<string, number>();
  sheet.rows.forEach((row, index) => {
    const where = "第 " + (index + 2) + " 行，";
    const name = group ? identity(row[group - 1], "组名", where) : "";
    const id = identity(row[key - 1], "样本编号", where);
    const pair = JSON.stringify([name, id]);
    if (pairs.has(pair))
      fail(
        where +
          "样本编号与第 " +
          pairs.get(pair) +
          " 行重复。请检查组别或编号。",
      );
    pairs.set(pair, index + 2);
    const x = fixed(row[a - 1], where + "A 列"),
      y = fixed(row[b - 1], where + "B 列");
    if (counts && (x < 0n || y < 0n || x % scale !== 0n || y % scale !== 0n))
      fail(where + "合计只接受非负整数。测量读数请关闭计数合计。");
    let slice = groups.get(name);
    if (!slice) {
      if (groups.size >= 32) fail("所选分组超过 32 组，请确认分组列。");
      slice = {
        name,
        total: section("小计", counts),
        bands: labels.map((label) => section(label, counts)),
      };
      groups.set(name, slice);
    }
    const item: Item = {
      index,
      delta: x - y,
      direction: x > y ? "higher" : x < y ? "lower" : "equal",
    };
    append(all, item, x, y);
    append(slice.total, item, x, y);
    if (by) {
      const raw = fixed(row[by - 1], where + "分档列");
      const value =
        (spec.absolute ? abs(raw) : raw) * (spec.percent ? 100n : 1n);
      const next = limits.findIndex((c) => value <= c);
      const i = next < 0 ? limits.length : next;
      append(slice.bands[i], item, x, y);
      append(pooled[i], item, x, y);
    }
  });
  return {
    all,
    pooled,
    groups: [...groups.values()],
    spec: {
      ...spec,
      limits: limits.map(exact).join(","),
      absolute: !!by && spec.absolute,
      percent: !!by && spec.percent,
    },
  };
}

// Differing signs have no automatic meaning. The reader decides whether a
// larger reading, throughput, latency or error count is favourable.
export function ranked(view: Section, filter?: Direction) {
  return view.items
    .filter((x) => !filter || x.direction === filter)
    .sort((x, y) => {
      const diff = abs(y.delta) - abs(x.delta);
      return diff > 0n ? 1 : diff < 0n ? -1 : x.index - y.index;
    });
}
