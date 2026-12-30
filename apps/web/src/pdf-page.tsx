import { useState, useEffect, useRef } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { containsDetail } from "./pdf-ink";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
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
    layer?: React.ReactNode;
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
  const initial = ranges[0]?.page_index ?? 0;
  const [current, setPageIndex] = useState(initial);
  const pageIndex = review ? review.page - 1 : current;
  const nav = (i: number) => (review ? review.go(i + 1) : setPageIndex(i));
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
  const [renderWidth, setRenderWidth] = useState(0),
    [zoom, setZoom] = useState(1);
  const frameId = [
    pageIndex,
    renderWidth,
    zoom,
    review ? JSON.stringify(ranges) : "",
  ].join("/");
  const error = loadError || drawError;

  useEffect(() => {
    const element = scroll.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) =>
      setRenderWidth(Math.max(160, Math.floor(entry.contentRect.width - 8))),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // Keep the authorized bytes only for the lifetime of this mounted document.
  // Resizing, zooming and paging never need another fetch.
  useEffect(() => {
    const abort = new AbortController();
    let destroy: (() => void) | undefined;
    void (async () => {
      const pdfjs = await import("pdfjs-dist");
      if (abort.signal.aborted) return;
      pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
      const response = await fetch(contentUrl, {
        signal: abort.signal,
        cache: "no-store",
      });
      if (!response.ok) throw new Error("source_unavailable");
      const data = await response.arrayBuffer();
      if (expectedHash) {
        const digest = await crypto.subtle.digest("SHA-256", data);
        const hex = Array.from(new Uint8Array(digest), (x) =>
          x.toString(16).padStart(2, "0"),
        ).join("");
        if (hex !== expectedHash) throw new Error("source_mismatch");
      }
      if (abort.signal.aborted) return;
      const task = pdfjs.getDocument({
        data: new Uint8Array(data),
        cMapUrl: "/pdfjs/cmaps/",
        cMapPacked: true,
        standardFontDataUrl: "/pdfjs/standard_fonts/",
        wasmUrl: "/pdfjs/wasm/",
      });
      destroy = () => {
        void task.destroy();
      };
      const doc = await task.promise;
      if (expectedPages !== undefined && doc.numPages !== expectedPages)
        throw Error("source_mismatch");
      if (!abort.signal.aborted) setPdf(doc);
    })().catch((e: unknown) => {
      if (!abort.signal.aborted)
        setLoadError(
          e instanceof Error && e.message === "source_mismatch"
            ? "文件内容与引用版本不一致，未显示原页。"
            : e instanceof Error && e.message === "source_unavailable"
              ? "无法读取授权文档"
              : "无法核验或打开当前版本的原始 PDF。",
        );
    });
    return () => {
      abort.abort();
      destroy?.();
    };
  }, [contentUrl, expectedHash, expectedPages]);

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
        scale: (renderWidth * zoom) / viewport.width,
      });
      const dpr = window.devicePixelRatio || 1;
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
  }, [frameId, pageIndex, pdf, renderWidth, zoom, ranges]);
  const boxes = ranges.filter((b) => b.page_index === pageIndex);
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
            onSubmit={(e) => {
              e.preventDefault();
              const n = Number(new FormData(e.currentTarget).get("page"));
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
            <button disabled={!pages}>跳转</button>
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
        {(!review || ranges.length > 0) && (
          <button
            className="text-button"
            onClick={() => {
              if (review && pageIndex === initial)
                anchor.current?.scrollIntoView({ block: "center" });
              else nav(initial);
            }}
          >
            {review ? "回到标记" : "返回引用页"}
          </button>
        )}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="pdf-scroll" ref={scroll}>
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
