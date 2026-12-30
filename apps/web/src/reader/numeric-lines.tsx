import type { ReactNode } from "react";
import type { Passage } from "./numeric-view";

export function MarkedText({
  passage,
  start = 0,
  end = passage.text.length,
}: {
  passage: Passage;
  start?: number;
  end?: number;
}) {
  const parts: ReactNode[] = [];
  let i = start;
  for (const hit of passage.hits) {
    const after = hit.index + hit.value.length;
    if (hit.index < start || after > end) continue;
    parts.push(
      passage.text.slice(i, hit.index),
      <mark key={hit.index}>{passage.text.slice(hit.index, after)}</mark>,
    );
    i = after;
  }
  parts.push(passage.text.slice(i, end));
  return <>{parts}</>;
}

export function NumericLines({
  passage: p,
  location,
}: {
  passage: Passage;
  location: string;
}) {
  return (
    <span className="ev-lines">
      <small>
        {location}
        {p.more && " · 省略处也有命中"}
      </small>
      {p.lead > 0 && (
        <>
          <span className="ev-lead">
            <MarkedText passage={p} end={p.lead} />
          </span>
          <span className="ev-gap" aria-label="中间原文已省略">
            …
          </span>
        </>
      )}
      <span className="ev-near">
        <MarkedText passage={p} start={p.start} end={p.end} />
      </span>
      {p.end < p.text.length && <span aria-label="后文已省略"> …</span>}
    </span>
  );
}
