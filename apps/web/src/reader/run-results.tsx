import { useMemo, useState } from "react";
import type { LocalSheet } from "./local-sheet";
import { exact } from "./paired-readings";
import {
  letters,
  sides,
  type Distribution,
  type Matches,
  type Outcome,
  type Pair,
  type RunSpec,
} from "./run-comparison";

type View = { files: Pair<LocalSheet>; spec: RunSpec };
export const num = (n: number | bigint) => n.toLocaleString("en-US");

function Origin({
  files,
  spec,
  side,
  line,
}: { side: 0 | 1; line: number | null } & View) {
  const file = files[side];
  const title = letters[side] + " 表";
  if (line === null)
    return <div className="rx-missing">{title}没有这个编号</div>;
  const row = file.rows[line - 2];
  return (
    <section className="lc-original" aria-label={title + "原行"}>
      <strong>
        {title} · 原表第 {num(line)} 行
      </strong>
      <div className="rx-values">
        {[spec.value[side], spec.guard[side]].filter(Boolean).map((col) => (
          <span key={col}>
            <bdi>{file.columns[col - 1]}</bdi> <bdi>{row[col - 1]}</bdi>
          </span>
        ))}
      </div>
      <dl>
        {file.columns.map((name, k) => (
          <div
            key={k}
            data-read={k + 1 === spec.value[side]}
            data-guard={k + 1 === spec.guard[side]}
          >
            <dt>
              {k + 1} · <bdi>{name}</bdi>
            </dt>
            <dd dir="auto">{row[k] || "（空）"}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Independent({ lists, ...view }: View & { lists: Pair<Distribution> }) {
  const [position, choose] = useState<[0 | 1, number]>([
    0,
    lists[0].center[0].row,
  ]);
  return (
    <>
      <h3>两份记录分别统计</h3>
      <p className="lc-hint">
        不逐行配对。数值高低不能单独说明差异原因，请核对单位和采集条件。
        {view.spec.si && (
          <strong className="rx-tail">
            按你的选择，已把 p、n、µ（μ、u）、m、k、M、G、T
            换回同一基本单位。无后缀的值不变。
          </strong>
        )}
      </p>
      <div className="rx-split">
        {sides.map((i) => {
          const data = lists[i];
          const values = [data.low, ...data.center, data.high];
          return (
            <section key={i} className="rx-dist">
              <span>
                {letters[i]} ·{" "}
                <bdi>{view.files[i].columns[view.spec.value[i] - 1]}</bdi> ·{" "}
                {num(data.n)} 行
              </span>
              <div>
                <small>中位数</small> <strong>{data.median}</strong>
              </div>
              {values.map((point, k) => {
                const label = !k
                  ? "最小"
                  : k === values.length - 1
                    ? "最大"
                    : "中间" + (data.center.length === 1 ? "" : k);
                return (
                  <button
                    type="button"
                    key={k}
                    aria-label={letters[i] + " 表" + label + "原行"}
                    aria-pressed={
                      i === position[0] && point.row === position[1]
                    }
                    onClick={() => choose([i, point.row])}
                  >
                    <span>
                      {label} · 第 {num(point.row)} 行
                    </span>
                    <b>
                      <bdi>
                        {
                          view.files[i].rows[point.row - 2][
                            view.spec.value[i] - 1
                          ]
                        }
                      </bdi>
                    </b>
                  </button>
                );
              })}
            </section>
          );
        })}
      </div>
      <small>
        点击读数看原行。相同值按文件顺序排列，偶数行取中间两个读数的均值。行号计入表头。
      </small>
      <Origin {...view} side={position[0]} line={position[1]} />
    </>
  );
}

type Category = "matched" | "conflict" | "left" | "right";

function Joined({ pairs: p, ...view }: View & { pairs: Matches }) {
  const matched = p.matched.length;
  const order: Category[] = ["matched", "conflict", "left", "right"];
  const [filter, setFilter] = useState<Category>(
    order.find((k) => p[k].length) ?? "matched",
  );
  const [index, move] = useState(0);
  const list = useMemo(() => {
    if (filter !== "matched") return p[filter];
    const magnitude = (n: bigint) => (n < 0n ? -n : n);
    return [...p.matched].sort((a, b) => {
      const difference = magnitude(b.delta!) - magnitude(a.delta!);
      return difference > 0n ? 1 : difference < 0n ? -1 : 0;
    });
  }, [filter, p]);
  const chosen = list[index];
  const categories = {
    matched: "计入比较",
    conflict: "条件不符",
    left: "仅 A 表",
    right: "仅 B 表",
  };
  const detail = {
    matched:
      "仅比较编号相同" +
      (p.guarded ? "、所选条件相同" : "") +
      "的记录。按差值绝对值从大到小排列。",
    conflict: "编号相同，所选条件不同，未计算差值。",
    left: "在 B 表找不到相同编号，未计入。",
    right: "在 A 表找不到相同编号，未计入。",
  };
  const guard = (side: 0 | 1) =>
    view.files[side].columns[view.spec.guard[side] - 1];
  const diff = p.sums && p.sums[0] - p.sums[1];
  return (
    <>
      <div className="lc-topline">
        <h3>
          {num(matched)} 对{matched ? "计入比较" : "可比较"}
        </h3>
        <span>
          两侧共有编号 <strong>{num(matched + p.conflict.length)}</strong>
        </span>
      </div>
      <p className="rx-warning">
        {p.guarded ? (
          <>
            只核对 <bdi>{guard(0)}</bdi>
            {guard(0) !== guard(1) && (
              <>
                {" "}
                / <bdi>{guard(1)}</bdi>
              </>
            )}{" "}
            的原值，其他条件和单位仍需确认。
          </>
        ) : (
          "仅按编号对应，未核条件。请确认两侧确属同一批样本、单位一致。"
        )}
      </p>
      {matched > 0 && (
        <>
          {p.sums && (
            <div className="lc-scope">
              <div>
                总差 A−B<strong>{num(diff!)}</strong>
              </div>
              {sides.map((i) => (
                <div key={i}>
                  {letters[i]} 合计<strong>{num(p.sums![i])}</strong>
                </div>
              ))}
            </div>
          )}
          <div className="lc-stripe" aria-hidden="true">
            {[p.higher, p.equal, p.lower].map((x, k) => (
              <div key={k} hidden={!x} style={{ flexGrow: x }} />
            ))}
          </div>
          <div className="lc-scale" aria-label="逐对读数">
            <span>
              A 较大 <b>{num(p.higher)}</b>
            </span>
            <span>
              相同 <b>{num(p.equal)}</b>
            </span>
            <span>
              B 较大 <b>{num(p.lower)}</b>
            </span>
          </div>
        </>
      )}
      <div className="rx-categories">
        {order
          .filter((k) => k !== "conflict" || p.guarded)
          .map((k) => (
            <button
              type="button"
              key={k}
              disabled={!p[k].length}
              aria-pressed={k === filter}
              onClick={() => {
                setFilter(k);
                move(0);
              }}
            >
              {categories[k]} <b>{num(p[k].length)}</b>
            </button>
          ))}
      </div>
      <small>{detail[filter]}行号计入表头。</small>
      <div className="rx-step">
        <strong>{categories[filter]}</strong>
        {chosen.delta !== undefined && (
          <span>本对 A−B {exact(chosen.delta)}</span>
        )}
        <button type="button" disabled={!index} onClick={() => move(index - 1)}>
          上一条
        </button>
        <label>
          <input
            type="number"
            key={filter + index}
            aria-label="查看第几条"
            min={1}
            max={list.length}
            defaultValue={index + 1}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                e.currentTarget.blur();
              }
            }}
            onBlur={(e) => {
              const n = e.target.valueAsNumber;
              if (Number.isInteger(n) && n > 0 && n <= list.length) move(n - 1);
              else e.target.value = String(index + 1);
            }}
          />{" "}
          / {num(list.length)}
        </label>
        <button
          type="button"
          disabled={index + 1 === list.length}
          onClick={() => move(index + 1)}
        >
          下一条
        </button>
      </div>
      <div className="rx-split">
        {sides.map((i) => (
          <Origin {...view} side={i} line={chosen.line[i]} key={i} />
        ))}
      </div>
    </>
  );
}

export function RunResults({ result, ...view }: View & { result: Outcome }) {
  return result.kind === "paired" ? (
    <Joined pairs={result.pairs} {...view} />
  ) : (
    <Independent lists={result.lists} {...view} />
  );
}
