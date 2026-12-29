import { useQuery } from "@tanstack/react-query";
import { Columns2, X } from "lucide-react";
import { type RefObject, useEffect, useRef, useState } from "react";
import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import { preview } from "./preview";
import "./study.css";

export type Study = components["schemas"]["StudyChoice"];
type Frame = components["schemas"]["StudyFrame"];
type RecordPlace = Study["subject"];
type File = { id: string; filename: string };
type Side = "subject" | "baseline";
export type StudyOption = {
  kb: string;
  files: File[];
  current?: Study;
  button?: RefObject<HTMLButtonElement | null>;
  previous?: Study | null;
  choose: (choice?: Study) => void;
};

function column(f: Frame, i: number, h: number) {
  return [
    ...new Set(
      f.preview
        .slice(0, h)
        .map((row) => row[i - 1])
        .filter(Boolean),
    ),
  ].join(" / ");
}

function records(f: Frame, r: RecordPlace) {
  return r.axis === "col"
    ? f.preview[0].map((_, i) => i + 1).slice(1)
    : f.preview.map((_, i) => i + 1).slice(r.headers);
}

function short(label: string, n = 58) {
  return label.length > n ? label.slice(0, n) + "…" : label;
}

function recordName(f: Frame, r: RecordPlace, i: number) {
  const row = r.axis === "row";
  const text = row
    ? f.preview[i - 1].slice(0, 6).filter(Boolean).join(" · ")
    : column(f, i, r.headers);
  return "第 " + i + (row ? " 行" : " 列") + (text ? " · " + short(text) : "");
}

