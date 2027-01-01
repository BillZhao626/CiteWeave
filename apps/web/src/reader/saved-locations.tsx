import type { ReactNode } from "react";
import type { Topic } from "./research-data";

type Place = Topic["entries"][number];

// A note records all collected pin IDs at the time it was saved. Display
// letters can be shared, and a pinned comparison can be any subset.
function membership(topic: Topic) {
  const basis = topic.note?.basis;
  if (
    !topic.changed ||
    !Array.isArray(basis) ||
    !basis.length ||
    basis.length > 24
  )
    return;
  const then = new Set(basis);
  if (
    then.size !== basis.length ||
    basis.some((id) => typeof id !== "string" || !id)
  )
    return;
  const kept = topic.entries.filter((entry) => then.has(entry.id));
  const added = topic.entries.filter((entry) => !then.has(entry.id));
  const removed = then.size - kept.length;
  if (removed < 0 || (!removed && !added.length)) return;
  return { count: then.size, kept, added, removed };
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
