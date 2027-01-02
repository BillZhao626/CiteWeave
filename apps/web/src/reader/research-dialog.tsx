import {
  Fragment,
  lazy,
  Suspense,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import { pageReview } from "./review-state";
import type { Review } from "./reading-math";
import {
  ArrowLeft,
  ArrowRight,
  BookMarked,
  Check,
  ChevronLeft,
  ChevronRight,
  Layers3,
  NotebookPen,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import { ApiError } from "../api";
import { Words } from "./research-words";
import {
  choices,
  readingRows,
  evidence,
  listTopics,
  topicListKey,
  refreshTopicLists,
  readTopic,
  rememberProgress,
  researchNames,
  researchError,
  revise,
  type Heading,
  type Location,
  type Change,
  type Topic,
  type Mutation,
  type Material,
} from "./research-data";
import {
  Byline,
  Marker,
  ResearchTrail,
  ResearchPage,
  Version,
} from "./research-view";
import { Evolution, type Edit } from "./evolution";
import { ExcerptPicker } from "./evolution-search";
import { TablePicker } from "./source-tables";
import type { TableTarget } from "./table-matrix";
import { canRecover, same, type Anchor, type Reading } from "./evolution-data";
import "./research.css";
import { CompareSources } from "./research-compare";
import { ResearchBrief } from "./research-brief";
import "./evolution.css";

import type { SkimLink } from "./skim";
const FigureNotes = lazy(() => import("./figure-notes"));
const ReadingMath = lazy(() => import("./reading-math"));
const PageStudy = lazy(() =>
  import("./pdf-frame").then((m) => ({ default: m.PageStudy })),
);
const Skim = lazy(() => import("./skim").then((m) => ({ default: m.Skim })));
const SectionReader = lazy(() =>
  import("./section-reader").then((m) => ({ default: m.SectionReader })),
);

type Screen = {
  kb: string;
  turn: string;
  close: () => void;
  evolution?: boolean;
  single?: boolean;
  browse?: boolean;
  direct?: "body" | "table" | "skim";
  initialTopic?: string;
  initialSlot?: string;
  startAt?: TableTarget;
  reading?: Reading;
};
const fresh = {
  staleTime: Infinity,
  gcTime: 0,
  retry: false,
  refetchOnReconnect: false,
  refetchOnWindowFocus: false,
} as const;
const key = (id: string) => ["reader", "research", "topic", id] as const;

function Including({
  m,
  selected,
  toggle,
  topic,
}: {
  m: Material;
  selected: string[];
  toggle: (id: string) => void;
  topic?: Topic;
}) {
  const existing = new Set(
    topic?.entries
      .filter((e) => e.material.reading_id === m.reading_id)
      .flatMap((e) => e.material.groups.map((g) => g.key)),
  );
  return (
    <div className="rq-pick">
      <h3>{m.question}</h3>
      <p>选择要保留的完整依据。文件署名与标题会随原文一同保存。</p>
      {m.groups.length === 0 && (
        <p role="status">本次没有可收录的原文。请在导读里查找具体段落。</p>
      )}
      {m.groups.map((g, i) => {
        const prior = existing.has(g.key);
        const checked = selected.includes(g.key);
        const head =
          i === 0 || g.source.version_id !== m.groups[i - 1].source.version_id;
        const pinned =
          g.role === "identity" &&
          m.groups.some(
            (x) => x.identity.includes(g.labels[0]) && selected.includes(x.key),
          );
        return (
          <div key={g.key}>
            {head && (
              <div className="rq-file">
                <Version g={g} />
                <Byline m={m} g={g} />
              </div>
            )}
            <label className="rq-select" data-pick={checked} data-name={g.key}>
              <input
                type="checkbox"
                aria-label={g.key + " " + g.title}
                checked={prior || checked || pinned}
                disabled={
                  prior || pinned || (!checked && selected.length >= 24)
                }
                onChange={() => toggle(g.key)}
              />
              <span>
                <strong>
                  <span className="rq-kind" data-role={g.role}>
                    {researchNames[g.role]}
                  </span>
                  {g.title} {prior ? "· 已收录" : pinned ? "· 随附" : ""}
                </strong>
                {g.cells.length ? (
                  <span>
                    {g.cells[0]
                      .slice(1)
                      .map((k) => k && evidence(m, k).text)
                      .join(" · ")}
                  </span>
                ) : (
                  readingRows(
                    g.labels.map((k) => evidence(m, k)),
                    g.role === "passage",
                  ).map((row) => {
                    const q = row[0],
                      k = q.ref.label;
                    return (
                      <span key={k}>
                        {row.map((i) => (
                          <Words key={i.ref.label} source={i} />
                        ))}
                        <small>{q.ref.location}</small>
                      </span>
                    );
                  })
                )}
              </span>
            </label>
          </div>
        );
      })}
    </div>
  );
}
type Draft = { text: string; checked: boolean };
function actualDraft(t: Topic) {
  return { text: t.note?.text ?? "", checked: !!t.note?.checked && !t.changed };
}
function Notes({
  review,
  pagesAtSave,
  topic: t,
  draft,
  edit,
  commit,
  clear,
  busy,
}: {
  review?: Review;
  pagesAtSave?: React.ReactNode;
  topic: Topic;
  draft?: Draft;
  edit: (d?: Draft) => void;
  commit: (d: Draft) => void;
  clear: () => void;
  busy: boolean;
}) {
  const pages = pageReview(t);
  const fields = draft ?? {
    ...actualDraft(t),
    ...(pages?.missing ? { checked: false } : {}),
  };
  const updated = t.entries.some((e) => e.updates.length > 0);
  const message =
    pages?.hint ??
    (updated
      ? "资料已有新版。请核对差异，书签仍指向原版本。"
      : t.changed
        ? "依据或比较条件有变化，原判断待复核。"
        : "");
  const [removing, ask] = useState(false);
  const draftStatus = useRef<HTMLParagraphElement>(null);
  const returnToDraft = useRef(false);
  useLayoutEffect(() => {
    if (!returnToDraft.current) return;
    returnToDraft.current = false;
    const status = draftStatus.current;
    if (!status || !draft) return;
    // The calculator can be several screens below the note. Bring back the
    // editor, without opening a mobile keyboard or focusing the submit button.
    status.focus({ preventScroll: true });
    status.closest("form")?.scrollIntoView?.({ block: "center" });
  }, [draft]);
  const plain = t.note && <p className="rq-note">{t.note.text}</p>;
  const notebook = review ? (
    <Suspense fallback={draft ? null : plain}>
      <ReadingMath
        key={t.revision_id}
        review={review}
        saved={!!t.note && !draft}
        changed={t.changed || updated}
        basis={draft ? undefined : t.note?.basis}
        text={fields.text}
        disabled={busy}
        update={(text) => {
          ask(false);
          returnToDraft.current = true;
          edit({ text, checked: false });
        }}
      />
    </Suspense>
  ) : null;
  return (
    <section className="rq-notes">
      <h3>
        <NotebookPen size={16} />
        我的判断
      </h3>
      {message && (
        <p role="status" className="rq-alert">
          {message}
        </p>
      )}
      {!draft && t.note ? (
        <div>
          <span
            className="rq-checked"
            data-needs-review={t.pdf_areas && !!message}
          >
            {pages?.label ??
              (t.changed
                ? "原记录"
                : t.note.checked
                  ? "我已核对所选原文"
                  : "待我核对")}
          </span>
          {pagesAtSave}
          {notebook ?? plain}
          <div className="rq-buttons">
            <button
              className="rq-btn"
              onClick={() => {
                ask(false);
                edit(fields);
              }}
            >
              {t.changed ? "复核判断" : "修改判断"}
            </button>
            <button
              className="rq-link"
              disabled={busy}
              onClick={() => {
                if (removing) {
                  ask(false);
                  clear();
                } else ask(true);
              }}
            >
              {removing ? "确认清除" : "清除"}
            </button>
            {removing && (
              <button className="rq-link" onClick={() => ask(false)}>
                取消
              </button>
            )}
          </div>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (fields.text.trim() && !busy) commit(fields);
          }}
        >
          {review && draft && !busy && (
            <p
              ref={draftStatus}
              tabIndex={-1}
              role="status"
              className="rq-draft-status"
            >
              判断草稿 · 尚未保存
            </p>
          )}
          {t.pdf_areas && t.note && t.changed && (
            <p className="rq-rebase">保存后，判断将关联当前收录的全部标记。</p>
          )}
          <textarea
            aria-label="我的判断"
            maxLength={1800}
            value={fields.text}
            disabled={busy}
            rows={6}
            onChange={(e) =>
              edit({ ...fields, text: e.target.value, checked: false })
            }
            placeholder={
              t.pdf_areas
                ? "写下核实的条件、结果和仍有疑问的地方。"
                : "哪些已有约定？还有什么需要确认？"
            }
          />
          <label className="rq-check">
            <input
              type="checkbox"
              checked={fields.checked}
              disabled={busy}
              onChange={(e) => edit({ ...fields, checked: e.target.checked })}
            />
            我已核对所选原文
          </label>
          <div className="rq-buttons">
            <button
              type="submit"
              className="rq-primary"
              disabled={busy || !draft || !fields.text.trim()}
            >
              保存判断
            </button>
            {draft && (
              <button
                type="button"
                className="rq-link"
                disabled={busy}
                onClick={() => edit()}
              >
                取消
              </button>
            )}
          </div>
        </form>
      )}
      {(draft || !t.note) && notebook}
      <p>仅留在本工作区。个人判断不参与自动回答，也不改变资料的效力。</p>
    </section>
  );
}
function Listing({
  data,
  open,
  compare,
}: {
  compare: (id: string) => void;
  data: Heading[];
  open: (id: string) => void;
}) {
  return (
    <div className="rq-list">
      {data.map((h) => (
        <Fragment key={h.topic_id}>
          <button onClick={() => open(h.topic_id)}>
            <BookMarked size={20} />
            <span>
              <strong>{h.title}</strong>
              <small>
                {h.pdf_areas ? "PDF 原页 · " : ""}
                {h.pins} 组依据 ·{" "}
                {new Date(h.updated).toLocaleString("zh-CN", { hour12: false })}
              </small>
            </span>
            <ChevronRight size={16} />
          </button>
          {h.figure_notes && (
            <div className="rq-place">
              <button className="rq-btn" onClick={() => compare(h.topic_id)}>
                {h.figure_notes === "open" ? "继续图文核对" : "图文核对"}
              </button>
            </div>
          )}
        </Fragment>
      ))}
    </div>
  );
}

