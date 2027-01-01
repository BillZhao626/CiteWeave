import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Check, Columns2, ExternalLink, PencilLine, X } from "lucide-react";
import { ApiError } from "../api";
import { PdfPage } from "../pdf-page";
import { PdfAccess } from "../pdf-session";
import { originalError } from "../pdf-original";
import { openOriginals, type Selection, type Side } from "./page-originals";
import { Overlay } from "./pdf-frame";
import { sameArea, type Area } from "./pdf-area-data";
import { ChapterList, ReviewPositions } from "./review-positions";
import {
  refreshTopicLists,
  researchError,
  revise,
  type Mutation,
} from "./research-data";
import { recentKey } from "./service";
import { RelatedPage } from "./related-page";
import "./pair-review.css";

type Tag = "A" | "B";
export type Review = {
  files: Selection;
  question: string;
  origin?: { id: string; page: number };
};
type Props = Review & { close: (topic?: string) => void; enhanced?: boolean };
type Mark = (box?: Area) => void;
const empty: never[] = [];

function place(side: Side) {
  const at = side.request;
  if (!at) return "手动选页";
  if (at.kind === "page") return side.hint ? "PDF 页码" : "页码超出范围";
  const label = (at.kind === "figure" ? "图 " : "表 ") + at.number;
  return label + (side.hint ? " · 题注线索" : " · 请手动查找");
}

function OnScreen({ ready }: { ready: (ok: boolean) => void }) {
  useLayoutEffect(() => {
    ready(true);
    return () => ready(false);
  }, [ready]);
  return null;
}

