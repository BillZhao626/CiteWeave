import { ArrowDownLeft, BookOpen, CalendarDays, UserRound } from "lucide-react";
import type { Result } from "./service";
import { Printed } from "./printed";
import type { Target } from "./quote";

export function MeetingNotes({
  result,
  show,
  prompt,
}: {
  result: Result;
  show: (target: Target) => void;
  prompt?: (question: string) => void;
}) {
  const { reading: b } = result;
  const text = new Map(result.excerpts.map((e) => [e.label, e.text]));
  const summary = b.focus.target === "recap";
  const timing = b.focus.target === "deadline";
  return (
    <section
      className="rd-meeting"
      aria-label={summary ? "纪要摘读" : "分工原句"}
    >
      {b.claims.map((c, i) => {
        const roles = c.assignments;
        const key = c.quotes[0];
        const location = b.references.find((r) => r.label === key);
        // Re-use the submitted checkboxes, even if their order differs from
        // the visible chronology or both records name the same person.
        const slot = location
          ? b.request.version_ids.indexOf(location.version_id)
          : -1;
        const prefix =
          b.documents.length > 1 && slot >= 0
            ? "只看 " + String.fromCharCode(65 + slot) + "，"
            : "";
        const notes = Array.from(text.get(key) ?? "");
        const marks = roles.flatMap((a) =>
          a.timing ? [a.actor, a.timing] : [a.actor],
        );
        return (
          <article key={i} className="rd-minute" data-task={roles.length > 0}>
            <div className="rd-minute-label">
              <strong>{c.text}</strong>
              {summary && location?.section && <span>{location.section}</span>}
            </div>
            <div>
              {!!roles.length && (
                <div className="rd-assignees">
                  {roles.map(({ actor, timing: when, relation }) => {
                    const name = notes.slice(actor.start, actor.end).join("");
                    const date =
                      when && notes.slice(when.start, when.end).join("");
                    const question =
                      prefix +
                      name +
                      (timing ? "负责什么？" : "什么时候要完成？");
                    return (
                      <div key={actor.start} className="rd-assignment">
                        <span>
                          <UserRound size={14} />
                          {name}
                        </span>
                        <span className={date ? "is-scheduled" : undefined}>
                          <CalendarDays size={14} />
                          {date
                            ? (relation === "by" ? "期限 · " : "计划 · ") + date
                            : "本句未定位到完成期限"}
                        </span>
                        {prompt && (
                          <button
                            type="button"
                            aria-label={"填入追问，" + question}
                            title={"填入追问　" + question}
                            onClick={() => prompt(question)}
                          >
                            {timing ? "问分工" : "问时间"}
                            <ArrowDownLeft size={13} />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
              <div className="rd-minute-prose">
                {c.quotes.map((k) => (
                  <span key={k}>
                    <Printed
                      text={text.get(k) ?? ""}
                      target={b.focus.target}
                      marks={
                        roles.length
                          ? marks.filter((m) => m.label === k)
                          : undefined
                      }
                    />
                  </span>
                ))}{" "}
                <button
                  type="button"
                  className="rd-multi"
                  onClick={() => show({ label: key, group: c.labels })}
                  title={location?.location}
                >
                  <BookOpen size={13} />
                  原文 {key}
                </button>
              </div>
            </div>
          </article>
        );
      })}
    </section>
  );
}