function CompareDraft({
  before,
  draft,
  carry,
}: {
  before: Topic;
  draft: Edit;
  carry: (current: Topic) => void;
}) {
  const [open, expand] = useState(false);
  const current = useQuery({
    ...fresh,
    queryKey: ["reader", "conflict", before.topic_id, before.revision_id],
    queryFn: ({ signal }) => readTopic(before.topic_id, signal),
    enabled: open,
  });
  if (!open)
    return <button onClick={() => expand(true)}>比较最新判断与草稿</button>;
  if (current.isError)
    return (
      <span>
        未能核对最新内容，草稿还在。
        <button onClick={() => void current.refetch()}>重新核对</button>
      </span>
    );
  if (!current.data || current.isFetching)
    return <span>正在核对保存状态…</span>;
  const next = current.data;
  const newer = next.findings?.find((f) => same(f.origin, draft.origin));
  return (
    <section className="ev-compare">
      <div>
        <strong>已保存的判断</strong>
        <p>{newer?.text ?? "当前没有这条判断"}</p>
      </div>
      <div>
        <strong>本窗口草稿 · 未提交</strong>
        <p>{draft.text}</p>
      </div>
      {canRecover(before, next, draft) ? (
        <button onClick={() => carry(next)}>
          保留草稿，按最新记录继续编辑
        </button>
      ) : (
        <p>依据已改变或关联判断已撤回。为避免误用，草稿不会带入新记录。</p>
      )}
    </section>
  );
}

