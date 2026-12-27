import { ArrowUpRight } from "lucide-react";
import type { Target } from "./quote";
import type { Point, Result } from "./service";
import "./rationale.css";

function Emphasis({ text }: { text: string }) {
  // Keep the entire item. Some authors use the first sentence as a label.
  const parts = text.match(
    /^([^.!?。！？:：]{3,90}(?:[。！？:：]|[.!?](?=\s)))([\s\S]+)$/u,
  );
  return parts ? (
    <>
      <strong>{parts[1]}</strong>
      {parts[2]}
    </>
  ) : (
    text
  );
}

function statement(p: Point) {
  return p.rationale?.endsWith("_before")
    ? p.labels.at(-1)!
    : p.labels.at(-1 - p.continuation.length)!;
}

export function RationaleView({
  result,
  show,
}: {
  result: Result;
  show: (target: Target) => void;
}) {
  const b = result.reading;
  const refs = new Map(b.references.map((r) => [r.label, r]));
  const text = new Map(result.excerpts.map((row) => [row.label, row.text]));
  const claims = new Map(b.claims.map((c) => [c.quotes[0], c]));
  function link(k: string, group: string[], title?: string) {
    const ref = refs.get(k)!;
    return (
      <button
        key={k}
        type="button"
        className="rd-why-ref"
        data-ref={k}
        title={text.get(k)}
        aria-label={["查看原文", title, k, ref.location]
          .filter(Boolean)
          .join(" ")}
        onClick={() => show({ label: k, group })}
      >
        {title && <span>{title}</span>}
        <b>{k}</b>
        {!title && <span>{ref.location}</span>}
        <ArrowUpRight size={13} aria-hidden="true" />
      </button>
    );
  }

  return (
    <div className="rd-why">
      {b.documents.map(({ source: s, points }) => {
        const who = s.identity!;
        const order = b.references
          .filter((r) => r.version_id === s.version_id)
          .map((r) => r.label);
        return (
          <section
            key={s.version_id}
            className="rd-why-source"
            aria-label={s.label + "的建议"}
          >
            <header>
              <h2>{s.label}</h2>
              <small>
                {s.version_label ?? s.filename} · v{s.sequence}
              </small>
              {link(who, order, "署名")}
            </header>
            {points.map((p) => {
              const anchor = statement(p);
              const c = claims.get(
                p.labels[p.labels.length - 1 - p.continuation.length],
              )!;
              const before = p.rationale?.endsWith("_before");
              const items = before ? c.quotes.slice(1, -1) : c.quotes.slice(1);
              const intro = before ? c.quotes[0] : undefined;
              const context = p.labels.slice(1, -c.quotes.length);
              const start = b.rationale_review?.causes.find(
                (m) => m.label === anchor,
              )?.start;
              const paragraph = text.get(anchor)!;
              const chars = start == null ? null : Array.from(paragraph);
              return (
                <article
                  key={anchor}
                  className="rd-why-entry"
                  data-id={anchor}
                  data-kind={p.rationale}
                >
                  <div className="rd-why-header">
                    <h3>{c.text}</h3>
                    <div>{context.map((k) => link(k, c.labels, "出处"))}</div>
                  </div>
                  {p.note && (
                    <p className="rd-why-note">
                      <span>建议译注</span>
                      {p.note.text}
                    </p>
                  )}
                  <div className="rd-why-body">
                    <div className="rd-why-line rd-why-anchor">
                      {link(anchor, c.labels)}
                      <p dir="auto">
                        {chars ? (
                          <>
                            {chars.slice(0, start).join("")}
                            <mark className="rd-why-reason">
                              {chars.slice(start).join("")}
                            </mark>
                          </>
                        ) : (
                          paragraph
                        )}
                      </p>
                    </div>
                    {intro && (
                      <div className="rd-why-line rd-why-intro">
                        {link(intro, c.labels)}
                        <p dir="auto">{text.get(intro)}</p>
                      </div>
                    )}
                    {items.length > 0 && (
                      <ol>
                        {items.map((k) => (
                          <li key={k} className="rd-why-line">
                            {link(k, c.labels)}
                            <p dir="auto">
                              <Emphasis text={text.get(k)!} />
                            </p>
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                </article>
              );
            })}
          </section>
        );
      })}
    </div>
  );
}
