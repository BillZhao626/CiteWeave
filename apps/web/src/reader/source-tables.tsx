import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Plus, Table2 } from "lucide-react";
import { findTables } from "./source-grid";
import { preview, type Reading } from "./evolution-data";
import {
  evidence,
  researchError,
  type Material,
  type Change,
  type Group,
  type Topic,
} from "./research-data";
import { Words } from "./research-words";
import "./source-tables.css";

export function SourceFrame({
  group,
  material,
  open,
}: {
  group: Group;
  material: Material;
  open?: (label: string) => void;
}) {
  const grid = group.source_table;
  if (!grid) return null;
  const held = grid.rows.flat().filter((x) => x.held).length;
  function show(k: string) {
    const q = evidence(material, k);
    const content = (
      <>
        <small>
          {q.ref.location} {open && <ArrowUpRight size={11} />}
        </small>
        {grid?.list_items.includes(k) && <em>列表项 · 未还原序号</em>}
        <span>
          <Words source={q} />
        </span>
      </>
    );
    return (
      <div className="st-point" key={k} data-label={k}>
        {open ? (
          <button
            type="button"
            data-open={k}
            data-loc={q.ref.location}
            onClick={() => open(k)}
          >
            {content}
          </button>
        ) : (
          content
        )}
        {!!q.notation?.length && (
          <details>
            <summary>核看公式源表示</summary>
            <code>{q.text}</code>
          </details>
        )}
      </div>
    );
  }
  return (
    <section
      className="st-original"
      data-grid={grid.number}
      aria-label={group.title}
    >
      <div className="st-guide">
        <strong>{group.title}</strong>
        <span>
          按正文出现次序编号。表外文字只按位置列出，适用范围请逐项核对。
        </span>
        {!!held && <em>{held} 格内容需核原件，未用于匹配。</em>}
      </div>
      {!!grid.before.length && (
        <div className="st-wrap" data-near="before">
          <h4>{grid.caption ? "表前题注" : "表前正文"}</h4>
          {grid.before.map(show)}
        </div>
      )}
      <div
        className="st-scroll"
        role="region"
        tabIndex={0}
        aria-label="按原表行列阅读"
      >
        <table aria-label={group.title}>
          <thead>
            <tr>
              <th scope="col">行</th>
              {Array.from({ length: grid.width }, (_, i) => (
                <th key={i} scope="col">
                  列 {i + 1}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.rows.map((row, i) => (
              <tr key={i}>
                <th scope="row">{i + 1}</th>
                {row.map((c) => (
                  <td
                    key={c.column}
                    colSpan={c.colspan}
                    rowSpan={c.rowspan}
                    data-col={c.column}
                    data-held={c.held || undefined}
                  >
                    {c.held ? (
                      <em>需核原件</em>
                    ) : c.labels.length ? (
                      c.labels.map(show)
                    ) : (
                      <small>空白格</small>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!!grid.after.length && (
        <div className="st-wrap" data-near="after">
          <h4>表后正文 · 可能已转入其他议题</h4>
          {grid.after.map(show)}
        </div>
      )}
    </section>
  );
}

export function TablePicker({
  reading,
  topic,
  title,
  busy,
  save,
}: {
  reading: Reading;
  topic?: Topic;
  title: string;
  busy: boolean;
  save: (x: Change) => void;
}) {
  const result = useQuery({
    queryKey: ["reader", "source-tables", reading.kb_id, reading.id],
    queryFn: ({ signal }) => findTables(reading, signal),
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  if (result.isError)
    return (
      <p role="alert">
        {researchError(result.error)}{" "}
        <button
          type="button"
          className="rq-btn"
          disabled={busy}
          onClick={() => void result.refetch()}
        >
          重新读取
        </button>
      </p>
    );
  if (!result.data || result.isFetching)
    return <p role="status">正在核对原表、相邻段落和可用单元格…</p>;
  const r = result.data;
  return (
    <div className="ev-find st-results">
      <div className="ev-results" role="status">
        正文有 {r.total} 张表 · 可核查 {r.available} 张 · {r.matched}{" "}
        张有相同用词 · 显示 {r.candidates.length} 张
      </div>
      <p className="st-limits">
        按原问查表前文字和可读单元格。大型表格、复杂版式和解析缺口可能未收录，未匹配的内容请在原件中核对。
      </p>
      {r.candidates.map(({ choice, material: m, above, in_cells }, i) => {
        const g = m.groups[0];
        const grid = g.source_table!;
        const inside = grid.rows.flatMap((row) => row.flatMap((c) => c.labels));
        const sample = preview(
          (above.length ? grid.before : inside).map((k) => evidence(m, k)),
          above.length ? above : in_cells,
        );
        const done = topic?.entries.some(
          (e) =>
            e.material.reading_id === m.reading_id &&
            e.material.groups.some((h) => h.key === g.key),
        );
        return (
          <details className="ev-match st-match" key={g.key} open={i === 0}>
            <summary>
              <span>
                <Table2 size={15} />
                {g.title}
                <small>{m.originals.length} 处原文</small>
              </span>
              <span className="ev-example">{sample}</span>
              <small>
                {above.length ? "表前　" + above.join(" · ") : ""}
                {in_cells.length ? "　表内　" + in_cells.join(" · ") : ""}
              </small>
            </summary>
            <SourceFrame group={g} material={m} />
            <footer className="ev-save">
              <span>原表与相邻原文一起保存，可逐处回看</span>
              <button
                type="button"
                className="rq-primary"
                disabled={busy || done || (!topic && !title.trim())}
                onClick={() =>
                  save({
                    kind: "source_table",
                    table: choice,
                    kb_id: m.kb_id,
                    reading_id: m.reading_id,
                    title: topic ? undefined : title.trim(),
                    evidence_digest: m.evidence_digest,
                    slots: [g.key],
                  })
                }
              >
                <Plus size={16} />
                {done
                  ? "已收录"
                  : !topic && !title.trim()
                    ? "先填写议题名称"
                    : "收录表和原文"}
              </button>
            </footer>
          </details>
        );
      })}
      {!r.matched && <p>本问没有匹配的原表。可切回正文查找相关段落。</p>}
    </div>
  );
}
