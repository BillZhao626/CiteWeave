import type { ReactNode } from "react";
import type { Topic } from "./research-data";
import type { MarkedPage } from "./pdf-strips";

type Place = Topic["entries"][number];

// A note records all collected pin IDs at the time it was saved. Display
// letters can be shared, and a pinned comparison can be any subset.
export function savedIds(topic: Topic) {
  const basis = topic.note?.basis;
  if (!Array.isArray(basis) || !basis.length || basis.length > 24) return;
  const then = new Set(basis);
  if (
    then.size !== basis.length ||
    basis.some((id) => typeof id !== "string" || !id)
  )
    return;
  return then;
}

function membership(topic: Topic) {
  const then = topic.changed && savedIds(topic);
  if (!then) return;
  const kept = topic.entries.filter((entry) => then.has(entry.id));
  const added = topic.entries.filter((entry) => !then.has(entry.id));
  const removed = then.size - kept.length;
  if (removed < 0 || (!removed && !added.length)) return;
  return { count: then.size, kept, added, removed };
}

// Only the note's immutable pin IDs can grant a shortcut. Neither pasted
// letters nor a later pin on the same part of a page can restore one.
export function SavedPages({
  topic,
  marks,
  selected,
  activeLink,
  open,
}: {
  topic: Topic;
  marks: MarkedPage[];
  selected?: string;
  activeLink?: React.Ref<HTMLButtonElement>;
  open: (id: string) => void;
}) {
  const then = savedIds(topic);
  if (!then || !topic.page_navigation) return null;
  const removed = membership(topic)?.removed ?? 0;
  if (marks.length < 2 && !removed) return null;
  const links = marks.flatMap(({ entries, badge, area, source }) => {
    const kept = entries.filter((e) => then.has(e.id));
    if (!kept.length) return [];
    const active = kept.find((e) => e.id === selected);
    const label =
      "查看原页 " +
      badge +
      " · " +
      source.filename +
      " · 第 " +
      area.page +
      " 页 · v" +
      source.sequence;
    return [
      <button
        key={badge}
        ref={active ? activeLink : undefined}
        type="button"
        title={label}
        aria-label={label}
        aria-pressed={!!active}
        onClick={() => open((active ?? kept[0]).id)}
      >
        {badge}
      </button>,
    ];
  });
  return links.length || removed ? (
    <div
      className="pv-note-pages"
      role="group"
      aria-label="保存判断时收录的原页"
    >
      <span>保存时的原页</span>
      {links}
      {removed > 0 && <small>原有标记中有 {removed} 条已移除</small>}
    </div>
  ) : null;
}

export function SavedLocations({
  topic,
  compact,
  children,
}: {
  topic: Topic;
  compact: boolean;
  children: (entry: Place) => ReactNode;
}) {
  const diff = membership(topic);
  const layout = compact ? "pc-locations" : undefined;
  if (!diff)
    return (
      <nav aria-label="按问题回看标记" className={layout}>
        {topic.entries.map(children)}
      </nav>
    );

  function group(label: string, entries: Place[], count: number, removed = 0) {
    const title = label + " " + count + " 条";
    const loss = removed ? "其中 " + removed + " 条已移除" : "";
    return (
      <div
        role="group"
        aria-label={[title, loss].filter(Boolean).join("，")}
        className="pc-period"
      >
        <div className="pc-period-title">
          <span>{title}</span>
          {loss && <small>{loss}</small>}
        </div>
        {entries.length > 0 && (
          <div className={layout ?? "pc-questions"}>
            {entries.map(children)}
          </div>
        )}
      </div>
    );
  }

  return (
    <nav aria-label="按问题回看标记">
      {group("保存判断时收录", diff.kept, diff.count, diff.removed)}
      {!!diff.added.length && group("后来加入", diff.added, diff.added.length)}
    </nav>
  );
}
