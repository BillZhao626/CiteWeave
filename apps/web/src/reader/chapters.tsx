import { ArrowDownRight, CornerDownRight, ListTree } from "lucide-react";
import { Pill, type Target } from "./quote";
import { ReportIndex } from "./report-index";
import type { Source } from "./service";

export type FollowChapter = (version: string, topic: string) => void;

export function ChapterMap({
  source,
  show,
  excerpt,
  follow,
  many,
}: {
  source: Source;
  show: (target: Target) => void;
  excerpt: Map<string, string>;
  follow?: FollowChapter;
  many: boolean;
}) {
  const { chapters } = source;
  if (!chapters.length) return null;
  if (source.agenda_sections?.length)
    return (
      <ReportIndex
        source={source}
        show={show}
        excerpt={excerpt}
        follow={follow}
      />
    );
  const leading = chapters.filter((s) => !s.parent);
  const children = chapters.filter((s) => s.parent);
  const max = Math.max(...leading.map((c) => c.body_blocks), 1);
  const titles = chapters.map((x) => x.label);
  const first = leading[0];
  const row = (c: Source["chapters"][number]) => {
    const title = excerpt.get(c.label);
    if (!title) return null;
    return (
      <li key={c.label} className="rd-chapter">
        <div className="rd-chapter-name">
          <button
            className="rd-section-link"
            onClick={() => show({ label: c.label, group: titles })}
          >
            {title}
          </button>
          <Pill label={c.label} group={titles} show={show} />
        </div>
        <div className="rd-chapter-rate">
          {!c.parent && (
            <span aria-hidden className="rd-meter">
              <span style={{ width: (100 * c.body_blocks) / max + "%" }} />
            </span>
          )}
          <span>{c.body_blocks.toLocaleString("zh-CN")} 块</span>
        </div>
        {c.can_focus && (
          <button
            className="rd-follow-chapter"
            aria-label={"追问章节 " + title}
            disabled={!follow}
            title={follow ? "将本节填入提问框" : "请回到最新一轮后追问"}
            onClick={() => follow?.(source.source.version_id, title.trim())}
          >
            <CornerDownRight size={13} />
            追问
          </button>
        )}
      </li>
    );
  };
  return (
    <section className="rd-outline" aria-label="主要章节">
      <div className="rd-outline-header">
        <h2>
          <ListTree size={17} />
          {many ? source.source.label : "主要章节"}
        </h2>
        <span>按可读正文块数排列</span>
      </div>
      <div className="rd-outline-grid" data-nested={!!children.length}>
        <ul>{leading.map(row)}</ul>
        {children.length > 0 && first && (
          <div className="rd-subsections">
            <h3>
              <ArrowDownRight size={15} />
              {excerpt.get(first.label)} · 子节
            </h3>
            <ul>{children.map(row)}</ul>
          </div>
        )}
      </div>
    </section>
  );
}
