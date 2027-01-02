import {
  lazy,
  Suspense,
  useEffect,
  useRef,
  useState,
  useMemo,
  useLayoutEffect,
} from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookMarked,
  Check,
  ChevronRight,
  GalleryVertical,
  Images,
  Columns2,
  LocateFixed,
  Scan,
  Search,
  Pin,
  RotateCcw,
} from "lucide-react";
import { leadsFor, nextPlaces, shortcuts, type Lead } from "./pdf-leads";
import { ApiError } from "../api";
import { FileLink, PageFrame } from "./pdf-frame";
import { CheckPaper, Reference, referenceFor } from "./pdf-check";
import type { MarkedPage } from "./pdf-strips";
import { useReadingSpot } from "./reading-spot";
import type { PageRun, FigureRun } from "./pdf-results";
import "./pdf-figures.css";
import {
  findPages,
  previewArea,
  continuePage,
  type Place,
  type Area,
  type Bounds,
} from "./pdf-area-data";
import {
  listTopics,
  topicListKey,
  refreshTopicLists,
  revise,
  researchError,
  type Mutation,
} from "./research-data";
import type { Brief } from "./service";
import {
  priorMark,
  visitFor,
  useMarkTopic,
  useCurrentMark,
  type NextMark,
} from "./pdf-question";
import "./pdf-question.css";

const ResearchDialog = lazy(() => import("./research-dialog"));
const FigureGallery = lazy(() => import("./pdf-figures"));
const PageResults = lazy(() => import("./pdf-results"));
const fresh = {
  gcTime: 0,
  staleTime: Infinity,
  retry: false,
  refetchOnReconnect: false,
  refetchOnWindowFocus: false,
} as const;

function PageSuggestions({
  b,
  start,
  focus,
  page,
  locked,
  visit,
}: {
  b: Brief;
  start: number;
  focus?: Lead;
  page: number;
  locked: boolean;
  visit: (n: number, h?: Lead) => void;
}) {
  const result = useQuery({
    ...fresh,
    queryKey: [
      "reader",
      "pdf-leads",
      b.kb_id,
      b.id,
      b.documents[0].source.version_id,
    ],
    queryFn: ({ signal }) => leadsFor(b, signal),
  });
  if (result.isError)
    return <small role="status">暂时无法定位，可用原词查页。</small>;
  if (!result.data) return <small role="status">正在按原问定位…</small>;
  const here = result.data.find((v) => v.page === start);
  const options = nextPlaces(result.data, start);
  if (!options.length && !here)
    return (
      <small role="status">没有定位到合适的原页。可试试原文中的术语。</small>
    );
  return (
    <section className="pv-leads" aria-label="按原问找页">
      <div>
        <strong>
          <LocateFixed size={15} />
          原页线索
        </strong>
        {here || page !== start ? (
          <button
            type="button"
            disabled={locked}
            onClick={() => visit(start, here)}
          >
            {page === start ? "定位本页" : "回第 " + start + " 页"}
          </button>
        ) : (
          <span>按原问查找</span>
        )}
      </div>
      {options.map((h) => (
        <button
          type="button"
          key={h.page}
          disabled={locked}
          aria-pressed={page === h.page && focus?.page === h.page}
          onClick={() => visit(h.page, h)}
        >
          <strong>第 {h.page} 页</strong>
          <span>
            {[...(h.label ? [h.label + " 附近"] : []), ...h.terms].join(" · ")}
          </span>
          <ChevronRight size={15} aria-hidden />
        </button>
      ))}
      <small>只提示查找位置，条件请在原页核对。</small>
    </section>
  );
}

type Position = { page: number; y: number; word?: string };
type Focus = Lead | Position;

