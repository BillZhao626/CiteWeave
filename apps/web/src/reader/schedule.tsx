import { ArrowUpRight, Clock3 } from "lucide-react";
import type { Brief } from "./service";
import type { Target } from "./quote";

function clock(n: number) {
  return [Math.floor(n / 60), n % 60]
    .map((v) => String(v).padStart(2, "0"))
    .join(":");
}

export function ScheduleView({
  b,
  show,
}: {
  b: Brief;
  show: (target: Target) => void;
}) {
  const record = b.schedule;
  if (!record) return null;
  const { lines, comparison, query } = record;
  const at = query.arrival;
  const min = Math.min(...lines.map((row) => row.start ?? 1440), at ?? 1440);
  const max = Math.max(...lines.map((row) => row.end ?? 0), at ?? 0);
  const span = (v: number) => (100 * v) / Math.max(1, max - min) + "%";
  const position = (v: number) => span(v - min);
  return (
    <section className="rd-schedule" aria-label="时段与条件">
      <div className="rd-schedule-heading">
        <Clock3 size={15} />
        {query.weekday} · {at != null ? "按你的到达时间核对" : "按本节原文核对"}
      </div>
      {record.revision === "reading-schedule-1" &&
        lines.some((line) => line.start == null) && (
          <p className="rd-caution">
            这是旧版判断。窗口停止服务不代表整个场地关闭，请以原文为准。
          </p>
        )}
      {comparison && <h2>{comparison}</h2>}
      {lines.map(
        (
          {
            source,
            rule,
            start,
            end,
            event,
            event_name: name,
            result,
            explanation,
          },
          i,
        ) => {
          const claim = b.claims[i];
          const schedule = start != null && end != null;
          const cut = schedule && event != null && event > start && event < end;
          const group = claim.labels;
          function reference(text: string, label: string) {
            return (
              <button
                type="button"
                className="rd-stamp"
                data-ref={label}
                onClick={() => show({ label, group })}
                title={"查看原文 " + label}
              >
                {text}
                <span>
                  {label} <ArrowUpRight size={12} />
                </span>
              </button>
            );
          }
          return (
            <div className="rd-hours-row" key={source}>
              <div>
                <h3>
                  {lines.length > 1 && (
                    <span className="rd-hours-id">{i ? "B" : "A"}</span>
                  )}
                  {result}
                </h3>
                <p>{explanation}</p>
              </div>
              <div className="rd-hours-proof">
                {schedule && (
                  <div className="rd-hours-track" aria-hidden="true">
                    <i
                      style={{
                        left: position(start),
                        width: span((cut ? event : end) - start),
                      }}
                    />
                    {cut && (
                      <i
                        className="rd-hours-after"
                        style={{
                          left: position(event),
                          width: span(end - event),
                        }}
                      />
                    )}
                    {at != null && <span style={{ left: position(at) }} />}
                  </div>
                )}
                <div className="rd-hours-links">
                  {reference(
                    schedule ? clock(start) + " – " + clock(end) : "查看时间表",
                    source,
                  )}
                  {rule &&
                    event != null &&
                    reference(name + " " + clock(event), rule)}
                  {schedule && at != null && (
                    <span className="rd-hours-marker">{clock(at)} 到达</span>
                  )}
                </div>
              </div>
            </div>
          );
        },
      )}
    </section>
  );
}
