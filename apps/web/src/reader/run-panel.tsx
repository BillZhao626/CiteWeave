import { useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check, Columns2, FolderOpen, ShieldCheck, X } from "lucide-react";
import {
  InvalidSheet,
  maxBytes,
  readSheet,
  type LocalSheet,
} from "./local-sheet";
import {
  separate,
  reconcile,
  letters,
  sides,
  type Outcome,
  type Pair,
  type RunSpec,
} from "./run-comparison";
import { runLine, type RunRecord } from "./run-note";
import { num, RunResults } from "./run-results";
import "./paired-panel.css";
import "./run-panel.css";

type Picked = { name: string; sheet: LocalSheet };
type Sources = Pair<Picked | undefined>;
type Metric = "value" | "key" | "extra" | "guard";
type Props = {
  saved?: RunRecord;
  text: string;
  disabled: boolean;
  leave: () => void;
  append: (value: string) => void;
};

function Preview({ chosen }: { chosen: Sources }) {
  return (
    <>
      <h3>先看列名和原值</h3>
      <p className="lc-hint">
        选择两份 UTF-8 逗号表。第一行为列名，以下每行一条记录。每份最多 4
        MiB、25,000 行、64 列、25 万个数据格。
      </p>
      {sides.map((i) => {
        const f = chosen[i]?.sheet;
        if (!f) return null;
        return (
          <section className="rx-preview" key={i}>
            <strong>
              {letters[i]} 表 · {num(f.rows.length)} 行 · {f.columns.length} 列
            </strong>
            <div className="lc-table">
              <table aria-label={letters[i] + " 表原始列预览"}>
                <thead>
                  <tr>
                    <th>列</th>
                    <th>列名</th>
                    <th>第 2 行</th>
                    {f.rows.length > 1 && <th>第 3 行</th>}
                  </tr>
                </thead>
                <tbody>
                  {f.columns.map((col, k) => (
                    <tr key={col}>
                      <th scope="row">{k + 1}</th>
                      <td>
                        <bdi>{col}</bdi>
                      </td>
                      {f.rows.slice(0, 2).map((row, j) => (
                        <td key={j}>
                          <bdi>{row[k]}</bdi>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}
      {!chosen.some(Boolean) && (
        <div className="rx-empty">
          <Columns2 size={32} />
          <strong>两份记录能逐条对应吗？</strong>
          <p>只知道采样间隔相同，先分别看范围和中位数。</p>
          <p>确实测了同一批样本，再按编号追查差异和漏项。</p>
        </div>
      )}
    </>
  );
}

export default function RunPanel({
  saved,
  text,
  disabled,
  append,
  leave,
}: Props) {
  const node = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const target = useRef<0 | 1>(0);
  const [chosen, setChosen] = useState<Sources>([undefined, undefined]);
  const [spec, setSpec] = useState(saved?.spec ?? separate);
  const [error, report] = useState("");
  const [busy, wait] = useState(false);
  const [active, show] = useState<{
    files: Pair<LocalSheet>;
    result: Outcome;
    line: string;
  }>();
  const [preview, reveal] = useState(false);
  const [kept, keep] = useState<string[]>([]);
  const waiting = busy || disabled;
  const both = !!chosen[0] && !!chosen[1];
  const items = active ? [...kept, active.line] : kept;
  const extra = items.join("\n");
  const merged = text + (text && !text.endsWith("\n") ? "\n" : "") + extra;
  const repeated =
    !!active && [...kept, ...text.split("\n")].includes(active.line);
  const full = merged.length > 1800;

  useLayoutEffect(() => {
    const p = node.current!;
    p.showModal();
    return () => p.close();
  }, []);

  useLayoutEffect(() => {
    if (!window.matchMedia?.("(max-width: 830px)").matches) return;
    const target = error
      ? "[role=alert]"
      : preview
        ? "footer"
        : active
          ? ".lc-results"
          : null;
    if (target)
      node.current?.querySelector(target)?.scrollIntoView({ block: "start" });
  }, [active, preview, error]);

  function edit(next: RunSpec) {
    setSpec(next);
    show(undefined);
    report("");
    reveal(false);
  }
  async function execute(records: Sources) {
    if (!records[0] || !records[1]) return;
    const files: Pair<LocalSheet> = [records[0].sheet, records[1].sheet];
    const result = reconcile(files, spec);
    const line = await runLine(files, spec, result);
    if (saved && saved.line !== line)
      throw new InvalidSheet(
        "原表指纹相符，但重算与记录不符。请核对笔记和算法版本。",
      );
    show({ files, result, line });
  }
  async function job(task: () => Promise<void>) {
    if (waiting) return;
    wait(true);
    reveal(false);
    show(undefined);
    report("");
    try {
      await task();
    } catch (e) {
      report(
        e instanceof InvalidSheet
          ? e.message
          : "无法读取或核对本机表格。请检查原文件。",
      );
    } finally {
      wait(false);
    }
  }
  function choose(file: File, i: 0 | 1) {
    void job(async () => {
      const next: Sources = [...chosen];
      next[i] = undefined;
      setChosen(next);
      if (!saved) setSpec(separate);
      if (file.size > maxBytes)
        throw new InvalidSheet("文件超过 4 MiB，未读取。");
      const sheet = await readSheet(
        await file.arrayBuffer(),
        saved?.hashes[i],
        "runs",
      );
      if (next.some((f) => f?.sheet.digest === sheet.digest))
        throw new InvalidSheet(
          "两份文件内容相同，不能当作两次独立实验。请核对来源。",
        );
      const loaded: Sources = [...next];
      loaded[i] = { name: file.name, sheet };
      setChosen(loaded);
      if (saved) await execute(loaded);
    });
  }
  function columns(label: string, role: Metric, optional = false) {
    return (
      <div className="rx-split">
        {sides.map((i) => {
          const name = letters[i] + " 表" + label;
          return (
            <label key={i}>
              {name}
              <select
                value={spec[role][i]}
                aria-label={name}
                onChange={(e) => {
                  const pair: Pair<number> = [...spec[role]];
                  pair[i] = Number(e.target.value);
                  edit({ ...spec, [role]: pair, si: false });
                }}
              >
                <option value={0}>{optional ? "不选" : "选一列"}</option>
                {chosen[i]?.sheet.columns.map((col, k) => (
                  <option key={k} value={k + 1}>
                    {k + 1} · {col}
                  </option>
                ))}
              </select>
            </label>
          );
        })}
      </div>
    );
  }
  return createPortal(
    <dialog
      ref={node}
      className="lc-panel rx-panel"
      aria-label="核对两份表"
      onCancel={(e) => {
        e.stopPropagation();
        e.preventDefault();
        leave();
      }}
    >
      <header>
        <div>
          <Columns2 size={20} />
          <h2>{saved ? "复算两份记录" : "核对两份表"}</h2>
        </div>
        <span>
          <ShieldCheck size={15} />
          原表只在本机读取
        </span>
        <button type="button" aria-label="关闭两表核对" onClick={leave}>
          <X size={18} />
        </button>
      </header>
      <input
        ref={picker}
        type="file"
        aria-label="本机记录文件"
        hidden
        accept=".csv,text/csv"
        disabled={waiting}
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) choose(f, target.current);
        }}
      />
      {error && (
        <p role="alert" className="lc-error">
          {error}
        </p>
      )}
      <div className="lc-work">
        <aside>
          {sides.map((i) => {
            const f = chosen[i];
            return (
              <div className="rx-file" key={i}>
                <div className="lc-filename">
                  <strong>
                    {letters[i]} · {f ? <bdi>{f.name}</bdi> : "本机 CSV"}
                  </strong>
                  <button
                    type="button"
                    disabled={waiting || !!kept.length}
                    aria-label={"选择 " + letters[i] + " 表"}
                    onClick={() => {
                      target.current = i;
                      picker.current?.click();
                    }}
                  >
                    <FolderOpen size={14} />
                    {f ? "换表" : "选择"}
                  </button>
                </div>
                {f ? (
                  <small>
                    {num(f.sheet.rows.length)} 行 · {f.sheet.columns.length} 列
                    · {f.sheet.digest.slice(0, 12)}
                    {!!f.sheet.trailing && (
                      <strong className="rx-tail">
                        表尾 {f.sheet.trailing} 行全空，未计入。指纹仍含这些行。
                      </strong>
                    )}
                  </small>
                ) : (
                  saved && (
                    <small>所需指纹 {saved.hashes[i].slice(0, 12)}…</small>
                  )
                )}
              </div>
            );
          })}
          {saved && !both ? (
            <small>请按原顺序选回两表。核对完整指纹后自动重算。</small>
          ) : (
            <>
              <fieldset disabled={waiting || !!saved}>
                <div className="rx-split">
                  {["分别统计", "按样本核对"].map((title, j) => (
                    <button
                      type="button"
                      key={title}
                      aria-pressed={!!j === spec.paired}
                      onClick={() => {
                        if (!!j !== spec.paired)
                          edit({ ...separate, paired: !!j, value: spec.value });
                      }}
                    >
                      {title}
                    </button>
                  ))}
                </div>
                {both && columns("读数", "value")}
                {both && !spec.paired && (
                  <>
                    <label className="lc-choice">
                      <input
                        type="checkbox"
                        aria-label="按十进制 SI 词头换算"
                        checked={!!spec.si}
                        disabled={!spec.value.every(Boolean)}
                        onChange={(e) =>
                          edit({ ...spec, si: e.target.checked })
                        }
                      />
                      两列单位相同，后缀是十进制倍数
                    </label>
                    <small>
                      仅在原文明确时勾选。k 为千，M 为百万，m
                      为千分之一。区分大小写。
                    </small>
                  </>
                )}
                {spec.paired && (
                  <>
                    <small>
                      同一批样本才能配对。编号必须唯一，重复时可再选一列共同识别。
                    </small>
                    {both && (
                      <>
                        {columns("编号", "key")}
                        {columns("补充编号", "extra", true)}
                        {columns("条件", "guard", true)}
                        <small>
                          编号和条件按文本核对，01 与 1 不同。条件不符会单列。
                        </small>
                        <label className="lc-choice">
                          <input
                            type="checkbox"
                            checked={spec.counts}
                            onChange={(e) =>
                              edit({ ...spec, counts: e.target.checked })
                            }
                          />
                          两侧是可加的同类计数
                        </label>
                      </>
                    )}
                  </>
                )}
              </fieldset>
              {!saved && (
                <button
                  type="button"
                  className="lc-action"
                  disabled={waiting || !both}
                  onClick={() => void job(() => execute(chosen))}
                >
                  {busy
                    ? "正在核对…"
                    : spec.paired
                      ? "核对全部编号"
                      : "计算两份统计"}
                </button>
              )}
            </>
          )}
          {saved && active && (
            <span className="lc-ok" role="status">
              <Check size={14} />
              两表重算与记录一致
            </span>
          )}
          {kept.length > 0 && (
            <div className="rx-kept">
              <strong>已暂存 {kept.length} 项</strong>
              <small>仅在本窗口保留，带入草稿后再保存。</small>
              {kept.map((row, i) => (
                <div key={row}>
                  <span>{row.split(" ｜ ")[1]}</span>
                  <button
                    type="button"
                    disabled={waiting}
                    onClick={() => {
                      keep(kept.filter((v) => v !== row));
                      reveal(false);
                    }}
                  >
                    移除第 {i + 1} 项
                  </button>
                </div>
              ))}
            </div>
          )}
          <small className="rx-privacy">
            关窗清空原表，请保留两份文件。
            {saved
              ? "复算不会修改笔记。"
              : "仅保存判断时提交所选摘要、列号和指纹。"}
          </small>
        </aside>
        <div className="lc-results" key={active?.line ?? "raw"}>
          {active ? (
            <RunResults
              spec={spec}
              files={active.files}
              result={active.result}
            />
          ) : saved ? (
            <>
              <h3>保存时的记录 · 待复算</h3>
              <p className="lc-hint">{saved.summary}</p>
              <p>{saved.how}</p>
              {sides.map((i) => (
                <code key={i}>
                  {letters[i]} · SHA-256 {saved.hashes[i]}
                </code>
              ))}
            </>
          ) : (
            <Preview chosen={chosen} />
          )}
        </div>
      </div>
      {!!items.length && !saved && (
        <footer>
          <div>
            {repeated ? (
              <p role="alert">这项结果已记录。</p>
            ) : full ? (
              <p role="alert">放入草稿将超过 1,800 字，请先精简判断。</p>
            ) : preview ? (
              <>
                <p>
                  确认{active ? "含本次的" : "仅暂存的"} {items.length}{" "}
                  项。另点「保存判断」才会写入工作区。
                </p>
                <code>{extra}</code>
              </>
            ) : (
              <span>
                {active ? "含本次" : "仅暂存"} {items.length} 项 ·
                只记录选法、汇总和指纹。不会替你确认原文。
              </span>
            )}
          </div>
          {preview ? (
            <>
              <button
                type="button"
                disabled={waiting}
                onClick={() => reveal(false)}
              >
                返回
              </button>
              <button
                type="button"
                className="lc-action"
                disabled={waiting || repeated || full}
                onClick={() => {
                  append(merged);
                  leave();
                }}
              >
                放入判断草稿
              </button>
            </>
          ) : (
            <>
              {active && (
                <button
                  type="button"
                  disabled={waiting || repeated || full}
                  onClick={() => {
                    keep(items);
                    edit({ ...spec, value: [0, 0] });
                  }}
                >
                  暂存并再核一项
                </button>
              )}
              <button
                type="button"
                disabled={waiting || repeated || full}
                onClick={() => reveal(true)}
              >
                预览两表记录
              </button>
            </>
          )}
        </footer>
      )}
    </dialog>,
    document.body,
  );
}
