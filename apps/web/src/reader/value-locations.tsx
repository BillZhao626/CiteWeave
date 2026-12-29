import { ArrowUpRight, ScanText, ChevronUp, ChevronDown } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import type { Result } from "./service";
import type { Target } from "./quote";
import "./value-locations.css";

// Keep the original coordinate system for proof and copy. Segment only for
// the preview, never for selection, and never split the marked phrase.
export function contextSlice(text: string, range: [number, number]) {
  const chars = Array.from(text);
  const start = chars.slice(0, range[0]).join("").length;
  const end = chars.slice(0, range[1]).join("").length;
  const segments =
    typeof Intl.Segmenter === "function"
      ? Array.from(
          new Intl.Segmenter("und", { granularity: "sentence" }).segment(text),
          (p) => p.index,
        )
      : [0];
  const first = segments.filter((i) => i <= start).length - 1;
  const last = segments.filter((i) => i < end).length - 1;
  const left = segments[first - 1] ?? 0,
    right = segments[last + 2] ?? text.length;
  return {
    start,
    end,
    left,
    right,
    from: segments[first] ?? 0,
    to: segments[last + 1] ?? text.length,
  };
}

function Passage({ text, span }: { text: string; span: [number, number] }) {
  const [full, expand] = useState(false);
  const { start, end, left, right, from, to } = contextSlice(text, span);
  const trim = left > 0 || right < text.length;
  return (
    <>
      <p
        data-before={!full && left > 0}
        data-after={!full && right < text.length}
      >
        {text.slice(full ? 0 : left, from)}
        <span className="cv-value-sentence">
          {text.slice(from, start)}
          <mark data-short={end - start <= 16}>{text.slice(start, end)}</mark>
          {text.slice(end, to)}
        </span>
        {text.slice(to, full ? text.length : right)}
      </p>
      {trim && (
        <button
          className="cv-value-more"
          type="button"
          aria-expanded={full}
          onClick={() => expand(!full)}
        >
          {full ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          {full ? "收起整段" : "展开整段"}
        </button>
      )}
    </>
  );
}

export function ValueLocations({
  result,
  show,
  collect,
}: {
  result: Result;
  show: (target: Target) => void;
  collect?: (key: string, location: string) => ReactNode;
}) {
  const refs = useRef(new Map<string, HTMLElement>());
  const { reading, condition_lines: lines = [] } = result;
  const proof = reading.condition_passages;
  if (proof?.method !== "value-locations-v1") return null;
  const items = new Map(lines.map((r) => [r.label, r.text]));
  const firsts = proof.groups.map((g) => g.references[0]);
  const labels = firsts.map((r) => r.label);
  const doc = reading.documents[0].source;
  const total = proof.matched_paragraphs!;
  return (
    <section className="cv-values" aria-label="数值出处">
      <div className="cv-value-intro">
        <div className="cv-value-head">
          <ScanText size={18} aria-hidden />
          <h2>数值出处</h2>
          <span>
            已列 {firsts.length} / {total} 段
          </span>
        </div>
        <div className="cv-value-meta">
          <span>
            {doc.filename} · v{doc.sequence}
          </span>
          {firsts.length > 1 && (
            <nav aria-label="跳到数值所在段落">
              {firsts.map((r) => (
                <button
                  key={r.label}
                  type="button"
                  onClick={() => {
                    const el = refs.current.get(r.label);
                    el?.focus({ preventScroll: true });
                    el?.scrollIntoView({ block: "start" });
                  }}
                >
                  {r.location.replace(/^正文\s+/, "")}
                </button>
              ))}
            </nav>
          )}
        </div>
      </div>
      <p className="cv-value-hint">
        显示相同数值和单位所在的句子及前后文。
        {total > firsts.length && (
          <strong>有 {total - firsts.length} 段未列出，可继续查找原文。</strong>
        )}
      </p>
      {proof.groups.map(({ references: group, match_span }) => {
        const r = group[0];
        const text = group.map((v) => items.get(v.label)).join("");
        return (
          <article
            key={r.label}
            tabIndex={-1}
            aria-label={r.location}
            ref={(el) => {
              if (el) refs.current.set(r.label, el);
              else refs.current.delete(r.label);
            }}
          >
            <div className="cv-value-bar">
              <button
                className="cv-value-original"
                type="button"
                data-quantity-ref={r.label}
                title="打开连续原文"
                aria-label={"核对 " + doc.filename + " " + r.location}
                onClick={() => show({ label: r.label, group: labels })}
              >
                {r.location.replace(/^正文\s+/, "")}
                <ArrowUpRight size={14} />
              </button>
              {r.section && <span>{r.section}</span>}
              {collect?.("condition-" + r.label, r.location)}
            </div>
            <Passage text={text} span={match_span!} />
          </article>
        );
      })}
      <p className="cv-value-hint">
        仅列出可核查的正文段落，未查表格、图像或不可读的公式。同一数字可能描述不同的实验。
      </p>
    </section>
  );
}
