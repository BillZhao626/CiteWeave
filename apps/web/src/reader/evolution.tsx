import { useLayoutEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getTurn } from "./service";
import { ExcerptPicker } from "./evolution-search";
import { SourceFrame } from "./source-tables";
import {
  ArrowUpRight,
  BookMarked,
  Check,
  CircleDot,
  Eye,
  FileText,
  GitBranch,
  Link2,
  NotebookPen,
  PencilLine,
  Unlink,
  X,
} from "lucide-react";
import {
  compact,
  keyOf,
  ordered,
  roles,
  same,
  type Anchor,
  type EventLine,
  type Finding,
  stamp,
  shortName,
} from "./evolution-data";
import {
  evidence,
  readingRows,
  type Location,
  type Topic,
} from "./research-data";
import { SectionName, Version, type Progress } from "./research-view";
import { Passage, Words } from "./research-words";

export type Edit = Omit<Finding, "review">;
const needs = (x: EventLine) => !!(x.newer || x.related || x.note?.review);
function Status({ item }: { item: EventLine }) {
  const f = item.note;
  return (
    <span
      className="ev-status"
      data-check={needs(item) ? "required" : f?.checked ? "done" : ""}
    >
      {needs(item) ? (
        "需复核"
      ) : f?.checked ? (
        <>
          <Check size={12} />
          我已核对
        </>
      ) : f ? (
        "未核对"
      ) : (
        "原文"
      )}
    </span>
  );
}
function Editor({
  rows,
  edit,
  draft,
  mutate,
  busy,
}: { rows: EventLine[]; draft: Edit; edit: (d?: Edit) => void } & Progress) {
  return (
    <section className="ev-edit">
      <header>
        <NotebookPen size={17} />
        我的判断
        <button
          onClick={() => edit()}
          disabled={busy}
          className="rq-icon"
          aria-label="取消编辑"
        >
          <X size={16} />
        </button>
      </header>
      <label>
        我将它归为
        <select
          value={draft.role}
          onChange={(e) =>
            edit({
              ...draft,
              checked: false,
              role: e.target.value as Finding["role"],
            })
          }
        >
          {Object.entries(roles).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <textarea
        aria-label="我的逐条判断"
        placeholder="发生了什么？写下条件和仍不确定的地方。"
        maxLength={900}
        value={draft.text}
        onChange={(e) =>
          edit({ ...draft, text: e.target.value, checked: false })
        }
      />
      {rows.length > 1 && (
        <details>
          <summary>
            <Link2 size={14} />
            关联之前的依据 · {draft.relates.length}
          </summary>
          <p>最多选 6 条。调整这条判断时，被关联的判断会提示复核。</p>
          {rows.map((r, i) => {
            if (same(r.origin, draft.origin)) return null;
            const linked = draft.relates.some((a) => same(a, r.origin));
            return (
              <label key={keyOf(r.origin)}>
                <input
                  type="checkbox"
                  checked={linked}
                  disabled={!linked && draft.relates.length >= 6}
                  onChange={() =>
                    edit({
                      ...draft,
                      checked: false,
                      relates: linked
                        ? draft.relates.filter((a) => !same(a, r.origin))
                        : [...draft.relates, r.origin],
                    })
                  }
                />
                <span>
                  {i + 1} · {shortName(r)}
                  <small>{compact(r).slice(0, 100)}</small>
                </span>
              </label>
            );
          })}
        </details>
      )}
      <footer>
        <label>
          <input
            type="checkbox"
            checked={draft.checked}
            onChange={(e) => edit({ ...draft, checked: e.target.checked })}
          />
          我核过原文
        </label>
        <button
          className="rq-primary"
          disabled={busy || !draft.text.trim()}
          onClick={() =>
            mutate({ ...draft, kind: "finding", text: draft.text.trim() })
          }
        >
          保存这条判断
        </button>
      </footer>
    </section>
  );
}

function Revisit({
  topic,
  item,
  busy,
  mutate,
}: { topic: Topic; item: EventLine } & Progress) {
  const [on, toggle] = useState(false);
  const mat = item.entry.material;
  const q = useQuery({
    queryKey: [
      "reader",
      "revisit-scope",
      topic.revision_id,
      mat.kb_id,
      mat.reading_id,
    ],
    queryFn: ({ signal }) => getTurn(mat.kb_id, mat.reading_id, signal),
    enabled: on,
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const reading = q.data?.reading;
  return (
    <div className="ev-revisit">
      <button
        className="rq-link"
        aria-expanded={on}
        onClick={() => toggle(!on)}
      >
        {on ? "收起复查" : "当时的问题与文件"}
      </button>
      {on && (
        <>
          <p>{mat.question}</p>
          {q.isPending ? (
            <p role="status">核对原始范围…</p>
          ) : q.isError ||
            !reading ||
            reading.request.question !== mat.question ||
            !reading.documents.some(
              (d) => d.source.version_id === item.group.source.version_id,
            ) ? (
            <p role="alert">无法核实旧资料，请重新打开议题。</p>
          ) : (
            <>
              <p>仅在原导读使用的 {reading.documents.length} 个版本中复查</p>
              <ExcerptPicker
                key={topic.revision_id}
                reading={reading}
                title=""
                topic={topic}
                busy={busy}
                save={mutate}
              />
            </>
          )}
        </>
      )}
    </div>
  );
}

function detailFor(x: EventLine, rows: EventLine[]) {
  return rows.filter(
    (o) =>
      o !== x &&
      (x.note?.relates.some((a) => same(a, o.origin)) ||
        o.note?.relates.some((a) => same(a, x.origin))),
  );
}

type Props = {
  topic: Topic;
  active?: Anchor;
  set: (a: Anchor) => void;
  focus: (x: Location) => void;
  browse?: boolean;
  draft?: Edit;
  edit: (e?: Edit) => void;
} & Progress;
export function Evolution({
  topic,
  browse,
  active,
  set,
  focus,
  mutate,
  busy,
  draft,
  edit,
}: Props) {
  const rows = ordered(topic);
  const [filter, narrow] = useState(false);
  const count = rows.filter(needs).length;
  const only = filter && !draft && count > 0;
  const list = only ? rows.filter(needs) : rows;
  const item =
    list.find((x) => same(x.origin, draft?.origin ?? active)) ?? list.at(-1)!;
  const { entry, origin, group, opening, note } = item;
  const open = (label: string) => focus({ pin_id: entry.id, label });
  const links = detailFor(item, rows);
  const priority = browse ? entry.focus_label : undefined;
  const originals = useRef<HTMLDivElement>(null);
  // The selected quotation may follow many paragraphs discussing other
  // conditions. Scroll this view alone. Leave alerts and the controls in place.
  const editing = !!draft;
  useLayoutEffect(() => {
    const box = originals.current;
    if (!priority || editing || !box) return;
    const target = box.querySelector<HTMLElement>('[data-priority="true"]');
    if (!target) return;
    const view = box.getBoundingClientRect(),
      row = target.getBoundingClientRect();
    if (row.top < view.top || row.bottom > view.bottom)
      box.scrollTop +=
        row.top - view.top - Math.max(0, (box.clientHeight - row.height) / 2);
  }, [priority, editing, entry.id]);
  const chosenCard = useRef<HTMLButtonElement>(null);
  const events = useRef<HTMLDivElement>(null);
  // Keep a newly collected source (or its edited interpretation) visible
  // inside its own list. Do not move the reader or steal keyboard focus.
  useLayoutEffect(() => {
    if (!entry.focus_label) return;
    const list = events.current,
      current = chosenCard.current;
    if (!list || !current) return;
    const bounds = list.getBoundingClientRect(),
      card = current.getBoundingClientRect();
    if (card.top < bounds.top || card.bottom > bounds.bottom) {
      list.scrollTop +=
        card.top - bounds.top - Math.max(8, (bounds.height - card.height) / 2);
    }
  }, [entry.id, entry.focus_label, note?.text, only]);
  function start() {
    edit({
      origin,
      text: note?.text ?? "",
      role: note?.role ?? "reading",
      relates: note?.relates ?? [],
      checked: false,
    });
  }
  return (
    <div className="ev-work">
      <div className="ev-line">
        <div className="ev-caption">
          <strong>
            <GitBranch size={16} />
            议题演进
          </strong>
          <span>
            {rows.length} 条依据 · {topic.findings?.length ?? 0} 条逐项判断
          </span>
          {count > 0 && (
            <button
              disabled={!!draft}
              aria-pressed={only}
              onClick={() => {
                narrow(!only);
                if (!only) set(rows.find(needs)!.origin);
              }}
            >
              {only ? "显示全部" : count + " 条需复核"}
            </button>
          )}
        </div>
        <div className="ev-events" ref={events}>
          {list.map((x, i) => {
            const chosen = same(item.origin, x.origin);
            const first = !i || stamp(list[i - 1].opening) !== stamp(x.opening);
            return (
              <div className="ev-node" key={keyOf(x.origin)}>
                {first && (
                  <div className="ev-date">
                    <CircleDot size={14} />
                    {stamp(x.opening)}
                  </div>
                )}
                <button
                  className="ev-event"
                  ref={chosen ? chosenCard : undefined}
                  aria-pressed={chosen}
                  disabled={!!draft || busy}
                  onClick={() => set(x.origin)}
                  data-file={x.group.source.filename}
                  data-slot={x.group.key}
                >
                  <span className="ev-event-head">
                    <span>{rows.indexOf(x) + 1}</span>
                    <b>
                      {x.note ? "我的判断 · " + roles[x.note.role] : "原文摘录"}
                    </b>
                    <Status item={x} />
                  </span>
                  {browse && (
                    <SectionName
                      group={x.group}
                      material={x.entry.material}
                      compact
                    />
                  )}
                  <span className="ev-claim">{compact(x)}</span>
                  <small>
                    <FileText size={13} />
                    {shortName(x)}
                  </small>
                </button>
              </div>
            );
          })}
        </div>
      </div>
      <div className="ev-evidence" key={keyOf(item.origin)}>
        <header>
          <Eye size={17} />
          <strong>核对依据 {rows.indexOf(item) + 1}</strong>
          <Status item={item} />
        </header>
        <div
          className="ev-panel"
          data-centered={priority && !draft ? "true" : undefined}
        >
          {needs(item) && (
            <p className="ev-miss">
              {item.newer
                ? "这份材料有更新的可用版本。此处仍是保存时的版本。"
                : item.related
                  ? "关联依据有更新的可用版本，请核对后再使用。"
                  : "相关判断有变动，旧内容保留，等待你复核。"}
            </p>
          )}
          {draft ? (
            <Editor
              rows={rows}
              draft={draft}
              edit={edit}
              busy={busy}
              mutate={mutate}
            />
          ) : (
            <div className="ev-control">
              <button className="rq-btn" disabled={busy} onClick={start}>
                <PencilLine size={15} />
                {note ? "编辑判断" : "写下判断"}
              </button>
              {entry.focus_label && (
                <button
                  className="rq-btn"
                  onClick={() => open(entry.focus_label!)}
                  disabled={busy}
                >
                  <BookMarked size={14} />
                  选中位置 ·{" "}
                  {evidence(entry.material, entry.focus_label).ref.location}
                </button>
              )}
              {note && !note.checked && !item.newer && !item.related && (
                <button
                  className="rq-btn"
                  disabled={busy}
                  onClick={() =>
                    mutate({
                      kind: "finding",
                      text: note.text,
                      role: note.role,
                      checked: true,
                      origin,
                      relates: note.relates,
                    })
                  }
                >
                  <Check size={14} />
                  已复核
                </button>
              )}
              {note && (
                <button
                  className="rq-link"
                  disabled={busy}
                  onClick={() => {
                    if (
                      window.confirm(
                        "撤回这条个人判断？原文仍会保留，关联判断需重新核对。",
                      )
                    )
                      mutate({ kind: "withdraw", origin });
                  }}
                >
                  <Unlink size={13} />
                  撤回判断
                </button>
              )}
            </div>
          )}
          <div className="ev-doc">
            <Version g={group} />
            {opening ? (
              <div className="ev-opening">
                {opening.lines.map((v) => (
                  <button
                    key={v.ref.label}
                    data-open={v.ref.label}
                    onClick={() => open(v.ref.label)}
                  >
                    <span>{v.text}</span>
                    <ArrowUpRight size={13} />
                  </button>
                ))}
              </div>
            ) : (
              <small>没有确认材料日期。未按收录时间推断。</small>
            )}
            <Revisit
              topic={topic}
              item={item}
              busy={busy || !!draft}
              mutate={mutate}
            />
          </div>
          {links.length > 0 && (
            <div className="ev-links">
              <span>
                <Link2 size={14} /> 已关联
              </span>
              {links.map((l) => (
                <button
                  key={keyOf(l.origin)}
                  disabled={!!draft || busy}
                  title={compact(l)}
                  onClick={() => {
                    narrow(false);
                    set(l.origin);
                  }}
                >
                  依据 {rows.indexOf(l) + 1} <ArrowUpRight size={13} />
                </button>
              ))}
            </div>
          )}
          <div className="ev-original">
            <h3>
              文档原文 <small>点选位置，查看上下文</small>
            </h3>
            {browse && <SectionName group={group} material={entry.material} />}
            <div
              className="ev-flow"
              ref={originals}
              role={priority ? "region" : undefined}
              aria-label={priority ? "收录时选中的原段及上下文" : undefined}
              tabIndex={priority ? 0 : undefined}
            >
              {group.source_table ? (
                <SourceFrame
                  group={group}
                  material={entry.material}
                  open={open}
                />
              ) : (
                readingRows(
                  Array.from(new Set([...group.identity, ...group.labels])).map(
                    (k) => evidence(entry.material, k),
                  ),
                  group.role === "passage",
                ).map((pieces) => {
                  const q = pieces[0],
                    k = q.ref.label;
                  if (pieces.length > 1)
                    return (
                      <div
                        className="ev-row"
                        key={k}
                        data-priority={k === priority || undefined}
                      >
                        <Passage pieces={pieces} open={open} />
                      </div>
                    );
                  return (
                    <div
                      className="ev-row"
                      key={k}
                      data-priority={k === priority || undefined}
                    >
                      <button
                        onClick={() => open(k)}
                        data-open={k}
                        data-loc={q.ref.location}
                      >
                        <small>
                          {q.ref.location} <ArrowUpRight size={12} />
                        </small>
                        <span>
                          <Words source={q} />
                        </span>
                      </button>
                      {!!q.notation?.length && (
                        <details>
                          <summary>核看公式源表示</summary>
                          <code>{q.text}</code>
                        </details>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
