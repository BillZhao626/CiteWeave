// Local arithmetic for personal PDF notes. Decimal text remains exact through
// comparisons. A clock event is not an information bit, even at the same rate.
type Dimension = readonly [number, number, number, number];
type Unit = {
  symbol: string;
  scale: number;
  dim: Dimension;
  group?: "log" | "percent" | "points";
};
export type Scalar = { n: bigint; d: bigint };
export type Reading = Scalar & { unit: Unit };
const none: Dimension = [0, 0, 0, 0];
const base: Unit = { symbol: "", dim: none, scale: 0 };
const marks = new Map<string, Unit>();
const si: [string, number][] = [
  ["p", -12],
  ["n", -9],
  ["µ", -6],
  ["m", -3],
  ["", 0],
  ["k", 3],
  ["M", 6],
  ["G", 9],
  ["T", 12],
];
// For readers explicitly interpreting a column in one common base unit.
// Never guess the meaning of a bare prefix in a formula.
export function prefixPower(mark: string) {
  const symbol = mark === "μ" || mark === "u" ? "µ" : mark;
  return si.find(([s]) => s === symbol)?.[1];
}
const byDimension = new Map<string, Unit[]>();
function define(
  dim: Dimension,
  symbol: string,
  aliases: string[],
  prefixes = si,
) {
  const choices: Unit[] = [];
  for (const [prefix, scale] of prefixes) {
    const unit = { dim, symbol: prefix + symbol, scale };
    for (const form of [symbol, ...aliases])
      for (const variant of prefix === "µ" ? ["µ", "μ", "u"] : [prefix])
        marks.set(variant + form, unit);
    choices.push(unit);
  }
  byDimension.set(dim.join(), choices);
}
define([1, 0, 0, 0], "J", []);
define([1, -1, 0, 0], "W", []);
const sub = si.filter(([, p]) => p <= 0);
define([0, 1, 0, 0], "s", [], sub);
marks.set("秒", marks.get("s")!);
define([0, 1, 0, -1], "s/周期", ["s/拍", "s/cycle"], sub);
define([0, 1, -1, 0], "s/bit", ["s/b", "s/信息位"], sub);
define([0, 0, 0, 1], "拍", ["周期", "cycle"], [["", 0]]);
define([0, -1, 0, 1], "Hz", []);
define(
  [0, 0, 1, 0],
  "bit",
  ["b"],
  si.filter(([, p]) => p >= 0),
);
for (const alias of ["位", "比特", "信息位"])
  marks.set(alias, marks.get("bit")!);
define(
  [0, 0, 1, -1],
  "bit/周期",
  ["b/周期", "bit/拍", "bit/cycle"],
  si.filter(([, p]) => p >= 0),
);
define(
  [0, -1, 1, 0],
  "bit/s",
  ["b/s", "bps"],
  si.filter(([, p]) => p >= 0),
);
define([1, 0, -1, 0], "J/bit", ["J/b", "J/信息位", "J/比特"]);
define([1, 0, 0, -1], "J/周期", ["J/拍", "J/cycle"]);
marks.set("", base);
marks.set("dB", { ...base, symbol: "dB", group: "log" });
marks.set("%", { ...base, symbol: "%", scale: -2, group: "percent" });
marks.set("个百分点", {
  ...base,
  symbol: "个百分点",
  scale: -2,
  group: "points",
});
const ordered = [...marks.keys()]
  .filter(Boolean)
  .sort((a, b) => b.length - a.length);
