import { BookOpen, FileText } from "lucide-react";
import type { Result, Point, Ref } from "./service";
import { Pill, type Target } from "./quote";
import "./section-guide.css";

type Show = (t: Target) => void;

// Python records Unicode codepoints, not UTF-16 offsets. Adjacent Word
// fragments concatenate exactly. Separate paragraphs keep a visible break.
export function passage(
  point: Point,
  originals: Map<string, string>,
  refs: Map<string, Ref>,
  expanded: boolean,
) {
  const all = point.labels
    .map((label, index) => {
      const sibling =
        index > 0 &&
        refs.get(label)?.location ===
          refs.get(point.labels[index - 1])?.location;
      return (index && !sibling ? "\n" : "") + (originals.get(label) ?? "");
    })
    .join("");
  const range = point.display_range;
  if (!range) return all;
  const chars = Array.from(all);
  const core = chars.slice(range.start, range.end).join("");
  if (!expanded) return core;
  return (
    <>
      {chars.slice(0, range.start).join("")}
      <mark>{core}</mark>
      {chars.slice(range.end).join("")}
    </>
  );
}

function values(
  point: Point,
  originals: Map<string, string>,
  refs: Map<string, Ref>,
) {
  // Only change typography for short, separate numeric literals. Never
  // concatenate parts of a split word or infer a row from its display label.
  if (point.display_range || point.category !== "finding") return;
  const items = point.labels.map((k) => originals.get(k) ?? "");
  const places = point.labels.map((k) => refs.get(k)?.location);
  if (
    point.labels.length > 2 ||
    !places.every(Boolean) ||
    new Set(places).size !== places.length ||
    !items.every((s) => /^-?\d{1,18}(\.\d{1,18})?$/.test(s))
  )
    return;
  return items;
}

function EvidenceLine({
  point,
  compact,
  scoped,
  expanded,
  originals,
  refs,
  show,
  filename,
}: {
  point: Point;
  compact: boolean;
  scoped: boolean;
  expanded: boolean;
  originals: Map<string, string>;
  refs: Map<string, Ref>;
  show: Show;
  filename: string;
}) {
  const numbers = compact && !expanded && values(point, originals, refs);
  const link = (key: string) => (
    <Pill
      key={key}
      label={key}
      group={point.labels}
      show={show}
      description={filename + " · " + refs.get(key)?.location}
    />
  );
  if (scoped && !point.display_range && !expanded) {
    // The clickable unit is the paragraph beside it. Adjacent chunks of
    // the same paragraph must still form a single uninterrupted sentence.
    const runs: { place: string; keys: string[] }[] = [];
    for (const k of point.labels) {
      const place = refs.get(k)?.location ?? "";
      const last = runs.at(-1);
      if (place && last?.place === place) last.keys.push(k);
      else runs.push({ place, keys: [k] });
    }
    return (
      <div className="rd-statement" data-type={point.category}>
        <div>{point.summary}</div>
        {runs.map(({ keys }) => (
          <div className="rd-statement-source" key={keys[0]}>
            <blockquote dir="auto">
              {keys.map((k) => originals.get(k) ?? "").join("")}
            </blockquote>
            <span>{keys.map(link)}</span>
          </div>
        ))}
      </div>
    );
  }
  return (
    <div
      className="rd-guide-item"
      data-type={point.category}
      data-numbers={numbers ? "true" : undefined}
    >
      <div>
        <span>{point.summary}</span>
        {!numbers && point.labels.map(link)}
      </div>
      <blockquote dir="auto">
        {numbers
          ? numbers.map((s, i) => (
              <span key={point.labels[i]}>
                {s} {link(point.labels[i])}
              </span>
            ))
          : passage(point, originals, refs, expanded)}
      </blockquote>
    </div>
  );
}

export function SectionGuide({
  result,
  expanded,
  show,
}: {
  result: Result;
  expanded: boolean;
  show: Show;
}) {
  const { reading: b } = result;
  const refs = new Map(b.references.map((r) => [r.label, r]));
  const originals = new Map(result.excerpts.map((e) => [e.label, e.text]));
  const paired = b.documents.length > 1;
  const focused = b.guide_revision === "questions-v3";
  const scoped =
    b.guide_revision === "scopes-v4" ||
    b.guide_revision === "scopes-v5" ||
    b.guide_revision === "sources-v6" ||
    b.guide_revision === "topic-return-v1";
  return (
    <section
      className="rd-guide"
      data-focused={focused || undefined}
      data-scoped={scoped || undefined}
      aria-label="按所选原文阅读"
    >
      <p className="rd-guide-note">
        <BookOpen aria-hidden size={16} />
        {b.guidance}
      </p>
      <div className="rd-guide-pages" data-paired={paired}>
        {b.documents.map(({ source, points }, n) => (
          <section
            className="rd-guide-file"
            key={source.version_id}
            aria-label={source.filename}
          >
            <header>
              {paired ? (
                <b>{String.fromCharCode(65 + n)}</b>
              ) : (
                <FileText aria-hidden size={15} />
              )}
              <strong>{source.filename}</strong>
              <small>v{source.sequence}</small>
            </header>
            {points.map((p, i) => (
              <EvidenceLine
                key={i}
                point={p}
                compact={focused}
                scoped={scoped}
                expanded={expanded}
                originals={originals}
                refs={refs}
                show={show}
                filename={source.filename}
              />
            ))}
          </section>
        ))}
      </div>
    </section>
  );
}

export function DraftNotice({ result, show }: { result: Result; show: Show }) {
  const titles = result.reading.draft_titles;
  if (!titles?.length) return null;
  return (
    <p className="rd-guide-note rd-draft-note">
      <span>
        引用的会议报告含草案，正式要求请核对适用版本的规范。{" "}
        {titles.map((k) => (
          <Pill
            key={k}
            label={k}
            group={titles}
            show={show}
            description="核对报告标题"
          />
        ))}
      </span>
    </p>
  );
}
