import {
  useContext,
  useState,
  useEffect,
  useLayoutEffect,
  useImperativeHandle,
  useRef,
} from "react";
import { reviewPosition } from "./pdf-position";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { containsDetail } from "./pdf-ink";
import { originalError } from "./pdf-original";
import { PdfAccess } from "./pdf-session";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import type { components } from "./generated/api";

type Props = {
  identity: string;
  contentUrl: string;
  ranges: components["schemas"]["Box"][];
  expectedHash?: string;
  review?: {
    page: number;
    total: number;
    go: (page: number) => void;
    returnTo?: React.Ref<() => void>;
    queuedPage?: number;
    layer?: React.ReactNode;
    // A second original may share the screen. Keep both legible without
    // changing the existing single-page layout and navigation.
    sideBySide?: "page" | "width";
    // Temporary wider reading leaves both paper cursors and marks intact.
    wide?: boolean;
    caption?: "figure" | "table";
    zoomArea?: { left: number; top: number; right: number; bottom: number };
    pointer?: { page: number; y: number };
    landing?: number;
  };
};

export function PdfPage(props: Props) {
  return (
    <PageRender
      key={
        props.contentUrl +
        "|" +
        props.identity +
        "|" +
        (props.expectedHash ?? "")
      }
      {...props}
    />
  );
}