const startsNumber = /^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?/u;
export class InvalidMath extends Error {}
function reject(reason: string): never {
  throw new InvalidMath(reason);
}
const pow = (scale: number) => 10n ** BigInt(scale);
const abs = (n: bigint) => (n < 0n ? -n : n);
function scale(x: Scalar, step: number): Scalar {
  return step < 0
    ? { n: x.n, d: x.d * pow(-step) }
    : { n: x.n * pow(step), d: x.d };
}
function combine(a: Dimension, b: Dimension, sign: number): Dimension {
  return [
    a[0] + sign * b[0],
    a[1] + sign * b[1],
    a[2] + sign * b[2],
    a[3] + sign * b[3],
  ];
}
function equalUnits(a: Unit, b: Unit) {
  return a.dim.join() === b.dim.join() && a.group === b.group;
}
function literal(text: string, u: Unit): { q: Reading; places: number } {
  const [body, e] = text.toLowerCase().split("e");
  const exp = Number(e ?? 0);
  if (Math.abs(exp) > 24 || body.length > 25)
    reject("单个数过长或指数超出 ±24。");
  const [whole, frac = ""] = body.split(".");
  const places = frac.length - exp;
  const value = scale(
    { n: BigInt((whole || "0") + frac), d: 1n },
    u.scale - places,
  );
  return { q: { ...value, unit: u }, places };
}
function displayUnit(x: Scalar, dim: Dimension): Unit {
  if (dim.join() === none.join()) return base;
  const choices = byDimension.get(dim.join());
  if (!choices) return { dim, symbol: "?", scale: 0 };
  let u = choices.find((v) => v.scale === 0)!;
  if (x.n)
    for (const candidate of choices) {
      const adjusted = scale(x, -candidate.scale);
      if (abs(adjusted.n) >= adjusted.d || candidate === choices[0])
        u = candidate;
    }
  return u;
}
function add(a: Reading, b: Reading, sign: bigint): Reading {
  if (!equalUnits(a.unit, b.unit)) reject("加减两边需要同类单位。");
  return { n: a.n * b.d + sign * b.n * a.d, d: a.d * b.d, unit: a.unit };
}
function product(a: Reading, b: Reading, divide: boolean): Reading {
  if (a.unit.group === "log" || b.unit.group === "log")
    reject("dB 只支持同单位相减或对照。");
  if (a.unit.group === "points" || b.unit.group === "points")
    reject("百分点表示差值，不能直接乘除。");
  if (divide && b.n === 0n) reject("除数不能为零。");
  const n = divide ? a.n * b.d * (b.n < 0n ? -1n : 1n) : a.n * b.n;
  const d = divide ? a.d * abs(b.n) : a.d * b.d;
  const dim = combine(a.unit.dim, b.unit.dim, divide ? -1 : 1);
  const percent =
    (a.unit.group === "percent" && !b.unit.symbol) ||
    (!divide && b.unit.group === "percent" && !a.unit.symbol);
  return { n, d, unit: percent ? marks.get("%")! : displayUnit({ n, d }, dim) };
}
function round(x: Scalar, places: number) {
  const p = scale(x, places);
  return ((2n * abs(p.n) + p.d) / (2n * p.d)) * (x.n < 0n ? -1n : 1n);
}
function decimal(x: Scalar): string {
  if (!x.n) return "0";
  const sign = x.n < 0n ? "−" : "";
  const n = abs(x.n);
  const digits = n.toString().length - x.d.toString().length;
  const trial = scale({ n, d: x.d }, -digits);
  let order = trial.n < trial.d ? digits - 1 : digits;
  const sci = order < -6 || order > 10;
  const places = sci ? 9 : Math.min(16, Math.max(1, 10 - order));
  let mantissa = scale({ n, d: x.d }, sci ? -order : 0);
  let r = round(mantissa, places);
  if (sci && r === pow(places + 1)) {
    r /= 10n;
    order++;
    mantissa = scale(mantissa, -1);
  }
  const whole = r / pow(places);
  const fraction = (r % pow(places))
    .toString()
    .padStart(places, "0")
    .replace(/0+$/u, "");
  const approx = mantissa.d * r !== mantissa.n * pow(places);
  return (
    (approx ? "≈ " : "") +
    sign +
    whole +
    (fraction ? "." + fraction : "") +
    (sci ? "e" + order : "")
  );
}
function printValue(q: Reading, unit = q.unit) {
  if (unit.symbol === "?") reject("该组合没有可显示的结果单位，请拆开核对。");
  return (
    decimal(scale(q, -unit.scale)) +
    (unit.symbol === "%" ? "" : " ") +
    unit.symbol
  ).trim();
}

class Formula {
  rest: string;
  depth = 0;
  constructor(s: string) {
    this.rest = s.trim();
  }
  skip(n: number) {
    this.rest = this.rest.slice(n).trimStart();
  }
  atom(): Reading {
    const minus = this.rest.startsWith("-");
    if (minus || this.rest.startsWith("+")) this.skip(1);
    let q: Reading;
    if (this.rest.startsWith("(")) {
      this.skip(1);
      if (++this.depth > 8) reject("括号最多嵌套八层。");
      q = this.sum();
      this.depth--;
      if (!this.rest.startsWith(")")) reject("括号没有配对。");
      this.skip(1);
    } else q = this.quantity().q;
    return { ...q, n: minus ? -q.n : q.n };
  }
  quantity() {
    const digits = this.rest.match(startsNumber)?.[0];
    if (!digits) reject("请填入数字。单位跟在数值后。");
    this.skip(digits.length);
    const spelling = ordered.find((v) => this.rest.startsWith(v)) ?? "";
    this.skip(spelling.length);
    return literal(digits, marks.get(spelling)!);
  }
  term() {
    let a = this.atom();
    while (this.rest.startsWith("*") || this.rest.startsWith("/")) {
      const divide = this.rest.startsWith("/");
      this.skip(1);
      a = product(a, this.atom(), divide);
    }
    return a;
  }
  sum() {
    let a = this.term();
    while (this.rest.startsWith("+") || this.rest.startsWith("-")) {
      const plus = this.rest.startsWith("+");
      this.skip(1);
      if (plus && a.unit.group === "log") reject("对数读数不作加法。");
      a = add(a, this.term(), plus ? 1n : -1n);
    }
    return a;
  }
  end() {
    if (this.rest) reject("有未识别的单位或符号，请核对完整算式。");
  }
}

