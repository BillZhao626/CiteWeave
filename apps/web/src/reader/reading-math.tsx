import { Fragment, lazy, Suspense, useRef, useState } from "react";
import {
  Calculator,
  Columns2,
  Check,
  CornerDownLeft,
  ExternalLink,
  FileSpreadsheet,
  TriangleAlert,
  X,
} from "lucide-react";
import {
  amounts,
  checkArithmetic,
  type Check as Result,
} from "./reading-arithmetic";
import type { MarkedPage } from "./pdf-strips";
import { heading, recordLine, type RecordLine } from "./paired-note";
import { runRecord, type RunRecord } from "./run-note";
import "./reading-math.css";

const RunPanel = lazy(() => import("./run-panel"));

const PairedPanel = lazy(() => import("./paired-panel"));

export type Review = {
  marks: MarkedPage[];
  open: (pin: string, button: HTMLButtonElement) => void;
};

type Trial = {
  formula: string;
  condition: string;
  refs: string[];
};
const operators = ["÷", "×", "+", "−", "(", ")", "=", "→"];
const lineTitle = "试算〔";
function command(d: Trial) {
  return (
    lineTitle +
    d.refs.join(" ") +
    "〕 " +
    d.formula.trim() +
    (d.condition.trim() ? " ｜ " + d.condition.trim() : "")
  );
}
// This is display markup for the reader's own text. No source, truth flag,
// result or external URL is accepted from the note.
export function trials(text: string) {
  return text.split("\n").flatMap((line, index) => {
    const match = line.match(
      /^试算〔([A-Z]{1,7}(?: [A-Z]{1,7}){0,23})〕\s*([^｜\n]+?)(?:\s*｜\s*(.*))?$/u,
    );
    if (!match) return [];
    const refs = match[1].split(" ");
    if (new Set(refs).size !== refs.length) return [];
    return [
      {
        index,
        line,
        refs,
        formula: match[2].trim(),
        condition: match[3] ?? "",
      },
    ];
  });
}
function Readout({ result }: { result: Result }) {
  const bad = result.kind === "different" || result.kind === "invalid";
  return (
    <div className="rm-math-out" data-warn={bad}>
      <div>
        {bad ? (
          <TriangleAlert size={15} />
        ) : result.kind === "same" ? (
          <Check size={15} />
        ) : null}
        <strong>{result.value}</strong>
      </div>
      {result.details.map((s) => (
        <span key={s}>{s}</span>
      ))}
    </div>
  );
}

function description(m: MarkedPage) {
  return (
    m.source.filename +
    " · v" +
    m.source.sequence +
    " · 第 " +
    m.area.page +
    " 页"
  );
}

