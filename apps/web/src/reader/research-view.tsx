import { useState, useRef, useEffect } from "react";
import {
  ArrowUpRight,
  Bookmark,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  FileText,
  MapPin,
  BookPlus,
  MinusCircle,
  Table2,
} from "lucide-react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  contextAt,
  passageSection,
  readingRows,
  evidence,
  locate,
  researchError,
  researchNames,
  tableReading,
  type Change,
  type Entry,
  type Group,
  type Location,
  type Material,
  type Topic,
} from "./research-data";

import { Passage, Words } from "./research-words";
import { CapturePreview } from "./research-capture";
import { SourceFrame } from "./source-tables";
export type Progress = { mutate: (action: Change) => void; busy: boolean };
type Focus = (pos: Location) => void;

export function nameOf(g: Group) {
  const s = g.source;
  return s.label || s.filename;
}
export function Version({ g }: { g: Group }) {
  const s = g.source;
  return (
    <span
      title={s.filename + " · v" + s.sequence + " · " + s.source_sha256}
      className="rq-version"
    >
      <FileText size={14} />
      {nameOf(g)}
      <span>
        版本 {s.sequence} · {s.source_sha256.slice(0, 8)}
      </span>
    </span>
  );
}

export function SectionName({
  material,
  group,
  compact = false,
}: {
  material: Material;
  group: Group;
  compact?: boolean;
}) {
  const title = passageSection(material, group);
  if (!title) return null;
  return (
    <span className="rq-excerpt-section" data-compact={compact || undefined}>
      <span>所在小节</span>
      <bdi dir="auto">{title}</bdi>
    </span>
  );
}

export function Byline({
  m,
  g,
  open,
}: {
  m: Material;
  g: Group;
  open?: (label: string) => void;
}) {
  if (!g.identity.length) return null;
  return (
    <div className="rq-identity">
      {g.identity.map((k) => {
        const label = evidence(m, k);
        return open ? (
          <button
            key={k}
            onClick={() => open(k)}
            title={label.ref.location + " · 查看署名或标题原文"}
          >
            {label.text}
          </button>
        ) : (
          <span key={k}>{label.text}</span>
        );
      })}
    </div>
  );
}

