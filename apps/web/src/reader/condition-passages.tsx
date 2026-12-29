import { ArrowUpRight, ScanText } from "lucide-react";
import type { Target } from "./quote";
import type { Result } from "./service";
import { Words } from "./research-words";
import "./condition-passages.css";

export function ConditionPassages({
  result,
  show,
}: {
  result: Result;
  show: (target: Target) => void;
}) {
  const { reading: b } = result;
  const proof = b.condition_passages;
  if (!proof) return null;
  const lines = new Map(
    result.condition_lines?.map((line) => [line.label, line]),
  );
  return (
    <section className="rc-passages" aria-label="按问题中的条件核对原文">
      <div className="rc-intro">
        <ScanText size={17} aria-hidden />
        <h2>条件原文</h2>
        <strong>
          {b.focus.topic} · {proof.expression}
        </strong>
        <span>按文件顺序排列，点击段号核查</span>
      </div>
      <div className="rc-editions" data-count={b.documents.length}>
        {b.documents.map(({ source: s }, i) => {
          const groups = proof.groups.filter(
            (g) => g.references[0].version_id === s.version_id,
          );
          return (
            <section key={s.version_id} className="rc-edition">
              <header>
                <span>{String.fromCharCode(65 + i)}</span>
                <div>
                  <h3>
                    {s.filename.split(/(?=_)/).map((word, k) => (
                      <span key={k}>
                        {k > 0 && <wbr />}
                        {word}
                      </span>
                    ))}
                  </h3>
                  <small>
                    v{s.sequence}
                    {groups.length > 0 && groups[0].references[0].section && (
                      <> · {groups[0].references[0].section}</>
                    )}
                  </small>
                </div>
              </header>
              {groups.length === 0 && (
                <p className="rc-no-match">
                  未在可核查的正文中匹配到这项条件。仅凭本次查找，无法判断这份材料给出的结论。
                </p>
              )}
              {groups.map(({ anchor, references: refs }, j) => {
                const group = refs.map((r) => r.label);
                const section = refs[0].section;
                return (
                  <div className="rc-band" key={anchor}>
                    {j > 0 &&
                      section !== groups[j - 1].references[0].section &&
                      section && <h4>{section}</h4>}
                    {refs.map((r) => {
                      const line = lines.get(r.label)!;
                      return (
                        <p
                          key={r.label}
                          data-before={r.ordinal < anchor}
                          data-anchor={r.ordinal === anchor}
                        >
                          <button
                            type="button"
                            data-quantity-ref={r.label}
                            onClick={() => show({ label: r.label, group })}
                            title={r.location + " · 对读原文"}
                            aria-label={"核对 " + s.filename + " " + r.location}
                          >
                            {r.location.replace(/^正文\s+/, "")}
                            <ArrowUpRight size={11} />
                          </button>
                          <span>
                            <Words source={line} />
                          </span>
                        </p>
                      );
                    })}
                  </div>
                );
              })}
            </section>
          );
        })}
      </div>
      <p className="rc-remark">
        按同句中的主题和量值摘录，保留相连的选项与注释。未核对表格及解析缺口，草案与提案仍以原文所述为准。
      </p>
    </section>
  );
}
