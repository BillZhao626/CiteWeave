import { ArrowUpRight, ScanText } from "lucide-react";
import type { Target } from "./quote";
import type { Result } from "./service";
import { Words } from "./research-words";
import "./condition-passages.css";

const signals = {
  "consensus-gap": "尚无共识",
  confirmation: "仍需确认",
  open: "原文标为未定",
  conditional: "先核实前提，再考虑选择",
  option: "原文选项",
  support: "原文写明支持",
};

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
  const review = proof.review;
  const cues = new Map(review?.signals.map((s) => [s.label, s.kind]));
  return (
    <section
      className={review ? "rc-passages rc-pending" : "rc-passages"}
      aria-label={review ? "按沿用条件核查待定事项" : "按问题中的条件核对原文"}
    >
      <div className="rc-intro">
        <ScanText size={17} aria-hidden />
        {review ? (
          <>
            <h2>哪些还没定</h2>
            <span>
              只核对{b.request.reply_to ? "所选回答" : "上轮"}的 {lines.size}{" "}
              段原文 · 点击段号核查
            </span>
          </>
        ) : (
          <>
            <h2>条件原文</h2>
            <strong>
              {b.focus.topic} · {proof.expression}
            </strong>
            <span>按文件顺序排列，点击段号核查</span>
          </>
        )}
      </div>
      {review && (
        <div className="rc-review-links" aria-label="按表述核对" role="group">
          {proof.groups.flatMap((g) => {
            const group = g.references.map((r) => r.label);
            return g.references.map((r) => {
              const kind = cues.get(r.label);
              if (!kind || kind === "option") return null;
              const file = b.request.version_ids.indexOf(r.version_id);
              return (
                <button
                  type="button"
                  key={r.label}
                  data-signal={kind}
                  onClick={() => show({ label: r.label, group })}
                  title={b.documents[file].source.filename + " · " + r.location}
                >
                  {signals[kind]}
                  <span>
                    {String.fromCharCode(65 + file)}{" "}
                    {r.location.replace(/^正文\s+/, "")}
                  </span>
                  <ArrowUpRight size={12} aria-hidden />
                </button>
              );
            });
          })}
        </div>
      )}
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
                  {review
                    ? "沿用的原文没有覆盖这份资料，无法判断其中的结论。"
                    : "未在可核查的正文中匹配到这项条件。仅凭本次查找，无法判断这份材料给出的结论。"}
                </p>
              )}
              {groups.map(({ anchor, references: refs }, j) => {
                const group = refs.map((r) => r.label);
                const section = refs[0].section;
                const band = (
                  <div className="rc-band" key={anchor}>
                    {j > 0 &&
                      section !== groups[j - 1].references[0].section &&
                      section && <h4>{section}</h4>}
                    {refs.map((r) => {
                      const line = lines.get(r.label)!;
                      const kind = cues.get(r.label);
                      return (
                        <p
                          key={r.label}
                          data-signal={kind}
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
                            {kind && (
                              <strong className="rc-signal">
                                {signals[kind]}
                              </strong>
                            )}
                            <Words source={line} />
                          </span>
                        </p>
                      );
                    })}
                  </div>
                );
                if (!review || group.some((k) => cues.has(k))) return band;
                return (
                  <details key={anchor}>
                    <summary>
                      未识别出待定标记 · 查看这 {group.length} 段原文
                    </summary>
                    {band}
                  </details>
                );
              })}
            </section>
          );
        })}
      </div>
      {review ? (
        <p className="rc-remark">{b.guidance}</p>
      ) : (
        <p className="rc-remark">
          按同句中的主题和量值摘录，保留相连的选项与注释。未核对表格及解析缺口，草案与提案仍以原文所述为准。
        </p>
      )}
    </section>
  );
}