function Matrix({
  entry,
  g,
  open,
  mutate,
  busy,
}: { entry: Entry; g: Group; open: (label: string) => void } & Progress) {
  const register = g.role === "register";
  const { rows, conditions, metrics, warning } = tableReading(entry, g);
  function cell(label: string | null) {
    if (!label) return null;
    const item = evidence(entry.material, label);
    return (
      <button
        className="rq-cell"
        title={item.ref.location + " · 打开原文"}
        onClick={() => open(label)}
      >
        <Words source={item} />
      </button>
    );
  }
  return (
    <section
      aria-label={register ? "文件关系原表" : "原表比较"}
      className="rq-table"
    >
      <div className="rq-table-count">
        <Table2 size={16} /> 按原表核对{" "}
        {register ? (
          <span>文件状态仅适用于本表中的记录</span>
        ) : (
          <span>
            已标 {conditions.length} 项条件 · {metrics.length} 项指标
          </span>
        )}
      </div>
      <div className="rq-stretch">
        <table>
          <thead>
            <tr>
              {g.cells[0].map((k, i) => (
                <th scope="col" key={k ?? i}>
                  {k ? cell(k) : "字段"}
                </th>
              ))}
              {!register && <th scope="col">我的标注</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label} data-role={r.role} data-varies={r.different}>
                <th scope="row">{cell(r.label)}</th>
                {r.values.map((k, i) => (
                  <td key={k ?? i}>{cell(k)}</td>
                ))}
                {!register && (
                  <td>
                    <select
                      aria-label={r.name + " 的用途"}
                      disabled={busy}
                      value={r.role ?? ""}
                      onChange={(e) =>
                        mutate({
                          kind: "row",
                          pin_id: entry.id,
                          label: r.label,
                          role:
                            e.target.value === "metric"
                              ? "metric"
                              : e.target.value === "condition"
                                ? "condition"
                                : null,
                        })
                      }
                    >
                      <option value="">未标</option>
                      <option value="condition">条件</option>
                      <option value="metric">指标</option>
                    </select>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!register && <p className="rq-advice">{warning}</p>}
    </section>
  );
}

export function Bundle({
  entry,
  group: g,
  focus,
  mutate,
  busy,
  browse,
  byline = true,
}: {
  entry: Entry;
  group: Group;
  focus: Focus;
  browse?: boolean;
  byline?: boolean;
} & Progress) {
  const m = entry.material;
  const open = (label: string) => focus({ pin_id: entry.id, label });
  return (
    <section className="rq-group">
      <div className="rq-group-title">
        <span className="rq-kind" data-role={g.role}>
          {researchNames[g.role]}
        </span>
        <Version g={g} />
      </div>
      {browse && <SectionName group={g} material={m} />}
      {byline && <Byline g={g} m={m} open={open} />}
      {g.source_table ? (
        <SourceFrame group={g} material={m} open={open} />
      ) : g.cells.length ? (
        <Matrix g={g} entry={entry} open={open} mutate={mutate} busy={busy} />
      ) : (
        <div className="rq-quotes">
          {readingRows(
            g.labels.map((k) => evidence(m, k)),
            g.role === "passage",
          ).map((parts) => {
            const item = parts[0],
              label = item.ref.label;
            if (parts.length > 1)
              return <Passage key={label} pieces={parts} open={open} />;
            return (
              <button
                key={label}
                onClick={() => open(label)}
                className="rq-original"
                aria-label={"核对 " + label + " " + item.ref.location}
              >
                <span>
                  <Words source={item} />
                </span>
                <small>
                  {item.ref.location} <ArrowUpRight size={12} />
                </small>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}

export type Pane = {
  browse?: boolean;
  topic: Topic;
  focus: Focus;
  leave: () => boolean;
} & Progress;
export function ResearchTrail({
  browse,
  topic,
  focus,
  mutate,
  busy,
  leave,
}: Pane) {
  const [remove, ask] = useState("");
  return (
    <div className="rq-sequence">
      {topic.entries.map((e, i) => {
        const meta = e.material;
        return (
          <article
            className="rq-stage"
            key={e.id}
            aria-label={"依据 " + (i + 1)}
          >
            <div className="rq-stage-head">
              <span className="rq-index">{String(i + 1).padStart(2, "0")}</span>
              <Link
                to={
                  "/kb/" + meta.kb_id + "?ask=read&reading=" + meta.reading_id
                }
                title="重开这次提问"
                onClick={(ev) => {
                  if (!leave()) ev.preventDefault();
                }}
              >
                {meta.question}
                <ArrowUpRight size={15} />
              </Link>
              {topic.entries.length > 1 &&
                (remove === e.id ? (
                  <div className="rq-inline">
                    <button
                      disabled={busy}
                      onClick={() => {
                        ask("");
                        mutate({ kind: "remove", pin_id: e.id });
                      }}
                    >
                      确认移出
                    </button>
                    <button onClick={() => ask("")}>取消</button>
                  </div>
                ) : (
                  <button
                    disabled={busy}
                    className="rq-icon"
                    aria-label={"从议题移出第 " + (i + 1) + " 组依据"}
                    onClick={() => ask(e.id)}
                  >
                    <MinusCircle size={15} />
                  </button>
                ))}
            </div>
            {e.updates.map((u) => (
              <div key={u.version_id} className="rq-alert">
                {
                  meta.groups.find((g) => g.source.version_id === u.version_id)
                    ?.source.filename
                }{" "}
                有更新。仍引用版本 {u.sequence}，请复核版本 {u.latest_sequence}
                。
              </div>
            ))}
            {meta.groups.map((g, j) => (
              <Bundle
                browse={browse}
                key={g.key}
                entry={e}
                group={g}
                focus={focus}
                mutate={mutate}
                busy={busy}
                byline={
                  !j ||
                  meta.groups[j - 1].source.version_id !==
                    g.source.version_id ||
                  meta.groups[j - 1].identity.join() !== g.identity.join()
                }
              />
            ))}
          </article>
        );
      })}
    </div>
  );
}

export function SideBySide({ browse, topic, focus, mutate, busy }: Pane) {
  const versions = new Map<string, { entry: Entry; g: Group }[]>();
  for (const entry of topic.entries)
    for (const g of entry.material.groups) {
      const list = versions.get(g.source.version_id) ?? [];
      list.push({ entry, g });
      versions.set(g.source.version_id, list);
    }
  const keys = [...versions.keys()];
  const [first, pick] = useState(keys[0]);
  const [second, next] = useState(keys[1] ?? keys[0]);
  const left = versions.has(first) ? first : keys[0];
  const right =
    versions.has(second) && second !== left
      ? second
      : keys.find((k) => k !== left);
  const grid = Array.from(versions.values())
    .flat()
    .filter((x) => x.g.cells.length);
  return (
    <section className="rq-pairs" aria-label="按文档核对">
      <p className="rq-advice">
        {right
          ? "逐份核对对象、条件与指标。相同单位或百分比不能单独证明结果可比。"
          : "目前只有一个原文版本。可以加入另一份资料进行对照。"}
      </p>
      {right && (
        <div className="rq-columns">
          {[left, right].map((key, i) => {
            const all = versions.get(key)!;
            return (
              <div key={key} className="rq-column">
                <select
                  aria-label={i ? "右侧资料" : "左侧资料"}
                  value={key}
                  onChange={(e) =>
                    i ? next(e.target.value) : pick(e.target.value)
                  }
                >
                  {keys.map((k) => {
                    const g = versions.get(k)![0].g;
                    return (
                      <option
                        key={k}
                        value={k}
                        disabled={i === 1 && k === left}
                      >
                        {nameOf(g)} · v{g.source.sequence} ·{" "}
                        {g.source.source_sha256.slice(0, 8)}
                      </option>
                    );
                  })}
                </select>
                {all.map(({ entry, g }, j) =>
                  g.cells.length ? (
                    <p key={entry.id + g.key} className="rq-advice">
                      {g.role === "register"
                        ? "文件关系与原始记录见下方。"
                        : "完整原表见下方，可逐行标注。"}
                    </p>
                  ) : (
                    <Bundle
                      browse={browse}
                      key={entry.id + g.key}
                      entry={entry}
                      group={g}
                      focus={focus}
                      mutate={mutate}
                      busy={busy}
                      byline={j === 0}
                    />
                  ),
                )}
              </div>
            );
          })}
        </div>
      )}
      {grid
        .filter((x) => [left, right].includes(x.g.source.version_id))
        .map(({ entry, g }) => (
          <Bundle
            browse={browse}
            key={entry.id + g.key}
            entry={entry}
            group={g}
            focus={focus}
            mutate={mutate}
            busy={busy}
          />
        ))}
      {!right && !grid.length && (
        <p>在导读中打开另一份资料，从“研究议题”选取原文。</p>
      )}
    </section>
  );
}

export function ResearchPage({
  topic,
  pos,
  mutate,
  busy,
  back,
}: { topic: Topic; pos: Location; back: () => void } & Progress) {
  const [center, shift] = useState<number>();
  const [spot, preview] = useState<number>();
  const trigger = useRef<HTMLButtonElement>(null);
  const scroll = useRef(0);
  const goBack = () => {
    preview(undefined);
    requestAnimationFrame(() => {
      if (panel.current) panel.current.scrollTop = scroll.current;
      trigger.current?.focus({ preventScroll: true });
    });
  };
  const { group, item } = locate(topic, pos);
  const current = useRef<HTMLElement>(null);
  const titleSpot = useRef<HTMLElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const on =
    topic.marker.pin_id === pos.pin_id && topic.marker.label === pos.label;
  const q = useQuery({
    queryKey: [
      "researchWindow",
      topic.topic_id,
      topic.revision_id,
      pos.pin_id,
      pos.label,
      center,
    ],
    queryFn: ({ signal }) => contextAt(topic, pos, center, signal),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  const range = q.isError ? undefined : q.data;
  const heading = range?.source_heading;
  useEffect(() => {
    if (!range) return;
    if (center == null) current.current?.scrollIntoView({ block: "center" });
    else if (heading && center === heading.ref.ordinal)
      titleSpot.current?.scrollIntoView({ block: "center" });
    else panel.current?.scrollTo(0, 0);
  }, [range, center, heading]);
  const selected = range?.display.find((b) => b.ordinal === spot);
  return (
    <>
      {selected && (
        <CapturePreview
          topic={topic}
          pos={pos}
          seen={selected}
          center={center}
          back={goBack}
          busy={busy}
          mutate={mutate}
        />
      )}
      <div className="rq-page" hidden={!!selected}>
        <div className="rq-line">
          <button className="rq-btn" onClick={back}>
            <ChevronLeft size={15} />
            回到议题
          </button>
          <Version g={group} />
          <button
            className="rq-btn"
            disabled={
              busy ||
              on ||
              !range ||
              center !== undefined ||
              pos.label.startsWith("M")
            }
            onClick={() => mutate({ kind: "bookmark", ...pos })}
          >
            <Bookmark size={15} />
            {on ? "下次从这里继续" : "记住这处原文"}
          </button>
        </div>
        {heading && (
          <button
            type="button"
            className="rq-section-link"
            aria-label={"定位摘录所在小节 " + heading.ref.location}
            onClick={() => {
              if (titleSpot.current)
                titleSpot.current.scrollIntoView({ block: "center" });
              else shift(heading.ref.ordinal);
            }}
          >
            <span>摘录所在小节</span>
            <bdi dir="auto">{heading.text}</bdi>
            <span>
              {heading.ref.location} <ArrowUpRight size={14} />
            </span>
          </button>
        )}
        <div className="rq-paper" ref={panel}>
          {q.isPending ? (
            <p role="status">正在核对版本、位置和原文…</p>
          ) : !range ? (
            <div role="alert">{researchError(q.error)}</div>
          ) : (
            range.display.map((b) => (
              <section
                key={b.ordinal}
                ref={
                  b.selected
                    ? current
                    : b.ordinal === heading?.ref.ordinal
                      ? titleSpot
                      : undefined
                }
                data-heading-origin={
                  b.ordinal === heading?.ref.ordinal || undefined
                }
                data-chosen={b.selected}
              >
                <small>
                  {b.location}
                  {b.ordinal === heading?.ref.ordinal && (
                    <span>摘录所在小节</span>
                  )}
                  {b.selected && (
                    <>
                      <MapPin size={12} />
                      所引位置
                    </>
                  )}
                  {range.capture_starts?.includes(b.ordinal) && (
                    <button
                      type="button"
                      className="rc-collect"
                      aria-label={"收录 " + b.location}
                      title="核对这处原文和上下文后，加入当前议题"
                      disabled={busy}
                      onClick={(e) => {
                        trigger.current = e.currentTarget;
                        scroll.current = panel.current?.scrollTop ?? 0;
                        preview(b.ordinal);
                      }}
                    >
                      <BookPlus size={14} />
                      收录
                    </button>
                  )}
                </small>
                <p>
                  {b.proof ? (
                    b.fragments.map((r) =>
                      r.selected ? (
                        <mark key={r.ordinal} data-ordinal={r.ordinal}>
                          {r.text}
                        </mark>
                      ) : (
                        r.text
                      ),
                    )
                  ) : (
                    <Words source={b} />
                  )}
                </p>
                {!!b.notation?.length && (
                  <details className="ev-syntax">
                    <summary>公式源表示</summary>
                    <code>{b.text}</code>
                  </details>
                )}
              </section>
            ))
          )}
          {range && range.skipped > 0 && (
            <p>此范围另有 {range.skipped} 个未显示的内容块。</p>
          )}
        </div>
        <footer className="rq-line">
          <button
            className="rq-btn"
            disabled={range?.previous == null}
            onClick={() => shift(range?.previous ?? undefined)}
          >
            <ChevronLeft size={15} />
            上文
          </button>
          <button
            className="rq-btn"
            disabled={!range}
            onClick={() => {
              shift(undefined);
              current.current?.scrollIntoView({ block: "center" });
            }}
          >
            <BookOpen size={14} />
            {item.ref.location}
          </button>
          <button
            className="rq-btn"
            disabled={range?.next == null}
            onClick={() => shift(range?.next ?? undefined)}
          >
            下文
            <ChevronRight size={15} />
          </button>
        </footer>
      </div>
    </>
  );
}

export function Marker({
  topic,
  focus,
  compact = false,
}: {
  topic: Topic;
  focus: Focus;
  compact?: boolean;
}) {
  const { item, group } = locate(topic, topic.marker);
  if (compact)
    return (
      <button
        type="button"
        className="rq-bookmark"
        title={nameOf(group) + " · " + item.ref.location}
        aria-label="从书签继续"
        onClick={() => focus(topic.marker)}
      >
        <Bookmark size={15} />
        <span>从书签继续</span>
      </button>
    );
  return (
    <button className="rq-bookmark" onClick={() => focus(topic.marker)}>
      <span>
        <Bookmark size={15} />
        从书签继续 <ArrowUpRight size={14} />
      </span>
      <strong>
        {nameOf(group)} · {item.ref.location}
      </strong>
      <span>
        <Words source={item} />
      </span>
    </button>
  );
}
