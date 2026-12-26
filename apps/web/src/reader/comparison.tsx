import { matchedParagraphs } from "./pair-excerpts";
import {
  ArrowUpRight,
  BookOpen,
  Calculator,
  ChevronRight,
  TextSearch,
} from "lucide-react";
import type { Target } from "./quote";
import type { Result } from "./service";
import { Printed } from "./printed";

export function SectionComparison({
  result,
  show,
}: {
  result: Result;
  show: (where: Target) => void;
}) {
  const { reading: b, excerpts } = result;
  const text = new Map(excerpts.map((x) => [x.label, x.text]));
  const pairs = b.compared;
  const names = b.documents.map(
    (d) =>
      d.source.filename.replace(/\.(?:docx|pdf|md|markdown|txt)$/iu, "") +
      " · v" +
      d.source.sequence,
  );
  const heading = (label: string) => text.get(label)?.trim() ?? "";
  const anchor = (column: number) => String.fromCharCode(65 + column);
  const entries = pairs.map((pair) => {
    const sections = pair.headings.map((ref) =>
      b.claims.filter((c) => c.labels.includes(ref)),
    );
    const paragraphs = sections.map((items) =>
      items.map((c) => ({
        label: c.quotes[0],
        text: text.get(c.quotes[0]) ?? "",
      })),
    );
    const shortcut =
      pair.calculation ||
      pair.same_wording ||
      sections.some((items) => items.some((c) => c.quotes.length !== 1))
        ? undefined
        : matchedParagraphs(paragraphs[0], paragraphs[1]);
    return { pair, sections, shortcut };
  });
  const hasPreview = entries.some((e) => e.pair.calculation || e.shortcut);
  function go(ref: string) {
    const section = document.getElementById("rd-row-" + ref);
    section?.focus({ preventScroll: true });
    section?.scrollIntoView({ block: "start" });
  }
  const columns = names.map((label, i) => (
    <div key={i}>
      <b>{anchor(i)}</b>
      <span title={label}>{label}</span>
    </div>
  ));
  return (
    <section className="rd-correspondence" aria-label="按同名章节比较">
      {!hasPreview && (
        <div className="rd-pair-index" aria-label="跳到对照章节">
          {pairs.map((p, i) => (
            <button
              type="button"
              key={p.headings[0]}
              onClick={() => go(p.headings[0])}
            >
              <span>{String(i + 1).padStart(2, "0")}</span>{" "}
              {heading(p.headings[0])}
            </button>
          ))}
        </div>
      )}
      {hasPreview && (
        <>
          <div className="rd-bands rd-preview-names">
            <strong>原文速览</strong>
            {columns}
          </div>
          <div className="rd-preview" aria-label="计算与原文速览">
            {entries.map(({ pair, shortcut }, j) => {
              const root = pair.headings[0];
              const calc = pair.calculation;
              const labels =
                calc?.measures.map((m) => m.label) ??
                shortcut?.map((x) => x.label) ??
                [];
              return (
                <div key={root} className="rd-preview-row">
                  <button
                    type="button"
                    className="rd-preview-anchor"
                    onClick={() => go(root)}
                    aria-label={"跳到" + heading(root)}
                  >
                    <span>{String(j + 1).padStart(2, "0")}</span>
                    {heading(root)}
                    <ChevronRight size={14} />
                  </button>
                  {calc ? (
                    <button
                      type="button"
                      className="rd-preview-inner rd-figures"
                      onClick={() => show({ label: labels[0], group: labels })}
                    >
                      <strong>
                        <Calculator size={15} />
                        {calc.result}
                      </strong>
                      <span>{calc.detail}</span>
                      <small>
                        {labels.join(" · ")}
                        <ArrowUpRight size={13} />
                      </small>
                    </button>
                  ) : shortcut ? (
                    shortcut.map(({ label, text: value }, i) => (
                      <button
                        type="button"
                        key={label}
                        className="rd-match-text"
                        onClick={() => show({ label, group: labels })}
                      >
                        <b>{anchor(i)}</b>{" "}
                        <Printed text={value} target={b.focus.target} />{" "}
                        <small>
                          {label}
                          <ArrowUpRight size={13} />
                        </small>
                      </button>
                    ))
                  ) : (
                    <button
                      type="button"
                      className="rd-preview-fallback"
                      onClick={() => go(root)}
                    >
                      {pair.same_wording ? "所列正文相同" : "查看本节对照"}
                      <ChevronRight size={14} />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
          <div className="rd-compare-more">
            逐节原文<span>速览每节最多摘一组，可点编号核对</span>
          </div>
        </>
      )}
      <div className="rd-bands">{columns}</div>
      {entries.map(({ pair, sections }, j) => {
        const calc = pair.calculation;
        const labels = calc?.measures.map((m) => m.label) ?? [];
        const sources = sections.flatMap((claims, i) => [
          pair.headings[i],
          ...new Set(claims.flatMap((c) => c.quotes)),
        ]);
        const title = heading(pair.headings[0]);
        return (
          <section
            key={pair.headings[0]}
            className="rd-aligned"
            id={"rd-row-" + pair.headings[0]}
            tabIndex={-1}
            aria-label={title + "对照"}
          >
            <header>
              <span className="rd-counter">
                {String(j + 1).padStart(2, "0")}
              </span>
              <h2>{title}</h2>
              {calc ? (
                <button
                  className="rd-reckon"
                  title={calc.detail + " 点击核对两个数值"}
                  onClick={() => show({ label: labels[0], group: labels })}
                >
                  <Calculator size={14} />
                  {calc.result}
                  <ChevronRight size={14} />
                </button>
              ) : (
                <span className="rd-compare-wording">
                  {pair.same_wording ? "所列正文相同" : "表述有别"}
                </span>
              )}
              <button
                type="button"
                className="rd-inline"
                aria-label={"对读" + title}
                onClick={() => show({ label: sources[1], group: sources })}
              >
                <TextSearch size={15} />
                对读本节
              </button>
            </header>
            {calc && <p className="rd-explain-change">{calc.detail}</p>}
            <div className="rd-side-text">
              {sections.map((claims, i) => (
                <div key={pair.headings[i]} aria-label={names[i]}>
                  <h3>
                    <b>{anchor(i)}</b>
                    {names[i]}
                  </h3>
                  {claims.map((c) => (
                    <p key={c.quotes[0]}>
                      {c.text !== "原文" && (
                        <span
                          className="rd-role"
                          data-pending={["待定", "提议", "未获批准"].includes(
                            c.text,
                          )}
                        >
                          {c.text}
                        </span>
                      )}
                      {c.quotes.map((label) => (
                        <Printed
                          key={label}
                          text={text.get(label) ?? ""}
                          target={b.focus.target}
                        />
                      ))}{" "}
                      <button
                        className="rd-multi"
                        title={"核对原文 " + c.quotes[0]}
                        onClick={() =>
                          show({ label: c.quotes[0], group: c.labels })
                        }
                      >
                        <BookOpen size={12} />
                        原文 {c.quotes[0]}
                      </button>
                    </p>
                  ))}
                </div>
              ))}
            </div>
          </section>
        );
      })}
    </section>
  );
}