function Original({
  side,
  tag,
  mark,
  choose,
  locked,
  ready,
  wide,
  mirror,
  restore,
  resume,
  remember,
}: {
  wide?: boolean;
  mirror?: () => void;
  restore?: boolean;
  resume?: number;
  remember: (n: number) => void;
  side: Side;
  tag: string;
  mark?: Area;
  choose: Mark;
  locked: boolean;
  ready: (ok: boolean) => void;
}) {
  const { file, url, open, hint } = side;
  const [page, show] = useState(resume ?? hint?.page ?? 1);
  const [pending, defer] = useState<number>();
  const [drawing, draw] = useState(false);
  const [error, notify] = useState("");
  const at = hint?.page === page;
  const [folded, fold] = useState(false);
  const linked = at && hint.related;
  const position = at
    ? hint.y
    : hint?.related?.page === page
      ? (hint.related.top + hint.related.bottom) / 2
      : undefined;
  const pointer = useMemo(
    () => (position === undefined || mark ? undefined : { page, y: position }),
    [position, mark, page],
  );
  function move(n: number) {
    if (
      locked ||
      n === page ||
      !Number.isInteger(n) ||
      n < 1 ||
      n > file.page_count
    )
      return;
    if (mark) {
      defer(n);
      return;
    }
    reset(n);
  }
  function reset(n: number) {
    choose();
    notify("");
    draw(false);
    defer(undefined);
    remember(n);
    show(n);
  }
  return (
    <section className="du-sheet" data-wide={wide} aria-label={"原件 " + tag}>
      <div className="du-file">
        <b>{tag}</b>
        <a
          title={file.filename + " · 另开原始 PDF"}
          href={url + "#page=" + page}
          target="_blank"
          rel="noopener noreferrer"
        >
          <span>{file.filename}</span>
          <ExternalLink size={13} />
        </a>
        <small title={"SHA-256 " + file.source_sha256}>v{file.sequence}</small>
        <button
          type="button"
          className="du-draw"
          data-chosen={!!mark}
          disabled={locked || !!pending}
          aria-pressed={drawing}
          onClick={() => {
            draw(!drawing);
            notify("");
          }}
        >
          {mark && !drawing ? <Check size={14} /> : <PencilLine size={14} />}
          {drawing ? "结束框选" : mark ? "已选 · 重框" : "框选依据"}
        </button>
      </div>
      <div className="du-strip">
        {pending ? (
          <>
            <span role="status">换页将移除此处框选</span>
            <button
              type="button"
              disabled={locked}
              onClick={() => reset(pending)}
            >
              改看第 {pending} 页
            </button>
            <button type="button" onClick={() => defer(undefined)}>
              取消
            </button>
          </>
        ) : error ? (
          <span role="alert">{error}</span>
        ) : drawing ? (
          <span>在原页拖出矩形，也可在页首选整页。</span>
        ) : (
          <>
            {hint && !at ? (
              <button
                type="button"
                disabled={locked}
                onClick={() => move(hint.page)}
              >
                回到第 {hint.page} 页
              </button>
            ) : (
              <span>{place(side)}</span>
            )}
            {linked && wide ? (
              <button
                type="button"
                disabled={locked || !!pending}
                onClick={() => move(linked.page)}
              >
                看第 {linked.page} 页正文
              </button>
            ) : linked ? (
              <button
                type="button"
                disabled={locked}
                aria-expanded={!folded}
                onClick={() => fold(!folded)}
              >
                {folded ? "也看正文" : "收起正文"}
              </button>
            ) : (
              hint && at && hint.y !== undefined && <span>请核对图表本身</span>
            )}
            {hint?.related?.page === page && <span>正文提及，非题注</span>}
            {!hint && !mirror && page === 1 && <span>从第 1 页打开</span>}
            {mirror && (
              <button type="button" onClick={mirror} disabled={locked}>
                {restore ? "恢复两篇" : "另一栏也看这篇"}
              </button>
            )}
            {mark && (
              <button type="button" disabled={locked} onClick={() => choose()}>
                移除框选
              </button>
            )}
          </>
        )}
      </div>
      <div className="du-volume">
        {wide && (
          <ChapterList
            side={side}
            page={page}
            move={move}
            disabled={locked || !!pending || drawing}
          />
        )}
        <section className="pv-paper">
          <PdfAccess.Provider value={open}>
            <PdfPage
              identity={file.id}
              contentUrl={url}
              expectedHash={file.source_sha256}
              ranges={empty}
              review={{
                page,
                total: file.page_count,
                go: move,
                wide,
                sideBySide: hint?.y !== undefined ? "width" : "page",
                caption:
                  at && side.request?.kind !== "page"
                    ? side.request?.kind
                    : undefined,
                zoomArea: mark,
                pointer,
                layer: (
                  <>
                    <OnScreen ready={ready} />
                    <Overlay
                      key={page}
                      area={mark}
                      select={(bounds) => {
                        if (locked) return;
                        if (bounds) {
                          choose({
                            ...bounds,
                            version_id: file.id,
                            source_sha256: file.source_sha256,
                            page,
                          });
                          draw(false);
                          notify("");
                        } else choose();
                      }}
                      active={drawing}
                      locked={locked || !!pending}
                      fail={notify}
                    />
                  </>
                ),
              }}
            />
          </PdfAccess.Provider>
        </section>
      </div>
      {linked && !folded && !wide && (
        <RelatedPage
          side={side}
          region={linked}
          jump={() => move(linked.page)}
          disabled={locked || !!pending}
        />
      )}
    </section>
  );
}

