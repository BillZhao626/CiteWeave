import { Table2 } from "lucide-react";
import { Printed } from "./printed";
import type { components } from "../generated/api";
import type { Result, Ref, Source } from "./service";
import type { Target } from "./quote";

type Grid = NonNullable<Source["grid"]>;
type Neighbor = components["schemas"]["NearbyBlock"];

export function groupFor(
  layout: Grid,
  row: (string | null)[] | undefined,
  column: number,
) {
  const group = [
    layout.headers[0],
    row?.[0],
    layout.headers[column],
    row?.[column],
  ];
  return [...new Set(group.filter((x): x is string => !!x))];
}

export function cellRole(layout: Grid, label: string) {
  if (layout.headers[0] === label) return "首列表头";
  if (layout.headers.includes(label)) return "字段与单位";
  if (layout.rows.some((row) => row[0] === label)) return "行名";
  return "原始值";
}

export function groupAt(layout: Grid, label: string) {
  const row = layout.rows.find((r) => r.includes(label));
  const i = (row ?? layout.headers).indexOf(label);
  return i < 0 ? [] : groupFor(layout, row, i);
}

export function citationFor(
  layout: Grid,
  item: Ref,
  source: Source["source"],
  excerpts: Result["excerpts"],
) {
  const labels = groupAt(layout, item.label);
  const content = new Map(excerpts.map((e) => [e.label, e.text]));
  if (!labels.length || !labels.every((k) => content.has(k)))
    throw new Error("reading_grid_invalid");
  const fields = labels.map((k) => "「" + content.get(k) + "」").join(" · ");
  return (
    fields +
    "\n" +
    source.filename +
    " v" +
    source.sequence +
    " · " +
    item.location
  );
}

export function cellName(ref: Ref) {
  if (!ref.cell) return ref.label;
  const address = ref.location.split(" · ").at(-1);
  return address && /^[A-Z]+\d+$/.test(address)
    ? address
    : "R" + ref.cell.row + "C" + ref.cell.column;
}

export function GridAnswer({
  doc,
  result,
  show,
  locators,
}: {
  doc: Source;
  result: Result;
  show: (t: Target) => void;
  locators: boolean;
}) {
  const grid = doc.grid;
  if (!grid) return null;
  const refs = new Map(result.reading.references.map((r) => [r.label, r]));
  const values = new Map(result.excerpts.map((e) => [e.label, e.text]));
  const name = refs.get(grid.headers[0])?.location.split(" · ")[0];
  const sheet = doc.source.format === "XLSX";
  const showCell = (
    label: string | null,
    row: (string | null)[] | undefined,
    i: number,
  ) => {
    if (!label)
      return (
        <span className="rd-grid-empty" title="空白或内容无法核实">
          未核实
        </span>
      );
    const link = refs.get(label);
    if (!link) return <span role="alert">未定位</span>;
    const value = values.get(label);
    const group = groupFor(grid, row, i);
    return (
      <button
        type="button"
        className="rd-grid-value"
        data-label={label}
        title={"核对 " + link.location + " · " + label}
        onClick={() => show({ label, group })}
        aria-label={[
          "核对",
          ...group.map((l) => values.get(l)),
          link.location,
        ].join(" ")}
      >
        <span>{value}</span>
        <small>
          {cellName(link)}
          {locators ? " · " + label : ""}
        </small>
      </button>
    );
  };
  return (
    <section className="rd-grid-card" aria-label="按行列核对">
      <header>
        <div>
          <Table2 size={17} />
          <strong>{doc.source.filename}</strong>{" "}
          <span>v{doc.source.sequence}</span>
        </div>
        <div>
          {name}
          {" · "}
          {grid.rows.length} / {grid.available_rows} 行 · {grid.headers.length}{" "}
          / {grid.available_columns} 列
        </div>
      </header>
      <div
        className="rd-grid-scroll"
        tabIndex={0}
        role="region"
        aria-label="表格摘录"
      >
        <table>
          <thead>
            <tr>
              {grid.headers.map((label, i) => (
                <th key={label} scope="col">
                  {showCell(label, undefined, i)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.rows.map((row) => (
              <tr key={row[0]}>
                {row.map((label, i) =>
                  i === 0 ? (
                    <th scope="row" key={i}>
                      {showCell(label, row, i)}
                    </th>
                  ) : (
                    <td key={i}>{showCell(label, row, i)}</td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <footer>
        {grid.headers.length +
          grid.rows.reduce((n, row) => n + row.filter(Boolean).length, 0)}{" "}
        处原文定位{" · "}
        {sheet
          ? "显示存储值，未计算公式或套用 Excel 格式。"
          : "按原文表格位置展示。"}
      </footer>
    </section>
  );
}

function columnName(index: number) {
  let name = "";
  for (let n = index; n > 0; n = Math.floor((n - 1) / 26))
    name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  return name;
}

export function TableWindow({
  match,
  rows,
  refItem,
  excel,
}: {
  match?: components["schemas"]["TextLocation"];
  rows: Neighbor[];
  refItem: Ref;
  excel: boolean;
}) {
  const items = rows.filter(
    (x) => x.cell && x.cell.frame === refItem.cell?.frame,
  );
  const ordered = (values: number[]) =>
    [...new Set(values)].sort((a, b) => a - b);
  const rs = ordered(items.map((x) => x.cell!.row));
  const cs = ordered(items.map((x) => x.cell!.column));
  return (
    <div className="rd-neighbor">
      <table aria-label="原表附近的单元格">
        <thead>
          <tr>
            <th scope="col">行</th>
            {cs.map((n) => (
              <th
                key={n}
                scope="col"
                data-coordinate={n === refItem.cell?.column}
              >
                {excel ? columnName(n) : "列 " + n}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rs.map((r) => (
            <tr key={r}>
              <th scope="row" data-coordinate={r === refItem.cell?.row}>
                {r}
              </th>
              {cs.map((c) => {
                const item = items.find(
                  (x) => x.cell?.row === r && x.cell.column === c,
                );
                return (
                  <td
                    key={c}
                    title={item?.location}
                    data-heading={!!item?.heading}
                    data-axis={c === cs[0]}
                    data-active={!!item?.selected}
                    data-missing={!item}
                  >
                    {item?.selected ? (
                      match ? (
                        <Printed
                          text={item.text}
                          target={null}
                          marks={[
                            {
                              label: refItem.label,
                              start: match.start,
                              end: match.end,
                            },
                          ]}
                        />
                      ) : (
                        <mark>{item.text}</mark>
                      )
                    ) : (
                      (item?.text ?? <span aria-label="未展示">—</span>)
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="rd-context-note">
        当前窗口显示 {items.length} 个原始单元格，保留表头和行名。
        {items.length < rs.length * cs.length
          ? "短横线表示未核实，不能按零计算。"
          : ""}
      </div>
    </div>
  );
}