function PageSearch({
  hidden,
  b,
  page,
  go,
  check,
  cursor,
  clear,
  locked,
  run,
  browse,
}: {
  b: Brief;
  page: number;
  go: (n: number, line?: Position) => void;
  check: boolean;
  cursor?: Position;
  clear: () => void;
  locked: boolean;
  hidden?: boolean;
  run?: PageRun;
  browse?: (value: PageRun) => void;
}) {
  const [word, type] = useState("");
  const [term, search] = useState("");
  const [plain, fallback] = useState(false);
  const positioned = check && !plain;
  const result = useQuery({
    ...fresh,
    enabled: !!term,
    queryKey: ["reader", "pdf-pages", b.kb_id, b.id, term, positioned],
    queryFn: ({ signal }) => findPages(b, term, signal, positioned),
  });
  const tokens = shortcuts(b.request.question);
  const points = result.data?.find((p) => p.page === page)?.centers ?? [];
  const at =
    cursor && term === cursor.word && page === cursor.page
      ? points.indexOf(cursor.y)
      : -1;
  const visit = (n: number, y?: number) =>
    run && browse
      ? browse({ ...run, target: n })
      : go(n, y === undefined ? undefined : { page: n, y, word: term });
  return (
    <section className="pv-search" hidden={hidden}>
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (run && locked) return;
          if (term === word.trim() && term) {
            clear();
            void result.refetch();
          } else search(word.trim());
        }}
      >
        <input
          aria-label="查找原文词"
          disabled={!!run && locked}
          placeholder="输入原文中的词或数值"
          value={word}
          maxLength={128}
          onChange={(e) => {
            type(e.target.value);
            search("");
            clear();
          }}
        />
        <button
          disabled={!word.trim() || result.isFetching || (!!run && locked)}
        >
          <Search size={15} />
          查页
        </button>
      </form>
      {!term && !!tokens.length && (
        <div className="pv-chips">
          <small>问题中的词</small>
          {tokens.map((token) => (
            <button
              key={token}
              onClick={() => {
                clear();
                type(token);
                search(token);
              }}
            >
              {token}
            </button>
          ))}
        </div>
      )}
      {!!term && (
        <div role="status">
          {result.isError ? (
            <>
              <p role="alert">{researchError(result.error)}</p>
              {positioned && (
                <button
                  type="button"
                  onClick={() => {
                    clear();
                    fallback(true);
                  }}
                >
                  改用普通查页
                </button>
              )}
            </>
          ) : result.isFetching ? (
            "正在查找…"
          ) : result.data?.length ? (
            <>
              <div className="pv-hit-tools">
                <small>找到 {result.data.length} 页 · 按原件顺序</small>
                {positioned && result.data.length > 1 && browse && !run && (
                  <button
                    type="button"
                    disabled={locked}
                    onClick={() => {
                      const hits = result.data!;
                      browse({ hits, word: term, target: hits[0].page });
                    }}
                  >
                    <GalleryVertical size={14} /> 连读命中页
                  </button>
                )}
              </div>
              <div className="pv-chips" aria-label="命中页码">
                {result.data.map(({ page: p, centers }) => (
                  <button
                    key={p}
                    aria-label={"查看第 " + p + " 页"}
                    aria-pressed={run ? undefined : p === page}
                    disabled={locked}
                    onClick={() => visit(p, centers[0])}
                  >
                    {p}
                  </button>
                ))}
              </div>
              {run ? (
                <small>
                  点页码跳转。
                  {result.data.length === b.documents[0].source.review_pages
                    ? "每一页都有匹配。"
                    : "已略过未命中的页。"}
                </small>
              ) : (
                positioned &&
                (points.length > 1 && at >= 0 ? (
                  <div className="pv-lines">
                    <span>
                      本页第 {at + 1} / {points.length} 处
                    </span>
                    <button
                      type="button"
                      disabled={locked || at === 0}
                      onClick={() => visit(page, points[at - 1])}
                    >
                      上一处
                    </button>
                    <button
                      type="button"
                      disabled={locked || at === points.length - 1}
                      onClick={() => visit(page, points[at + 1])}
                    >
                      下一处
                    </button>
                  </div>
                ) : (
                  <small>点页码定位到首个命中行。请核对原件。</small>
                ))
              )}
            </>
          ) : (
            <p>可检索文字中未找到。试试更短的原词，或直接翻页。</p>
          )}
        </div>
      )}
    </section>
  );
}

type WorkspaceProps = {
  spread?: (page: number) => void;
  check?: boolean;
  leads?: boolean;
  entryKey?: string;
  prior?: Place;
  remember: (p: Place) => void;
  reading: Brief;
  writable: boolean;
  state?: unknown;
  savingQuestion?: boolean;
  onNotice?: (message?: string) => void;
  dismiss?: () => void;
  picked?: NextMark;
  pick?: (mark: NextMark | undefined) => void;
};

