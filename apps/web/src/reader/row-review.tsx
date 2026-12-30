import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import type { Reading } from "./evolution-data";
import {
  evidence,
  researchError,
  type Material,
  type Quote,
} from "./research-data";
import { Words } from "./research-words";
import { openTable } from "./source-grid";
import {
  checkSupplement,
  reviewRows,
  type Plan,
  type Line,
} from "./source-rows";
import "./row-review.css";

type Focus = {
  line: Line;
  m: Material;
  point: Quote;
  target: HTMLButtonElement;
};

function LineView({
  line,
  choose,
}: {
  line: Line;
  choose: (f: Focus) => void;
}) {
  const { grid, m, row, number, cells } = line;
  function link(p: Quote, kind: string) {
    return (
      <button
        type="button"
        className={kind}
        title={p.ref.location + " · 回查原表"}
        data-ref={p.ref.label}
        onClick={(e) => choose({ line, point: p, m, target: e.currentTarget })}
      >
        <Words source={p} />
        <ArrowUpRight size={11} aria-hidden />
      </button>
    );
  }
  return (
    <article className="cv-line" data-number={number} data-row={row}>
      <header>
        <b>
          文件第 {number} 张 · 第 {row} 行
        </b>
        {line.hits.length ? (
          <span>找到 {line.hits.join("、")}</span>
        ) : (
          <span>相同首列</span>
        )}
      </header>
      {grid.caption ? (
        <div className="cv-caption">
          {grid.before.map((k) => (
            <span key={k}>{link(evidence(m, k), "cv-notice")} </span>
          ))}
        </div>
      ) : (
        <div className="cv-caption">题注未核实，请查看原表上下文</div>
      )}
      <dl>
        {cells.map((c) => (
          <div
            key={c.column}
            data-col={c.column}
            data-hit={c.hits.length || undefined}
          >
            <dt>
              {c.head?.text.trim()
                ? link(c.head, "cv-key")
                : "第 " + c.column + " 列 · 核原件"}
              {c.second && (
                <span className="cv-second" data-row="2">
                  第 2 行 {link(c.second, "cv-context")}
                </span>
              )}
            </dt>
            <dd>
              {c.value
                ? link(c.value, "cv-measure")
                : c.empty
                  ? "空白格"
                  : "需核原件"}
            </dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

export function RowReview({
  plan,
  reading,
  source,
}: {
  plan: Plan;
  reading: Reading;
  source: (m: Material) => ReactNode;
}) {
  const requested = plan.extra.map((x) => x.number);
  const more = useQuery({
    queryKey: ["reader", "row-review", reading.kb_id, reading.id, requested],
    queryFn: async ({ signal }) => {
      const list = [];
      for (const x of plan.extra) {
        const material = await openTable(reading, x, signal);
        checkSupplement(plan, material);
        list.push(material);
      }
      return list;
    },
    enabled: requested.length > 0,
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
  });
  const [chosen, choose] = useState<Focus>();
  const back = useRef<HTMLButtonElement | null>(null);
  const view = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (!chosen) {
      back.current?.focus({ preventScroll: true });
      back.current?.scrollIntoView({ block: "center", inline: "nearest" });
      back.current = null;
      return;
    }
    back.current = chosen.target;
    const cell = view.current?.querySelector<HTMLElement>(
      '.st-point[data-label="' + CSS.escape(chosen.point.ref.label) + '"]',
    );
    if (cell) {
      cell.tabIndex = -1;
      cell.dataset.cued = "true";
      cell.focus({ preventScroll: true });
      cell.scrollIntoView({ block: "center", inline: "center" });
    }
  }, [chosen]);
  if (more.isError)
    return (
      <p role="alert">
        {researchError(more.error)} 补表未核实，请切回目录。
        <button
          className="rq-btn"
          type="button"
          onClick={() => void more.refetch()}
        >
          重试
        </button>
      </p>
    );
  if (requested.length && !more.data)
    return <p role="status">正在从所选版本核对表头与原值…</p>;
  const groups = reviewRows(plan, more.data ?? []);
  const catalogue = [...plan.unlabelled].map(
    ([n, prior]) =>
      more.data?.find((m) => m.groups[0].source_table?.number === n) ?? prior,
  );
  const stub = chosen?.line.cells[0];
  const cell = chosen?.point.ref.cell;
  const head = cell && chosen?.line.cells[cell.column - 1]?.head;
  return (
    <>
      {chosen && (
        <div className="cv-return" ref={view}>
          <div className="st-return">
            <button
              className="rq-btn"
              type="button"
              onClick={() => choose(undefined)}
            >
              <ArrowLeft size={14} />
              返回数值核对
            </button>
            <b>
              {cell
                ? "文件第 " +
                  chosen.line.number +
                  " 张 · 第 " +
                  cell.row +
                  " 行 · 第 " +
                  cell.column +
                  " 列"
                : chosen.point.ref.location}
            </b>
            {cell &&
              cell.row === chosen.line.row &&
              chosen.line.key &&
              stub?.head &&
              stub.value && (
                <span className="cv-where">
                  <Words source={stub.head} />{" "}
                  <strong>
                    <Words source={stub.value} />
                  </strong>
                </span>
              )}
            {cell && cell.column !== 1 && head && (
              <span className="cv-where">
                <Words source={head} />
              </span>
            )}
          </div>
          {source(chosen.m)}
        </div>
      )}
      <div className="cv-lines" hidden={!!chosen}>
        <div className="cv-intro">
          <strong>
            定位数字{"\u3000"}
            {plan.found.join(" · ")}
          </strong>
          <span>
            {groups.length > 0 ? "列出 " + groups.flat().length + " 行" : ""}
            {catalogue.length > 0 ? "　附 " + catalogue.length + " 张原表" : ""}
          </span>
        </div>
        <p>
          点原值或列名回查。首行按列显示，首列表头与行名相同不代表实验条件一致。引用时请用作者题注。
        </p>
        {catalogue.map((m) => (
          <div key={m.groups[0].key} className="cv-gap">
            <p>原问匹配中有数字缺少完整列名。请在下表核对表头和其他行。</p>
            {source(m)}
          </div>
        ))}
        {groups.map((lines) => {
          const a = lines[0];
          const repeated =
            new Set(lines.map((x) => x.number)).size < lines.length;
          return (
            <section className="cv-bundle" key={a.number + "-" + a.row}>
              <h4>
                {a.key ? (
                  <>
                    <span>
                      <Words source={a.cells[0].head!} />
                    </span>
                    <b>
                      <Words source={a.cells[0].value!} />
                    </b>
                  </>
                ) : (
                  <b>
                    文件第 {a.number} 张 · 第 {a.row} 行
                  </b>
                )}
                {a.captionMatch !== undefined &&
                  (a.captionMatch ? (
                    <span className="cv-bound">题注含 {a.captionMatch}</span>
                  ) : (
                    <em>题注未匹配原问中的标识，单独核对</em>
                  ))}
                {repeated && <em>同表有重名行，已分别列出</em>}
              </h4>
              <div className="cv-pair">
                {lines.map((l) => (
                  <LineView
                    key={l.number + "-" + l.row}
                    line={l}
                    choose={choose}
                  />
                ))}
              </div>
            </section>
          );
        })}
        <p>
          仅在选中版本的部分表格里按字面定位。未换算单位，未核实的表头、复杂单元格和其他数值请查目录或原件。
        </p>
      </div>
    </>
  );
}
