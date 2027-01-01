import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  Check,
  ChevronRight,
  Images,
  Link2,
  NotebookPen,
  RefreshCw,
  Unlink,
} from "lucide-react";
import { ApiError } from "../api";
import {
  getPair,
  hasUpdates,
  putPair,
  type PairRequest,
  type ReadingPair,
} from "./figure-notes-data";
import {
  listTopics,
  readTopic,
  refreshTopicLists,
  researchError,
  topicListKey,
  type Location,
  type Topic,
} from "./research-data";
import { Bundle, ResearchPage } from "./research-view";
import { FileLink, PageFrame } from "./pdf-frame";
import { Originals } from "./pdf-compare";
import { compareLimit, selections } from "./pdf-strips";
import "./figure-notes.css";

const once = {
  gcTime: 0,
  retry: false,
  refetchOnWindowFocus: false,
  refetchOnMount: "always",
} as const;
const readOnly = {
  busy: true,
  mutate: () => {
    throw Error("pair_is_read_only");
  },
};
type Edit = { figures?: Topic; ids: string[]; note: string; checked: boolean };
type Detail = { page: string } | { position: Location };

function Picker({ choose }: { choose: (pages: Topic) => void }) {
  const [offset, move] = useState(0);
  const [target, setTarget] = useState("");
  const list = useQuery({
    ...once,
    queryKey: [...topicListKey, offset],
    queryFn: ({ signal }) => listTopics(offset, signal),
  });
  const figure = useQuery({
    ...once,
    queryKey: ["reader", "pick-figures", target],
    enabled: !!target,
    queryFn: ({ signal }) => readTopic(target, signal),
  });
  const pages = figure.data;
  const items = list.data?.filter((h) => h.pdf_areas);
  if (target)
    return (
      <div className="fn-pick">
        <button className="rq-link" onClick={() => setTarget("")}>
          ‹ 返回标记列表
        </button>
        {figure.isFetching ? (
          <p role="status">核对原件版本…</p>
        ) : figure.error || !pages?.pdf_areas ? (
          <p role="alert">这组标记暂时无法读取，未关联。</p>
        ) : (
          <>
            <strong>{pages.title}</strong>
            <p>请先核对文件和问题。不同格式或同名文件的版本可能不同。</p>
            {pages.entries.map((e) => (
              <div key={e.id} className="fn-sample">
                {e.material.question}
                <small>
                  {e.material.groups[0].source.filename} · 第{" "}
                  {e.material.groups[0].area?.page} 页
                </small>
              </div>
            ))}
            <button className="rq-primary" onClick={() => choose(pages)}>
              并排看这组原图 <ChevronRight size={15} />
            </button>
          </>
        )}
      </div>
    );
  return (
    <div className="fn-pick">
      <p>请选一个已有的 PDF 议题。在原页框选并保存过的图表会列在这里。</p>
      {list.isFetching ? (
        <p role="status">正在读取…</p>
      ) : list.error ? (
        <p role="alert">{researchError(list.error)}</p>
      ) : items?.length ? (
        items.map((h) => (
          <button
            className="fn-option"
            key={h.topic_id}
            onClick={() => setTarget(h.topic_id)}
          >
            <span>
              {h.title}
              <small>
                {h.pins} 处标记 ·{" "}
                {new Date(h.updated).toLocaleDateString("zh-CN")}
              </small>
            </span>
            <ChevronRight size={16} />
          </button>
        ))
      ) : (
        <strong>当前页还没有 PDF 标记。</strong>
      )}
      <div className="rq-buttons">
        {!!offset && (
          <button className="rq-btn" onClick={() => move(offset - 30)}>
            上一页
          </button>
        )}
        {list.data?.length === 30 && (
          <button className="rq-btn" onClick={() => move(offset + 30)}>
            下一页
          </button>
        )}
      </div>
    </div>
  );
}

