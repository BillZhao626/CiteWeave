import { useState } from "react";
import {
  ArrowUpRight,
  BookOpen,
  BookmarkCheck,
  Check,
  ChevronRight,
  History,
  RefreshCw,
  ScrollText,
} from "lucide-react";
import {
  keyOf,
  ordered,
  roles,
  shortName,
  sourceRows,
  stamp,
  type Anchor,
  type EventLine,
} from "./evolution-data";
import { readingRows, type Location, type Topic } from "./research-data";
import { SourceFrame } from "./source-tables";
import { Passage, Words } from "./research-words";
import "./research-brief.css";

type Data = NonNullable<Topic["brief"]>;
type Status = Data["items"][number];
type Row = EventLine & { status?: Status; number: number };
const changed = {
  added: "新增",
  edited: "改写",
  checked: "已核对",
  revisit: "核对状态有变",
};
const hold = {
  version: "原文有新版",
  related: "关联原文有新版",
  review: "需复核",
  unchecked: "尚未核对",
};

function prepare(topic: Topic, brief: Data): Row[] | undefined {
  const states = new Map(brief.items.map((x) => [keyOf(x.origin), x]));
  const rows = ordered(topic);
  if (
    states.size !== brief.items.length ||
    states.size !== (topic.findings ?? []).length ||
    rows.filter((x) => x.note).length !== states.size
  )
    return;
  const result: Row[] = [];
  for (const item of rows) {
    const status = states.get(keyOf(item.origin));
    const expected = item.newer
      ? "version"
      : item.related
        ? "related"
        : item.note?.review
          ? "review"
          : !item.note?.checked
            ? "unchecked"
            : null;
    if (!!status !== !!item.note || (status && status.hold !== expected))
      return;
    const quotes = sourceRows(item);
    if (
      !quotes.length ||
      quotes.some((q) => q.ref.version_id !== item.group.source.version_id)
    )
      return;
    result.push({ ...item, status, number: result.length + 1 });
    states.delete(keyOf(item.origin));
  }
  return states.size ? undefined : result;
}

