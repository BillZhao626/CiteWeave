import { BookOpen, ArrowUpRight } from "lucide-react";
import type { Target } from "./quote";
import type { Brief } from "./service";
import { Printed } from "./printed";

export function RecordProgress({
  b,
  excerpt,
  show,
}: {
  b: Brief;
  excerpt: Map<string, string>;
  show: (t: Target) => void;
}) {
  const order = b.record_order;
  if (!order) return null;
  return (
    <div className="rd-progress">
      {[order.later, order.earlier].map((label, i) => {
        const document = b.documents.find((d) => d.source.identity === label);
        const claims = b.claims.filter((c) => c.labels[0] === label);
        const relevant =
          document?.points.filter(
            (p) => !b.focus.category || p.category === b.focus.category,
          ) ?? [];
        return (
          <section
            key={label}
            className={i ? "is-past" : ""}
            aria-label={i ? "较早记录" : "较晚记录"}
          >
            <div className="rd-progress-head">
              <span>{i ? "较早记录" : "较晚记录"}</span>
              <button
                title={"核对原文标题 " + label}
                onClick={() => show({ label, group: [label] })}
              >
                {excerpt.get(label)} <small>{label}</small>{" "}
                <ArrowUpRight size={13} />
              </button>
              <small>
                {i
                  ? "仅供回看"
                  : order.basis === "date"
                    ? "按标题日期"
                    : "按标题序号"}
              </small>
            </div>
            {!relevant.length && (
              <p className="rd-no-progress">
                {b.focus.category === "open"
                  ? "没找到直接标为待定的内容。不能由此认定所有事项已经确定。"
                  : "没有找到符合本问的明确记录。"}
              </p>
            )}
            {claims.map((claim) => {
              const id = claim.quotes[0];
              const kind = document?.points.find(
                (p) => p.labels.includes(id) && p.labels.at(-1) === id,
              )?.category;
              return (
                <div key={id} className="rd-progress-line" data-category={kind}>
                  <strong>
                    {i && kind === "open" ? "当时" : ""}
                    {claim.text}
                  </strong>
                  <p>
                    <Printed
                      text={excerpt.get(id) ?? ""}
                      target={b.focus.target}
                    />
                  </p>
                  <button
                    className="rd-multi"
                    onClick={() => show({ label: id, group: claim.labels })}
                  >
                    <BookOpen size={13} />
                    原文 {id}
                  </button>
                </div>
              );
            })}
          </section>
        );
      })}
    </div>
  );
}