function Settings({
  option,
  frames,
  close,
}: {
  option: StudyOption;
  frames: Frame[];
  close: () => void;
}) {
  const { files } = option;
  const previous = option.current ?? option.previous;
  const single = files.length === 1;
  const available = (id: string) => frames.filter((f) => f.version_id === id);
  const file = (id: string) => files.find((f) => f.id === id)!;
  const frame = (r: RecordPlace) =>
    available(r.version_id).find((f) => f.table === r.table)!;
  const initial = (f: Frame): RecordPlace => ({
    version_id: f.version_id,
    table: f.table,
    axis: f.width > 2 ? "col" : "row",
    headers: 1,
    position: 0,
  });
  const [a, setA] = useState(
    () => previous?.subject ?? initial(available(files[0].id)[0]),
  );
  const [b, setB] = useState(
    () => previous?.baseline ?? initial(available(files.at(-1)!.id)[0]),
  );
  const [two, split] = useState(!single || a.table !== b.table);
  // Reopening an answer may restore its places, never approval to subtract.
  const [out, pick] = useState<number[]>(
    previous?.aligned && !option.current ? [] : (previous?.measures ?? []),
  );
  const [relative, setRelative] = useState(!!previous?.relative);
  const basis =
    frames.length > 0 && frames.every((f) => f.basis === frames[0].basis)
      ? frames[0].basis
      : undefined;
  const [conditions, setConditions] = useState<number[]>(
    basis ? (previous?.basis?.conditions ?? []) : [],
  );
  const same = single && a.table === b.table;
  const left = frame(a);
  const availableContext = !!(left.above?.length || frame(b).above?.length);
  const [withContext, enableContext] = useState(
    () => !previous || previous.context === "numbered",
  );
  const clear = () => {
    pick([]);
    setConditions([]);
    setRelative(false);
  };
  function layout(side: Side, value: RecordPlace) {
    clear();
    if (side === "subject") setA(value);
    else setB(value);
    if (!two && side === "subject") setB({ ...value, position: 0 });
  }
  function selectFrame(side: Side, r: RecordPlace) {
    const f = frame(r),
      rows = f.preview;
    const field = (update: Partial<RecordPlace>) =>
      layout(side, { ...r, position: 0, ...update });
    const headerOptions = Array.from(
      { length: Math.min(4, f.height - 1) },
      (_, n) => n + 1,
    );
    if (f.width === 2 && r.axis === "col") headerOptions.unshift(0);
    return (
      <fieldset className="st-layout">
        <legend title={file(r.version_id).filename}>
          {two ? (side === "subject" ? "关注 · " : "参照 · ") : ""}
          {file(r.version_id).filename}
        </legend>
        <label>
          原表
          <select
            aria-label={side === "subject" ? "关注原表" : "参照原表"}
            value={f.table}
            onChange={(e) =>
              layout(
                side,
                initial(
                  available(r.version_id).find(
                    (x) => x.table === Number(e.target.value),
                  )!,
                ),
              )
            }
          >
            {available(r.version_id).map((x) => (
              <option key={x.table} value={x.table}>
                文件第 {x.table} 张表 ·
                {short(x.preview[0].filter(Boolean).join(" · "), 42)} （
                {x.height} × {x.width}）
              </option>
            ))}
          </select>
        </label>
        <div className="st-controls">
          <label>
            对象位置
            <select
              value={r.axis}
              onChange={(e) =>
                field({
                  axis: e.target.value as RecordPlace["axis"],
                  headers: r.headers || 1,
                })
              }
            >
              <option value="col">按列比较</option>
              <option value="row">按行比较</option>
            </select>
          </label>
          <label>
            表头占几行
            <select
              value={r.headers}
              onChange={(e) => field({ headers: Number(e.target.value) })}
            >
              {headerOptions.map((h) => (
                <option key={h} value={h}>
                  {h ? h + " 行" : "无表头 · 键值"}
                </option>
              ))}
            </select>
          </label>
        </div>
        {!!f.above?.length && <p className="st-near">{f.above.join(" · ")}</p>}
        <div
          className="st-sample"
          tabIndex={0}
          aria-label="原表开头，可左右滚动"
        >
          <table>
            <tbody>
              {rows.slice(0, Math.max(4, r.headers + 2)).map((row, i) => (
                <tr key={i} data-head={i < r.headers}>
                  <th scope="row">{i + 1}</th>
                  {row.map((text, j) => (
                    <td key={j} title={text}>
                      {text}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {f.held > 0 && (
          <small>有 {f.held} 格含无法安全还原的内容，将提示核对原件。</small>
        )}
      </fieldset>
    );
  }
  const position = (side: Side, r: RecordPlace) => (
    <label>
      {side === "subject" ? "关注对象" : "参照对象"}
      <select
        value={r.position}
        onChange={(e) => {
          clear();
          (side === "subject" ? setA : setB)({
            ...r,
            position: Number(e.target.value),
          });
        }}
      >
        <option value={0}>选择{r.axis === "row" ? "行" : "列"}</option>
        {records(frame(r), r).map((i) => (
          <option key={i} value={i}>
            {recordName(frame(r), r, i)}
          </option>
        ))}
      </select>
    </label>
  );
  const complete =
    a.position > 0 &&
    b.position > 0 &&
    (!same || (!two && a.position !== b.position));
  const allowed =
    !same &&
    basis === "basis-v2" &&
    left.aligned === "matched-v1" &&
    frame(b).aligned === "matched-v1";
  const flat =
    allowed &&
    complete &&
    a.axis === b.axis &&
    a.headers === 1 &&
    b.headers === 1;
  const offers = useQuery({
    queryKey: ["reading-matches", option.kb, a, b],
    queryFn: async ({ signal }) =>
      unwrap(
        await preview(signal, () =>
          api.POST("/v1/knowledge-bases/{kb_id}/readings/study-matches", {
            params: { path: { kb_id: option.kb } },
            body: { subject: a, baseline: b },
          }),
        ),
      ),
    enabled: flat,
    retry: false,
    refetchOnWindowFocus: false,
    gcTime: 0,
  });
  const matched =
    flat && offers.isSuccess && !offers.isFetching ? offers.data : [];
  const unconfirmed =
    !same && out.some((n) => !matched.some((m) => m.subject_position === n));
  const fields =
    a.axis === "row"
      ? left.preview[0].map(
          (_, i) => [i + 1, column(left, i + 1, a.headers)] as const,
        )
      : left.preview.map((row, i) => [i + 1, row[0]] as const).slice(a.headers);
  return (
    <>
      <div className="st-mode">
        {single && available(files[0].id).length > 1 ? (
          <label>
            <input
              type="checkbox"
              checked={two}
              onChange={(e) => {
                clear();
                split(e.target.checked);
                setB(
                  e.target.checked
                    ? initial(
                        available(a.version_id).find(
                          (f) => f.table !== a.table,
                        )!,
                      )
                    : { ...a, position: 0 },
                );
              }}
            />{" "}
            同一份资料选两张表
          </label>
        ) : (
          <span>
            {single
              ? "选择同表中的两组记录"
              : "跨文件仅对照同名字段，不自动换算"}
          </span>
        )}
        <button
          type="button"
          onClick={() => {
            setA(b);
            setB(a);
            clear();
          }}
        >
          交换关注与参照
        </button>
      </div>
      <div className="st-columns" data-two={two}>
        {selectFrame("subject", a)}
        {two && selectFrame("baseline", b)}
      </div>
      {availableContext && (
        <label className="st-attach">
          <input
            type="checkbox"
            checked={withContext}
            onChange={(e) => enableContext(e.target.checked)}
          />
          保留带表号的表前原文
        </label>
      )}
      <div className="st-controls st-pairing">
        {position("subject", a)}
        {position("baseline", b)}
      </div>
      {same && two && (
        <p role="alert">请为参照选择另一张表，或取消选两张表。</p>
      )}
      {same && !two && records(left, a).length < 2 && (
        <p role="status">此方向没有两组记录。可更换比较方向或检查表头行数。</p>
      )}
      {basis && complete && (
        <fieldset className="st-criteria">
          <legend>
            先核对哪些条件 <small>可选 · 最多 8 项</small>
          </legend>
          <p>从关注侧选择需要核对的字段。原文相同、不同和缺项会分开标出。</p>
          <div>
            {fields.map(([i, t]) => (
              <label key={i}>
                <input
                  type="checkbox"
                  value={i}
                  checked={conditions.includes(i)}
                  disabled={
                    !t ||
                    out.includes(i) ||
                    (conditions.length >= 8 && !conditions.includes(i))
                  }
                  onChange={(e) =>
                    setConditions(
                      e.target.checked
                        ? [...conditions, i]
                        : conditions.filter((n) => n !== i),
                    )
                  }
                />
                {t || "未命名"} <small>#{i}</small>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {allowed && complete && (
        <fieldset className="st-measures st-paired">
          <legend>
            计算跨表差值 <small>可选 · 关注减参照</small>
          </legend>
          {!flat ? (
            <p>仅支持同方向、单行表头。仍可核对原文。</p>
          ) : offers.isError ? (
            <p role="alert">配对未能核实。可只核对原文，或重新选择记录。</p>
          ) : offers.isPending || offers.isFetching ? (
            <p role="status">正在逐项核对两张表的字段和单位…</p>
          ) : matched.length ? (
            <>
              <p>
                仅列出两表中各出现一次、标注单位相同的可计算项。核实前提后勾选，差值不能说明哪种方案更好。
              </p>
              <div>
                {matched.map((m) => {
                  const i = m.subject_position;
                  return (
                    <label key={i}>
                      <input
                        type="checkbox"
                        value={i}
                        checked={out.includes(i)}
                        disabled={
                          conditions.includes(i) ||
                          (out.length >= 8 && !out.includes(i))
                        }
                        onChange={(e) =>
                          pick(
                            e.target.checked
                              ? [...out, i]
                              : out.filter((n) => n !== i),
                          )
                        }
                      />
                      <span>
                        {m.heading}{" "}
                        <small>
                          #{i} 对 #{m.baseline_position}
                        </small>
                      </span>
                      <b>
                        {m.subject_value} <span>−</span> {m.baseline_value}
                      </b>
                    </label>
                  );
                })}
              </div>
            </>
          ) : (
            <p>
              未找到可安全相减的单值。可对照原文，检查字段是否唯一、表头单位是否一致。
            </p>
          )}
        </fieldset>
      )}
      {unconfirmed && !(flat && offers.isFetching) && (
        <p role="alert">
          上次勾选的计算项无法核实。
          <button type="button" onClick={() => pick([])}>
            取消计算，保留前提
          </button>
        </p>
      )}
      {same && complete && (
        <fieldset className="st-measures">
          <legend>
            计算差值 <small>可选 · 关注减参照</small>
          </legend>
          <div>
            {fields.map(([i, t]) => (
              <label key={i}>
                <input
                  type="checkbox"
                  checked={out.includes(i)}
                  disabled={
                    !t ||
                    conditions.includes(i) ||
                    (out.length >= 8 && !out.includes(i))
                  }
                  value={i}
                  onChange={(e) => {
                    const next = e.target.checked
                      ? [...out, i]
                      : out.filter((n) => n !== i);
                    pick(next);
                    if (!next.length) setRelative(false);
                  }}
                />
                {t || "未命名"} <small>#{i}</small>
              </label>
            ))}
          </div>
          {!!out.length && (
            <label>
              <input
                type="checkbox"
                checked={relative}
                onChange={(e) => setRelative(e.target.checked)}
              />{" "}
              我确认这些读数单位一致且有绝对零点，同时计算相对差
            </label>
          )}
        </fieldset>
      )}
      <footer>
        <span>核对上方预览和表头。只对本轮生效。</span>
        <button
          type="button"
          disabled={!complete || unconfirmed}
          onClick={() => {
            option.choose({
              subject: a,
              baseline: b,
              measures: [...out].sort((x, y) => x - y),
              relative,
              ...(!same && out.length
                ? { aligned: "matched-v1" as const }
                : {}),
              ...(basis
                ? {
                    basis: {
                      method: basis,
                      conditions: [...conditions].sort((x, y) => x - y),
                    },
                  }
                : {}),
              ...(withContext && availableContext
                ? { context: "numbered" as const }
                : {}),
            });
            close();
          }}
        >
          用这两组记录
        </button>
      </footer>
    </>
  );
}

function Configure({
  option,
  close,
}: {
  option: StudyOption;
  close: () => void;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const { kb, files } = option,
    ids = files.map((f) => f.id);
  const q = useQuery({
    queryKey: ["reading-study", kb, ids],
    queryFn: async ({ signal }) =>
      unwrap(
        await preview(signal, () =>
          api.POST("/v1/knowledge-bases/{kb_id}/readings/study-tables", {
            params: { path: { kb_id: kb } },
            body: { version_ids: ids },
          }),
        ),
      ),
    retry: false,
    refetchOnWindowFocus: false,
    gcTime: 0,
  });
  useEffect(() => {
    const d = modal.current!;
    d.showModal();
    return () => d.close();
  }, []);
  const data = q.data ?? [];
  const last = option.current ?? option.previous;
  const reuse =
    last &&
    [last.subject, last.baseline].every((s) =>
      data.some((f) => f.table === s.table && s.version_id === f.version_id),
    );
  return (
    <dialog
      className="st-modal"
      ref={modal}
      aria-label="比较原表"
      onCancel={close}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <header>
        <h2>
          <Columns2 size={18} />
          比较原表
        </h2>
        <button type="button" aria-label="关闭比较设置" onClick={close}>
          <X size={16} />
        </button>
      </header>
      {q.isPending ? (
        <p role="status">正在核对原表位置…</p>
      ) : q.isError ? (
        <p role="alert">原表未能读取。请核对文件版本，或一次选择一份。</p>
      ) : !ids.every((id) => data.some((f) => f.version_id === id)) ? (
        <p>没有在每份资料里都找到可定位的 Word 表格。可改用查找原文。</p>
      ) : (
        <Settings
          option={
            reuse
              ? option
              : { ...option, current: undefined, previous: undefined }
          }
          frames={data}
          close={close}
        />
      )}
    </dialog>
  );
}

export function StudyPicker({
  option,
  blocked,
}: {
  option: StudyOption;
  blocked: boolean;
}) {
  const [open, toggle] = useState(false);
  return (
    <>
      <button
        className="st-switch"
        ref={option.button}
        type="button"
        aria-pressed={!!option.current}
        disabled={blocked}
        onClick={() => toggle(true)}
      >
        <Columns2 size={14} />
        {option.current ? "对照已选记录" : "比较原表"}
      </button>
      {option.current && (
        <button
          type="button"
          className="st-remove"
          disabled={blocked}
          aria-label="移除本轮对照"
          onClick={() => option.choose()}
        >
          <X size={14} />
        </button>
      )}
      {open && <Configure option={option} close={() => toggle(false)} />}
    </>
  );
}