type Actions = {
  focus: (x: Location) => void;
  examine: (x: Anchor) => void;
  busy: boolean;
};
function Sources({ row, focus, examine, busy }: Actions & { row: Row }) {
  const [open, setOpen] = useState(false);
  const material = sourceRows(row);
  const rows = readingRows(material, row.group.role === "passage");
  const discussion = row.group.source_table?.discussion;
  const file = row.group.source;
  const see = (label: string) => {
    if (!busy) focus({ pin_id: row.entry.id, label });
  };
  return (
    <div className="rb-sources">
      <button
        type="button"
        className="rb-cite"
        disabled={busy}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <BookOpen size={14} />
        <span>{shortName(row)}</span>
        <span>
          v{file.sequence} ·{" "}
          {discussion
            ? "1 张表 · " + discussion.paragraphs.length + " 段引文"
            : rows.length + " 处"}
        </span>
        <ChevronRight size={13} />
      </button>
      {open && (
        <div className="rb-words">
          <div>
            <span>文档原文 · {file.source_sha256.slice(0, 8)}</span>
            <button disabled={busy} onClick={() => examine(row.origin)}>
              查看完整依据 <ArrowUpRight size={13} />
            </button>
          </div>
          {discussion ? (
            <SourceFrame
              group={row.group}
              material={row.entry.material}
              open={busy ? undefined : see}
            />
          ) : (
            rows.map((parts) => {
              const q = parts[0],
                id = q.ref.label;
              return parts.length > 1 ? (
                <Passage pieces={parts} key={id} open={see} />
              ) : (
                <button
                  type="button"
                  className="rb-line"
                  key={id}
                  data-open={id}
                  disabled={busy}
                  onClick={() => see(id)}
                >
                  <span>
                    {q.ref.location}
                    <ArrowUpRight size={12} />
                  </span>
                  <span>
                    <Words source={q} />
                  </span>
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}

function Compare({
  data,
  mark,
  busy,
}: {
  data: Data;
  mark: () => void;
  busy: boolean;
}) {
  const counts = (v: Status["change"]) =>
    data.items.filter((x) => x.change === v).length;
  const changedChecks = counts("checked") + counts("revisit");
  const same = !data.removed && !data.items.some((x) => x.change);
  return (
    <section className="rb-since">
      <h3>
        <History size={17} />
        {data.marked_at ? "与上次进度相比" : "研究进度"}
      </h3>
      {data.marked_at ? (
        <>
          <time dateTime={data.marked_at}>
            {new Date(data.marked_at).toLocaleString("zh-CN", {
              hour12: false,
            })}{" "}
            记录
          </time>
          <dl>
            {[
              ["新增", counts("added")],
              ["改写", counts("edited")],
              ["撤回", data.removed],
            ].map(([label, n]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{n}</dd>
              </div>
            ))}
          </dl>
          {same && <p>逐项判断没有变化。</p>}
          {!!changedChecks && <p>另有 {changedChecks} 条核对状态改变。</p>}
          {(!!data.sources_added || !!data.sources_removed) && (
            <p>
              依据新增 {data.sources_added} 组，移出 {data.sources_removed} 组。
            </p>
          )}
          {!!data.basis_changed && (
            <p>{data.basis_changed} 处表格选择有变动。</p>
          )}
        </>
      ) : (
        <p>
          记下现在读到的内容。下次打开，可以看到哪些判断改过、哪些还要再查。
        </p>
      )}
      <button
        type="button"
        className="rq-primary"
        disabled={busy || data.marked_here}
        onClick={mark}
      >
        {data.marked_here ? <Check size={15} /> : <BookmarkCheck size={15} />}
        {data.marked_here ? "已记下本次进度" : "记下本次进度"}
      </button>
      <small>只对比两次记录的差异。记进度不会替你确认判断。</small>
    </section>
  );
}
type Props = Actions & {
  topic: Topic;
  mark: () => void;
  refresh: () => void;
};
export function ResearchBrief({ topic, mark, refresh, ...actions }: Props) {
  const data = topic.brief;
  const all = data && prepare(topic, data);
  const [only, setOnly] = useState(false);
  if (!data || !all)
    return (
      <div role="alert" className="rq-alert">
        无法核实小结与依据，请重新读取议题。
        <button onClick={refresh}>重新读取</button>
      </div>
    );
  const safe = all.filter((x) => x.status && !x.status.hold);
  const held = all.filter((x) => x.status?.hold);
  const missing = all.length - safe.length - held.length;
  const count = safe.filter((x) => x.status?.change).length;
  const filter = !!count && only;
  const visible = filter ? safe.filter((x) => x.status?.change) : safe;
  const latest = !!all.find((x) => x.newer);
  const heads = new Set(safe.map((x) => x.group.source.version_id)).size;
  return (
    <div className="rb-work">
      <section className="rb-main" aria-label="已核研究小结">
        <header className="rb-heading">
          <div>
            <h3>
              <ScrollText size={19} />
              我的研究小结
            </h3>
            <p>
              据我核对过的 {safe.length} 条判断整理，涉及 {heads} 个原文版本。
            </p>
          </div>
          <div className="rb-tools">
            {!!count && (
              <button
                className="rq-btn"
                disabled={actions.busy}
                aria-pressed={filter}
                onClick={() => setOnly((x) => !x)}
              >
                {filter ? "显示全部" : "只看变动 " + count}
              </button>
            )}
            <button
              type="button"
              className="rq-btn"
              disabled={actions.busy}
              onClick={refresh}
            >
              <RefreshCw size={13} />
              刷新
            </button>
          </div>
        </header>
        {!visible.length && (
          <p className="rb-empty">
            {held.length
              ? "判断还要复核，暂不列入小结。"
              : "先在议题演进中写下判断并核对出处。"}
          </p>
        )}
        {visible.map((row, i) => {
          const note = row.note!;
          const update = row.status!.change;
          const date = stamp(row.opening);
          return (
            <div className="rb-block" key={keyOf(row.origin)}>
              {(!i || stamp(visible[i - 1].opening) !== date) && (
                <h4>{date}</h4>
              )}
              <article data-pin={row.entry.id} data-slot={row.group.key}>
                <div className="rb-role">
                  <strong>{roles[note.role]}</strong>
                  {update && <span>{changed[update]}</span>}
                  <button
                    type="button"
                    disabled={actions.busy}
                    onClick={() => actions.examine(row.origin)}
                  >
                    依据 {row.number}
                    <ArrowUpRight size={13} />
                  </button>
                </div>
                <p className="rb-judgment">{note.text}</p>
                <Sources row={row} {...actions} />
              </article>
            </div>
          );
        })}
        <footer>
          日期取自材料，新增与改写指我的研究记录。意见、会议记录和正式规范须分别核实。
        </footer>
      </section>
      <aside className="rb-side" aria-label="研究进度与待复核项">
        <Compare data={data} busy={actions.busy} mark={mark} />
        {!!held.length && (
          <section className="rb-queue">
            <h3>暂未列入 · {held.length}</h3>
            {held.map((r) => (
              <button
                type="button"
                key={keyOf(r.origin)}
                disabled={actions.busy}
                onClick={() => actions.examine(r.origin)}
              >
                <strong>
                  依据 {r.number} · {hold[r.status!.hold!]}
                  {r.status?.change ? " · " + changed[r.status.change] : ""}
                </strong>
                <span>{r.group.source.filename}</span>
                <ArrowUpRight size={14} />
              </button>
            ))}
          </section>
        )}
        {(topic.note || !!missing || latest) && (
          <section className="rb-info">
            {!!missing && <p>{missing} 组原文没有逐项判断。</p>}
            {latest && <p>部分文档有新版，旧出处仍保留。</p>}
            {topic.note && (
              <p>
                {topic.changed
                  ? "整篇笔记的依据已变，请到研究脉络复核。"
                  : "研究脉络里的整篇笔记独立保存，不随逐项判断更新。"}
                小结没有引用这段笔记。
              </p>
            )}
          </section>
        )}
      </aside>
    </div>
  );
}