export default function ReadingMath({
  review: { marks, open },
  text,
  disabled,
  update,
  basis,
  changed,
  saved = false,
}: {
  review: Review;
  text: string;
  disabled: boolean;
  update: (replacement: string) => void;
  basis?: string[];
  changed: boolean;
  saved?: boolean;
}) {
  const [draft, setDraft] = useState<Trial>();
  // A confirmation belongs to this exact immutable draft. Each edit, even a
  // change back to a previous value, creates a new one.
  const [confirmed, confirmUse] = useState<Trial>();
  const [runs, setRuns] = useState<true | RunRecord>();
  const [sheet, setSheet] = useState<true | RecordLine>();
  const [original, replace] = useState<ReturnType<typeof trials>[number]>();
  const input = useRef<HTMLTextAreaElement>(null);
  const parsed = trials(text);
  const candidates = draft ? amounts(text) : [];
  const choices = new Map(marks.map((m) => [m.badge, m]));
  function active(key: string) {
    return choices
      .get(key)
      ?.entries.find((e) => !basis || basis.includes(e.id));
  }
  const missing = (row?: Trial) =>
    row?.refs.filter((key) => !active(key)) ?? [];
  const unavailable = missing(original);
  function start(item?: ReturnType<typeof trials>[number]) {
    replace(item);
    setDraft(
      item
        ? { ...item, refs: missing(item).length ? [] : item.refs }
        : { refs: [], formula: "", condition: "" },
    );
    requestAnimationFrame(() => {
      const field = input.current;
      if (!field) return;
      field.focus({ preventScroll: true });
      field.closest("fieldset")?.scrollIntoView?.({ block: "nearest" });
    });
  }
  const hit = draft?.formula.trim()
    ? checkArithmetic(draft.formula)
    : undefined;
  const pending = draft ? command(draft) : "";
  const addition = text + (text && !text.endsWith("\n") ? "\n" : "") + pending;
  const lines = text.split("\n");
  const same = original && lines[original.index] === original.line;
  if (original && same) lines[original.index] = pending;
  const revision = lines.join("\n");
  const canReplace = same && revision !== text;
  const tooLong = addition.length > 1800;
  const formulaChanged =
    original && draft && original.formula !== draft.formula.trim();
  const refsChanged =
    original &&
    draft &&
    (original.refs.length !== draft.refs.length ||
      draft.refs.some((ref) => !original.refs.includes(ref)));
  const reusing =
    !!original?.condition &&
    !!draft &&
    draft.condition.trim() === original.condition &&
    (formulaChanged || refsChanged);
  const needsReview = reusing && confirmed !== draft;
  const previous =
    original && formulaChanged ? checkArithmetic(original.formula) : undefined;
  const invalid =
    needsReview ||
    !draft?.refs.length ||
    !hit ||
    hit.kind === "invalid" ||
    disabled;
  function save(v: string) {
    if (invalid || v.length > 1800) return;
    update(v);
    setDraft(undefined);
  }
  function insert(s: string) {
    const el = input.current;
    if (!el || !draft) return;
    const a = el.selectionStart ?? el.value.length;
    const b = el.selectionEnd ?? a;
    const after = el.value.slice(0, a) + s + el.value.slice(b);
    if (after.length > 200) return;
    setDraft({ ...draft, formula: after });
    requestAnimationFrame(() => {
      if (input.current === el) {
        el.focus();
        el.setSelectionRange(a + s.length, a + s.length);
      }
    });
  }
  // Keep the exact saved order, without printing formulas twice. A draft
  // already has the full original text in the editor.
  function prose(from: number, until?: number) {
    if (!saved) return;
    const lines = text.split("\n").slice(from, until);
    const records = lines.map((line) => recordLine(line) ?? runRecord(line));
    if (records.some(Boolean)) {
      return lines.map((line, i) => {
        const check = records[i];
        if (!check)
          return (
            <p className="rq-note" key={i}>
              {line || "\u00a0"}
            </p>
          );
        if ("hashes" in check)
          return (
            <section key={i} className="rm-math-record">
              <strong>
                两表核对 · {check.spec.paired ? "按编号" : "分别统计"}
              </strong>
              <span>{check.summary}</span>
              <small>{check.how}</small>
              <small>
                保存时的个人记录，需选两份原表复算。
                {changed ? "资料有变化，请先核对来源。" : ""}
              </small>
              <details>
                <summary>查看保存的内容</summary>
                <code>{line}</code>
              </details>
              <button
                type="button"
                disabled={disabled || !!draft}
                onClick={() => setRuns(check)}
              >
                <Columns2 size={14} />
                选两表复算
              </button>
            </section>
          );
        return (
          <section key={i} className="rm-math-record">
            <strong>原表核算 · {heading(check)}</strong>
            <span>{check.summary}</span>
            {check.context && <small>全表 · {check.context}</small>}
            <small>{check.how}</small>
            <small>
              {check.position?.group ? "按组在原表中首次出现的顺序编号。" : ""}
              保存时的读数，需选原表复算。
            </small>
            <details>
              <summary>查看保存的内容</summary>
              <code>{line}</code>
            </details>
            <button
              type="button"
              disabled={disabled || !!draft}
              onClick={() => setSheet(check)}
            >
              <FileSpreadsheet size={14} />
              选原表复算
            </button>
          </section>
        );
      });
    }
    const words = lines.join("\n");
    return words ? <p className="rq-note">{words}</p> : null;
  }
  return (
    <div className="rm-math" role="group" aria-label="个人试算">
      {parsed.map((row, i) => (
        <Fragment key={row.index}>
          {prose(i ? parsed[i - 1].index + 1 : 0, row.index)}
          <section className="rm-math-record">
            <div className="rm-math-top">
              <span>
                {row.condition
                  ? "假设 · " + row.condition
                  : "个人试算 " + (parsed.length > 1 ? i + 1 : "")}
              </span>
              {!draft && (
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => start(row)}
                >
                  改算
                </button>
              )}
            </div>
            <Readout result={checkArithmetic(row.formula)} />
            {row.formula.length <= 38 ? (
              <code>{row.formula}</code>
            ) : (
              <details>
                <summary>查看我的算式</summary>
                <code>{row.formula}</code>
              </details>
            )}
            <div className="rm-math-refs">
              {row.refs.map((key) => {
                const m = choices.get(key);
                const entry = active(key);
                if (!m || !entry)
                  return (
                    <span className="rm-math-missing" key={key}>
                      {key} {m ? "不在原依据中" : "当前没有此选区"}
                    </span>
                  );
                return (
                  <button
                    key={key}
                    type="button"
                    title={description(m)}
                    onClick={(event) => open(entry.id, event.currentTarget)}
                  >
                    <ExternalLink size={12} />
                    {key} · 第 {m.area.page} 页 · v{m.source.sequence}
                  </button>
                );
              })}
            </div>
          </section>
        </Fragment>
      ))}
      {prose(parsed.length ? parsed[parsed.length - 1].index + 1 : 0)}
      {parsed.length > 0 && (
        <small>
          {changed
            ? "资料或选区有变化，请复核原先的条件。"
            : "编号只指本议题。复算不确认取数和工况。"}
        </small>
      )}
      {draft ? (
        <fieldset
          aria-label="编辑试算"
          disabled={disabled}
          className="rm-math-pad"
        >
          <div className="rm-math-top">
            <strong>
              <Calculator size={15} /> 试算
            </strong>
            <button type="button" onClick={() => setDraft(undefined)}>
              <X size={14} /> 放弃
            </button>
          </div>
          <div className="rm-math-help">
            数字后带单位。用 = 核对读数，用 → 比较变化，基准放左边。
          </div>
          <textarea
            ref={input}
            rows={Math.max(
              1,
              Math.min(5, Math.ceil(draft.formula.length / 24)),
            )}
            spellCheck={false}
            autoComplete="off"
            aria-label="试算式"
            placeholder="输入算式或选下方数字"
            value={draft.formula}
            maxLength={200}
            onChange={(e) =>
              setDraft({
                ...draft,
                formula: e.target.value.replace(/[\r\n]+/g, " "),
              })
            }
          />
          <div className="rm-math-ops">
            {operators.map((s) => (
              <button
                type="button"
                key={s}
                onClick={() => insert(" " + s + " ")}
              >
                {s}
              </button>
            ))}
          </div>
          {!!candidates.length && (
            <>
              <small>从判断取数 · 请核对单位</small>
              <div className="rm-math-refs rm-math-tokens">
                {candidates.map(({ token, around }) => (
                  <button
                    type="button"
                    key={token}
                    title={around}
                    onClick={() => insert(token)}
                  >
                    {token}
                  </button>
                ))}
              </div>
            </>
          )}
          {hit && (
            <div role="status">
              {previous && (
                <div className="rm-before">
                  <span>改算前</span>
                  <strong>{previous.value}</strong>
                </div>
              )}
              <Readout result={hit} />
            </div>
          )}
          <details>
            <summary>支持的单位与限制</summary>
            <span>
              可用 SI 前缀，区分大小写。支持
              W、J、s、Hz、拍、bit、bit/s、J/bit、J/周期、% 等。dB
              只算差值。等号右边写单个数和单位，按末位另检验四舍五入。复算无法判定取数、工况或实验是否可比。
            </span>
          </details>
          {unavailable.length > 0 && (
            <small className="rm-math-missing" role="status">
              原式的 {unavailable.join("、")}{" "}
              无法回查。请重选本次依据，保留原式并追加。
            </small>
          )}
          <small>选取本次依据 · 可多选</small>
          <div className="rm-math-refs">
            {marks.map((m) => {
              const key = m.badge;
              const on = draft.refs.includes(key);
              return (
                <button
                  type="button"
                  key={key}
                  title={description(m)}
                  aria-pressed={on}
                  onClick={() =>
                    setDraft({
                      ...draft,
                      refs: on
                        ? draft.refs.filter((x) => x !== key)
                        : [...draft.refs, key],
                    })
                  }
                >
                  {on && <Check size={13} />}
                  {key} · 第 {m.area.page} 页 · v{m.source.sequence}
                </button>
              );
            })}
          </div>
          <input
            type="text"
            aria-label="试算假设"
            maxLength={180}
            value={draft.condition}
            placeholder="适用条件或假设（可选）"
            onChange={(e) => setDraft({ ...draft, condition: e.target.value })}
          />
          {reusing && (
            <div className="rm-reuse" data-confirmed={!needsReview}>
              <span role="status">
                {needsReview
                  ? (formulaChanged && refsChanged
                      ? "算式和依据"
                      : formulaChanged
                        ? "算式"
                        : "依据") + "已改。请修改上面的假设，或确认仍然适用。"
                  : "本次沿用原假设。"}
              </span>
              <button
                type="button"
                aria-pressed={!needsReview}
                onClick={() => confirmUse(needsReview ? draft : undefined)}
              >
                {needsReview ? "沿用原假设" : "取消沿用"}
              </button>
            </div>
          )}
          {tooLong && (
            <span role="status">追加会超过 1800 字，请先精简判断。</span>
          )}
          {original && !same && (
            <span role="status">原式已变动，只能追加。</span>
          )}
          <div className="rm-math-refs">
            <button
              type="button"
              className="rm-math-add"
              disabled={
                invalid || tooLong || parsed.some((r) => r.line === pending)
              }
              onClick={() => save(addition)}
            >
              <CornerDownLeft size={14} />
              {original ? "另加一式" : "放入判断草稿"}
            </button>
            {original && same && unavailable.length === 0 && (
              <button
                type="button"
                disabled={invalid || !canReplace || revision.length > 1800}
                onClick={() => save(revision)}
              >
                替换原式
              </button>
            )}
          </div>
          <small>先放入草稿，再保存判断。试算不会替你确认工况。</small>
        </fieldset>
      ) : (
        <button
          type="button"
          className="rm-math-start"
          disabled={disabled}
          onClick={() => start()}
        >
          <Calculator size={15} />
          {parsed.length ? "再算一笔" : "试算数值与单位"}
        </button>
      )}
      {!draft && (
        <button
          type="button"
          className="rm-math-start"
          disabled={disabled}
          onClick={() => setSheet(true)}
        >
          <FileSpreadsheet size={15} />
          核对逐行数据
        </button>
      )}
      {!draft && (
        <button
          className="rm-math-start"
          type="button"
          disabled={disabled}
          onClick={() => setRuns(true)}
        >
          <Columns2 size={15} />
          核对两份表
        </button>
      )}
      {runs && (
        <Suspense fallback={<small role="status">正在打开核对表…</small>}>
          <RunPanel
            saved={runs === true ? undefined : runs}
            text={text}
            disabled={disabled}
            leave={() => setRuns(undefined)}
            append={update}
          />
        </Suspense>
      )}
      {sheet && (
        <Suspense fallback={<small role="status">正在打开核对表…</small>}>
          <PairedPanel
            saved={sheet === true ? undefined : sheet}
            text={text}
            disabled={disabled}
            leave={() => setSheet(undefined)}
            append={update}
          />
        </Suspense>
      )}
    </div>
  );
}
