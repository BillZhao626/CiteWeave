import { useId, useRef, useState } from "react";
import { ArrowUpRight, ChevronDown, Columns2, ListChecks } from "lucide-react";
import type { Target } from "./quote";
import type { Side } from "./source-proof";
import "./source-proof.css";

export function SourceProof({
  sides,
  show,
  subject,
}: {
  sides: Side[];
  show: (target: Target) => void;
  subject: string;
}) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const id = useId();
  if (!sides.length) return null;
  const count = sides.reduce(
    (sum, side) => sum + side.passages.filter((p) => p.listed).length,
    0,
  );
  const title = count
    ? `核对完整名单 · ${count} 项`
    : `对照 ${sides.length} 份原文`;
  const action = open ? "收起原文对照" : title;
  return (
    <>
      <button
        type="button"
        ref={button}
        className="rd-source-proof-toggle"
        aria-expanded={open}
        aria-controls={id}
        aria-label={action + " · " + subject}
        onClick={() => setOpen(!open)}
      >
        {count ? <ListChecks size={15} /> : <Columns2 size={14} />}
        {action}
        <ChevronDown size={13} />
      </button>
      <section
        className="rd-source-proof"
        aria-label={subject + " · 原文核对"}
        id={id}
        hidden={!open}
        onKeyDown={(event) => {
          if (event.key !== "Escape") return;
          event.preventDefault();
          event.stopPropagation();
          setOpen(false);
          button.current?.focus();
        }}
      >
        {open && (
          <>
            <div className="rd-source-proof-cols" data-count={sides.length}>
              {sides.map(({ source, passages }) => (
                <article
                  key={source.version_id}
                  className="rd-source-proof-col"
                >
                  <header>
                    <b>{source.label}</b>
                    <span>{source.version_label || source.filename}</span>
                  </header>
                  {passages.map((item) => (
                    <button
                      type="button"
                      className="rd-source-proof-line"
                      data-listed={item.listed}
                      data-origin={item.direct ? "cited" : "supplement"}
                      key={item.label}
                      title={
                        source.label +
                        " · " +
                        item.location +
                        " · " +
                        item.label
                      }
                      onClick={() =>
                        show({ label: item.label, group: item.group })
                      }
                    >
                      <span className="rd-source-proof-ref">
                        <b>{item.label}</b>
                        {item.listed
                          ? item.direct
                            ? "摘要引文"
                            : "同一名单"
                          : item.location}
                        <ArrowUpRight size={12} />
                      </span>
                      <span className="rd-source-proof-text" dir="auto">
                        {item.text}
                      </span>
                    </button>
                  ))}
                </article>
              ))}
            </div>
            {count > 0 && (
              <p className="rd-source-proof-note">
                同一名单中的补充条目也可点开核查。列入评估不表示获选。
              </p>
            )}
          </>
        )}
      </section>
    </>
  );
}
