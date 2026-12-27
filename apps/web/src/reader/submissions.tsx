import { ArrowUpRight, BookOpen, ListFilter, Search } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { canReadOpening, findOptions, type Result } from "./service";
import type { Target } from "./quote";
import type { FindStart } from "./find";
import { ProposalBrowser } from "./proposal-browser";
import "./submissions.css";

export function ProposalSection({
  heading,
  result,
  group,
  show,
}: {
  heading?: Result["reading"]["documents"][number]["points"][number]["proposal_heading"];
  result: Result;
  group: string[];
  show: (t: Target) => void;
}) {
  if (!heading) return null;
  const label = heading.label;
  const ref = result.reading.references.find((x) => x.label === label);
  return (
    <button
      className="rd-proposal-section"
      type="button"
      data-ref={label}
      aria-label={`核对小节标题 ${label} · ${ref?.location}`}
      onClick={() => show({ label, group })}
    >
      <span>
        {heading.revision === "word-opening-v1" ? "同名标题" : "小节标题"} ·{" "}
        {ref?.location} · {label} <ArrowUpRight size={13} />
      </span>
      {result.excerpts.find((x) => x.label === label)?.text}
    </button>
  );
}

export function Submissions({
  askReason,
  result,
  show,
  expanded,
  inspect,
}: {
  result: Result;
  show: (t: Target) => void;
  expanded: boolean;
  inspect: (start: FindStart) => void;
  askReason?: (label: string) => React.ReactNode;
}) {
  const { reading: b, excerpts } = result;
  const text = new Map(excerpts.map((e) => [e.label, e.text]));
  const index = new Map(b.references.map((ref) => [ref.label, ref]));
  // The map contains title positions only. No adjacent text is requested
  // until the user opens the source. Never block a committed answer on it.
  const openings = useQuery({
    ...findOptions(b, {
      section_opening: true,
      version_id: null,
      offset: 0,
      not_excerpted: true,
    }),
    enabled: canReadOpening(b),
  });
  return (
    <section className="rd-positions" aria-label="按署名核对提议">
      <div className="rd-proposal-bar">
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
            {b.documents.some((d) => d.points.some((p) => p.proposal_heading))
              ? "正文命中按同一条建议与从属条款统计。另列的章节提议只在小节标题里定位到主题，不计入正文命中。"
              : "同一行的词任选其一。各行必须同时在一条提案及其从属条款中命中。译注不参与匹配。"}
          </p>
        </details>
        {openings.isSuccess &&
          openings.data.hits.length > 0 &&
          canReadOpening(b) && (
            <button
              type="button"
              className="rd-proposal-open"
              title="只查标题和紧邻原文，不把邻段计为回答依据"
              onClick={() => inspect({ section: true })}
            >
              <BookOpen size={15} aria-hidden="true" />
              查同名小节
            </button>
          )}
        <ProposalBrowser key={b.id} result={result} />
      </div>
      <div className="rd-authors">
        {b.documents.map((d) => {
          const s = d.source;
          const at = b.request.version_ids.indexOf(s.version_id);
          const rows = b.claims.filter((c) =>
            c.labels.includes(s.identity ?? ""),
          );
          // A byline alone locates the issuer. It cannot support a proposal.
          const identityOnly =
            at >= 0 &&
            !!s.identity &&
            index.get(s.identity)?.version_id === s.version_id &&
            s.matched === 0 &&
            !d.points.length &&
            rows.length === 1 &&
            rows[0].labels.length === 1 &&
            !rows[0].quotes.length;
          const facets = b.focus.facets ?? [];
          const term =
            facets.length === 1 &&
            facets[0].alternatives.includes(facets[0].name)
              ? facets[0].name
              : "";
          const action = term ? `在原文查「${term}」` : "逐词核对原文";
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
                  {b.revision === "signed-brief-2" && !!s.matched && (
                    <span className="rd-signed-total">
                      展示 {d.points.length} 处 · 匹配 {s.matched} 处
                    </span>
                  )}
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
              <div>
                {rows.map((c, i) => {
                  const p = d.points.find((pt) =>
                    pt.labels.every((l) => c.labels.includes(l)),
                  );
                  const body =
                    p?.labels.slice(-p.continuation.length - 1) ?? [];
                  const [actor, ...note] = c.text.split("　");
                  const lines = c.quotes.length
                    ? c.quotes
                    : expanded
                      ? body
                      : [];
                  return (
                    <div
                      key={i}
                      className="rd-recommend"
                      data-byline={identityOnly}
                      data-opening={
                        p?.proposal_heading?.revision === "word-opening-v1"
                      }
                    >
                      <p>
                        <strong>
                          {b.revision === "signed-brief-2" &&
                            rows.length > 1 && (
                              <span className="rd-signed-number">{i + 1}</span>
                            )}
                          {actor}
                        </strong>
                        {note.length > 0 && (
                          <>
                            {"　"}
                            {note.join("　")}
                          </>
                        )}
                      </p>
                      <ProposalSection
                        heading={p?.proposal_heading}
                        result={result}
                        group={c.labels}
                        show={show}
                      />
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
                        {!!body[0] &&
                          (!!note.length || !!lines.length) &&
                          askReason?.(body[0])}
                        {(identityOnly || p?.proposal_heading) &&
                          facets.length > 0 && (
                            <button
                              type="button"
                              className="rd-missing-open"
                              aria-label={action + " · " + s.label}
                              onClick={() =>
                                inspect({ version: s.version_id, term })
                              }
                            >
                              <Search size={14} aria-hidden="true" />
                              {action}
                            </button>
                          )}
                        {p?.marker && (
                          <span title={p.marker.template}>Word 自动编号</span>
                        )}
                      </footer>
                    </div>
                  );
                })}
              </div>
            </section>
          );
        })}
      </div>
    </section>
  );
}