export type Check = {
  kind: "value" | "different" | "same" | "round" | "change" | "invalid";
  value: string;
  details: string[];
};
function compare(left: Reading, right: Reading) {
  if (!equalUnits(left.unit, right.unit))
    reject("两边的单位口径不同，无法对照。");
  const delta = add(right, left, -1n);
  const points = left.unit.group === "percent";
  const diff = points
    ? printValue(delta, marks.get("个百分点"))
    : printValue(delta);
  const details = ["从 " + printValue(left) + " 到 " + printValue(right)];
  if (!left.unit.symbol && [left, right].every((q) => q.n >= 0n && q.n <= q.d))
    details.push(
      "若两者都是占比，差 " + printValue(delta, marks.get("个百分点")),
    );
  if (left.unit.group !== "log" && left.unit.group !== "points") {
    if (left.n > 0n && right.n >= 0n) {
      details.push(
        "相对变化 " + printValue(product(delta, left, true), marks.get("%")),
      );
      details.push(
        "后者是原来的 " + printValue(product(right, left, true)) + " 倍",
      );
    } else details.push("基准不为正或结果为负，仅比较差值。");
  }
  return { kind: "change", value: "差值 " + diff, details } as const;
}
function run(input: string): Check {
  if (input.length > 200) reject("每条算式最多 200 个字符。");
  const normalized = input.replace(
    /(\d)\s*×\s*10([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)/gu,
    (_, one: string, power: string) =>
      one +
      "e" +
      [...power].map((p) => "0123456789+-"["⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻".indexOf(p)]).join(""),
  );
  const f = new Formula(
    normalized
      .replaceAll("−", "-")
      .replaceAll("×", "*")
      .replaceAll("÷", "/")
      .replaceAll("％", "%")
      .replaceAll("＝", "=")
      .replaceAll("->", "→"),
  );
  const left = f.sum();
  if (f.rest.startsWith("→")) {
    f.skip(1);
    const right = f.sum();
    f.end();
    return compare(left, right);
  }
  const value = printValue(left);
  if (!f.rest) return { kind: "value", value, details: [] };
  if (!f.rest.startsWith("="))
    return reject("有未识别的单位或符号，请核对完整算式。");
  f.skip(1);
  const sign = f.rest.startsWith("-") ? -1n : 1n;
  if (sign < 0n || f.rest.startsWith("+")) f.skip(1);
  const { q, places } = f.quantity();
  f.end();
  const right = { ...q, n: q.n * sign };
  if (!equalUnits(left.unit, right.unit))
    return {
      kind: "different",
      value,
      details: ["单位口径不同，不能与 " + printValue(right) + " 直接核等。"],
    };
  const exact = left.n * right.d === right.n * left.d;
  const inUnit = scale(left, -right.unit.scale);
  const rounded =
    round(inUnit, places) === round(scale(right, -right.unit.scale), places);
  const kind = exact ? "same" : rounded ? "round" : "different";
  const details = [
    exact
      ? "与等号右侧数值相同。"
      : rounded
        ? "只在右侧末位四舍五入后相同。"
        : "与写下的 " + printValue(right) + " 不同。",
  ];
  if (!exact)
    details.push(
      "相差 " + printValue(add(left, right, -1n), right.unit) + "（左减右）",
    );
  return { kind, value: printValue(left, right.unit), details };
}
export function checkArithmetic(input: string): Check {
  try {
    return run(input);
  } catch (error) {
    if (!(error instanceof InvalidMath)) throw error;
    return { kind: "invalid", value: "未能复算", details: [error.message] };
  }
}

/** Offer contiguous spans of the reader's own words, never inferred pairs.
 * Skip doubtful numeric boundaries and unsupported spellings. */
export function amounts(text: string) {
  const found = new Map<string, { token: string; around: string }>();
  const number =
    /[+−-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+|\s*×\s*10[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?/gu;
  for (const line of text.split("\n")) {
    if (line.trimStart().startsWith("试算〔")) continue;
    for (const match of line.matchAll(number)) {
      const start = match.index;
      const before = line.slice(0, start);
      const digits = match[0];
      const suffix = line.slice(start + digits.length);
      const after = suffix.trimStart();
      const key = ordered.find((name) => after.startsWith(name)) ?? "";
      const tail = key ? after.slice(key.length) : suffix;
      if (!key && (!/[.eE×]/u.test(digits) || /^[a-zA-Z°]/u.test(after)))
        continue;
      if (key === "位" && /^\p{Script=Han}/u.test(tail)) continue;
      if (
        /[.\dA-Za-z_/%–—~～×÷+−-]$/u.test(before) ||
        /(?:第|版本|§|[<>≥≤±–—~～×÷]|[0-9]\s*[-−/,])\s*$/u.test(before) ||
        /^[\dA-Za-z_⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺℉°%]/u.test(tail) ||
        /^\s*(?:[/–—~～×÷±·*^²³／]|[-−]\s*\d|[.,]\d|[eE][+-]?\d)/u.test(tail)
      )
        continue;
      const token = line.slice(start, line.length - tail.length);
      if (token.length > 36 || checkArithmetic(token).kind !== "value")
        continue;
      if (!found.has(token))
        found.set(token, {
          token,
          around: line.slice(
            Math.max(0, start - 23),
            line.length - tail.length + 24,
          ),
        });
      if (found.size === 24) return [...found.values()];
    }
  }
  return [...found.values()];
}