export default function ResearchDialog({
  kb,
  turn,
  close,
  evolution = false,
  single = false,
  browse = false,
  direct,
  initialTopic = "",
  initialSlot,
  startAt,
  reading,
}: Screen) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [offset, move] = useState(0);
  const [id, setId] = useState(initialTopic);
  const [paired, compare] = useState("");
  const [quick, setQuick] = useState(initialSlot);
  const [picking, pick] = useState(!!direct || !!initialSlot);
  const singleSource =
    single &&
    reading?.request.version_ids.length === 1 &&
    reading.documents.length === 1 &&
    reading.documents[0].source.version_id === reading.request.version_ids[0]
      ? reading.documents[0].source
      : undefined;
  const suggested =
    (direct || initialSlot) && singleSource && reading
      ? reading.request.question
          .replace(/[\p{Cf}\p{Cc}\p{Cs}]+/gu, " ")
          .trim()
          .slice(0, 100)
          .replace(/\p{Cs}$/u, "")
          .trimEnd()
      : "";
  // In the single-file reader every collection route shares the visible name.
  // Clearing an editable name must never silently restore the suggestion.
  const named = !!(browse && direct && singleSource?.format === "DOCX");
  const [title, setTitle] = useState(initialSlot || named ? suggested : "");
  const collectionTitle = named ? title : title || suggested;
  const [selected, mark] = useState<string[]>(initialSlot ? [initialSlot] : []);
  const [mode, modeTo] = useState<"trail" | "pair" | "time" | "brief">(
    (initialSlot || initialTopic) && evolution ? "time" : "trail",
  );
  const [active, showEvent] = useState<Anchor>();
  const [finding, write] = useState<Edit>();
  const [pickMode, selectMode] = useState<
    "answer" | "body" | "table" | "sections" | "skim"
  >(direct ?? "answer");
  const exploring = pickMode !== "answer";
  const [start, locate] = useState<SkimLink>();
  const skimmable =
    direct === "skim" && browse && singleSource?.format === "DOCX";
  const skim = skimmable && pickMode === "skim";
  const sections =
    browse && singleSource?.format === "DOCX" && pickMode === "sections";
  const [page, read] = useState<Location>();
  // On narrow screens the board and the original share the outer scroller.
  // Hiding the long board can clamp its scrollTop before the reader returns.
  const returnPlace = useRef<{
    scroller: HTMLElement;
    top: number;
    button: HTMLElement | null;
  } | null>(null);
  function inspectComparison(pos: Location) {
    const scroller = dialog.current?.querySelector<HTMLElement>(".rq-body");
    const active = document.activeElement;
    if (scroller) {
      returnPlace.current = {
        scroller,
        top: scroller.scrollTop,
        button:
          active instanceof HTMLElement && scroller.contains(active)
            ? active
            : null,
      };
    }
    read(pos);
  }
  useLayoutEffect(() => {
    if (page) return;
    const place = returnPlace.current;
    returnPlace.current = null;
    if (!place || !place.scroller.isConnected || mode !== "pair") return;
    place.scroller.scrollTop = place.top;
    if (place.button?.isConnected) place.button.focus({ preventScroll: true });
  }, [page, mode]);
  const [draft, edit] = useState<Draft>();
  const [message, announce] = useState("");
  const cache = useQueryClient();
  const history = useQuery({
    ...fresh,
    queryKey: [...topicListKey, offset],
    queryFn: ({ signal }) => listTopics(offset, signal),
    enabled: (!id && !picking) || !!quick,
  });
  const topic = useQuery({
    ...fresh,
    queryKey: key(id),
    refetchOnMount: initialTopic ? "always" : true,
    refetchOnWindowFocus: () =>
      mode === "brief" && !picking && !page && !pending.current
        ? "always"
        : false,
    queryFn: ({ signal }) => readTopic(id, signal),
    enabled: !!id,
  });
  const items = useQuery({
    ...fresh,
    queryKey: ["reader", "choices", kb, turn],
    queryFn: ({ signal }) => choices(kb, turn, signal),
    enabled: picking && !!turn && !exploring,
  });
  // A study may have changed in another window while its source was open.
  // Keep the same fragment expanded on an unchanged revision but hide the
  // whole brief (including its actions) until its authority is rechecked.
  const rechecking = mode === "brief" && !picking && topic.isFetching;
  const t =
    id &&
    topic.data?.topic_id === id &&
    !topic.isError &&
    (!topic.isFetching || rechecking)
      ? topic.data
      : undefined;
  const changes = useMutation({
    mutationFn: revise,
    retry: false,
    gcTime: 0,
    onSuccess: (current, request) => {
      const changed = current.revision_id !== request.body.operation_id;
      cache.setQueryData(key(current.topic_id), current);
      void refreshTopicLists(cache);
      const action = request.body.change;
      if (
        action.kind === "pin" ||
        action.kind === "excerpt" ||
        action.kind === "source_table"
      ) {
        // Only explicit chapter reading stays in place after its own confirmed save.
        // Replayed operations followed by another edit always open current state.
        const stay =
          !changed && sections && picking && action.kind === "excerpt";
        pick(stay);
        setQuick(undefined);
        setId(current.topic_id);
        mark([]);
        setTitle("");
        if (!stay) selectMode("answer");
        showEvent(
          changed
            ? undefined
            : { pin_id: request.body.operation_id, slot: action.slots[0] },
        );
        modeTo(
          evolution &&
            (action.kind === "excerpt" ||
              action.kind === "source_table" ||
              mode === "time")
            ? "time"
            : "trail",
        );
      }
      if (
        request.body.change.kind === "note" ||
        request.body.change.kind === "clear_note"
      )
        edit(undefined);
      if (changed || action.kind === "finding" || action.kind === "withdraw")
        write(undefined);
      if (changed || action.kind === "excerpt") read(undefined);
      announce(
        changed ? "上次操作已提交，之后又有改动。已打开最新记录。" : "已保存",
      );
    },
  });
  const progress = useMutation({
    mutationFn: rememberProgress,
    retry: false,
    gcTime: 0,
    onSuccess: (current) => {
      cache.setQueryData(key(current.topic_id), current);
      announce("已记下研究进度");
    },
  });
  const busy = changes.isPending || progress.isPending;
  const uncertain =
    changes.isError &&
    (!(changes.error instanceof ApiError) || changes.error.status >= 500);
  const pending = useRef(false);
  useEffect(() => {
    const d = dialog.current!;
    d.showModal();
    return () => d.close();
  }, []);
  function abandon() {
    return (
      !busy &&
      (!(
        draft ||
        finding ||
        (quick
          ? title !== suggested
          : selected.length || (title && (!named || title !== suggested))) ||
        uncertain
      ) ||
        window.confirm("还有未确认保存的内容，确定离开吗？"))
    );
  }
  function leave() {
    if (!abandon()) return false;
    close();
    return true;
  }
  function route(next: string, add = false) {
    if (!abandon()) return;
    if (next && next !== id)
      cache.removeQueries({ queryKey: key(next), exact: true });
    setQuick(undefined);
    setId(next);
    pick(add);
    selectMode("answer");
    write(undefined);
    setTitle(named && !next && add ? suggested : "");
    mark([]);
    read(undefined);
    edit(undefined);
    changes.reset();
    progress.reset();
    announce("");
    if (next !== id) {
      showEvent(undefined);
      modeTo(evolution && next && !add ? "time" : "trail");
    }
  }
  function send(req: Mutation) {
    if (busy || pending.current) return;
    pending.current = true;
    announce("");
    changes.mutate(req, {
      onSettled: () => {
        pending.current = false;
      },
    });
  }
  function mutate(action: Change) {
    if (
      uncertain ||
      (id && !t) ||
      (!id &&
        action.kind !== "pin" &&
        action.kind !== "excerpt" &&
        action.kind !== "source_table")
    )
      return;
    const op = crypto.randomUUID();
    send({
      topic: id || op,
      body: { operation_id: op, expected: t?.revision_id, change: action },
    });
  }
  const chosen = quick && items.data?.groups.find((g) => g.key === quick);
  const duplicate =
    !!quick &&
    !!t?.entries.some(
      (e) =>
        e.material.reading_id === turn &&
        e.material.groups.some((g) => g.key === quick),
    );
  function save() {
    if (
      !items.data ||
      !selected.length ||
      (id ? !t : !title.trim()) ||
      (quick && (!chosen || duplicate))
    )
      return;
    const m = items.data;
    mutate({
      kind: "pin",
      reading_id: turn,
      kb_id: kb,
      title: id ? undefined : title.trim(),
      evidence_digest: m.evidence_digest,
      slots: m.groups.filter((g) => selected.includes(g.key)).map((g) => g.key),
    });
  }
  function reload() {
    if (!abandon()) return;
    edit(undefined);
    changes.reset();
    progress.reset();
    announce("");
    mark(quick ? [quick] : []);
    read(undefined);
    write(undefined);
    if (id) void topic.refetch();
    if (picking && !exploring) void items.refetch();
    if (!id && !picking) void history.refetch();
  }
  const error =
    progress.error ||
    changes.error ||
    (id && topic.error) ||
    (picking && !exploring && items.error) ||
    (!id && !picking && history.error);
  const conflict =
    error instanceof ApiError &&
    error.message === "research_revision_changed" &&
    !!finding &&
    !!t;
  const disabled =
    busy || uncertain || conflict || progress.isError || rechecking;
  function carry(next: Topic) {
    if (!finding || !t || !canRecover(t, next, finding)) return;
    cache.setQueryData(key(next.topic_id), next);
    void refreshTopicLists(cache);
    changes.reset();
    read(undefined);
    showEvent(finding.origin);
    write({ ...finding, checked: false });
    announce("草稿未提交，请重新核对");
  }
  const View = mode === "trail" ? ResearchTrail : CompareSources;
  const files = t
    ? new Set(
        t.entries.flatMap((e) =>
          e.material.groups.map((g) => g.source.version_id),
        ),
      ).size
    : 0;
  const submit = (d: Draft) => mutate({ kind: "note", ...d });
  const home = !picking && !id;
  return (
    <dialog
      ref={dialog}
      aria-label="研究议题"
      className="rq"
      onCancel={(e) => {
        e.preventDefault();
        if (page) read(undefined);
        else leave();
      }}
    >
      <div className="rq-shell">
        <header className="rq-head">
          {!home ? (
            <button
              className="rq-btn"
              disabled={busy}
              onClick={() => route(picking ? id : "")}
            >
              <ArrowLeft size={14} />
              {picking && id ? (sections ? "查看议题" : "返回") : "全部议题"}
            </button>
          ) : (
            <BookMarked size={24} />
          )}
          <div>
            <h2>
              {home
                ? "研究议题"
                : picking
                  ? id
                    ? "收录到「" + (t?.title ?? "…") + "」"
                    : quick
                      ? "收录此段"
                      : skim
                        ? "首尾速读"
                        : direct
                          ? "只查本文"
                          : "新建议题"
                  : (t?.title ?? "打开议题")}
            </h2>
            {t && !picking && (
              <small>
                {files} 个原文版本 · {t.entries.length} 组依据 ·{" "}
                {new Date(t.updated).toLocaleString("zh-CN", { hour12: false })}
              </small>
            )}
          </div>
          <span className="rq-status" role="status">
            {busy ? (
              "正在提交…"
            ) : !error && message && !(draft && t?.pdf_areas) ? (
              <>
                <Check size={14} />
                {message}
              </>
            ) : null}
          </span>
          {!picking && !page && turn && !t?.pdf_areas && (
            <button
              className="rq-primary"
              disabled={disabled || (!t && !home)}
              onClick={() => route(id, true)}
            >
              <Plus size={15} />
              {home ? "用本次导读新建" : "收录本次原文"}
            </button>
          )}
          <button
            className="rq-icon"
            aria-label="关闭研究议题"
            disabled={busy}
            onClick={leave}
          >
            <X size={19} />
          </button>
        </header>
        {!!error && (
          <div className="rq-alert rq-error" role="alert">
            {progress.isError
              ? progress.error instanceof ApiError &&
                progress.error.message === "research_revision_changed"
                ? "另一处已修改议题。没有改动研究进度，请读取最新记录。"
                : "无法确认这次研究进度。请重新读取记录，核实上次进度。"
              : uncertain
                ? "没有收到有效回执。可以用同一请求确认；未确认前请勿重复添加。"
                : conflict
                  ? "另一处更新了判断。本次未提交，下面仍是打开时的内容。"
                  : researchError(error)}
            {conflict && t && finding && (
              <CompareDraft before={t} draft={finding} carry={carry} />
            )}
            {uncertain && changes.variables && (
              <button onClick={() => send(changes.variables)}>
                确认本次操作
              </button>
            )}
            <button onClick={reload}>
              <RefreshCw size={13} />
              {conflict ? "放弃草稿并重读" : "读取最新记录"}
            </button>
          </div>
        )}
        {home ? (
          <section className="rq-home">
            <h3>继续上次的研究</h3>
            <p>
              {turn
                ? "打开已有议题，收录这次找到的原文，或新建一个议题。"
                : "打开导读或历史提问后，可以跨资料库收录原文。"}
            </p>
            {history.isFetching ? (
              <p role="status">正在读取…</p>
            ) : (
              !error &&
              history.data && (
                <Listing data={history.data} open={route} compare={compare} />
              )
            )}
            {history.data?.length === 0 && !error && (
              <div className="rq-empty">
                <Layers3 size={32} />
                <strong>
                  {offset ? "这一页没有更多可读议题" : "还没有保存议题"}
                </strong>
                <p>
                  把几次阅读里的方案、条件和待定项放在一起。回到这里就能从书签继续核查。
                </p>
              </div>
            )}
            {(offset > 0 || history.data?.length === 30) && (
              <div className="rq-line">
                <button
                  className="rq-btn"
                  disabled={!offset}
                  onClick={() => move(offset - 30)}
                >
                  <ChevronLeft size={14} />
                  上一页
                </button>
                <button
                  className="rq-btn"
                  disabled={history.data?.length !== 30}
                  onClick={() => move(offset + 30)}
                >
                  下一页
                  <ChevronRight size={14} />
                </button>
              </div>
            )}
          </section>
        ) : picking ? (
          <div className={"rq-new" + (sections || skim ? " sr-new" : "")}>
            {direct && singleSource && reading && (
              <div className="st-scope">
                <strong>{reading.request.question}</strong>
                <span>
                  {singleSource.filename} · 版本 {singleSource.sequence} ·{" "}
                  {singleSource.source_sha256.slice(0, 8)}
                </span>
                <small>
                  仅核对这份原文。保留原问答和已选范围，跨文件比较仍需相应资料。
                </small>
              </div>
            )}
            {quick && (
              <label>
                收录到
                <select
                  aria-label="收录到"
                  value={id}
                  disabled={disabled || history.isFetching}
                  onChange={(e) => {
                    const next = e.target.value;
                    if (next && next !== id)
                      cache.removeQueries({ queryKey: key(next), exact: true });
                    changes.reset();
                    setId(next);
                  }}
                >
                  <option value="">新建议题</option>
                  {history.data
                    ?.filter((h) => !h.pdf_areas)
                    .map((h) => (
                      <option key={h.topic_id} value={h.topic_id}>
                        {h.title}
                      </option>
                    ))}
                </select>
                {history.isError ? (
                  <button type="button" onClick={() => void history.refetch()}>
                    重读议题
                  </button>
                ) : (
                  history.data?.length === 30 && <small>最近 30 项</small>
                )}
              </label>
            )}
            {!id && !skim && (
              <label>
                {direct ? "收录时使用的议题名称" : "议题名称"}
                <input
                  value={title}
                  disabled={disabled}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder={
                    named ? "请填写议题名称" : suggested || "想持续跟进的问题"
                  }
                  maxLength={100}
                />
              </label>
            )}
            {!quick && evolution && reading && reading.documents.length > 0 && (
              <nav className="rq-tabs ev-choices" aria-label="收录方式">
                {skimmable && (
                  <button
                    disabled={disabled || !!selected.length}
                    aria-pressed={skim}
                    onClick={() => selectMode("skim")}
                  >
                    首尾速读
                  </button>
                )}
                <button
                  disabled={disabled}
                  aria-pressed={!exploring}
                  onClick={() => selectMode("answer")}
                >
                  本轮依据
                </button>
                <button
                  disabled={disabled || !!selected.length}
                  aria-pressed={pickMode === "body"}
                  onClick={() => selectMode("body")}
                >
                  {direct ? "正文" : "追踪原文"}
                </button>
                {browse && singleSource?.format === "DOCX" && (
                  <button
                    disabled={disabled || !!selected.length}
                    aria-pressed={sections}
                    onClick={() => {
                      locate(undefined);
                      selectMode("sections");
                    }}
                  >
                    按章节读
                  </button>
                )}
                {singleSource?.format === "DOCX" && (
                  <button
                    disabled={disabled || !!selected.length}
                    aria-pressed={pickMode === "table"}
                    onClick={() => selectMode("table")}
                  >
                    原表与条件
                  </button>
                )}
                {!!selected.length && <small>取消勾选后可切换</small>}
              </nav>
            )}
            {skim && reading ? (
              <Suspense fallback={<p role="status">正在打开首尾原文…</p>}>
                <Skim
                  reading={reading}
                  busy={disabled}
                  returnTo={start}
                  open={(target) => {
                    locate(target);
                    selectMode("sections");
                  }}
                />
              </Suspense>
            ) : sections && reading ? (
              <Suspense fallback={<p role="status">正在打开正文目录…</p>}>
                <SectionReader
                  key={
                    reading.id + "/" + (start?.row.pieces[0].ref.ordinal ?? "")
                  }
                  start={start}
                  reading={reading}
                  topic={t}
                  title={collectionTitle}
                  busy={disabled || Boolean(id && !t) || !!changes.error}
                  save={mutate}
                  finish={() => route(id)}
                />
              </Suspense>
            ) : pickMode === "table" &&
              reading &&
              singleSource?.format === "DOCX" ? (
              <TablePicker
                startAt={startAt}
                key={reading.id + "/" + (t?.revision_id ?? "")}
                reading={reading}
                topic={t}
                title={collectionTitle}
                busy={disabled || Boolean(id && !t)}
                save={mutate}
              />
            ) : exploring && reading ? (
              <ExcerptPicker
                allowFocus={browse}
                initial={!!direct}
                key={reading.id + "/" + (t?.revision_id ?? "")}
                reading={reading}
                topic={t}
                title={collectionTitle}
                busy={disabled || Boolean(id && !t)}
                save={mutate}
              />
            ) : (
              <>
                {items.isPending ? (
                  <p>正在核对来源…</p>
                ) : (
                  items.data &&
                  !items.isError && (
                    <Including
                      selected={selected}
                      m={
                        quick
                          ? { ...items.data, groups: chosen ? [chosen] : [] }
                          : items.data
                      }
                      topic={t}
                      toggle={(k) => {
                        if (!disabled) {
                          mark((s) =>
                            s.includes(k)
                              ? s.filter((i) => i !== k)
                              : [...s, k],
                          );
                        }
                      }}
                    />
                  )
                )}
                <footer className="rq-line">
                  <span>
                    {quick
                      ? duplicate
                        ? "这段原文已在议题中"
                        : "收录原文，判断由你填写"
                      : "选中 " + selected.length + " / 24 条"}
                  </span>
                  <button
                    className="rq-primary"
                    disabled={
                      disabled ||
                      !selected.length ||
                      !items.data ||
                      duplicate ||
                      (!!quick && !chosen) ||
                      (id ? !t : !title.trim()) ||
                      items.isError
                    }
                    onClick={save}
                  >
                    {id ? "加入议题" : "创建并收录"}
                    <ArrowRight size={15} />
                  </button>
                </footer>
              </>
            )}
          </div>
        ) : t?.pdf_areas ? (
          <Suspense fallback={<p role="status">正在打开原页…</p>}>
            <PageStudy
              key={t.topic_id}
              topic={t}
              mutate={mutate}
              locked={disabled || !!draft}
            >
              {(review, pagesAtSave) => (
                <Notes
                  review={review}
                  pagesAtSave={pagesAtSave}
                  topic={t}
                  draft={draft}
                  edit={edit}
                  busy={disabled}
                  commit={submit}
                  clear={() => mutate({ kind: "clear_note" })}
                />
              )}
            </PageStudy>
          </Suspense>
        ) : t ? (
          <div className="rq-body">
            {rechecking && (
              <p className="rq-wait" role="status">
                正在核对最新进度与原文…
              </p>
            )}
            <div
              className="rq-board"
              data-evolution={mode === "time" || mode === "brief"}
              hidden={!!page || rechecking}
            >
              <div className="rq-left">
                <nav className="rq-tabs" aria-label="议题视图">
                  {t.figure_notes && (
                    <button
                      disabled={!!draft || !!finding || disabled}
                      onClick={() => compare(t.topic_id)}
                    >
                      图文核对
                    </button>
                  )}
                  {evolution && (
                    <button
                      disabled={!!draft || disabled}
                      aria-pressed={mode === "time"}
                      onClick={() => modeTo("time")}
                    >
                      议题演进
                    </button>
                  )}
                  {evolution && t.brief && (
                    <button
                      disabled={!!draft || !!finding || disabled}
                      aria-pressed={mode === "brief"}
                      onClick={() => {
                        if (mode === "brief") return;
                        modeTo("brief");
                        reload();
                      }}
                    >
                      研究小结
                    </button>
                  )}
                  <button
                    aria-pressed={mode === "trail"}
                    disabled={!!finding || disabled}
                    onClick={() => modeTo("trail")}
                  >
                    研究脉络
                    {evolution && t.note && (
                      <span className="ev-tag">
                        {t.changed ? " · 笔记需复核" : " · 有笔记"}
                      </span>
                    )}
                  </button>
                  <button
                    aria-pressed={mode === "pair"}
                    disabled={!!finding || disabled}
                    onClick={() => modeTo("pair")}
                  >
                    并排对照
                  </button>
                  <small>
                    {mode === "brief"
                      ? "只收录我已核对的逐项判断"
                      : mode === "time"
                        ? "按材料中的日期分组 · 同期不代表采纳或替代"
                        : mode === "trail"
                          ? "按收录顺序 · 日期与效力以原文为准"
                          : "逐列核对原始口径"}
                  </small>
                  {mode === "time" && <Marker topic={t} focus={read} compact />}
                </nav>
                {mode === "brief" ? (
                  !progress.isError && (
                    <ResearchBrief
                      browse={browse}
                      key={t.revision_id}
                      topic={t}
                      focus={read}
                      busy={disabled}
                      examine={(origin) => {
                        showEvent(origin);
                        modeTo("time");
                      }}
                      refresh={reload}
                      mark={() => {
                        if (pending.current || disabled) return;
                        announce("");
                        pending.current = true;
                        progress.mutate(t, {
                          onSettled: () => {
                            pending.current = false;
                          },
                        });
                      }}
                    />
                  )
                ) : mode === "time" ? (
                  <Evolution
                    browse={browse}
                    topic={t}
                    active={active}
                    set={showEvent}
                    focus={read}
                    busy={disabled}
                    mutate={mutate}
                    draft={finding}
                    edit={write}
                  />
                ) : (
                  <div className="rq-main" key={mode}>
                    <View
                      browse={browse}
                      topic={t}
                      focus={
                        browse && mode === "pair" ? inspectComparison : read
                      }
                      mutate={mutate}
                      busy={disabled || !!draft}
                      leave={leave}
                    />
                  </div>
                )}
              </div>
              {mode !== "time" && mode !== "brief" && (
                <aside className="rq-side">
                  <Marker topic={t} focus={read} />
                  <Notes
                    topic={t}
                    draft={draft}
                    edit={edit}
                    busy={disabled}
                    commit={submit}
                    clear={() => mutate({ kind: "clear_note" })}
                  />
                </aside>
              )}
            </div>
            {page && (
              <ResearchPage
                topic={t}
                pos={page}
                back={() => {
                  read(undefined);
                  if (mode === "brief") void topic.refetch();
                }}
                mutate={mutate}
                busy={disabled || !!finding || !!draft}
              />
            )}
          </div>
        ) : (
          !error && (
            <p className="rq-wait" role="status">
              正在核对资料权限与原文…
            </p>
          )
        )}
      </div>
      {paired && (
        <Suspense fallback={<p role="status">载入图文核对…</p>}>
          <FigureNotes id={paired} close={() => compare("")} />
        </Suspense>
      )}
    </dialog>
  );
}