function FullPage({
  topic,
  id,
  back,
}: {
  topic: Topic;
  id: string;
  back: () => void;
}) {
  const g = topic.entries.find((e) => e.id === id)!.material.groups[0];
  const [page, go] = useState(g.area!.page);
  return (
    <div className="fn-page pv-filepane">
      <header>
        <button className="rq-btn" onClick={back}>
          <ArrowLeft size={16} />
          回到图文核对
        </button>
        <FileLink source={g.source} />
      </header>
      <PageFrame source={g.source} page={page} go={go} pin={g.area!} />
    </div>
  );
}

// The locator is geometry, not a thumbnail or an inferred description.
function Position({
  area: a,
}: {
  area: ReturnType<typeof selections>[number]["area"];
}) {
  return (
    <svg
      className="fn-place"
      viewBox="0 0 10000 10000"
      aria-hidden="true"
      preserveAspectRatio="none"
    >
      <rect
        x={a.left}
        y={a.top}
        width={a.right - a.left}
        height={a.bottom - a.top}
        fill="currentColor"
      />
    </svg>
  );
}

function MarkIndex({
  marks,
  ready,
}: {
  marks: ReturnType<typeof selections>;
  ready: boolean;
}) {
  const grouped = new Map<string, typeof marks>();
  for (const m of marks) {
    const question = m.entries.map((e) => e.material.question).join(" / ");
    grouped.set(question, [...(grouped.get(question) ?? []), m]);
  }
  return (
    <nav className="fn-questions" aria-label="按问题找原图">
      {Array.from(grouped, ([question, items]) => (
        <div key={question}>
          <span>{question}</span>
          <div>
            {items.map((m) => (
              <button
                key={m.badge}
                type="button"
                disabled={!ready}
                title={
                  m.source.filename +
                  " · 第 " +
                  m.area.page +
                  " 页 · 距页顶 " +
                  Math.round(m.area.top / 100) +
                  "%"
                }
                aria-label={
                  "定位 " +
                  m.badge +
                  " · 第 " +
                  m.area.page +
                  " 页 · 距页顶 " +
                  Math.round(m.area.top / 100) +
                  "%"
                }
                onClick={(e) => {
                  const pane = e.currentTarget.closest(".fn-graphics");
                  const strip =
                    pane?.querySelectorAll<HTMLButtonElement>(".pc-strip")[
                      marks.indexOf(m)
                    ];
                  if (strip) {
                    strip.focus({ preventScroll: true });
                    strip.scrollIntoView({
                      block: "center",
                      behavior: "instant",
                    });
                  }
                }}
              >
                <Position area={m.area} />
                <b>{m.badge}</b>第 {m.area.page} 页
              </button>
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
}

function PairBoard({
  data,
  edit,
  update,
  detail,
  view,
  pending,
  request,
  withdraw,
  locked,
}: {
  data: ReadingPair;
  edit?: Edit;
  update: (x?: Edit) => void;
  detail?: Detail;
  view: (x?: Detail) => void;
  pending: boolean;
  request: (c: PairRequest["change"]) => void;
  withdraw: () => void;
  locked: boolean;
}) {
  const { text, status } = data;
  const saved = status !== "empty";
  const editing = !!edit;
  const unavailable = status === "unavailable";
  const figures = edit ? edit.figures : (data.figures ?? undefined);
  const ids = edit ? edit.ids : data.selections;
  const [verified, setVerified] = useState("");
  const marks = useMemo(
    () =>
      selections(ids.map((id) => figures!.entries.find((e) => e.id === id)!)),
    [ids, figures],
  );
  const stamp = JSON.stringify([figures?.revision_id, ...ids]);
  const ready = !!marks.length && verified === stamp;
  const done = useCallback(() => setVerified(stamp), [stamp]);
  const needs = hasUpdates(text, figures, ids);
  const error = needs
    ? "所用文件已有新版。这里保留原版本，比较前请复核。"
    : status === "recheck"
      ? "文字依据或比较条件已变，原判断待复核。"
      : "";
  const old = () =>
    update({
      figures: data.figures ?? undefined,
      ids: data.selections,
      note: data.note ?? "",
      checked: false,
    });
  const active = edit ?? { figures, ids, note: "", checked: false };
  const chosen = editing || !saved;
  const blocked = locked || pending;
  const changeFigures = (next: Topic) => {
    setVerified("");
    update({
      ...active,
      checked: false,
      figures: next,
      ids:
        next.entries.length <= compareLimit
          ? next.entries.map((e) => e.id)
          : [],
    });
  };
  const [remove, confirm] = useState(false);
  return (
    <>
      <div className="fn-main" hidden={!!detail}>
        <div className="fn-basis">
          <section className="fn-text" aria-label="判断的文字依据">
            <header>
              <BookOpen size={16} />
              正文与原表 <small>{text.pins} 组</small>
            </header>
            {text.entries.map((e) => (
              <article key={e.id}>
                <h3>{e.material.question}</h3>
                {e.material.groups.map((g) => (
                  <Bundle
                    key={g.key}
                    entry={e}
                    group={g}
                    focus={(position) => view({ position })}
                    {...readOnly}
                    browse
                  />
                ))}
              </article>
            ))}
          </section>
          <section className="fn-graphics" aria-label="判断的原图依据">
            <header>
              <Images size={16} />
              <span title={figures?.title}>
                PDF 原图{figures && " · " + ids.length + " 处"}
              </span>
              {figures && chosen && (
                <button
                  className="rq-link"
                  disabled={blocked}
                  onClick={() =>
                    update({
                      ...active,
                      figures: undefined,
                      ids: [],
                      checked: false,
                    })
                  }
                >
                  换一组
                </button>
              )}
            </header>
            {!figures ? (
              unavailable && !editing ? (
                <p className="fn-hint">
                  原依据已移除或当前不可访问，旧判断已隐藏。可撤回或重新选择。
                </p>
              ) : (
                <Picker choose={changeFigures} />
              )
            ) : (
              <>
                {chosen && (
                  <div className="fn-choices">
                    <p>选择要与文字一起保存的标记，最多 {compareLimit} 处。</p>
                    {figures.entries.map((e) => (
                      <label key={e.id}>
                        <input
                          type="checkbox"
                          disabled={
                            blocked ||
                            (!ids.includes(e.id) && ids.length >= compareLimit)
                          }
                          checked={ids.includes(e.id)}
                          onChange={() => {
                            setVerified("");
                            update({
                              ...active,
                              checked: false,
                              ids: ids.includes(e.id)
                                ? ids.filter((id) => id !== e.id)
                                : [...ids, e.id],
                            });
                          }}
                        />
                        <Position area={e.material.groups[0].area!} />
                        <span>
                          第 {e.material.groups[0].area?.page} 页 ·{" "}
                          {e.material.question}
                        </span>
                      </label>
                    ))}
                  </div>
                )}
                {!!marks.length && (
                  <>
                    {!chosen && <MarkIndex marks={marks} ready={ready} />}
                    <Originals
                      key={stamp}
                      marks={marks}
                      open={(id) => view({ page: id })}
                      width={840}
                      verified={done}
                    />
                    {marks.map((m) => (
                      <small key={m.badge} className="fn-caption">
                        {m.badge} · {m.source.filename} · v{m.source.sequence} ·{" "}
                        {m.source.source_sha256.slice(0, 8)}
                      </small>
                    ))}
                  </>
                )}
              </>
            )}
          </section>
        </div>
        <section className="fn-decision" aria-label="我的图文判断">
          {error && (
            <p className="rq-alert" role="status">
              {error}
            </p>
          )}
          <div className="fn-actions">
            <strong>
              <NotebookPen size={16} />
              我的图文判断
            </strong>
            <small>个人记录 · 不写入文档或导读答案</small>
            {saved && !editing && (
              <div className="rq-buttons">
                {remove ? (
                  <>
                    <button
                      className="rq-btn"
                      disabled={blocked}
                      onClick={withdraw}
                    >
                      确认撤回判断与关联
                    </button>
                    <button className="rq-link" onClick={() => confirm(false)}>
                      取消
                    </button>
                  </>
                ) : (
                  <>
                    <button className="rq-btn" disabled={blocked} onClick={old}>
                      {unavailable
                        ? "重新选择"
                        : error
                          ? "重新核对"
                          : "修改判断"}
                    </button>
                    <button
                      className="rq-link"
                      disabled={blocked}
                      onClick={() => confirm(true)}
                    >
                      <Unlink size={14} />
                      撤回
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
          {!chosen ? (
            data.note && (
              <div>
                <span
                  className="fn-label"
                  data-verified={ready && data.checked}
                >
                  {!ready
                    ? "原图核对中或不可用"
                    : data.checked
                      ? "我已核对两边原文"
                      : status === "recheck"
                        ? "原记录 · 待复核"
                        : "待我核对"}
                </span>
                <p className="fn-note">{data.note}</p>
              </div>
            )
          ) : figures ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (
                  !ready ||
                  blocked ||
                  !edit?.note.trim() ||
                  (!saved && !editing)
                )
                  return;
                request({
                  kind: "pair",
                  figure_topic_id: figures.topic_id,
                  figure_revision_id: figures.revision_id,
                  selections: ids,
                  note: edit.note.trim(),
                  checked: edit.checked && !needs,
                });
              }}
            >
              <textarea
                aria-label="图文判断"
                value={active.note}
                onChange={(e) =>
                  update({ ...active, note: e.target.value, checked: false })
                }
                placeholder="两边的实验条件一致吗？哪些结果可以比较？"
                maxLength={1800}
                disabled={blocked}
              />
              <div className="fn-actions">
                <label>
                  <input
                    type="checkbox"
                    checked={active.checked && !needs && ready}
                    disabled={!ready || blocked || needs || !active.note.trim()}
                    onChange={(e) =>
                      update({ ...active, checked: e.target.checked })
                    }
                  />{" "}
                  我已核对两边原文
                </label>
                <div className="rq-buttons">
                  <button
                    className="rq-link"
                    type="button"
                    disabled={blocked}
                    onClick={() => update()}
                  >
                    取消
                  </button>
                  <button
                    className="rq-primary"
                    disabled={blocked || !ready || !active.note.trim()}
                  >
                    <Link2 size={15} />
                    保存图文判断
                  </button>
                </div>
              </div>
            </form>
          ) : (
            <p>
              选好文字和图表后，把判断与两处原文一起保存。
              {editing && (
                <button
                  className="rq-link"
                  disabled={blocked}
                  onClick={() => update()}
                >
                  取消修改
                </button>
              )}
            </p>
          )}
        </section>
      </div>
      {detail &&
        ("page" in detail && figures ? (
          <FullPage topic={figures} id={detail.page} back={() => view()} />
        ) : "position" in detail ? (
          <ResearchPage
            topic={text}
            pos={detail.position}
            back={() => view()}
            {...readOnly}
          />
        ) : null)}
    </>
  );
}

export default function FigureNotes({
  id,
  close,
}: {
  id: string;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [edit, update] = useState<Edit>();
  const [detail, view] = useState<Detail>();
  const [message, announce] = useState("");
  const mutex = useRef(false);
  const cache = useQueryClient();
  const key = ["reader", "figure-notes", id];
  const read = useQuery({
    ...once,
    queryKey: key,
    queryFn: ({ signal }) => getPair(id, signal),
    refetchOnWindowFocus: () =>
      !edit && !detail && !mutex.current ? "always" : false,
  });
  const record = read.isError || read.isFetching ? undefined : read.data;
  const commit = useMutation({
    mutationFn: (input: PairRequest) => putPair(id, input),
    gcTime: 0,
    retry: false,
    onSuccess: (data, body) => {
      cache.setQueryData(key, data);
      void refreshTopicLists(cache);
      update(undefined);
      view(undefined);
      announce(
        data.revision_id !== body.operation_id
          ? "已载入后续的修改"
          : body.change.kind === "unpair"
            ? "已撤回，两个议题均保留"
            : "图文判断已保存",
      );
    },
    onSettled: () => {
      mutex.current = false;
    },
  });
  const send = (body: PairRequest) => {
    if (mutex.current || read.isFetching) return;
    announce("");
    mutex.current = true;
    commit.mutate(body);
  };
  function request(change: PairRequest["change"]) {
    if (!record || commit.isError) return;
    send({
      operation_id: crypto.randomUUID(),
      expected: record.revision_id,
      text_revision_id: record.text.revision_id,
      change,
    });
  }
  useEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    return () => modal.close();
  }, []);
  const confirmDiscard = () =>
    !(edit || commit.isError) ||
    window.confirm("还有未确认保存的图文判断。确定放弃当前草稿吗？");
  function back() {
    if (detail) {
      view(undefined);
      return;
    }
    if (!mutex.current && confirmDiscard()) close();
  }
  function reload() {
    if (mutex.current || !confirmDiscard()) return;
    update(undefined);
    view(undefined);
    commit.reset();
    announce("");
    void read.refetch();
  }
  const problem = commit.error;
  const certain =
    problem instanceof ApiError &&
    [401, 403, 404, 409, 413, 422].includes(problem.status);
  const denied =
    problem instanceof ApiError && [401, 403, 404].includes(problem.status);
  return (
    <dialog
      ref={dialog}
      className="rq fn-dialog"
      aria-label="图文核对"
      onCancel={(e) => {
        e.preventDefault();
        e.stopPropagation();
        back();
      }}
    >
      <div className="rq-shell">
        {!detail && (
          <header className="fn-head">
            <button
              className="rq-btn"
              onClick={back}
              disabled={commit.isPending}
            >
              <ArrowLeft size={15} />
              返回议题
            </button>
            <div>
              <small>图文核对</small>
              <h2>{record?.text.title ?? "研究议题"}</h2>
            </div>
            <span role="status">
              {commit.isPending ? (
                "正在保存…"
              ) : message && !edit && !read.isFetching && record ? (
                <>
                  <Check size={14} />
                  {message}
                </>
              ) : null}
            </span>
            <button
              className="rq-icon"
              disabled={commit.isPending || read.isFetching}
              aria-label="重新读取两边原文"
              title="重新读取两边原文"
              onClick={reload}
            >
              <RefreshCw size={15} />
            </button>
          </header>
        )}
        {problem && (
          <div className="fn-error" role="alert">
            <p>
              {!certain
                ? "保存结果未确认，请用原请求核对。"
                : problem.message === "research_newer_source"
                  ? "资料已有新版，本次没有保存。"
                  : researchError(problem)}
            </p>
            {!certain && (
              <button className="rq-btn" onClick={() => send(commit.variables)}>
                用原请求核对
              </button>
            )}
            <button className="rq-btn" onClick={reload}>
              读取最新记录
            </button>
          </div>
        )}
        {read.isFetching ? (
          <p className="rq-wait" role="status">
            正在核对两个议题…
          </p>
        ) : read.error ? (
          <p className="rq-wait" role="alert">
            {researchError(read.error)}
          </p>
        ) : (
          !denied &&
          record && (
            <PairBoard
              key={record.revision_id ?? "new"}
              data={record}
              edit={edit}
              update={(next) => {
                update(next);
                announce("");
              }}
              detail={detail}
              view={view}
              pending={commit.isPending}
              locked={commit.isError}
              request={request}
              withdraw={() => request({ kind: "unpair" })}
            />
          )
        )}
      </div>
    </dialog>
  );
}
