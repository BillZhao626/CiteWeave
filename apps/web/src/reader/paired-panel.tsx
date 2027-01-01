import { useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Check,
  FileSpreadsheet,
  FolderOpen,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  InvalidSheet,
  maxBytes,
  readSheet,
  type LocalSheet,
} from "./local-sheet";
import {
  compare,
  emptySpec,
  type Comparison,
  type PairSpec,
} from "./paired-readings";
import { makeLine, type RecordLine } from "./paired-note";
import { Results, Sample } from "./paired-results";
import "./paired-panel.css";

type Props = {
  saved?: RecordLine;
  text: string;
  disabled: boolean;
  leave: () => void;
  append: (value: string) => void;
};
function Controls({
  sheet,
  spec,
  edit,
}: {
  sheet: LocalSheet;
  spec: PairSpec;
  edit: (s: PairSpec) => void;
}) {
  const column = (
    label: string,
    field: "a" | "b" | "group" | "key" | "by",
    none = "请选择",
  ) => (
    <label>
      {label}
      <select
        aria-label={label}
        value={spec[field]}
        onChange={(e) => edit({ ...spec, [field]: Number(e.target.value) })}
      >
        <option value={0}>{none}</option>
        {sheet.columns.map((s, i) => (
          <option key={s} value={i + 1}>
            {i + 1} · {s}
          </option>
        ))}
      </select>
    </label>
  );
  function toggle(k: "counts" | "absolute" | "percent", label: string) {
    return (
      <label className="lc-choice">
        <input
          type="checkbox"
          checked={spec[k]}
          onChange={(e) => edit({ ...spec, [k]: e.target.checked })}
        />
        {label}
      </label>
    );
  }
  return (
    <>
      {column("样本编号", "key")}
      <small>按文本区分，组内必须唯一。</small>
      {column("A 列", "a")}
      {column("B 列", "b")}
      {toggle("counts", "两列是同类计数，可以相加")}
      <hr />
      {column("按哪列分组", "group", "不分组")}
      {column("按数值分档", "by", "不分档")}
      {!!spec.by && (
        <>
          {toggle("absolute", "取绝对值")}
          {toggle("percent", "比例转为百分数（0.01 → 1%）")}
          <label>
            {spec.percent ? "分界值（%）" : "分界值（原单位）"}
            <input
              value={spec.limits}
              type="text"
              maxLength={180}
              placeholder="用逗号分隔"
              onChange={(e) => edit({ ...spec, limits: e.target.value })}
            />
          </label>
          <small>最多 8 个，等于分界的归较低档。</small>
        </>
      )}
    </>
  );
}