export default function PdfWorkspace(props: WorkspaceProps) {
  const { check, writable, reading, state } = props;
  const visit = useMemo(
    () => (check && writable ? visitFor(reading, state) : undefined),
    [check, writable, reading, state],
  );
  const topic = useMarkTopic(visit?.topic, true);
  const previous = useMemo(
    () =>
      visit && !topic.isError && topic.data
        ? priorMark(reading, visit, topic.data)
        : undefined,
    [reading, visit, topic.data, topic.isError],
  );

  // Show only the accepted question and guidance until a fresh authorized
  // topic read has completed. Its cached marks could have been withdrawn.
  if (visit && !topic.isFetchedAfterMount && !topic.isError)
    return (
      <div className="pv-study pv-reading">
        <aside className="pv-notebook">
          <div className="pv-kicker">
            <Scan size={16} /> 原页研究
          </div>
          <h2>{reading.request.question}</h2>
          <p>{reading.guidance}</p>
        </aside>
        <div role="status" className="rd-loading">
          正在核对上问的原件标记…
        </div>
      </div>
    );
  return (
    <Paper
      {...props}
      previous={previous}
      returning={visit?.topic}
      unavailable={!!visit && !previous}
    />
  );
}

function Paper({
  reading: b,
  entryKey,
  spread,
  prior,
  remember,
  writable,
  leads,
  check = false,
  pick,
  picked,
  previous,
  savingQuestion,
  onNotice,
  returning,
  unavailable,
  dismiss,
}: WorkspaceProps & {
  previous?: MarkedPage;
  returning?: string;
  unavailable: boolean;
}) {
  const source = b.documents[0].source;
  const cache = useQueryClient();
  const [start] = useState(
    () => previous?.area.page ?? (returning ? 1 : continuePage(b, prior)),
  );
  // Reopen only this visit. A deliberately carried mark has its own, stricter
  // verification flow, including when the mark has since been withdrawn.
  const { pane, spot } = useReadingSpot(
    b,
    check && writable && !returning ? entryKey : undefined,
  );
  const [page, setPage] = useState(spot?.page ?? start);
  const [resuming, setResuming] = useState(!!spot);
  const originalPage = resuming ? start : page;
  function show(n: number) {
    setResuming(false);
    setPage(n);
  }
  const [focus, point] = useState<Focus>();
  const [flow, browse] = useState<PageRun | FigureRun | { gallery: number }>();
  const [returnTo, offerReturn] = useState<FigureRun>();
  const [kept, hold] = useState<NextMark | "prior">();
  const confirmed = useCurrentMark(b, kept === "prior" ? undefined : kept);
  const held = kept === "prior" ? previous : confirmed;
  useEffect(() => {
    remember({
      kb: b.kb_id,
      thread: b.thread_id,
      turn: b.id,
      version: source.version_id,
      file: source.source_sha256,
      // A tab hint is not the context for a follow-up question.
      page: originalPage,
    });
  }, [
    b.id,
    b.kb_id,
    b.thread_id,
    source.version_id,
    source.source_sha256,
    originalPage,
    remember,
  ]);
  const [active, draw] = useState(false);
  const [area, setArea] = useState<Area>();
  const [warning, fail] = useState("");
  const [targetId, target] = useState<string>();
  const id = targetId ?? (previous ? returning! : "");
  const [offset, move] = useState(0);
  const [name, rename] = useState(() =>
    Array.from(
      b.request.question.replace(/[\p{Cf}\p{Cc}\p{Cs}]+/gu, " ").trim(),
    )
      .slice(0, 100)
      .join(""),
  );
  const [dialog, open] = useState("");
  type Save = { canTurn: boolean; destination?: number };
  const latch = useRef<Save | null>(null);
  const [queuedPage, queuePage] = useState<number>();
  const notebook = useRef<HTMLElement>(null);
  const controls = useRef<HTMLElement>(null);
  const history = useQuery({
    ...fresh,
    enabled: !!area,
    queryKey: [...topicListKey, offset],
    queryFn: ({ signal }) => listTopics(offset, signal),
  });
  const preview = useQuery({
    ...fresh,
    enabled: !!area,
    queryKey: ["reader", "preview-area", b.kb_id, b.id, area],
    queryFn: ({ signal }) => previewArea(b, area!, signal),
  });
  const receipt = useMutation({
    mutationFn: revise,
    retry: false,
    gcTime: 0,
    onSuccess: (data) => {
      cache.setQueryData(["reader", "research", "topic", data.topic_id], data);
      void refreshTopicLists(cache);
      setArea(undefined);
      draw(false);
      fail("");
      target(data.topic_id);
      move(0);
    },
  });
  const unsure =
    receipt.isError &&
    (!(receipt.error instanceof ApiError) || receipt.error.status >= 500);
  const notice = unsure
    ? "请先确认选区是否已保存"
    : receipt.isPending
      ? "正在保存选区…"
      : area
        ? "先保存或清除选区，再发送"
        : undefined;
  // Sending a new question replaces this page. Preserve the draft and
  // the original operation id until the selection has a known outcome.
  useLayoutEffect(() => {
    if (!notice || !onNotice) return;
    onNotice(notice);
    return () => onNotice();
  }, [notice, onNotice]);
  const locked = !!savingQuestion || receipt.isPending || unsure;
  // Reveal the controls without changing keyboard focus or the PDF's
  // own scroll position, selection or zoom.
  useLayoutEffect(() => {
    const pane = notebook.current,
      card = controls.current;
    if (!area || !pane || !card) return;
    if (pane.clientHeight >= pane.scrollHeight) {
      // In a stacked reader the expanding save form can push both the
      // toolbar and the original out of view. Keep them below the form.
      const stack = pane.parentElement;
      if (!stack || stack.scrollHeight <= stack.clientHeight || flow) return;
      const offset =
        card.getBoundingClientRect().top - stack.getBoundingClientRect().top;
      if (offset > 0) stack.scrollTop += Math.ceil(offset);
      return;
    }
    const below =
      card.getBoundingClientRect().bottom - pane.getBoundingClientRect().bottom;
    if (below > 0) pane.scrollTop += Math.ceil(below) + 12;
  }, [
    area,
    flow,
    id,
    history.isError,
    history.data,
    preview.isError,
    receipt.isError,
  ]);
  const canRead = check && !locked && !active && !area;
  const view = check ? flow : undefined;
  const gallery = view && "gallery" in view ? view : undefined;
  const run = view && "hits" in view ? view : undefined;
  const figures = run && "linked" in run ? run : undefined;
  const inCapture = !!run && !canRead;
  function exit() {
    if (!inCapture) browse(undefined);
  }
  const chosen = history.data?.find((h) => h.pdf_areas && h.topic_id === id);
  const choices = history.data?.filter((h) => h.pdf_areas) ?? [];
  const valid = !!(
    area &&
    preview.data &&
    !preview.isError &&
    !preview.isFetching &&
    (id ? chosen && !history.isFetching && !history.isError : name.trim())
  );
  function select(box?: Bounds, onPage = page) {
    if (locked) return;
    fail("");
    receipt.reset();
    setArea(
      box
        ? {
            ...box,
            page: onPage,
            version_id: source.version_id,
            source_sha256: source.source_sha256,
          }
        : undefined,
    );
  }
  function go(n: number, lead?: Focus) {
    if (inCapture) return;
    if (latch.current) {
      if (!lead && !savingQuestion && latch.current.canTurn) {
        latch.current.destination = n === page ? undefined : n;
        queuePage(latch.current.destination);
      }
      return;
    }
    exit();
    if (page === n) {
      if (lead && !area && !locked) point({ ...lead });
      return;
    }
    if (
      locked ||
      (area && !window.confirm("当前选区还未保存。放弃选区并换页？"))
    )
      return;
    if (area) select();
    point(lead);
    show(n);
    draw(false);
    fail("");
  }
  function send(request: Mutation, canTurn = false) {
    if (latch.current) return;
    // This single, replaceable intent belongs to this mounted page and
    // operation only. Never carry it over to a retry or a newer head.
    const flight: Save = { canTurn };
    latch.current = flight;
    receipt.mutate(request, {
      onSettled: (data, error) => {
        if (latch.current !== flight) return;
        latch.current = null;
        queuePage(undefined);
        const { change, operation_id } = request.body;
        if (
          error ||
          !data ||
          !flight.destination ||
          data.topic_id !== request.topic ||
          data.revision_id !== operation_id ||
          change.kind !== "pdf_area" ||
          change.area.page !== page ||
          referenceFor(b, data, change.area)?.entries[0].id !== operation_id
        )
          return;
        point(undefined);
        show(flight.destination);
      },
    });
  }
  function save() {
    if (!writable || !area || !preview.data || !valid || locked) return;
    const op = crypto.randomUUID();
    send(
      {
        topic: id || op,
        body: {
          operation_id: op,
          expected: chosen?.revision_id,
          change: {
            kind: "pdf_area",
            title: id ? undefined : name.trim(),
            reading_id: b.id,
            kb_id: b.kb_id,
            area,
            evidence_digest: preview.data.evidence_digest,
            slots: [preview.data.groups[0].key],
          },
        },
      },
      !view,
    );
  }
  const request = receipt.isSuccess ? receipt.variables.body.change : undefined;
  const current = useMarkTopic(
    check && receipt.isSuccess ? receipt.data.topic_id : undefined,
  );
  const found =
    receipt.isSuccess &&
    current.data &&
    !current.isError &&
    request?.kind === "pdf_area"
      ? referenceFor(b, current.data, request.area)
      : undefined;
  const latest =
    receipt.isSuccess &&
    found &&
    found.entries[0].id === receipt.variables.body.operation_id
      ? {
          from: b.id,
          version: source.version_id,
          topic: receipt.data.topic_id,
          entry: found.entries[0].id,
          page: found.area.page,
        }
      : undefined;
  const manual = focus && !("terms" in focus) ? focus : undefined;
  const marked =
    previous && page === previous.area.page && !focus && kept !== "prior";
  const attached = !!latest && picked?.entry === latest.entry;
  const frame = (
    <>
      {held && check && (
        <Reference
          key={held.entries[0].id}
          mark={held}
          close={() => hold(undefined)}
          locked={locked || !!area || active}
          back={() =>
            go(held.area.page, {
              page: held.area.page,
              y: Math.round((held.area.top + held.area.bottom) / 2),
            })
          }
        />
      )}
      {gallery ? (
        <Suspense fallback={<p role="status">打开原件图表…</p>}>
          <FigureGallery
            key={source.version_id}
            source={source}
            back={gallery.gallery}
            visit={browse}
            close={exit}
          />
        </Suspense>
      ) : run ? (
        <Suspense fallback={<p role="status">打开命中页…</p>}>
          <PageResults
            index={(n) => browse({ gallery: n })}
            origin={
              figures
                ? (link) => {
                    if (!canRead) return;
                    offerReturn({ ...figures, target: link.page });
                    go(link.from.page, link.from);
                  }
                : undefined
            }
            source={source}
            run={run}
            visit={(page, y) => go(page, { page, y })}
            exit={exit}
            capture={
              inCapture
                ? (n) => ({
                    area: area?.page === n ? area : undefined,
                    active,
                    locked,
                    fail,
                    select: (box) => {
                      if (!writable || locked || area || !active) return;
                      select(box, n);
                      if (box) draw(false);
                    },
                  })
                : undefined
            }
          />
        </Suspense>
      ) : (
        <PageFrame
          source={source}
          page={page}
          landing={
            resuming && spot?.page === page && !focus ? spot.y : undefined
          }
          pin={marked ? previous.area : undefined}
          pointer={
            manual ? (check ? manual : undefined) : leads ? focus : undefined
          }
          go={go}
          queuedPage={queuedPage}
          editor={writable ? { area, active, select, fail, locked } : undefined}
        />
      )}
    </>
  );
  return (
    <div className="pv-study pv-reading">
      <aside className="pv-notebook" ref={notebook}>
        <div className="pv-kicker">
          <Scan size={16} /> 原页研究
          {check && !view && (
            <button
              className="pv-map-toggle"
              type="button"
              disabled={!canRead}
              onClick={() => {
                offerReturn(undefined);
                browse({ gallery: 0 });
              }}
            >
              <Images size={15} /> 图表页
            </button>
          )}
        </div>
        <h2>{b.request.question}</h2>
        {spread && !view && !returning && !held && (
          <button
            type="button"
            className="pv-map-toggle pv-compare-here"
            disabled={locked || !!area || active}
            onClick={() => spread(page)}
          >
            <Columns2 size={15} />
            保留此页对照
          </button>
        )}
        <p>{b.guidance}</p>
        {previous && (
          <section className="pv-prior" aria-label="上问选区">
            <div>
              <BookMarked size={15} />
              上问选区 · 第 {previous.area.page} 页
              <button
                type="button"
                aria-label="取消本问对照"
                disabled={!canRead}
                onClick={dismiss}
              >
                取消
              </button>
            </div>
            <p>{previous.entries[0].material.question}</p>
            <div>
              {(!marked || view) && (
                <button
                  type="button"
                  disabled={!canRead}
                  onClick={() => {
                    hold(undefined);
                    point(undefined);
                    go(previous.area.page);
                  }}
                >
                  回到选区
                </button>
              )}
              {kept !== "prior" && (
                <button
                  type="button"
                  disabled={!canRead}
                  onClick={() => hold("prior")}
                >
                  {held ? "换成上问选区" : "上问留在上方"}
                </button>
              )}
              <button
                type="button"
                disabled={!canRead}
                onClick={() => open(returning!)}
              >
                查看原议题
              </button>
            </div>
          </section>
        )}
        {unavailable && (
          <p className="pv-prior-missing" role="alert">
            上问选区已移除或无法核对。可以查看原页，请在研究议题中重新确认。
          </p>
        )}
        {!resuming && !returning && start > 1 && page === start && (
          <small className="pv-kicker">接着上次读到的第 {start} 页</small>
        )}
        {check && !view && returnTo && (
          <div className="pv-actions">
            <button
              type="button"
              disabled={!canRead}
              onClick={() => {
                browse(returnTo);
                offerReturn(undefined);
              }}
            >
              <RotateCcw size={14} /> 回到图表 · 第 {returnTo.target} 页
            </button>
          </div>
        )}
        {leads && !gallery && !figures && (
          <PageSuggestions
            b={b}
            start={start}
            page={page}
            focus={focus && "terms" in focus ? focus : undefined}
            locked={locked || active || !!area}
            visit={go}
          />
        )}
        <PageSearch
          hidden={!!gallery || !!figures}
          b={b}
          page={page}
          go={go}
          cursor={manual}
          check={check}
          run={run && "word" in run ? run : undefined}
          browse={canRead ? browse : undefined}
          locked={locked || inCapture}
          clear={() => {
            offerReturn(undefined);
            exit();
            if (manual?.word) point(undefined);
          }}
        />
        {gallery ? (
          <p>先看原页缩览，打开后可核对图号、坐标轴与条件。</p>
        ) : writable ? (
          <section className="pv-add" ref={controls}>
            <div className="pv-actions">
              <button
                aria-pressed={active}
                disabled={locked || (!!run && !!area)}
                onClick={() => {
                  draw(!active);
                  fail("");
                }}
              >
                <Scan size={16} />
                {active ? "退出框选" : "框选依据"}
              </button>
              {area && (
                <button disabled={locked} onClick={() => select()}>
                  <RotateCcw size={14} />
                  清除选区
                </button>
              )}
            </div>
            {warning && <p role="alert">{warning}</p>}
            {!area && !warning && (
              <p>
                {active
                  ? "在页上拖出矩形，或用右上角的“选整页”。"
                  : run
                    ? "可在连读时直接框选。只有保存后才会收录到议题。"
                    : "把数据、表头和条件一起带回研究议题。"}
              </p>
            )}
            {area && (
              <div className="pv-choice">
                <strong>
                  第 {area.page} 页 ·{" "}
                  {receipt.isPending
                    ? "正在保存选区"
                    : unsure
                      ? "保存状态待确认"
                      : preview.isError
                        ? "选区无法核实"
                        : preview.isFetching
                          ? "核对中…"
                          : "选区待保存"}
                </strong>
                {preview.isError && (
                  <button onClick={() => void preview.refetch()}>
                    重新核验
                  </button>
                )}
                <label>
                  保存到原页议题
                  <select
                    aria-label="保存到原页议题"
                    disabled={locked || history.isFetching}
                    value={id}
                    onChange={(e) => {
                      receipt.reset();
                      target(e.target.value);
                    }}
                  >
                    <option value="">新建议题</option>
                    {id && !chosen && (
                      <option disabled value={id}>
                        请重新选择
                      </option>
                    )}
                    {choices.map((h) => (
                      <option key={h.topic_id} value={h.topic_id}>
                        {h.title}
                      </option>
                    ))}
                  </select>
                </label>
                {history.isError ? (
                  <button onClick={() => void history.refetch()}>
                    重新读取已有议题
                  </button>
                ) : (
                  (offset > 0 || history.data?.length === 30) && (
                    <div className="pv-actions">
                      {offset > 0 && (
                        <button
                          disabled={locked}
                          onClick={() => {
                            target("");
                            move(offset - 30);
                          }}
                        >
                          上一批
                        </button>
                      )}
                      {history.data?.length === 30 && (
                        <button
                          disabled={locked}
                          onClick={() => {
                            target("");
                            move(offset + 30);
                          }}
                        >
                          更早的议题
                        </button>
                      )}
                    </div>
                  )
                )}
                {!id && (
                  <input
                    aria-label="原页议题名称"
                    placeholder="议题名称"
                    value={name}
                    disabled={locked}
                    onChange={(e) => rename(e.target.value)}
                    maxLength={100}
                  />
                )}
                {receipt.isError && (
                  <div role="alert">
                    {unsure
                      ? "未收到有效回执。用同一个请求确认后再操作。"
                      : receipt.error instanceof ApiError &&
                          receipt.error.message === "research_revision_changed"
                        ? "另一处已更新议题。本次修改未提交，选区仍保留。请重读列表，核对议题后再保存。"
                        : researchError(receipt.error)}
                    {unsure && receipt.variables ? (
                      <button onClick={() => send(receipt.variables)}>
                        确认本次操作
                      </button>
                    ) : (
                      <button
                        onClick={() => {
                          receipt.reset();
                          void history.refetch();
                        }}
                      >
                        重读议题列表
                      </button>
                    )}
                  </div>
                )}
                <button
                  className="pv-primary"
                  disabled={locked || !valid || receipt.isError}
                  onClick={save}
                >
                  <BookMarked size={16} />
                  {receipt.isPending ? "正在保存…" : "保存选区和问题"}
                </button>
              </div>
            )}
          </section>
        ) : (
          <p>当前只可查看。未启用原页收录。</p>
        )}
        {receipt.isSuccess && (
          <div className="pv-saved" role="status">
            <span>
              <Check size={16} />
              {check && !latest
                ? "标记已移除或无法核对"
                : receipt.data.revision_id ===
                    receipt.variables.body.operation_id
                  ? request?.kind === "pdf_area"
                    ? "已收录第 " + request.area.page + " 页"
                    : "已收录"
                  : "操作已处理，记录又有更新"}
            </span>
            {latest && latest.entry !== held?.entries[0].id && (
              <button
                className="pv-hold"
                type="button"
                disabled={locked || active}
                onClick={() => hold(latest)}
              >
                <Pin size={14} />
                {held ? "改用这段对照" : "留在上方对照"}
              </button>
            )}
            {latest && pick && (
              <button
                className="pv-next"
                type="button"
                aria-pressed={attached}
                disabled={!canRead}
                onClick={() => pick(attached ? undefined : latest)}
              >
                <BookMarked size={14} />
                {attached
                  ? "下问将对照第 " + latest.page + " 页"
                  : "接着这处问"}
              </button>
            )}
            <button onClick={() => open(receipt.data.topic_id)}>
              回看标记与判断
            </button>
          </div>
        )}
      </aside>
      <div className="pv-filepane" ref={pane}>
        <FileLink source={source} />
        {check ? (
          <CheckPaper version={source.version_id}>{frame}</CheckPaper>
        ) : (
          frame
        )}
      </div>
      {dialog && (
        <Suspense fallback={<span>读取标记…</span>}>
          <ResearchDialog
            initialTopic={dialog}
            kb={b.kb_id}
            turn=""
            close={() => open("")}
          />
        </Suspense>
      )}
    </div>
  );
}