export default function PairReview({
  files,
  question,
  origin,
  close,
  enhanced = false,
}: Props) {
  const kb = files[0].kb_id;
  const cache = useQueryClient();
  const modal = useRef<HTMLDialogElement>(null);
  const lookup = useRef<AbortController | undefined>(undefined);
  const blocked = useRef(false);
  const [sides, show] = useState<Awaited<ReturnType<typeof openOriginals>>>();
  const [problem, fail] = useState("");
  const [wide, expand] = useState<Tag>();
  const [mirrored, repeat] = useState<Tag>();
  const [places, remember] = useState<Record<string, number>>({});
  const [previewed, verify] = useState(false);
  const [a, b] = sides
    ? [
        mirrored === "B" ? sides[1] : sides[0],
        mirrored === "A" ? sides[0] : sides[1],
      ]
    : [];
  const same = !!a && !!b && a.file.id === b.file.id;
  const [first, markFirst] = useState<Area>();
  const [second, markSecond] = useState<Area>();
  const [left, seeLeft] = useState(false);
  const [right, seeRight] = useState(false);
  const [saving, wait] = useState(false);
  const [editing, edit] = useState(false);
  const [discard, askDiscard] = useState(false);
  const [pending, check] = useState<Mutation>();
  const [message, tell] = useState("");
  const [receipt, saved] = useState<{ id: string; current: boolean }>();
  const suggested = useMemo(
    () => Array.from(question.replace(/\s+/g, " ")).slice(0, 72).join(""),
    [question],
  );
  const [title, name] = useState(suggested);
  const [note, write] = useState("");
  const locked = saving || !!pending || !!receipt || discard || editing;
  const dirty =
    !receipt &&
    (!!first ||
      !!second ||
      !!note ||
      title !== suggested ||
      saving ||
      !!pending);
  const duplicate = !!first && !!second && sameArea(first, second);
  const canSave = !!first && !!second && left && right && !duplicate;
  const canCommit = canSave && (!same || previewed);
  function pane(tag: Tag, side: Side) {
    const isA = tag === "A";
    const key = tag + side.file.id;
    const mayReplace =
      enhanced &&
      files.length === 2 &&
      !question &&
      !locked &&
      !(isA ? second : first);
    return (
      <Original
        key={key}
        tag={tag}
        side={side}
        ready={isA ? seeLeft : seeRight}
        choose={isA ? markFirst : markSecond}
        mark={isA ? first : second}
        locked={locked}
        wide={enhanced ? wide === tag : undefined}
        resume={places[key]}
        remember={(n) => remember((was) => ({ ...was, [key]: n }))}
        mirror={
          mayReplace && (!mirrored || mirrored === tag)
            ? () => {
                repeat(mirrored ? undefined : tag);
                expand(undefined);
              }
            : undefined
        }
        restore={!!mirrored}
      />
    );
  }

  useEffect(() => {
    const node = modal.current!;
    node.showModal();
    const owner = new AbortController();
    const search = new AbortController();
    lookup.current = search;
    void openOriginals(files, question, owner, search.signal, origin?.page)
      .then((pair) => {
        if (!owner.signal.aborted) show(pair);
      })
      .catch((e: unknown) => {
        if (!owner.signal.aborted) {
          fail(originalError(e));
          owner.abort();
        }
      });
    return () => {
      search.abort();
      owner.abort();
      node.close();
    };
  }, [files, question, origin]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function leave() {
    if (blocked.current) return;
    if (dirty) askDiscard(true);
    else close();
  }
  async function save() {
    if (blocked.current || receipt || discard || !editing) return;
    let tx = pending;
    if (!tx) {
      if (!canCommit || !title.trim()) return;
      const id = crypto.randomUUID();
      tx = {
        topic: id,
        body: {
          operation_id: id,
          change: {
            ...(same
              ? { kind: "pdf_spread" as const, reading_id: origin?.id ?? null }
              : { kind: "pdf_pair" as const }),
            kb_id: kb,
            question: question || title.trim(),
            title: title.trim(),
            note: note.trim() || null,
            areas: [first, second],
          },
        },
      };
    }
    blocked.current = true;
    wait(true);
    tell("");
    try {
      const result = await revise(tx);
      check(undefined);
      saved({ id: tx.topic, current: result.revision_id === tx.topic });
      void refreshTopicLists(cache);
      void cache
        .cancelQueries({ queryKey: recentKey(kb) })
        .then(() => cache.invalidateQueries({ queryKey: recentKey(kb) }));
    } catch (err) {
      if (
        !pending &&
        err instanceof ApiError &&
        [400, 401, 403, 404, 409, 413, 422].includes(err.status)
      ) {
        tell(researchError(err));
      } else {
        check(tx);
        tell("尚未确认保存结果。可用同一编号再次确认，不会重复收录。");
      }
    } finally {
      blocked.current = false;
      wait(false);
    }
  }

  return (
    <dialog
      ref={modal}
      className="du-modal"
      aria-labelledby="du-heading"
      onCancel={(e) => {
        e.preventDefault();
        leave();
      }}
    >
      <div className="du-shell">
        <header className="du-head">
          <h2 id="du-heading">
            <Columns2 size={19} />
            {same ? "同篇对照" : "并排核对"}
          </h2>
          <div tabIndex={0}>{question || "浏览原件 · 收录时再写核查问题"}</div>
          {enhanced && sides && !editing && (
            <section className="du-layout" aria-label="阅读布局">
              {(["A", undefined, "B"] as const).map((tag) => (
                <button
                  type="button"
                  key={tag ?? "both"}
                  aria-pressed={wide === tag}
                  disabled={locked}
                  onClick={() => expand(tag)}
                >
                  {tag ? "细读 " + tag : "并排"}
                </button>
              ))}
            </section>
          )}
          <button
            type="button"
            aria-label="关闭并排核对"
            disabled={saving}
            onClick={leave}
          >
            <X size={19} />
          </button>
        </header>
        {a && b ? (
          <>
            <div
              className="pv-study du-spread"
              data-reading={wide}
              inert={same && editing}
            >
              {pane("A", a)}
              {pane("B", b)}
            </div>
            {same && editing && first && second && (
              <ReviewPositions
                a={a}
                b={b}
                left={first}
                right={second}
                verified={verify}
              />
            )}
          </>
        ) : (
          <section className="du-wait">
            {problem ? (
              <div role="alert">{problem} 请关闭并检查文件的版本和权限。</div>
            ) : (
              <>
                <div role="status">正在核对原件和页码…</div>
                <button type="button" onClick={() => lookup.current?.abort()}>
                  跳过题注查找，手动翻页
                </button>
              </>
            )}
          </section>
        )}
        {sides && (
          <footer className="du-foot">
            {discard ? (
              <div className="du-line">
                <div role="alert">
                  {pending
                    ? "保存可能已完成。关闭前请记下议题名，从研究议题检查。"
                    : question
                      ? "尚未保存的框选和判断会被清除。原问题会保留。"
                      : "尚未保存的框选、问题和判断会被清除。"}
                </div>
                <button type="button" onClick={() => close()}>
                  仍然关闭
                </button>
                <button
                  type="button"
                  className="du-primary"
                  onClick={() => askDiscard(false)}
                >
                  继续核对
                </button>
              </div>
            ) : receipt ? (
              <div className="du-line">
                <div role="status">
                  {receipt.current
                    ? "两处原文已存入「" +
                      title.trim() +
                      "」。可从研究议题重新打开。"
                    : "保存后议题已有新改动。上方保留本次选区，请查看最新记录。"}
                </div>
                <button type="button" onClick={leave}>
                  完成
                </button>
                <button
                  type="button"
                  className="du-primary"
                  onClick={() => close(receipt.id)}
                >
                  查看研究议题
                </button>
              </div>
            ) : editing ? (
              <>
                <div className="du-fields">
                  <label>
                    {question ? "新议题名称" : "核查问题（同时用作新议题名称）"}
                    <input
                      maxLength={100}
                      value={title}
                      readOnly={saving || !!pending}
                      onChange={(e) => name(e.target.value)}
                    />
                  </label>
                  <label>
                    我的判断（可选，保留为待核实）
                    <textarea
                      rows={2}
                      maxLength={1800}
                      placeholder="条件哪里一致？哪些差异可能改变判断？"
                      readOnly={saving || !!pending}
                      value={note}
                      onChange={(e) => write(e.target.value)}
                    />
                  </label>
                </div>
                <div className="du-line">
                  {message ? (
                    <div role="alert">{message}</div>
                  ) : (
                    <div role="status">
                      {same
                        ? origin
                          ? "将在新议题中引用本次阅读的两处原文。"
                          : "将创建一个研究议题和一条原页阅读记录。"
                        : "将创建一个研究议题和两条原页阅读记录。"}
                    </div>
                  )}
                  {!pending && (
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => {
                        edit(false);
                        tell("");
                      }}
                    >
                      调整选区
                    </button>
                  )}
                  <button
                    type="button"
                    className="du-primary"
                    disabled={
                      saving || (!pending && (!canCommit || !title.trim()))
                    }
                    onClick={() => void save()}
                  >
                    {saving
                      ? "正在核对…"
                      : pending
                        ? "确认本次保存"
                        : "保存两处原文"}
                  </button>
                </div>
              </>
            ) : (
              <div className="du-line">
                <div role="status">
                  {duplicate
                    ? "两处框选相同。请保留一处，重新框选另一处。"
                    : canSave
                      ? "已选 A 第 " +
                        first.page +
                        " 页和 B 第 " +
                        second.page +
                        " 页。可一起保存，稍后继续。"
                      : "当前只读。可分别框选条件和结果，留给下次复查。"}
                </div>
                <span>{Number(!!first) + Number(!!second)} / 2 处</span>
                <button
                  type="button"
                  className="du-primary"
                  disabled={!canSave}
                  onClick={() => edit(true)}
                >
                  {same ? "核对选区并收录" : "收录到新议题"}
                </button>
              </div>
            )}
          </footer>
        )}
      </div>
    </dialog>
  );
}
