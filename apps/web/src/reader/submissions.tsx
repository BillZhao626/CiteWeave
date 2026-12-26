import { ArrowUpRight, BookOpen, ListFilter } from "lucide-react";
import type { Result } from "./service";
import type { Target } from "./quote";
import "./submissions.css";

export function Submissions({
  result,
  show,
  expanded,
}: {
  result: Result;
  show: (t: Target) => void;
  expanded: boolean;
}) {
  const { reading: b, excerpts } = result;
  const text = new Map(excerpts.map((e) => [e.label, e.text]));
  const index = new Map(b.references.map((ref) => [ref.label, ref]));
  return (
    <section className="rd-positions" aria-label="按署名核对提议">
      <details className="rd-facets">
        <summary>
          <ListFilter size={15} />
          在同一条建议内核对
          {b.focus.facets?.map((f) => (
            <span key={f.name}>{f.name}</span>
          ))}
          <small>查看检索词</small>
        </summary>
        {b.focus.origin === "matched" && (
          <p>
            没有指定比较角度时，按各方在不同建议中反复提到的同一对象和方面举例。每一方都要有至少两条，重复摘录只算一次。可在下方直接改问其他方面。
          </p>
        )}
        {b.focus.facets?.map((f) => (
          <p key={f.name}>
            <b>{f.name}</b> {f.alternatives.join(" / ")}
          </p>
        ))}
        <p>
          同一行的词任选其一。各行必须同时在一条提案及其从属条款中命中。译注不参与匹配。
        </p>
      </details>
      <div className="rd-authors">
        {b.documents.map((d) => {
          const s = d.source;
          const at = b.request.version_ids.indexOf(s.version_id);
          const rows = b.claims.filter((c) =>
            c.labels.includes(s.identity ?? ""),
          );
          return (
            <section
              className="rd-author"
              key={s.version_id}
              data-source={at % 3}
            >
              <header>
                <span>
                  {String.fromCharCode(65 + at)} ·{" "}
                  {s.version_label || s.filename}
                </span>
                {s.identity && (
                  <button
                    type="button"
                    data-ref={s.identity}
                    onClick={() =>
                      show({ label: s.identity!, group: [s.identity!] })
                    }
                  >
                    核对署名 {s.identity} <ArrowUpRight size={13} />
                  </button>
                )}
              </header>
              {rows.map((c, i) => {
                const p = d.points.find((pt) =>
                  pt.labels.every((l) => c.labels.includes(l)),
                );
                const body = p?.labels.slice(-p.continuation.length - 1) ?? [];
                const [actor, ...note] = c.text.split("　");
                const lines = c.quotes.length ? c.quotes : expanded ? body : [];
                return (
                  <div key={i} className="rd-recommend">
                    <p>
                      <strong>{actor}</strong>
                      {note.length > 0 && (
                        <>
                          {"　"}
                          {note.join("　")}
                        </>
                      )}
                    </p>
                    {lines.map((l, j) => (
                      <blockquote key={l} data-child={j > 0}>
                        {text.get(l)}
                      </blockquote>
                    ))}
                    <footer>
                      {body.map((l, j) => (
                        <button
                          className="rd-multi"
                          key={l}
                          data-ref={l}
                          type="button"
                          title={index.get(l)?.location}
                          onClick={() => show({ label: l, group: c.labels })}
                        >
                          <BookOpen size={13} />
                          {j ? "条件" : "原文"} ·{" "}
                          {index.get(l)?.location.replace(/^正文 /, "")} · {l}
                        </button>
                      ))}
                      {p?.marker && (
                        <span title={p.marker.template}>Word 自动编号</span>
                      )}
                    </footer>
                  </div>
                );
              })}
            </section>
          );
        })}
      </div>
    </section>
  );
}
