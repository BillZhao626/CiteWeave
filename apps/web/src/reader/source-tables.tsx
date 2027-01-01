import { useEffect, useMemo, useRef, useState } from "react";
import type { components } from "../generated/api";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  ChevronRight,
  ArrowUpRight,
  Plus,
  Table2,
} from "lucide-react";
import { findTables, openTable } from "./source-grid";
import { planRows } from "./source-rows";
import {
  matchesTarget,
  type TableSpot,
  type TableTarget,
} from "./table-matrix";
import { RowReview } from "./row-review";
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

function Mentions({
  group,
  material,
  open,
}: {
  group: Group;
  material: Material;
  open?: (label: string) => void;
}) {
  const info = group.source_table?.discussion;
  if (!info) return null;
  const shown = info.paragraphs.length;
  return (
    <div className="st-found">
      {info.status === "unlabelled" ? (
        <p>没有可核实的题注编号，未关联其他原文。</p>
      ) : info.status === "ambiguous" ? (
        <p>可能有重号题注，未关联其他原文。</p>
      ) : (
        <>
          <header>
            <BookOpen size={15} />
            <strong>写到 {info.marker} 的原文</strong>
            <small>
              {shown} / {info.matches} 段
            </small>
          </header>
          {shown ? (
            <p>按题注编号定位，可能包含图注。请核对比较对象和试验条件。</p>
          ) : !info.matches ? (
            <p>
              可核对的普通正文中未找到这一写法。缩写、编号范围或公式可能未覆盖。
            </p>
          ) : null}
          {info.matches > shown && (
            <p>
              <em>
                另有 {info.matches - shown} 段未列出，可在正文中继续查找。
              </em>
            </p>
          )}
          <div
            className="st-texts"
            role="region"
            aria-label="同编号的原文"
            tabIndex={0}
          >
            {info.paragraphs.map(({ labels, start }) => {
              const pieces = labels.map((k) => evidence(material, k));
              const words = Array.from(pieces.map((o) => o.text).join(""));
              const end = start + Array.from(info.marker ?? "").length;
              let length = 0;
              const here =
                pieces.find((o) => {
                  length += Array.from(o.text).length;
                  return length > start;
                }) ?? pieces[0];
              const ref = here.ref;
              const content = (
                <>
                  <small>
                    {ref.location}
                    {open && <ArrowUpRight size={12} />}
                  </small>
                  <span>
                    {words.slice(0, start).join("")}
                    <mark>{words.slice(start, end).join("")}</mark>
                    {words.slice(end).join("")}
                  </span>
                </>
              );
              return (
                <div
                  className="st-mention"
                  key={labels[0]}
                  data-loc={ref.location}
                >
                  {open ? (
                    <button
                      type="button"
                      data-open={ref.label}
                      data-loc={ref.location}
                      onClick={() => open(ref.label)}
                    >
                      {content}
                    </button>
                  ) : (
                    content
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}

// Pin by physical position only when enough of the grid stays visible.
// No information about header semantics is inferred from the first row.
function useGridEdges(grid: Group["source_table"]) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!grid?.discussion || !el || typeof ResizeObserver === "undefined")
      return;
    const table = el.querySelector("table"),
      first = table?.tBodies[0]?.rows[0],
      header = table?.tHead;
    if (
      !first ||
      !header ||
      !table ||
      table.querySelector('td:not([rowspan="1"]),td:not([colspan="1"])')
    )
      return;
    const refresh = () => {
      el.style.setProperty(
        "--st-top",
        header.getBoundingClientRect().height + "px",
      );
      el.dataset.top = String(
        header.offsetHeight + first.offsetHeight < el.clientHeight / 2,
      );
      el.dataset.left = String(
        first.cells[0].offsetWidth + first.cells[1].offsetWidth <
          el.clientWidth / 2,
      );
    };
    const watch = new ResizeObserver(refresh);
    for (const node of [el, header, table, first, first.cells[1]])
      watch.observe(node);
    refresh();
    return () => {
      watch.disconnect();
      delete el.dataset.top;
      delete el.dataset.left;
      el.style.removeProperty("--st-top");
    };
  }, [grid]);
  return box;
}

export function SourceFrame({
  spot,
  group,
  material,
  open,
}: {
  spot?: TableSpot;
  group: Group;
  material: Material;
  open?: (label: string) => void;
}) {
  const grid = group.source_table;
  const box = useGridEdges(grid);
  const [wide, setWide] = useState(false);
  const selected = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!spot || !selected.current) return;
    const handle = requestAnimationFrame(() =>
      selected.current?.scrollIntoView({ block: "center", inline: "center" }),
    );
    return () => cancelAnimationFrame(handle);
  }, [spot]);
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
      <div
        className="st-point"
        key={k}
        data-label={k}
        ref={spot?.value === k ? selected : undefined}
        data-spot={
          spot?.value === k
            ? "value"
            : spot?.labels.includes(k)
              ? "label"
              : undefined
        }
      >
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
      data-wide={wide || undefined}
      data-paired={grid.discussion ? "yes" : undefined}
      aria-label={group.title}
    >
      <div className="st-guide">
        <strong>{group.title}</strong>
        {spot && (
          <span className="st-trace">
            选中 {evidence(material, spot.value).text} ·{" "}
            {evidence(material, spot.value).ref.location}（按文件顺序）
            <br />
            {spot.labels
              .filter((k) => !grid.before.includes(k))
              .map((k) => evidence(material, k).text)
              .join(" / ")}
          </span>
        )}
        {!grid.discussion && (
          <>
            <span>
              按正文出现次序编号。表外文字只按位置列出，适用范围请逐项核对。
            </span>
          </>
        )}
        {!!held && <em>{held} 格内容需核原件，未用于匹配。</em>}
      </div>
      {!!grid.before.length && (
        <div className="st-wrap" data-near="before">
          <h4>{grid.caption ? "表前题注" : "表前正文"}</h4>
          {grid.before.map(show)}
        </div>
      )}
      {grid.discussion && grid.width > 3 && (
        <div className="st-mode">
          <button
            type="button"
            className="rq-btn"
            aria-pressed={wide}
            onClick={() => setWide((v) => !v)}
          >
            {wide ? "并排对读" : "横向展开"}
          </button>
          <span>共 {grid.width} 列，表内可横向滚动</span>
        </div>
      )}
      <div className={grid.discussion ? "st-pair" : undefined}>
        <div
          ref={box}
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
                      title={
                        grid.discussion
                          ? "第 " + (i + 1) + " 行 · 第 " + c.column + " 列"
                          : undefined
                      }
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
        {grid.discussion && (
          <Mentions group={group} material={material} open={open} />
        )}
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

type Choice = components["schemas"]["TableChoice"];
type Directory = components["schemas"]["TableDirectory"];
type Listing = Directory["entries"][number];
type PickProps = {
  startAt?: TableTarget;
  reading: Reading;
  topic?: Topic;
  title: string;
  busy: boolean;
  save: (x: Change) => void;
};

function SaveTable({
  topic,
  title,
  busy,
  save,
  choice,
  material: m,
}: Omit<PickProps, "reading"> & { choice: Choice; material: Material }) {
  const g = m.groups[0];
  const count = g.source_table?.discussion?.paragraphs.length;
  const done = topic?.entries.some(
    (e) =>
      e.material.reading_id === m.reading_id &&
      e.material.groups.some((h) => h.key === g.key),
  );
  return (
    <footer className="ev-save">
      <span>
        {count === undefined
          ? "原表与相邻原文一起保存，可逐处回看"
          : count
            ? "将收录这张表和所列 " + count + " 段原文，判断由你确认。"
            : "仅收录当前原表和已显示的题注。"}
      </span>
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
            : count === undefined
              ? "收录表和原文"
              : count
                ? "收录表与引文"
                : "收录原表"}
      </button>
    </footer>
  );
}

function Review({
  entry,
  back,
  ...props
}: PickProps & { entry: Listing; back: () => void }) {
  const { reading, busy } = props;
  const result = useQuery({
    // The inline readout may still be mounted. A click must check the
    // authorized original again instead of consuming its preview cache.
    queryKey: [
      "reader",
      "table-review",
      reading.kb_id,
      reading.id,
      entry.number,
    ],
    queryFn: ({ signal }) => openTable(reading, entry, signal),
    refetchOnMount: "always",
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const m = result.data;
  const target =
    props.startAt?.number === entry.number ? props.startAt : undefined;
  const spot = target && target.value !== null ? target : undefined;
  return (
    <div className="st-review">
      <div className="st-return">
        <button type="button" className="rq-btn" disabled={busy} onClick={back}>
          <ArrowLeft size={14} />
          返回表目录
        </button>
        <span>
          文件内第 {entry.number} 张表 · {entry.height} 行 × {entry.width} 列
        </span>
      </div>
      {result.isError ? (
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
      ) : !m || result.isFetching ? (
        <p role="status">正在核对表格与引文中的题注编号…</p>
      ) : target && !matchesTarget(m, target) ? (
        <p role="alert">所选出处与本次原表不一致，请从目录重新核对。</p>
      ) : (
        <>
          <SourceFrame group={m.groups[0]} material={m} spot={spot} />
          <SaveTable
            {...props}
            choice={{
              number: entry.number,
              version_id: reading.request.version_ids[0],
              layout: "discussion-v1",
            }}
            material={m}
          />
        </>
      )}
    </div>
  );
}

function DirectoryView({
  directory,
  total,
  ...props
}: PickProps & { directory: Directory; total: number }) {
  const [at, setAt] = useState<number | undefined>(props.startAt?.number);
  const entry = directory.entries.find((x) => x.number === at);
  const [previous, setPrevious] = useState<number>();
  const focus = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    if (previous === undefined || entry) return;
    focus.current?.focus({ preventScroll: true });
    focus.current?.scrollIntoView({ block: "nearest" });
  }, [entry, previous]);
  if (entry)
    return (
      <Review
        {...props}
        entry={entry}
        back={() => {
          setPrevious(entry.number);
          setAt(undefined);
        }}
      />
    );
  return (
    <div className="st-catalogue">
      <p>
        选一张表，同时查看写到该表号的原文。文件顺序与作者的题注编号可能不同。
      </p>
      {total > directory.entries.length && (
        <p className="st-limits">
          文件共 {total} 张表，显示 {directory.entries.length}{" "}
          张。未列出的表请回原件核查。
        </p>
      )}
      <ol>
        {directory.entries.map((x) => (
          <li key={x.number}>
            <button
              type="button"
              ref={previous === x.number ? focus : undefined}
              data-number={x.number}
              disabled={props.busy}
              onClick={() => setAt(x.number)}
            >
              <span className="st-no">第 {x.number} 张</span>
              <span>{x.caption || "缺少可核对的题注"}</span>
              <small>
                {x.height} 行 × {x.width} 列
              </small>
              <ChevronRight size={16} />
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function TablePicker(props: PickProps) {
  const { reading, busy } = props;
  const [view, select] = useState<"home" | "matched" | "rows">("home");
  const result = useQuery({
    queryKey: ["reader", "source-tables", reading.kb_id, reading.id],
    queryFn: ({ signal }) => findTables(reading, signal),
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const review = useMemo(() => {
    try {
      return { plan: result.data && planRows(result.data) };
    } catch (error) {
      return { error: researchError(error) };
    }
  }, [result.data]);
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
  const dir = r.directory?.entries.length ? r.directory : null;
  return (
    <div className="ev-find st-results">
      {dir && (
        <div className="st-tabs" role="group" aria-label="查看原表的方式">
          <button
            type="button"
            disabled={busy}
            aria-pressed={view === "home"}
            onClick={() => select("home")}
          >
            <BookOpen size={14} />
            对读目录 · {dir.entries.length}
          </button>
          <button
            type="button"
            disabled={busy}
            aria-pressed={view === "matched"}
            onClick={() => select("matched")}
          >
            原问匹配 · {r.candidates.length}
          </button>
          {review.plan && (
            <button
              type="button"
              className="cv-check"
              disabled={busy}
              aria-pressed={view === "rows"}
              onClick={() => select("rows")}
            >
              数值核对
            </button>
          )}
          {review.error && (
            <small role="alert">数值核对不可用。{review.error}</small>
          )}
          {view === "home" && !r.matched && (
            <small>未匹配到原问，可直接选表</small>
          )}
        </div>
      )}
      {view === "rows" && review.plan ? (
        <RowReview
          reading={reading}
          plan={review.plan}
          key={reading.id}
          source={(m) => {
            const g = m.groups[0],
              grid = g.source_table!;
            return (
              <>
                <SourceFrame group={g} material={m} />
                <SaveTable
                  {...props}
                  material={m}
                  choice={{
                    number: grid.number,
                    version_id: g.source.version_id,
                    layout: grid.discussion ? "discussion-v1" : "context-v1",
                  }}
                />
              </>
            );
          }}
        />
      ) : dir && view !== "matched" ? (
        <DirectoryView {...props} directory={dir} total={r.total} />
      ) : (
        <>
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
            const inside = grid.rows.flatMap((row) =>
              row.flatMap((c) => c.labels),
            );
            const sample = preview(
              (above.length ? grid.before : inside).map((k) => evidence(m, k)),
              above.length ? above : in_cells,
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
                <SaveTable {...props} choice={choice} material={m} />
              </details>
            );
          })}
          {!r.matched && <p>本问没有匹配的原表。可切回正文查找相关段落。</p>}
        </>
      )}
    </div>
  );
}