function PageRender({
  identity,
  contentUrl,
  ranges,
  expectedHash,
  review,
}: Props) {
  const openPdf = useContext(PdfAccess);
  const initial = ranges[0]?.page_index ?? 0;
  const [current, setPageIndex] = useState(initial);
  const pageIndex = review ? review.page - 1 : current;
  const nav = (i: number) => (review ? review.go(i + 1) : setPageIndex(i));
  const pointer = review?.pointer;
  const expectedPages = review?.total;
  const [pdf, setPdf] = useState<PDFDocumentProxy>();
  const [loadError, setLoadError] = useState("");
  const [drawError, setDrawError] = useState("");
  const pages = pdf?.numPages ?? 0;
  const [ready, setReady] = useState("");
  const [size, setSize] = useState({ width: 500, height: 707 });
  const canvas = useRef<HTMLCanvasElement>(null),
    anchor = useRef<HTMLDivElement>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const aligned = useRef("");
  const paired = !!(review?.sideBySide || review?.zoomArea);
  const [renderWidth, setRenderWidth] = useState(0),
    [maxHeight, setMaxHeight] = useState(0),
    [narrowScale, setNarrow] = useState(review?.sideBySide === "page" ? 0 : 1),
    [wideScale, setWide] = useState(1);
  const scaleMode = review?.wide ? wideScale : narrowScale;
  const setZoom = review?.wide ? setWide : setNarrow;
  const resume = useRef<{ page: number; x: number; y: number } | undefined>(
    undefined,
  );
  const auto = useRef({ x: 0, y: 0 });
  const rememberScroll = () => {
    const pane = scroll.current;
    const sheet = canvas.current;
    if (
      review?.wide === undefined ||
      !pane ||
      !sheet ||
      ready !== frameId ||
      (Math.abs(pane.scrollLeft - auto.current.x) < 1 &&
        Math.abs(pane.scrollTop - auto.current.y) < 1)
    )
      return;
    const frame = pane.getBoundingClientRect(),
      rect = sheet.getBoundingClientRect();
    if (!rect.width || !rect.height || !pane.clientHeight || !pane.clientWidth)
      return;
    resume.current = {
      page: pageIndex,
      x: (frame.x + pane.clientWidth / 2 - rect.x) / rect.width,
      y: (frame.y + pane.clientHeight / 2 - rect.y) / rect.height,
    };
  };
  const area = review?.zoomArea;
  const selection = scaleMode === -1 ? area : undefined;
  const zoom = scaleMode === -1 && !selection ? 1 : scaleMode;
  const fitHeight = zoom > 0 ? 0 : maxHeight;
  const ratioX = selection ? (selection.right - selection.left) / 10000 : 1;
  const ratioY = selection ? (selection.bottom - selection.top) / 10000 : 1;
  const frameId = [
    pageIndex,
    review?.wide ? "wide" : "",
    renderWidth,
    fitHeight,
    zoom,
    selection ? JSON.stringify(selection) : "",
    review ? JSON.stringify(ranges) : "",
  ].join("/");
  const error = loadError || drawError;

  const temporary = review?.wide !== undefined;
  useEffect(() => {
    const element = scroll.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      // A temporarily hidden pane in the optional reading layout retains
      // its last width. Other viewers still size from width alone.
      if (temporary && entry.contentRect.width === 0) return;
      setRenderWidth(Math.max(160, Math.floor(entry.contentRect.width - 8)));
      if (paired)
        setMaxHeight(Math.max(140, Math.floor(entry.contentRect.height - 4)));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [paired, temporary]);

  // Wait for React to attach the actual, zoomed mark. A fixed top offset
  // can hide the last line even when the complete rectangle fits.
  useLayoutEffect(() => {
    if (!expectedPages || ready !== frameId || !scroll.current) return;
    const pane = scroll.current;
    // Dismissing a lookup on a rendered page must not erase the reader's
    // scroll position. A different page, scale or selection still realigns.
    if (
      aligned.current === frameId &&
      (!anchor.current || review?.wide !== undefined)
    )
      return;
    if (resume.current?.page !== pageIndex) resume.current = undefined;
    const landing =
      !aligned.current && !anchor.current && !pointer && !ranges.length
        ? review?.landing
        : undefined;
    aligned.current = frameId;
    const position = anchor.current
      ? reviewPosition(
          pane,
          anchor.current,
          pointer && !ranges.length ? "line" : "selection",
        )
      : { top: 0, left: 0 };
    const page = canvas.current?.getBoundingClientRect();
    const container = pane.getBoundingClientRect();
    if (selection && page) {
      position.left =
        pane.scrollLeft +
        page.left -
        container.left +
        (page.width * (selection.left + selection.right)) / 20000 -
        pane.clientWidth / 2;
      position.top =
        pane.scrollTop +
        page.top -
        container.top +
        (page.height * (selection.top + selection.bottom)) / 20000 -
        pane.clientHeight / 2;
      if (review?.wide !== undefined) resume.current = undefined;
    } else if (page && review?.wide !== undefined && resume.current) {
      const center = resume.current;
      position.left =
        pane.scrollLeft +
        page.left -
        container.left +
        page.width * center.x -
        pane.clientWidth / 2;
      position.top =
        pane.scrollTop +
        page.top -
        container.top +
        page.height * center.y -
        pane.clientHeight / 2;
    } else if (page && landing !== undefined) {
      // Apply to the first verified canvas once, without a citation or a marker.
      position.top =
        pane.scrollTop +
        page.top -
        container.top +
        (page.height * landing) / 10000 -
        pane.clientHeight / 2;
    } else if (review?.caption && anchor.current && pointer) {
      // A caption at the edge leaves room for the plot above or rows below.
      const y =
        anchor.current.getBoundingClientRect().top -
        container.top +
        pane.scrollTop;
      position.top =
        y - (review.caption === "figure" ? pane.clientHeight - 42 : 28);
    }
    pane.scrollTo({ ...position, behavior: "instant" });
    auto.current = { x: pane.scrollLeft, y: pane.scrollTop };
    // In a stacked layout the page can be entirely below the question.
    // Reveal the requested line in that second viewport as well. Keep
    // keyboard focus on the button and leave saved areas and the body alone.
    if (landing !== undefined && canvas.current) {
      const reader = pane.closest<HTMLElement>(".pv-reading");
      if (reader && reader.scrollHeight > reader.clientHeight) {
        const frame = reader.getBoundingClientRect();
        const rect = canvas.current.getBoundingClientRect();
        const target = rect.top + (rect.height * landing) / 10000;
        reader.scrollTo({
          top: reader.scrollTop + target - frame.top - reader.clientHeight / 2,
          behavior: "instant",
        });
      }
    } else if (pointer && !ranges.length && anchor.current) {
      const reader = pane.closest<HTMLElement>(".pv-reading");
      if (reader && reader.scrollHeight > reader.clientHeight) {
        const file = pane.closest<HTMLElement>(".pv-filepane");
        const compare = file?.querySelector(".pv-reference");
        const top =
          file && compare && file.offsetHeight <= reader.clientHeight + 1
            ? reader.scrollHeight - reader.clientHeight
            : reviewPosition(reader, anchor.current, "line").top;
        reader.scrollTo({ top, behavior: "instant" });
      }
    }
  }, [
    ready,
    frameId,
    expectedPages,
    pointer,
    ranges.length,
    selection,
    review?.caption,
    review?.landing,
    review?.wide,
    pageIndex,
  ]);

  // Keep the authorized bytes only for the lifetime of this mounted document.
  // Resizing, zooming and paging never need another fetch.
  useEffect(() => {
    const abort = new AbortController();
    void openPdf(contentUrl, abort.signal, expectedHash, expectedPages)
      .then((doc) => {
        if (!abort.signal.aborted) setPdf(doc);
      })
      .catch((e: unknown) => {
        if (!abort.signal.aborted) setLoadError(originalError(e));
      });
    return () => abort.abort();
  }, [contentUrl, expectedHash, expectedPages, openPdf]);

  useEffect(() => {
    if (!pdf || !renderWidth) return;
    let stopped = false;
    let task: RenderTask | undefined;
    let frame: number | undefined;
    const target = canvas.current;
    if (!target) return;
    setReady("");
    setDrawError("");
    void (async () => {
      const page = await pdf.getPage(pageIndex + 1);
      if (stopped) return;
      const viewport = page.getViewport({ scale: 1 });
      const display = page.getViewport({
        scale:
          zoom > 0
            ? (renderWidth * zoom) / viewport.width
            : Math.min(
                renderWidth / viewport.width / ratioX,
                fitHeight / viewport.height / ratioY,
                (4 * renderWidth) / viewport.width,
              ),
      });
      const density = window.devicePixelRatio || 1;
      const dpr = paired
        ? Math.min(
            density,
            Math.sqrt(9000000 / (display.width * display.height)),
            8192 / Math.max(display.width, display.height),
          )
        : density;
      target.width = display.width * dpr;
      target.height = display.height * dpr;
      setSize({ width: display.width, height: display.height });
      task = page.render({
        canvas: target,
        viewport: display,
        transform: [dpr, 0, 0, dpr, 0, 0],
      });
      await task.promise;
      if (stopped) return;
      const context = target.getContext("2d");
      const visible = ranges.filter((box) => box.page_index === pageIndex);
      if (
        !context ||
        !containsDetail(
          target.width,
          target.height,
          visible,
          (x, y, w, h) => context.getImageData(x, y, w, h).data,
        )
      ) {
        setDrawError(
          expectedPages
            ? "这处标记未显示可辨认的内容。请查看原件。"
            : "引用位置未显示出可辨认的内容。请切换到连续原文或打开原件。",
        );
        return;
      }
      setReady(frameId);
      if (expectedPages) return;
      frame = requestAnimationFrame(() => {
        const pane = scroll.current;
        if (!pane || stopped) return;
        pane.scrollTo({
          top: Math.max(
            0,
            (anchor.current?.offsetTop ?? 0) - pane.clientHeight / 3,
          ),
          behavior: "instant",
        });
      });
    })().catch(() => {
      if (!stopped) setDrawError("无法显示这一页，请核对原始 PDF。");
    });
    return () => {
      stopped = true;
      task?.cancel();
      if (frame !== undefined) cancelAnimationFrame(frame);
    };
  }, [
    frameId,
    pageIndex,
    pdf,
    renderWidth,
    fitHeight,
    ratioX,
    ratioY,
    paired,
    zoom,
    ranges,
    expectedPages,
  ]);
  const boxes = ranges.filter((b) => b.page_index === pageIndex);
  function backToMark() {
    if (review && pageIndex === initial && scroll.current && anchor.current) {
      scroll.current.scrollTo({
        ...reviewPosition(scroll.current, anchor.current),
        behavior: "instant",
      });
    } else nav(initial);
  }
  useImperativeHandle(review?.returnTo, () => backToMark);
  return (
    <>
      <div className="pdf-toolbar">
        <label className="pdf-zoom">
          缩放
          <select
            aria-label="PDF 缩放"
            value={zoom}
            onChange={(event) => setZoom(Number(event.target.value))}
          >
            {paired && <option value={0}>全页</option>}
            {area && <option value={-1}>按选区</option>}
            <option value={0.75}>75%</option>
            <option value={1}>适宽</option>
            <option value={1.25}>125%</option>
            <option value={1.5}>150%</option>
            <option value={2}>200%</option>
          </select>
        </label>
        <button
          aria-label="上一页"
          disabled={pageIndex === 0}
          onClick={() => nav(pageIndex - 1)}
        >
          <ChevronLeft size={16} />
        </button>
        {review ? (
          <form
            className="pv-goto"
            key={pageIndex}
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget))
                e.currentTarget.reset();
            }}
            onSubmit={(e) => {
              e.preventDefault();
              const n = Number(new FormData(e.currentTarget).get("page"));
              // The request may be deferred or declined. Only the rendered
              // page can change the toolbar's persistent page number.
              e.currentTarget.reset();
              if (Number.isInteger(n) && n > 0 && n <= pages) review.go(n);
            }}
          >
            <input
              required
              aria-label="原件页码"
              name="page"
              type="number"
              defaultValue={pageIndex + 1}
              min={1}
              max={pages || review.total}
            />
            <span>/ {pages || "…"} 页</span>
            <button
              disabled={!pages}
              onPointerDown={(e) =>
                e.currentTarget.focus({ preventScroll: true })
              }
            >
              跳转
            </button>
          </form>
        ) : (
          <span>
            第 <strong>{pageIndex + 1}</strong> / {pages || "…"} 页
          </span>
        )}
        <button
          aria-label="下一页"
          disabled={!pages || pageIndex + 1 >= pages}
          onClick={() => nav(pageIndex + 1)}
        >
          <ChevronRight size={16} />
        </button>
        {area && (
          <button
            type="button"
            className="text-button"
            onClick={() => setZoom(selection ? 1 : -1)}
          >
            {selection ? "回到适宽" : "按选区缩放"}
          </button>
        )}
        {review?.landing !== undefined && ready === frameId && !error && (
          <small className="pv-kicker pv-continuation">
            本标签页续读 · 第 {pageIndex + 1} 页
          </small>
        )}
        {review?.queuedPage && (
          <div className="pv-turn">
            <span role="status">保存后去第 {review.queuedPage} 页</span>
            <button
              type="button"
              className="text-button"
              onClick={() => review.go(review.page)}
            >
              取消翻页
            </button>
          </div>
        )}
        {(!review || ranges.length > 0) && (
          <button className="text-button" onClick={backToMark}>
            {review ? "回到标记" : "返回引用页"}
          </button>
        )}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div
        className="pdf-scroll"
        ref={scroll}
        onScroll={review?.wide === undefined ? undefined : rememberScroll}
      >
        <div
          className="pdf-page"
          style={{ width: size.width, height: size.height }}
          data-page-index={pageIndex}
        >
          <canvas
            key={frameId}
            ref={canvas}
            hidden={ready !== frameId}
            aria-label={`原始 PDF 第 ${pageIndex + 1} 页`}
            style={{
              width: size.width,
              height: size.height,
              visibility: ready === frameId ? "visible" : "hidden",
            }}
          />
          {ready === frameId &&
            !error &&
            pointer?.page === pageIndex + 1 &&
            !boxes.length && (
              <div
                className="pv-pointer"
                ref={anchor}
                aria-hidden
                style={{ top: (pointer.y / 10000) * size.height }}
              />
            )}
          {ready === frameId && !error && review?.layer}
          {ready === frameId &&
            boxes.map((box, i) => (
              <div
                key={i}
                ref={i === 0 ? anchor : undefined}
                className="evidence-highlight"
                data-evidence-id={identity}
                style={{
                  left: box.left * size.width,
                  top: box.top * size.height,
                  width: (box.right - box.left) * size.width,
                  height: (box.bottom - box.top) * size.height,
                }}
              />
            ))}
        </div>
      </div>
      {!review && (
        <small className="evidence-note">
          高亮标记对应原文字符范围。文档和答案均绑定具体版本。
        </small>
      )}
    </>
  );
}
