import {
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { ArrowUpLeft } from "lucide-react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { PdfAccess } from "../pdf-session";
import { originalError } from "../pdf-original";
import { type FoundPage, type Source, validateSource } from "./pdf-area-data";
import { fileUrl } from "./pdf-strips";
import { Overlay, type Editor } from "./pdf-frame";
import {
  paintResult,
  relativePoint,
  surfaceBudget,
  type Surface,
} from "./pdf-result-pages";
import "./pdf-results.css";
import type { FigurePage } from "./pdf-links";

export type PageRun = {
  hits: FoundPage[];
  target: number;
  word: string;
};
export type FigureRun = {
  linked: true;
  target: number;
  hits: FigurePage[];
  incomplete: boolean;
};
type Entry = FoundPage | FigurePage;
type ShowOrigin = (item: FigurePage) => void;
type Visit = (page: number, y: number) => void;
type Capture = (page: number) => Editor;

function ResultPage({
  hit,
  pdf,
  width,
  reserve,
  visit,
  ratio,
  capture,
}: {
  hit: Entry;
  pdf: PDFDocumentProxy;
  width: number;
  reserve: Surface;
  visit: Visit;
  ratio: (value: number) => void;
  capture?: Capture;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [state, set] = useState<"opening" | "painted" | "error">("opening");
  const n = hit.page;
  const place = "centers" in hit ? hit.centers[0] : 5000;
  const editor = capture?.(n);
  useEffect(() => {
    const ctrl = new AbortController();
    paintResult(
      pdf,
      n,
      width,
      window.devicePixelRatio || 1,
      canvas.current!,
      reserve,
      ctrl.signal,
    )
      .then((value) => {
        if (ctrl.signal.aborted) return;
        ratio(value);
        set("painted");
      })
      .catch(() => {
        if (!ctrl.signal.aborted) set("error");
      });
    return () => ctrl.abort();
  }, [pdf, n, width, reserve, ratio]);

  return (
    <>
      <button
        type="button"
        disabled={state !== "painted" || !!capture}
        className="pv-result-button"
        aria-label={"回第 " + n + " 页核查"}
        title="点击原文，回到这一处"
        onClick={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          visit(
            n,
            event.detail === 0
              ? place
              : relativePoint(rect.top, rect.height, event.clientY),
          );
        }}
      >
        <canvas hidden={state !== "painted"} ref={canvas} aria-hidden />
        {state === "painted" && "centers" in hit && (
          <svg
            className="pv-result-gutter"
            aria-hidden
            viewBox="0 0 10 10000"
            preserveAspectRatio="none"
          >
            <path
              d={hit.centers.map((y) => "M0 " + y + "h10").join(" ")}
              vectorEffect="non-scaling-stroke"
              stroke="currentColor"
              strokeWidth="3"
            />
          </svg>
        )}
      </button>
      {editor && state === "painted" && <Overlay {...editor} />}
      {state === "error" && (
        <p role="alert">
          第 {n} 页未能显示。
          <button
            type="button"
            disabled={!!capture}
            onClick={() => visit(n, place)}
          >
            改用单页查看
          </button>
        </p>
      )}
      {state === "opening" && <span>正在绘制第 {n} 页…</span>}
    </>
  );
}

function Space({
  origin,
  hit,
  gap,
  width,
  pdf,
  reserve,
  visit,
  capture,
}: {
  origin?: ShowOrigin;
  hit: Entry;
  gap: number;
  width: number;
  pdf?: PDFDocumentProxy;
  reserve: Surface;
  visit: Visit;
  capture?: Capture;
}) {
  // Keep only the dimensions when the canvas leaves the viewport.
  const [ratio, setRatio] = useState(Math.SQRT2);
  return (
    <article data-result-page={hit.page}>
      <header>
        <strong>第 {hit.page} 页</strong>
        {"centers" in hit ? (
          <span>{hit.centers.length} 处</span>
        ) : (
          <span>{hit.kind}</span>
        )}
        {gap > 0 && <span>已略过 {gap} 页</span>}
        {pdf && origin && "from" in hit && (
          <button
            type="button"
            className="pv-backlink"
            disabled={!!capture}
            onClick={() => origin(hit)}
            title="回到原文中指向本页的链接"
          >
            查看第 {hit.from.page} 页引用处
          </button>
        )}
      </header>
      <div
        className="pv-result-space"
        style={{ width: width || undefined, aspectRatio: 1 / ratio }}
      >
        {pdf && width > 0 && (
          <ResultPage
            key={width}
            hit={hit}
            pdf={pdf}
            width={width}
            reserve={reserve}
            visit={visit}
            ratio={setRatio}
            capture={capture}
          />
        )}
      </div>
    </article>
  );
}

export default function PageResults({
  source,
  origin,
  index,
  run,
  visit,
  exit,
  capture,
}: {
  source: Source;
  run: PageRun | FigureRun;
  origin?: ShowOrigin;
  index?: (page: number) => void;
  visit: Visit;
  exit: () => void;
  capture?: Capture;
}) {
  const pane = useRef<HTMLDivElement>(null);
  const open = useContext(PdfAccess);
  const reserve = useMemo(surfaceBudget, []);
  const [pdf, ready] = useState<PDFDocumentProxy>();
  const [error, fail] = useState("");
  const [width, resize] = useState(0);
  const [visible, show] = useState(new Set<number>());
  const url = fileUrl(source),
    hash = source.source_sha256,
    count = validateSource(source);
  const hits = run.hits;
  const linked = "linked" in run;
  const [middle, identify] = useState(run.target);
  useEffect(() => {
    const ctrl = new AbortController();
    void open(url, ctrl.signal, hash, count)
      .then((doc) => {
        if (!ctrl.signal.aborted) ready(doc);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(originalError(e));
      });
    return () => ctrl.abort();
  }, [open, url, hash, count]);

  useLayoutEffect(() => {
    const root = pane.current!;
    // Page headers scroll out of view above a figure. Report the physical
    // page through the centre of the viewport, including after a chip jump.
    let current: IntersectionObserver | undefined;
    const items = root.querySelectorAll("[data-result-page]");
    const size = new ResizeObserver(([entry]) => {
      resize(Math.max(160, Math.floor(entry.contentRect.width - 8)));
      const margin = Math.max(0, Math.floor((root.clientHeight - 1) / 2));
      current?.disconnect();
      current = new IntersectionObserver(
        (entries) => {
          for (const item of entries)
            if (item.isIntersecting && item.intersectionRect.height > 0)
              identify(Number(item.target.getAttribute("data-result-page")));
        },
        { root, rootMargin: -margin + "px 0px" },
      );
      items.forEach((node) => current!.observe(node));
    });
    size.observe(root);
    const watch = new IntersectionObserver(
      (entries) => {
        show((prev) => {
          const next = new Set(prev);
          for (const e of entries) {
            const page = Number(e.target.getAttribute("data-result-page"));
            if (e.isIntersecting) next.add(page);
            else next.delete(page);
          }
          return next;
        });
      },
      { root, rootMargin: "96px 0px" },
    );
    items.forEach((node) => watch.observe(node));
    return () => {
      size.disconnect();
      current?.disconnect();
      watch.disconnect();
    };
  }, [hits]);
  useLayoutEffect(() => {
    const root = pane.current!;
    const item = root.querySelector<HTMLElement>(
      '[data-result-page="' + run.target + '"]',
    );
    if (!item) return;
    root.scrollTop +=
      item.getBoundingClientRect().top - root.getBoundingClientRect().top;
    // On a stacked desk the search results and page can't be seen together.
    // Move only the study pane, keeping the pinned reference and exit in view.
    const study = root.closest<HTMLElement>(".pv-study");
    if (study && getComputedStyle(study).flexDirection === "column")
      study.scrollTop = study.scrollHeight;
    root.focus({ preventScroll: true });
  }, [run]);

  return (
    <section
      className="pv-result-reader"
      aria-label={linked ? "连读图表原页" : "连读命中页"}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          if (!capture) exit();
        }
      }}
    >
      <header className={linked ? "pv-figure-tools" : undefined}>
        <strong>
          第 {middle} 页 ·{" "}
          {linked
            ? "图表链接所指 " + hits.length + " 页"
            : "共 " + hits.length + " 页命中"}
        </strong>
        <span>
          {capture
            ? "框选时暂停跳转，保存或清除选区后可继续"
            : linked
              ? run.incomplete
                ? "部分链接不可用，点原页核查"
                : "点原文回单页核查"
              : "蓝线标出命中行，点原文回单页核查"}
        </span>
        {linked && index && (
          <button
            type="button"
            disabled={!!capture}
            onClick={() => index(middle)}
          >
            图表缩览
          </button>
        )}
        <button type="button" disabled={!!capture} onClick={exit}>
          <ArrowUpLeft size={15} />
          退出连读
        </button>
      </header>
      {error ? (
        <p role="alert">{error}</p>
      ) : (
        !pdf && <p role="status">核对当前版本…</p>
      )}
      <div
        className="pv-result-list"
        hidden={!!error}
        ref={pane}
        tabIndex={0}
        role="region"
        aria-label={
          linked ? "按原件顺序查看图表页" : "按原件顺序查看命中页 · " + run.word
        }
      >
        {hits.map((hit, i) => (
          <Space
            key={hit.page}
            hit={hit}
            origin={linked ? origin : undefined}
            width={width}
            pdf={visible.has(hit.page) ? pdf : undefined}
            reserve={reserve}
            gap={hit.page - 1 - (hits[i - 1]?.page ?? 0)}
            visit={visit}
            capture={capture}
          />
        ))}
        <footer>
          {linked
            ? "已到最后一页 · 只列出文内图表链接指向的页，仍可手动翻阅原件"
            : "已到最后一处 · 仅列出可检索文字命中的页"}
        </footer>
      </div>
    </section>
  );
}
