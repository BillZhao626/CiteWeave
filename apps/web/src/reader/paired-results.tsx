import { useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  FileSpreadsheet,
} from "lucide-react";
import type { LocalSheet } from "./local-sheet";
import {
  exact,
  ranked,
  type Comparison,
  type Direction,
  type Section,
} from "./paired-readings";

import { isPart, type Position, type Selection } from "./paired-position";

function ScopeStats({
  selection,
  result,
}: {
  selection: Selection;
  result: Comparison;
}) {
  if (!isPart(selection.position)) return null;
  const item = (title: string, section: Section) => {
    const { items, sums, higher, equal, lower } = section;
    return (
      <div>
        <span>
          {title} · {items.length.toLocaleString("en-US")} 对
        </span>
        {sums ? (
          <strong>
            A−B = {sums.a > sums.b ? "+" : ""}
            {(sums.a - sums.b).toLocaleString("en-US")}
            <small>
              A {sums.a.toLocaleString("en-US")} · B{" "}
              {sums.b.toLocaleString("en-US")}
            </small>
          </strong>
        ) : (
          <strong>
            A 较大 {higher}
            <small>
              相同 {equal} · B 较大 {lower}
            </small>
          </strong>
        )}
      </div>
    );
  };
  return (
    <section className="lc-scope" aria-label="选中范围与整体">
      {item(selection.position.band ? "本段" : "本组", selection.section)}
      {selection.parent && item("本组", selection.parent)}
      {item("全表", result.all)}
    </section>
  );
}

