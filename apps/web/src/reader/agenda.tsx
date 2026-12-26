import { ArrowDownLeft, BookOpen } from "lucide-react";
import { Pill, type Target } from "./quote";
import "./minutes.css";
import type { Point, Result } from "./service";

// An agenda's quotation starts with the line introducing its options.
const lead = (point: Point) =>
  point.labels[point.labels.length - point.continuation.length - 1];

function grouped(points: Point[]) {
  // The checked result may revisit a topic later for its action items.
  // Group adjacent records only, preserving the server's source order.
  const groups: [string, Point[]][] = [];
  for (const point of points) {
    const key = point.labels[0];
    const last = groups.at(-1);
    if (last && last[0] === key) last[1].push(point);
    else groups.push([key, [point]]);
  }
  return groups;
}

// Only the heading's original number can be used as a shortcut. Its index
// in the filtered answer may no longer be its index in the record.
function itemNumber(title: string) {
  return title.match(
    /^(?:#{1,6}\s+)?(?:议题|议程|专题)?\s*([1-9]\d?|[一二三四五六七八九十]+)\s*[、.．:：)）]/u,
  )?.[1];
}

export function AgendaNotes({
  result,
  show,
  prompt,
}: {
  result: Result;
  show: (target: Target) => void;
  prompt?: (q: string) => void;
}) {
  const { reading: b } = result;
  const structured = !!b.focus.minutes_view;
  const visibleHeading = (value: string) =>
    structured
      ? value
          .trim()
          .replace(/^#{1,6}\s+/u, "")
          .replace(/^(\*\*|__)(.+)\1$/u, "$2")
          .trim()
      : value;
  const lines = new Map(result.excerpts.map((x) => [x.label, x.text]));
  const proof = new Map(b.claims.map((c) => [c.quotes[0], c]));
  return (
    <section
      className="rd-agenda"
      data-recorded={structured || undefined}
      data-pair={(structured && b.documents.length === 2) || undefined}
      aria-label="按议题读纪要"
    >
      {b.documents.map(({ source, points }) => {
        const slot = b.request.version_ids.indexOf(source.version_id);
        const code = String.fromCharCode(65 + slot);
        const prefix =
          b.request.version_ids.length > 1 ? "只看 " + code + "，" : "";
        return (
          <section className="rd-agenda-record" key={source.version_id}>
            <div className="rd-agenda-date">
              <span className="rd-index">{code}</span>
              <strong>{visibleHeading(source.label)}</strong>
              {source.identity && (
                <Pill
                  label={source.identity}
                  show={show}
                  description="核对会议记录"
                />
              )}
              <span>{source.filename}</span>
            </div>
            {!points.length && b.documents.length > 1 && (
              <p className="rd-no-progress">这份记录中未定位到对应内容。</p>
            )}
            {grouped(points).map(([key, rows]) => {
              const title = visibleHeading((lines.get(key) ?? "").trim());
              const number = itemNumber(title);
              const bare = rows[0].labels.length === 1;
              const findOpen =
                !b.focus.category &&
                rows.length > 1 &&
                rows.some((row) => row.category === "open");
              const follow =
                number &&
                !bare &&
                (findOpen ||
                  b.focus.category ||
                  b.focus.topic ||
                  (structured && b.focus.minutes_view !== "record")) &&
                prefix +
                  "第" +
                  number +
                  "个议题" +
                  (findOpen ? "还有哪些没定？" : "有哪些记录？");
              const showTitle =
                bare || structured
                  ? title
                  : title.replace(/\s+--+[^-\n]{1,64}$/u, "").trim();
              return (
                <article key={lead(rows[0])}>
                  <div className="rd-agenda-topic">
                    <h3>
                      {showTitle}
                      <Pill
                        label={key}
                        group={[...new Set(rows.flatMap((r) => r.labels))]}
                        show={show}
                        description="核对原议题"
                      />
                    </h3>
                    {bare && (
                      <span className="rd-agenda-bare">
                        {proof.get(key)?.text}
                      </span>
                    )}
                    {prompt && follow && (
                      <button
                        className="rd-agenda-follow"
                        type="button"
                        onClick={() => prompt(follow)}
                        title={"填入追问　" + follow}
                        aria-label={"填入追问，" + follow}
                      >
                        {findOpen ? "问待议事项" : "看完整议题"}
                        <ArrowDownLeft size={13} />
                      </button>
                    )}
                  </div>
                  {!bare &&
                    rows.map((p, i) => {
                      const target = lead(p);
                      const c = proof.get(target)!;
                      const section =
                        p.labels.length >= 3 ? p.labels[1] : undefined;
                      const preceding = rows[i - 1];
                      return (
                        <div key={target}>
                          {section &&
                            (!preceding ||
                              preceding.labels.length < 3 ||
                              preceding.labels[1] !== section) && (
                              <div className="rd-agenda-part">
                                {visibleHeading(lines.get(section) ?? "")}
                                <Pill
                                  label={section}
                                  group={c.labels}
                                  show={show}
                                  description="核对小节"
                                />
                              </div>
                            )}
                          <div
                            className="rd-agenda-detail"
                            data-category={p.category}
                            data-line={target}
                          >
                            <strong>{c.text}</strong>
                            <div
                              className={
                                c.quotes.length > 1
                                  ? "rd-option-lines"
                                  : undefined
                              }
                            >
                              {c.quotes.map((key) => (
                                <p key={key}>
                                  {lines.get(key)}{" "}
                                  <button
                                    className="rd-multi"
                                    type="button"
                                    title="查看原句和所属议题"
                                    data-ref={key}
                                    onClick={() =>
                                      show({ label: key, group: c.labels })
                                    }
                                  >
                                    <BookOpen size={13} />
                                    原文 {key}
                                  </button>
                                </p>
                              ))}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                </article>
              );
            })}
          </section>
        );
      })}
    </section>
  );
}
