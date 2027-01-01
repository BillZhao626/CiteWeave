import { lazy, Suspense, useRef, useState } from "react";
import { ArrowUpRight, Table2, RotateCcw } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import type { components } from "../generated/api";
import type { Brief } from "./service";
import { researchError, type Material } from "./research-data";
import { findTables, openTable } from "./source-grid";
import {
  automatic,
  inherited,
  locate,
  alongside,
  options,
  pinpoint,
  readMatrix,
  restrict,
  sameLabel,
  type Matrix,
  type Selection,
  type TableSpot,
  type TableTarget,
} from "./table-matrix";
import "./table-readout.css";

const ResearchDialog = lazy(() => import("./research-dialog"));
type Listing = components["schemas"]["TableListing"];
type Props = { reading: Brief; browse: boolean };

const transient = {
  retry: false,
  staleTime: Infinity,
  gcTime: 0,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
};

function Filter({
  title,
  values,
  value,
  choose,
}: {
  title: string;
  values: string[];
  value?: string;
  choose: (text?: string) => void;
}) {
  if (values.length < 2) return null;
  return values.length > 5 ? (
    <label className="tr-filter">
      <span>{title}</span>
      <select
        value={value ?? ""}
        onChange={(e) => choose(e.target.value || undefined)}
      >
        <option value="">全部 · {values.length}</option>
        {values.map((x) => (
          <option key={x} value={x}>
            {x}
          </option>
        ))}
      </select>
    </label>
  ) : (
    <div className="tr-filter" role="group" aria-label={title}>
      <span>{title}</span>
      <button type="button" aria-pressed={!value} onClick={() => choose()}>
        全部
      </button>
      {values.map((x) => (
        <button
          key={x}
          type="button"
          aria-pressed={value === x}
          onClick={() => choose(x)}
        >
          {x}
        </button>
      ))}
    </div>
  );
}

function returnTo(trigger: HTMLButtonElement | null) {
  // While the native modal is open, the rest of the page is inert. Restore
  // focus after it unmounts, without stealing it from a subsequent action.
  requestAnimationFrame(() => {
    if (trigger?.isConnected && document.activeElement === document.body)
      trigger.focus({ preventScroll: true });
  });
}

function Original({
  reading,
  browse,
  target,
  close,
}: Props & { target: TableTarget; close: () => void }) {
  return (
    <Suspense fallback={<span role="status">核对出处…</span>}>
      <ResearchDialog
        evolution
        single
        direct="table"
        browse={browse}
        reading={reading}
        startAt={target}
        kb={reading.kb_id}
        turn={reading.id}
        close={close}
      />
    </Suspense>
  );
}

function SourceOnly({
  manual,
  target,
  ...props
}: Props & { manual: boolean; target: TableTarget }) {
  // Manual selection is a request to read the source. Background matches
  // must not interrupt reading or move focus into a dialog.
  const [opened, show] = useState(manual);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <div className="tr-source">
      <p className="tr-note">无法可靠整理这张表的读数，请对照作者原表。</p>
      <button
        className="rd-small"
        ref={trigger}
        type="button"
        onClick={() => show(true)}
      >
        查看作者原表
        <ArrowUpRight size={13} aria-hidden="true" />
      </button>
      {opened && (
        <Original
          {...props}
          target={target}
          close={() => {
            show(false);
            returnTo(trigger.current);
          }}
        />
      )}
    </div>
  );
}

