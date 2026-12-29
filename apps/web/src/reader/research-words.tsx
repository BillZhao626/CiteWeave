import { useId } from "react";
import { ArrowUpRight } from "lucide-react";
import type { Quote } from "./research-data";
export function Words({
  source,
}: {
  source: Pick<Quote, "text" | "notation">;
}) {
  return !source.notation?.length ? (
    <>{source.text}</>
  ) : (
    <>
      {source.notation.map((part, i) =>
        part.kind === "sub" ? (
          <sub key={i}>{part.value}</sub>
        ) : part.kind === "sup" ? (
          <sup key={i}>{part.value}</sup>
        ) : (
          <span key={i}>{part.value}</span>
        ),
      )}
    </>
  );
}

// A label forwards clicks to the native button for that fragment. The
// paragraph itself contains no separators, offsets or synthetic citation.
export function Passage({
  pieces,
  open,
}: {
  pieces: Quote[];
  open: (label: string) => void;
}) {
  const id = useId();
  return (
    <div className="rq-paragraph">
      <p>
        {pieces.map(({ ref, text }, i) => (
          <label key={ref.label} htmlFor={id + "-" + i}>
            {text}
          </label>
        ))}
      </p>
      <div className="rq-buttons">
        {pieces.map(({ ref }, i) => (
          <button
            type="button"
            id={id + "-" + i}
            key={ref.label}
            className="rq-piece"
            data-open={ref.label}
            data-loc={ref.location}
            aria-label={`核对 ${ref.label} ${ref.location} 第 ${i + 1} 处，共 ${pieces.length} 处`}
            onClick={() => open(ref.label)}
          >
            {ref.location} · {i + 1}/{pieces.length}
            <ArrowUpRight size={12} />
          </button>
        ))}
      </div>
    </div>
  );
}
