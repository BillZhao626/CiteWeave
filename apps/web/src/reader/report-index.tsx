import { BookOpen, ArrowUpRight, CornerDownRight } from "lucide-react";
import type { FollowChapter } from "./chapters";
import type { Target } from "./quote";
import type { Source } from "./service";
import "./report-index.css";

type Chapter = Source["chapters"][number];

export function ReportIndex({
  source,
  excerpt,
  show,
  follow,
}: {
  source: Source;
  excerpt: Map<string, string>;
  show: (target: Target) => void;
  follow?: FollowChapter;
}) {
  const {
    chapters,
    agenda_sections: steps,
    agenda_examples: examples,
  } = source;
  const byLabel = new Map(chapters.map((c) => [c.label, c]));
  const roots = chapters.filter((c) => !c.parent);
  const lead = roots[0];
  if (!lead || !steps?.length) return null;
  const section = (c: Chapter) => excerpt.get(c.label)?.trim() ?? "";
  const go = (c: Chapter) =>
    show({ label: c.label, group: chapters.map((x) => x.label) });
  const link = (c: Chapter) => (
    <button type="button" className="rd-intro-link" onClick={() => go(c)}>
      {section(c)}
      <sup>{c.label}</sup>
    </button>
  );
  const action = (c: Chapter) => {
    const ask = c.can_focus && follow;
    return (
      <button
        type="button"
        key={c.label}
        className="rd-chapter-action"
        onClick={() =>
          ask ? follow(source.source.version_id, section(c)) : go(c)
        }
        title={ask ? "带入问题框，继续追问" : "定位原文章节"}
      >
        {section(c)}
        {ask ? <CornerDownRight size={13} /> : <ArrowUpRight size={13} />}
      </button>
    );
  };
  const menu = steps
    .map((k) => byLabel.get(k))
    .filter((c): c is Chapter => !!c);
  const named = chapters.filter((c) => c.parent && steps.includes(c.parent));
  return (
    <section className="rd-intro" aria-label="会议导览">
      <p>
        报告中篇幅最多的是{link(lead)}，共有 {menu.length} 个直接子节。
        {roots.length > 1 && (
          <>
            其他主要章节包括
            {roots.slice(1).map((s, i) => (
              <span key={s.label}>
                {i > 0 ? "、" : ""}
                {link(s)}
              </span>
            ))}
            。
          </>
        )}
      </p>
      <div className="rd-index-grid">
        <div>
          <h2>
            <BookOpen size={15} /> {section(lead)}
          </h2>
          <div className="rd-index-topics">{menu.map(action)}</div>
        </div>
        {named.length > 0 && (
          <div className="rd-index-pick" data-example={!!examples?.length}>
            <h2>{examples?.length ? "议题实例" : "含归纳表或评估清单"}</h2>
            {named.map((c) => (
              <div key={c.label} className="rd-index-highlight">
                {action(c)}
                <button
                  type="button"
                  className="rd-index-key"
                  onClick={() => go(c)}
                  aria-label={"核对章节 " + section(c)}
                >
                  {c.label}
                  <ArrowUpRight size={12} />
                </button>
                {examples
                  ?.filter((p) => p.chapter === c.label)
                  .map((p) => {
                    const label =
                      p.labels[p.labels.length - p.continuation.length - 1];
                    const title =
                      p.record_role === "评估候选"
                        ? p.summary
                        : (p.note?.text ?? excerpt.get(label));
                    return (
                      <p key={label} className="rd-index-fact">
                        {title}{" "}
                        <button
                          type="button"
                          onClick={() => show({ label, group: p.labels })}
                          aria-label={"核查议题实例 " + label}
                        >
                          原文 {label}
                          <ArrowUpRight size={12} />
                        </button>
                      </p>
                    );
                  })}
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