type Data = { sheet: LocalSheet; result: Comparison };
function RowDetail({
  sheet,
  result,
  selection,
  back,
}: Data & { selection: Selection; back: () => void }) {
  const { section, label } = selection;
  const [filter, setFilter] = useState<Direction>();
  const [page, turn] = useState(0);
  const [line, show] = useState<number>();
  const { a, b, key, by, group } = result.spec;
  const rows = useMemo(() => ranked(section, filter), [section, filter]);
  const size = 7,
    pages = Math.ceil(rows.length / size);
  const cells = line === undefined ? undefined : sheet.rows[line];
  const filters: [Direction | undefined, string, number][] = [
    [undefined, "全部", section.items.length],
    ["higher", "A 较大", section.higher],
    ["equal", "相同", section.equal],
    ["lower", "B 较大", section.lower],
  ];
  return (
    <>
      <div className="lc-nav">
        <button type="button" onClick={back}>
          <ArrowLeft size={15} />
          分组表
        </button>
        <strong>{label}</strong>
      </div>
      <ScopeStats result={result} selection={selection} />
      <div className="lc-filters">
        {filters.map(([name, txt, n]) => (
          <button
            type="button"
            key={txt}
            disabled={!n}
            aria-pressed={filter === name}
            onClick={() => {
              turn(0);
              setFilter(name);
              show(undefined);
            }}
          >
            {txt} {n}
          </button>
        ))}
      </div>
      <p className="lc-hint">
        {filter ? "仅筛选明细，汇总范围不变。" : "先看绝对差较大的样本。"}
        行号含第一行表头。
      </p>
      <div className="lc-table">
        <table aria-label="原始样本">
          <thead>
            <tr>
              <th>原行</th>
              {!!group && <th>组别</th>}
              <th>{result.spec.useKey ? "编号（分档）" : "编号"}</th>
              {!!by && by !== key && <th>条件原值</th>}
              <th>A</th>
              <th>B</th>
              <th>A−B</th>
            </tr>
          </thead>
          <tbody>
            {rows
              .slice(page * size, (page + 1) * size)
              .map(({ index, delta }) => {
                const r = sheet.rows[index];
                return (
                  <tr key={index} data-active={index === line}>
                    <th>
                      <button
                        type="button"
                        aria-expanded={index === line}
                        onClick={() => show(line === index ? undefined : index)}
                      >
                        第 {index + 2} 行
                      </button>
                    </th>
                    {!!group && <td>{r[group - 1]}</td>}
                    <td>{r[key - 1]}</td>
                    {!!by && by !== key && <td>{r[by - 1]}</td>}
                    <td>{r[a - 1]}</td>
                    <td>{r[b - 1]}</td>
                    <td>{exact(delta)}</td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>
      <div className="lc-nav lc-end">
        <button
          type="button"
          aria-label="上一页样本"
          disabled={!page}
          onClick={() => {
            turn(page - 1);
            show(undefined);
          }}
        >
          <ChevronLeft size={15} />
        </button>
        <span>
          {page + 1} / {pages}
        </span>
        <button
          type="button"
          aria-label="下一页样本"
          disabled={page + 1 >= pages}
          onClick={() => {
            turn(page + 1);
            show(undefined);
          }}
        >
          <ChevronRight size={15} />
        </button>
      </div>
      {cells && line !== undefined && (
        <section aria-label="原行全部字段" className="lc-original">
          <strong>
            第 {line + 2} 行 · 原表的 {cells.length} 列
          </strong>
          <dl>
            {sheet.columns.map((name, i) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{cells[i] || "（空）"}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
    </>
  );
}

function Description({ sheet, result }: Data) {
  const { a, b, group, by, percent, absolute } = result.spec;
  const col = (n: number) => sheet.columns[n - 1];
  return (
    <div className="lc-columns">
      <span>
        <b>A</b> {col(a)}
      </span>
      <span>
        <b>B</b> {col(b)}
      </span>
      {group > 0 && (
        <span>
          <b>分组</b> {col(group)}
        </span>
      )}
      {by > 0 && (
        <span>
          <b>分档</b> {absolute ? "|" + col(by) + "|" : col(by)}
          {percent ? " × 100%" : ""}
        </span>
      )}
    </div>
  );
}

export function Results({
  sheet,
  result,
  selected,
  select,
  restore,
}: Data & {
  restore?: { label: string; position?: Position };
  selected?: Selection;
  select: (position?: Position) => void;
}) {
  const { groups, all, spec } = result;
  const [together, pool] = useState(
    !!selected?.position.band && !selected.position.group && !!spec.group,
  );
  const top = useRef<HTMLDivElement>(null);
  function jump(to?: Position) {
    select(to);
    if (top.current) top.current.scrollTop = 0;
  }
  const bins = groups[0].bands.length;
  const row = (
    label: string,
    section: Section,
    position: Position,
    total = false,
  ) => {
    const { sums, higher, equal, lower, items } = section;
    return (
      <tr key={position.band} data-total={total}>
        <th>
          {items.length ? (
            <button
              type="button"
              onClick={() => jump(position)}
              title="查看对应的原表记录"
            >
              {label}
              <ChevronRight size={13} />
            </button>
          ) : (
            <span>{label}</span>
          )}
        </th>
        <td>{items.length}</td>
        {sums && (
          <>
            <td>{sums.a.toString()}</td>
            <td>{sums.b.toString()}</td>
            <td>
              <strong>{(sums.a - sums.b).toString()}</strong>
            </td>
          </>
        )}
        <td>{higher}</td>
        <td>{equal}</td>
        <td>{lower}</td>
      </tr>
    );
  };
  return (
    <div className="lc-results" ref={top} aria-label="核算结果">
      <Description sheet={sheet} result={result} />
      {restore && (
        <div className="lc-restore" role="status">
          <span>正在查看其他范围。记录的是{restore.label}。</span>
          <button
            type="button"
            onClick={() => {
              const pos = restore.position;
              pool(!!pos?.band && !pos.group && !!spec.group);
              jump(isPart(pos) ? pos : undefined);
            }}
          >
            回到记录范围
          </button>
        </div>
      )}
      {selected ? (
        <RowDetail
          key={selected.position.group + "/" + selected.position.band}
          sheet={sheet}
          result={result}
          selection={selected}
          back={() => jump()}
        />
      ) : (
        <>
          <div className="lc-topline">
            <button type="button" onClick={() => jump({ group: 0, band: 0 })}>
              全部 {all.items.length.toLocaleString("en-US")} 对{" "}
              <ChevronRight size={14} />
            </button>
            {bins > 0 && groups.length > 1 && (
              <button
                type="button"
                className="lc-swap"
                aria-pressed={together}
                onClick={() => pool(!together)}
              >
                {together ? "分组查看" : "合看相同区间"}
              </button>
            )}
            {all.sums ? (
              <span>
                总差 A−B <strong>{(all.sums.a - all.sums.b).toString()}</strong>
              </span>
            ) : (
              <span>按行比较，未合计读数</span>
            )}
          </div>
          <div className="lc-stripe" aria-hidden="true">
            {[all.higher, all.equal, all.lower].map((n, i) => (
              <div key={i} style={{ flexGrow: n }} />
            ))}
          </div>
          <div className="lc-scale">
            <span>
              A 较大 <b>{all.higher}</b>
            </span>
            <span>
              相同 <b>{all.equal}</b>
            </span>
            <span>
              B 较大 <b>{all.lower}</b>
            </span>
          </div>
          <p className="lc-hint">
            点首列看明细，选中后可单独记录。
            {together
              ? "正在合看 " + groups.length + " 组，合并前请核对条件。"
              : bins > 0
                ? "等于分界的归入较低一档。"
                : "读数大小不代表优劣。"}
          </p>
          <div className="lc-table">
            <table aria-label="逐行比较汇总">
              <thead>
                <tr>
                  <th>{bins ? "区间" : "组别"}</th>
                  <th>样本数</th>
                  {spec.counts && (
                    <>
                      <th>A 合计</th>
                      <th>B 合计</th>
                      <th>A−B</th>
                    </>
                  )}
                  <th>A 较大</th>
                  <th>相同</th>
                  <th>B 较大</th>
                </tr>
              </thead>
              {(together
                ? [{ name: "", total: all, bands: result.pooled }]
                : groups
              ).map((g, i) => (
                <tbody key={g.name}>
                  {bins > 0 && g.name && (
                    <tr className="lc-section">
                      <th colSpan={spec.counts ? 8 : 5}>
                        第 {i + 1} 组 · {sheet.columns[spec.group - 1]} ·{" "}
                        {g.name}
                      </th>
                    </tr>
                  )}
                  {g.bands.map((band, j) =>
                    row(band.label, band, {
                      group: g.name ? i + 1 : 0,
                      band: j + 1,
                    }),
                  )}
                  {row(
                    bins ? (together ? "全表" : "小计") : g.name || "全部",
                    g.total,
                    { group: g.name ? i + 1 : 0, band: 0 },
                    !!bins,
                  )}
                </tbody>
              ))}
            </table>
          </div>
        </>
      )}
    </div>
  );
}

export function Sample({ sheet }: { sheet: LocalSheet }) {
  return (
    <section className="lc-results">
      <h3>
        <FileSpreadsheet size={18} />
        先看原表
      </h3>
      <p className="lc-hint">
        同一行的 A 和 B 必须来自同一样本。请核对两列的单位、条件和口径。
      </p>
      <div className="lc-table">
        <table aria-label="原始列预览">
          <thead>
            <tr>
              <th>列名</th>
              {sheet.rows.slice(0, 2).map((_, i) => (
                <th key={i}>第 {i + 2} 行</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sheet.columns.map((name, i) => (
              <tr key={name}>
                <th>
                  {i + 1} · {name}
                </th>
                {sheet.rows.slice(0, 2).map((row, j) => (
                  <td key={j}>{row[i]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
