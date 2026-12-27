import { useId, useRef, useState } from "react";
import { ArrowUpRight, ChevronDown, ListTree } from "lucide-react";
import type { RecordSide } from "./source-proof";
import type { Target } from "./quote";
import "./record-context.css";

export const evaluationNotice =
  "以下是评估安排，列为候选或基线并不代表方案已获采用。";

export function RecordContext({
  sides,
  subject,
  show,
}: {
  sides: RecordSide[];
  subject: string;
  show: (target: Target) => void;
}) {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  if (!sides.length) return null;
  const action = open ? "收起条件" : "看条件";
  return (
    <>
      <button
        ref={trigger}
        type="button"
        className="rd-record-trigger"
        aria-label={action + " · " + subject}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <ListTree size={15} aria-hidden />
        {action}
        <ChevronDown size={13} aria-hidden />
      </button>
      <section
        className="rd-record-context"
        aria-label={subject + " · 同条记录的条件"}
        id={id}
        hidden={!open}
        onKeyDown={(e) => {
          if (e.key !== "Escape") return;
          e.preventDefault();
          e.stopPropagation();
          setOpen(false);
          trigger.current?.focus();
        }}
      >
        {open &&
          sides.map(({ source, passages, role, note, evaluation }) => (
            <article className="rd-record-entry" key={source.version_id}>
              <header>
                <b>{source.label}</b>
                <span>{source.version_label || source.filename}</span>
                <span className="rd-record-role">{role}</span>
              </header>
              {evaluation && (
                <p className="rd-record-warning">{evaluationNotice}</p>
              )}
              {note && (
                <div className="rd-record-note">
                  <span>本机译注</span>
                  <p dir="auto">{note}</p>
                </div>
              )}
              <div className="rd-record-lines">
                {passages.map(
                  ({ label, location, text, group, direct, method }) => (
                    <button
                      type="button"
                      className="rd-record-line"
                      data-cited={direct}
                      key={label}
                      title={[
                        source.label,
                        location,
                        direct ? "摘要引文" : "同条补充",
                      ].join(" · ")}
                      onClick={() => show({ label, group })}
                    >
                      <span className="rd-record-ref">
                        <b>{label}</b>
                        {location}
                        <ArrowUpRight size={12} aria-hidden />
                      </span>
                      <span className="rd-record-pair">
                        {method && (
                          <span className="rd-record-method">
                            <span>译注</span>
                            {method}
                          </span>
                        )}
                        <span className="rd-record-original" dir="auto">
                          {text}
                        </span>
                      </span>
                    </button>
                  ),
                )}
              </div>
            </article>
          ))}
      </section>
    </>
  );
}