function Numbers({
  reading,
  browse,
  material,
  matrix,
  context,
  caption,
}: Props & {
  material: Material;
  context?: string;
  matrix: Matrix;
  caption: string;
}) {
  const [manual, filter] = useState<Selection>();
  const picked =
    manual ?? sameLabel(matrix, context ?? reading.request.question);
  const [target, show] = useState<TableSpot>();
  const trigger = useRef<HTMLButtonElement | null>(null);
  const { rows, columns } = restrict(matrix, picked);
  const { values, leaves } = options(matrix);
  const links = context ? [] : alongside(material, matrix, { rows, columns });
  const grid = material.groups[0].source_table!;
  const narrowed = picked.side.some(Boolean) || picked.field;
  return (
    <>
      <div className="tr-guide">
        <strong>{caption}</strong>
        <span>第 {grid.number} 张原表 · 点击数值核对表头与原格</span>
      </div>
      {links.length === 1 &&
        links.map(({ row, pairs, text, origin }) => (
          <details className="tr-link" key={origin.label + ":" + row.index}>
            <summary>
              <span>{origin.location} 也写到同一行的数值</span>
              <strong>{row.side.map((v) => v.text).join(" / ")}</strong>
              {pairs.map((c) => (
                <span key={c.index}>
                  {c.path.map((v) => v.text).join(" / ")}{" "}
                  <b>{row.values[c.index].text}</b>
                </span>
              ))}
              <span>读原段</span>
            </summary>
            <p>按表号和相同数字定位，含义请对照原文。</p>
            <blockquote>{text}</blockquote>
          </details>
        ))}
      <div className="tr-options">
        {matrix.axes.map((axis, i) => (
          <Filter
            key={axis.label}
            title={axis.text}
            values={values[i]}
            value={picked.side[i]}
            choose={(next) => {
              const side = Array.from(picked.side);
              side[i] = next;
              filter({ ...picked, side });
            }}
          />
        ))}
        <Filter
          title="列字段"
          values={leaves}
          value={picked.field}
          choose={(field) => filter({ ...picked, field })}
        />
      </div>
      <div className="tr-count">
        <span role="status">
          {!manual && narrowed && (
            <strong>
              {context ? "沿用上一轮同名项" : "仅看原问同名项"}{" "}
              {picked.side.find(Boolean)} ·{" "}
            </strong>
          )}
          {rows.length} 组 · {rows.length * columns.length} 个原值
        </span>
        {narrowed && (
          <button type="button" onClick={() => filter({ side: [] })}>
            <RotateCcw size={12} />
            还原全表
          </button>
        )}
      </div>
      {rows.length ? (
        <div
          className="tr-window"
          role="region"
          aria-label="按条件查看原值"
          tabIndex={0}
        >
          <table aria-label={caption}>
            <thead>
              <tr>
                <th scope="col">
                  {matrix.axes.map((a) => a.text).join(" / ")}
                </th>
                {columns.map((c) => (
                  <th key={c.index} scope="col">
                    {c.path.map((v) => (
                      <span key={v.label}>{v.text}</span>
                    ))}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.index}>
                  <th scope="row">
                    {r.side.map((v) => (
                      <span key={v.label}>{v.text}</span>
                    ))}
                  </th>
                  {columns.map((c) => {
                    const cell = r.values[c.index];
                    const where = [...r.side, ...c.path, cell]
                      .map((v) => v.text)
                      .join(" · ");
                    return (
                      <td key={cell.label}>
                        <button
                          type="button"
                          title={where}
                          aria-label={where + " · 回原格"}
                          data-point={cell.label}
                          onClick={(e) => {
                            trigger.current = e.currentTarget;
                            show(pinpoint(material, matrix, r, c));
                          }}
                        >
                          {cell.text}
                          <ArrowUpRight size={11} aria-hidden="true" />
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>没有同时满足这些条件的行。可还原全表检查。</p>
      )}
      <p className="tr-note">原数照录。比较前请核实正文和脚注。</p>
      {target && (
        <Original
          reading={reading}
          browse={browse}
          target={target}
          close={() => {
            show(undefined);
            returnTo(trigger.current);
          }}
        />
      )}
    </>
  );
}

function Sheet({
  manual,
  entry,
  context,
  ...props
}: Props & { manual: boolean; entry: Listing; context?: string }) {
  const { reading } = props;
  const selected = useQuery({
    queryKey: [
      "reader",
      "table-discussion",
      reading.kb_id,
      reading.id,
      entry.number,
    ],
    queryFn: ({ signal }) => openTable(reading, entry, signal),
    ...transient,
  });
  if (selected.isError)
    return (
      <p role="alert">{researchError(selected.error)} 请重新打开「找原表」。</p>
    );
  if (!selected.data || selected.isFetching)
    return <p role="status">核对行列与表头…</p>;
  const matrix = readMatrix(selected.data);
  if (
    !matrix ||
    (context && !sameLabel(matrix, context).side.includes(context))
  )
    return (
      <SourceOnly
        {...props}
        manual={manual}
        target={{
          number: entry.number,
          digest: selected.data.evidence_digest,
          value: null,
        }}
      />
    );
  return (
    <Numbers
      {...props}
      material={selected.data}
      context={context}
      matrix={matrix}
      caption={entry.caption}
    />
  );
}

export default function TableReadout(props: Props) {
  const { reading } = props;
  const [asked, setAsked] = useState(false);
  const active = asked || automatic(reading);
  const report = useQuery({
    enabled: active,
    queryKey: ["reader", "source-tables", reading.kb_id, reading.id],
    queryFn: ({ signal }) => findTables(reading, signal),
    ...transient,
  });
  const [choice, choose] = useState<number>();
  if (!active)
    return (
      <button
        className="rd-small tr-manual"
        type="button"
        onClick={() => setAsked(true)}
      >
        <Table2 size={14} />
        按条件读表
      </button>
    );
  if (report.isError)
    return <p role="alert">原表暂不可用。{researchError(report.error)}</p>;
  const data = report.data;
  const entries = data?.directory?.entries;
  if (!data || report.isFetching)
    return (
      <p className="tr-message" role="status">
        正在核对本篇的原表目录…
      </p>
    );
  if (!entries?.length)
    return <p className="tr-message">未找到可核查题注的表格。</p>;
  const hit = locate(data);
  const previous = hit ? undefined : inherited(reading, data);
  const context = choice === undefined ? previous?.term : undefined;
  const selected = entries.find(
    (e) => e.number === (choice ?? hit?.entry.number ?? previous?.entry.number),
  );
  return (
    <section className="tr-read" aria-label="按条件读表">
      <div className="tr-line">
        <h2>
          <Table2 size={16} />
          按条件读表
        </h2>
        {selected && (
          <span>
            {context
              ? "本问命中表中有上轮主题"
              : choice === undefined
                ? hit?.via
                : "手选原表"}
          </span>
        )}
        <select
          aria-label="选择作者原表"
          value={selected?.number ?? ""}
          onChange={(e) => choose(Number(e.target.value))}
        >
          <option value="">
            {selected ? "收起读数" : "按题注选表 · " + entries.length}
          </option>
          {entries.map((e) => (
            <option key={e.number} value={e.number}>
              第 {e.number} 张 · {e.caption}
            </option>
          ))}
        </select>
      </div>
      {selected && (
        <Sheet
          {...props}
          key={selected.number}
          manual={choice !== undefined}
          entry={selected}
          context={context}
        />
      )}
    </section>
  );
}
