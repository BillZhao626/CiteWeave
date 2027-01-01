import { ArrowUpRight, BookOpen, FileText } from "lucide-react";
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
  contribution,
  scoped,
  expanded,
  originals,
  refs,
  show,
  filename,
}: {
  point: Point;
  compact: boolean;
  contribution?: boolean;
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
  if (contribution && !expanded) {
    // A compact link opens the first cited line and its complete ordered
    // group. Expanding keeps each exact line and citation individually visible.
    const first = point.labels[0];
    const last = point.labels[point.labels.length - 1];
    const start = refs.get(first)?.location;
    const end = refs.get(last)?.location;
    const where = first === last ? start : `${start} – ${end}`;
    return (
      <div className="rd-trace-point" data-type={point.category}>
        <div>
          <strong>{point.summary}</strong>
          <button
            type="button"
            className="rd-cite"
            aria-label={`核对原文 ${first}，${where}`}
            title={filename + " · " + where}
            onClick={() => show({ label: first, group: point.labels })}
          >
            {where} <ArrowUpRight aria-hidden size={12} />
          </button>
        </div>
        <blockquote dir="auto">
          {passage(point, originals, refs, false)}
        </blockquote>
      </div>
    );
  }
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

function Contribution({
  result,
  expanded,
  show,
  originals,
  refs,
}: {
  result: Result;
  expanded: boolean;
  show: Show;
  originals: Map<string, string>;
  refs: Map<string, Ref>;
}) {
  const { reading: b } = result;
  const answer = b.trace_answer;
  const ref = answer && refs.get(answer.label);
  const owner =
    ref && b.documents.find((d) => d.source.version_id === ref.version_id);
  const anchor = ref && owner?.points.find((p) => p.labels.includes(ref.label));
  return (
    <section className="rd-guide rd-trace" aria-label="原稿与会议记录">
      {answer && ref && owner && anchor ? (
        <>
          <section className="rd-guide-note rd-direct" aria-label="追问答案">
            <div>
              <p>{answer.text}</p>
              <button
                type="button"
                className="rd-cite"
                title={owner.source.filename + " · " + ref.location}
                aria-label={`核对这句依据 ${ref.label}，${ref.location}`}
                onClick={() => show({ label: ref.label, group: anchor.labels })}
              >
                <BookOpen aria-hidden size={14} />
                {["decision", "open"].includes(anchor.category)
                  ? "会议原文"
                  : "提案原文"}
                <span>{ref.location}</span>
                <ArrowUpRight aria-hidden size={12} />
              </button>
            </div>
          </section>
          <p className="rd-trace-context">{b.guidance}</p>
        </>
      ) : (
        <p className="rd-guide-note">
          <BookOpen aria-hidden size={16} />
          {b.guidance}
        </p>
      )}
      <div className="rd-trace-files">
        {b.documents.map(({ source, points }, index) => {
          const record = points.some((point) =>
            ["decision", "open", "mention"].includes(point.category),
          );
          const primary = points.filter(
            (point) => point.category !== "identity",
          );
          const details = primary.length
            ? points.filter((point) => point.category === "identity")
            : [];
          const render = (point: Point) => (
            <EvidenceLine
              key={point.labels[0]}
              point={point}
              compact={false}
              scoped={false}
              contribution
              expanded={expanded}
              show={show}
              refs={refs}
              originals={originals}
              filename={source.filename}
            />
          );
          return (
            <section
              key={source.version_id}
              className="rd-guide-file"
              aria-label={source.filename}
              data-role={record ? "report" : "original"}
            >
              <header>
                <b>{String.fromCharCode(65 + index)}</b>
                <strong>
                  {primary.length
                    ? record
                      ? "会议记录"
                      : "提案原稿"
                    : "文件核对"}
                </strong>
                <span>{source.filename}</span>
                <small>v{source.sequence}</small>
              </header>
              {(expanded || !primary.length ? points : primary).map(render)}
              {!expanded && !!details.length && (
                <details className="rd-trace-meta">
                  <summary>
                    {record ? "核对场次和章节" : "核对署名与原稿编号"}
                  </summary>
                  {details.map(render)}
                </details>
              )}
            </section>
          );
        })}
      </div>
    </section>
  );
}

function ComparisonContext({
  points,
  expanded,
  refs,
  originals,
  show,
}: {
  points: Point[];
  expanded: boolean;
  refs: Map<string, Ref>;
  originals: Map<string, string>;
  show: Show;
}) {
  const [lead, ...other] = points.filter((p) => p.category === "summary");
  const links = points.filter((p) => p.category === "mention");
  const line = (point: Point) => (
    <div className="rd-pair-line" key={point.labels[0]}>
      <div className="rd-pair-key">
        <strong>{point.summary}</strong>
        <span>{refs.get(point.labels[0])?.location}</span>
        <div>
          {point.labels.map((label) => (
            <Pill
              key={label}
              label={label}
              group={point.labels}
              show={show}
              description={refs.get(label)?.location}
            />
          ))}
        </div>
      </div>
      <blockquote dir="auto">
        {passage(point, originals, refs, expanded)}
      </blockquote>
    </div>
  );
  return (
    <div className="rd-pair-context">
      {line(lead)}
      {!!links.length && (
        <section aria-label="同篇指标原句">
          <h3>同篇指标原句</h3>
          {links.map(line)}
        </section>
      )}
      {other.length > 0 &&
        (expanded ? (
          other.map(line)
        ) : (
          <details>
            <summary>还有 {other.length} 段同时出现这两项读数</summary>
            {other.map(line)}
          </details>
        ))}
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
  if (
    b.guide_revision === "contributions-v1" ||
    b.guide_revision === "contributions-v2" ||
    b.guide_revision === "contributions-reply-v1"
  )
    return (
      <Contribution
        result={result}
        expanded={expanded}
        show={show}
        originals={originals}
        refs={refs}
      />
    );
  const paired = b.documents.length > 1;
  const focused = b.guide_revision === "questions-v3";
  const scoped =
    b.guide_revision === "scopes-v4" ||
    b.guide_revision === "scopes-v5" ||
    b.guide_revision === "sources-v6" ||
    b.guide_revision === "cover-list-v1" ||
    b.guide_revision === "option-check-v1" ||
    b.guide_revision === "topic-return-v1" ||
    b.guide_revision === "within-document-v1" ||
    b.guide_revision === "author-comparison-v1";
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
            {b.guide_revision === "comparison-context-v1" ? (
              <ComparisonContext
                key={b.id}
                points={points}
                show={show}
                originals={originals}
                refs={refs}
                expanded={expanded}
              />
            ) : (
              points.map((p, i) => (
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
              ))
            )}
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
