import { useQuery } from "@tanstack/react-query";
import { GitBranch, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import { preview } from "./preview";
import "./revisions.css";

export type Columns = components["schemas"]["RevisionColumns"];
type Frame = components["schemas"]["RevisionFrame"];

export type RevisionOption = {
  kb: string;
  version: string;
  current?: Columns;
  previous?: Columns | null;
  choose: (next?: Columns) => void;
};

function ColumnForm({
  table,
  active,
  apply,
}: {
  table: Frame;
  active?: Columns;
  apply: (c: Columns) => void;
}) {
  const [kind, setKind] = useState<Columns["kind"]>(active?.kind ?? "revision");
  const [older, selectOlder] = useState(active?.previous ?? 0);
  const [later, selectLater] = useState(active?.following ?? 0);
  const [status, selectStatus] = useState(active?.status ?? 0);
  const options = table.fields.slice(1);
  const valid = older && later && new Set([older, later, status]).size === 3;
  const field = (
    caption: string,
    val: number,
    change: (v: number) => void,
    optional = false,
  ) => (
    <label>
      {caption}
      <select value={val} onChange={(e) => change(Number(e.target.value))}>
        <option value="0">{optional ? "不显示状态" : "选择对应表头"}</option>
        {options.map((f) => (
          <option key={f.column} value={f.column}>
            {f.name}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <>
      <p className="rv-id">
        用首列 <strong>{table.fields[0].name}</strong>{" "}
        查找编号。请按每一行的含义确认前后方向。
      </p>
      <div className="rv-kind">
        <button
          type="button"
          aria-pressed={kind === "revision"}
          onClick={() => setKind("revision")}
        >
          修订版本
        </button>
        <button
          type="button"
          aria-pressed={kind === "replacement"}
          onClick={() => setKind("replacement")}
        >
          文件替代
        </button>
      </div>
      <div className="rv-fields">
        {field(
          kind === "revision" ? "从哪份修订而来" : "它取代了谁",
          older,
          selectOlder,
        )}
        {field(
          kind === "revision" ? "后来修订为哪份" : "谁取代了它",
          later,
          selectLater,
        )}
        {field("文件状态（可选）", status, selectStatus, true)}
      </div>
      {!!older && !!later && !valid && (
        <p role="alert">前身、后继和状态需要使用不同的列。</p>
      )}
      <footer>
        <span>
          仅核查本表内互相指向的编号。文件处理状态无法证明技术内容已被采纳。
        </span>
        <button
          className="rv-apply"
          disabled={!valid}
          type="button"
          onClick={() =>
            apply({
              frame: table.frame,
              kind,
              previous: older,
              following: later,
              status: status || null,
            })
          }
        >
          本轮按这些列查
        </button>
      </footer>
    </>
  );
}

function Configure({
  option,
  close,
}: {
  option: RevisionOption;
  close: () => void;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const { kb, version } = option;
  const resume = option.current ?? option.previous;
  const [selected, select] = useState(resume?.frame);
  const q = useQuery({
    queryKey: ["revision-fields", kb, version],
    queryFn: async ({ signal }) =>
      unwrap(
        await preview(signal, () =>
          api.POST("/v1/knowledge-bases/{kb_id}/readings/revision-fields", {
            params: { path: { kb_id: kb } },
            body: { version_ids: [version] },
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
  const rows = q.data ?? [];
  const frame = rows.find((f) => f.frame === selected) ?? rows[0];
  return (
    <dialog
      className="rv-config"
      ref={modal}
      aria-label="选择文件关系"
      onCancel={close}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <header>
        <h2>选择文件关系</h2>
        <button type="button" aria-label="取消设置" onClick={close}>
          <X size={18} />
        </button>
      </header>
      {q.isPending ? (
        <p role="status">读取所选版本的表头…</p>
      ) : q.isError ? (
        <p role="alert">表头读取失败。请关闭后重新核对文件范围。</p>
      ) : !frame ? (
        <p>
          未识别出可核对的表格。请使用首列为唯一编号、含前身与后继两列的工作表。
        </p>
      ) : (
        <>
          {rows.length > 1 ? (
            <label>
              工作表
              <select
                value={frame.frame}
                onChange={(e) => select(e.target.value)}
              >
                {rows.map((f) => (
                  <option key={f.frame} value={f.frame}>
                    {f.name}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <span className="rv-sheet">{frame.name}</span>
          )}
          <ColumnForm
            key={frame.frame}
            table={frame}
            active={resume?.frame === frame.frame ? resume : undefined}
            apply={(c) => {
              option.choose(c);
              close();
            }}
          />
        </>
      )}
    </dialog>
  );
}

export function RevisionPicker({
  option,
  blocked,
}: {
  option: RevisionOption;
  blocked: boolean;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        disabled={blocked}
        className="rv-switch"
        aria-pressed={!!option.current}
        onClick={() => setOpen(true)}
      >
        <GitBranch size={14} />
        {option.current
          ? option.current.kind === "revision"
            ? "本轮查修订"
            : "本轮查替代"
          : "追踪修订"}
      </button>
      {option.current && (
        <button
          type="button"
          className="rv-clear"
          disabled={blocked}
          aria-label="取消本轮追踪"
          onClick={() => option.choose()}
        >
          <X size={14} />
        </button>
      )}
      {open && <Configure option={option} close={() => setOpen(false)} />}
    </>
  );
}
