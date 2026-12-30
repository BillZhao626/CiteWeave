import { useRef, useState } from "react";
import { ArrowUpRight, Check, Columns2, RefreshCw } from "lucide-react";
import { focusedRow, type Entry, type Quote } from "./research-data";
import { SectionName, SideBySide, Version, type Pane } from "./research-view";
import { Passage, Words } from "./research-words";
import "./research-compare.css";

type Selection = { entry: Entry; row: Quote[] };

// A focused paragraph is a reader choice, not a ranked hit. A second
// reading of the very same position is not an independent selection.
function selections(entries: Entry[]) {
  const seen = new Set<string>();
  const items: Selection[] = [];
  for (const entry of entries) {
    const row = focusedRow(entry);
    if (!row) continue;
    const ref = row[0].ref;
    const key = ref.version_id + "/" + ref.ordinal;
    if (seen.has(key)) continue;
    seen.add(key);
    items.push({ entry, row });
  }
  return items;
}

function SelectedPassage({
  item: { entry, row },
  focus,
}: {
  item: Selection;
  focus: Pane["focus"];
}) {
  const m = entry.material;
  const g = m.groups[0];
  const first = row[0].ref;
  const open = (label: string) => focus({ pin_id: entry.id, label });
  return (
    <section
      className="rq-match"
      data-pin={entry.id}
      aria-label={first.location}
    >
      <header>
        <span className="rq-focus-location">{first.location}</span>
        <button
          type="button"
          className="rq-link"
          onClick={() => open(first.label)}
        >
          原文与上下文 <ArrowUpRight size={14} />
        </button>
      </header>
      <Version g={g} />
      <SectionName material={m} group={g} />
      {row.length > 1 ? (
        <Passage pieces={row} open={open} />
      ) : (
        <button
          className="rq-focus-text"
          type="button"
          onClick={() => open(first.label)}
        >
          <Words source={row[0]} />
        </button>
      )}
    </section>
  );
}

function Compare({ items, pane }: { items: Selection[]; pane: Pane }) {
  const all = pane.topic.entries;
  const groups = all.flatMap((e) => e.material.groups);
  const byDocument =
    new Set(groups.map((g) => g.source.version_id)).size > 1 ||
    groups.some((g) => g.cells.length > 0);
  const [match, toggle] = useState(!byDocument || items.length === all.length);
  const [chosen, choose] = useState<string[]>(
    items.length === 2 ? items.map((x) => x.entry.id) : [],
  );
  const complete = chosen.length === 2;
  const board = useRef<HTMLElement>(null);
  const pair = chosen.map((id) => items.find((i) => i.entry.id === id)!);
  function change(next: string[]) {
    choose(next);
    if (next.length !== 1) {
      board.current?.scrollIntoView({ block: "start" });
      board.current?.focus({ preventScroll: true });
    }
  }
  return (
    <section
      className="rq-match-board"
      ref={board}
      aria-label="核对依据"
      tabIndex={-1}
    >
      <div className="rq-match-bar">
        {byDocument ? (
          <div className="rq-match-modes" role="group" aria-label="对照方式">
            <button
              type="button"
              aria-pressed={match}
              onClick={() => toggle(true)}
            >
              按选段
            </button>
            <button
              type="button"
              aria-pressed={!match}
              onClick={() => toggle(false)}
            >
              按文档
            </button>
          </div>
        ) : (
          <strong>
            <Columns2 size={15} /> 同一版本 · {items.length} 处选段
          </strong>
        )}
        {match && complete && items.length > 2 && (
          <button type="button" className="rq-link" onClick={() => change([])}>
            <RefreshCw size={14} /> 重新选择
          </button>
        )}
      </div>
      {!match ? (
        <SideBySide {...pane} />
      ) : complete ? (
        <>
          <div className="rq-match-columns">
            {pair.map((item) => (
              <SelectedPassage
                key={item.entry.id}
                item={item}
                focus={pane.focus}
              />
            ))}
          </div>
          <p className="rq-match-hint">
            这里只看收录时选中的段落。请到原文核对前提和例外，再判断能否比较。
            {all.length > 2 && "本次选择仅用于查看，个人判断仍属于整个议题。"}
          </p>
        </>
      ) : (
        <>
          <p role="status" className="rq-match-hint">
            {chosen.length
              ? "再选一处，对照两段原文。"
              : "选两处想一起看的原文。"}
            按收录顺序列出有选段的材料。
          </p>
          <div className="rq-match-options">
            {items.map(({ entry, row }) => {
              const active = entry.id === chosen[0];
              const g = entry.material.groups[0];
              return (
                <button
                  key={entry.id}
                  type="button"
                  aria-pressed={active}
                  data-pin={entry.id}
                  onClick={() =>
                    active ? choose([]) : change([...chosen, entry.id])
                  }
                >
                  <span className="rq-focus-location">
                    {row[0].ref.location}
                    {active && <Check size={15} />}
                  </span>
                  <span>
                    <Version g={g} />
                    <SectionName material={entry.material} group={g} compact />
                    <span className="rq-match-preview">
                      {row.map((q) => (
                        <Words key={q.ref.label} source={q} />
                      ))}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}

export function CompareSources(pane: Pane) {
  const items = pane.browse ? selections(pane.topic.entries) : [];
  if (items.length < 2) return <SideBySide {...pane} />;
  // An edit to a note can keep the view. A different scope cannot borrow it.
  const identity = JSON.stringify([
    pane.topic.topic_id,
    ...pane.topic.entries.map((x) => [x.id, x.focus_label]),
  ]);
  return <Compare key={identity} pane={pane} items={items} />;
}