export default function PairedPanel({
  saved,
  text,
  disabled,
  leave,
  append,
}: Props) {
  const panel = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<{ name: string; sheet: LocalSheet }>();
  const [spec, change] = useState(saved?.spec ?? emptySpec);
  const [active, show] = useState<{ result: Comparison; line: string }>();
  const [error, report] = useState("");
  const [busy, setBusy] = useState(false);
  const [replay, setReplay] = useState(!!saved);
  const [preview, setPreview] = useState(false);

  useLayoutEffect(() => {
    const el = panel.current!;
    el.showModal();
    return () => el.close();
  }, []);

  const check = saved && replay ? saved : undefined;
  const combined =
    text + (text && !text.endsWith("\n") ? "\n" : "") + (active?.line ?? "");
  const repeated = !!active && text.split("\n").includes(active.line);
  function edit(s: PairSpec) {
    change(s);
    report("");
    show(undefined);
    setPreview(false);
  }
  async function job(task: () => Promise<void>) {
    if (busy || disabled) return;
    setBusy(true);
    report("");
    show(undefined);
    setPreview(false);
    try {
      await task();
    } catch (e) {
      report(
        e instanceof InvalidSheet
          ? e.message
          : "无法读取或核对本机数据。请确认文件仍然可读。",
      );
    } finally {
      setBusy(false);
    }
  }
  async function run(sheet: LocalSheet) {
    const result = compare(sheet, spec);
    const line = await makeLine(sheet, result);
    if (check && check.line !== line)
      throw new InvalidSheet(
        "原表指纹相同，但重算与记录不符。请检查笔记或算法版本。",
      );
    show({ result, line });
  }
  function choose(f: File) {
    void job(async () => {
      setFile(undefined);
      if (f.size > maxBytes) throw new InvalidSheet("文件超过 4 MiB，未读取。");
      if (!check) change(emptySpec);
      const sheet = await readSheet(await f.arrayBuffer(), check?.digest);
      if (check) await run(sheet);
      setFile({ name: f.name, sheet });
    });
  }
  function select() {
    picker.current?.click();
  }
  const waiting = busy || disabled;
  return createPortal(
    <dialog
      ref={panel}
      className="lc-panel"
      aria-label="核对逐行数据"
      onCancel={(e) => {
        e.stopPropagation();
        e.preventDefault();
        leave();
      }}
    >
      <header>
        <div>
          <FileSpreadsheet size={20} />
          <h2>{check ? "复算个人记录" : "逐行核对"}</h2>
        </div>
        <span>
          <ShieldCheck size={15} />
          原表只在本机读取
        </span>
        <button type="button" aria-label="关闭逐行核对" onClick={leave}>
          <X size={18} />
        </button>
      </header>
      <input
        type="file"
        accept=".csv,text/csv"
        ref={picker}
        aria-label="本机 CSV 文件"
        hidden
        disabled={waiting}
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) choose(f);
        }}
      />
      {error && (
        <p role="alert" className="lc-error">
          {error}
        </p>
      )}
      {!file ? (
        <section className="lc-start">
          <FileSpreadsheet size={35} />
          <h3>{check ? "选择当时用的 CSV" : "用原始记录复核这项判断"}</h3>
          {check ? (
            <>
              <p>{check.summary}</p>
              <p>{check.how}</p>
              <code>SHA-256 {check.digest}</code>
              <p>
                会先核对完整文件，再按记录里的选法重算。重算不会确认原文或修改笔记。
              </p>
            </>
          ) : (
            <>
              <p>
                选同一行的两列，对照每个样本的差异。可以按实验条件分组和分档，再点回具体哪一行。
              </p>
              <p>
                首行为列名，每行一个样本。UTF-8 逗号表，最大 4 MiB、25,000
                行、64 列、25 万个数据格。
              </p>
            </>
          )}
          <button
            type="button"
            className="lc-action"
            onClick={select}
            disabled={waiting}
          >
            <FolderOpen size={16} />
            {busy ? "正在核对…" : "选择本机 CSV"}
          </button>
          <small>关窗即清空本次表格。请自行保留原文件。</small>
        </section>
      ) : (
        <>
          <div className="lc-work">
            <aside>
              <div className="lc-filename">
                <strong>{file.name}</strong>
                <button type="button" disabled={waiting} onClick={select}>
                  换表
                </button>
              </div>
              <small>
                {file.sheet.rows.length.toLocaleString("en-US")} 行 ·{" "}
                {file.sheet.columns.length} 列 ·{" "}
                {file.sheet.digest.slice(0, 10)}
              </small>
              {check && active && (
                <span className="lc-ok" role="status">
                  <Check size={15} />
                  本次重算与记录一致
                </span>
              )}
              <fieldset disabled={waiting || !!check}>
                <Controls sheet={file.sheet} spec={spec} edit={edit} />
              </fieldset>
              {check ? (
                <button
                  type="button"
                  onClick={() => {
                    setReplay(false);
                    edit(spec);
                  }}
                  disabled={waiting}
                >
                  用这张表另算
                </button>
              ) : (
                <button
                  className="lc-action"
                  type="button"
                  disabled={waiting}
                  onClick={() => void job(() => run(file.sheet))}
                >
                  {busy ? "正在核对…" : "核对全部记录"}
                </button>
              )}
            </aside>
            {active ? (
              <Results sheet={file.sheet} result={active.result} />
            ) : (
              <Sample sheet={file.sheet} />
            )}
          </div>
          {active && !check && (
            <footer>
              <div>
                <strong>只记录全表汇总和核算方法。</strong>{" "}
                原始行、列名和文件名不会放进笔记。请自行判断条件是否可比。
                {repeated && <p role="status">这条记录已在判断中。</p>}
                {combined.length > 1800 && (
                  <p role="alert">追加会超过 1,800 字，请先精简个人判断。</p>
                )}
                {preview && (
                  <>
                    <p>
                      以下汇总、选法和指纹将放入草稿。另点「保存判断」才会写入工作区。
                    </p>
                    <code>{active.line}</code>
                  </>
                )}
              </div>
              {!preview ? (
                <button
                  type="button"
                  disabled={waiting || repeated || combined.length > 1800}
                  onClick={() => setPreview(true)}
                >
                  预览核算记录
                </button>
              ) : (
                <button
                  type="button"
                  className="lc-action"
                  disabled={waiting || repeated || combined.length > 1800}
                  onClick={() => {
                    append(combined);
                    leave();
                  }}
                >
                  放入判断草稿
                </button>
              )}
            </footer>
          )}
        </>
      )}
    </dialog>,
    document.body,
  );
}
