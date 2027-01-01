import { useState, useEffect, useRef, useMemo, useContext } from "react";
import { ArrowUpLeft, GalleryVertical, Images } from "lucide-react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { PdfAccess } from "../pdf-session";
import { originalError } from "../pdf-original";
import { type Source, validateSource } from "./pdf-area-data";
import { fileUrl } from "./pdf-strips";
import { figurePages, type FigurePage } from "./pdf-links";
import type { FigureRun } from "./pdf-results";
import { paintResult, surfaceBudget, type Surface } from "./pdf-result-pages";

type Group = { pdf: PDFDocumentProxy; hits: FigurePage[]; incomplete: boolean };

function Thumbnail({
  pdf,
  row,
  reserve,
}: {
  pdf: PDFDocumentProxy;
  row: FigurePage;
  reserve: Surface;
}) {
  const dest = useRef<HTMLCanvasElement>(null);
  const [phase, set] = useState<"loading" | "ready" | "failed">("loading");
  useEffect(() => {
    const ctrl = new AbortController();
    paintResult(
      pdf,
      row.page,
      180,
      window.devicePixelRatio || 1,
      dest.current!,
      reserve,
      ctrl.signal,
    )
      .then(() => {
        if (!ctrl.signal.aborted) set("ready");
      })
      .catch(() => {
        if (!ctrl.signal.aborted) set("failed");
      });
    return () => ctrl.abort();
  }, [pdf, row, reserve]);
  return (
    <>
      <canvas ref={dest} aria-hidden hidden={phase !== "ready"} />
      {phase === "loading" && <small>绘制中…</small>}
      {phase === "failed" && <small>缩览不可用，可查看原页</small>}
    </>
  );
}

function Cards({
  index,
  choose,
  back,
}: {
  index: Group;
  choose: (n: number) => void;
  back?: number;
}) {
  const pane = useRef<HTMLDivElement>(null);
  const reserve = useMemo(surfaceBudget, []);
  const [visible, show] = useState(new Set<number>());
  useEffect(() => {
    const root = pane.current!;
    const observer = new IntersectionObserver(
      (rows) => {
        show((last) => {
          const next = new Set(last);
          for (const row of rows) {
            const n = Number(row.target.getAttribute("data-sheet"));
            if (row.isIntersecting) next.add(n);
            else next.delete(n);
          }
          return next;
        });
      },
      { root, rootMargin: "90px 0px" },
    );
    root.querySelectorAll("[data-sheet]").forEach((e) => observer.observe(e));
    const target =
      back &&
      root.querySelector<HTMLButtonElement>('[data-sheet="' + back + '"]');
    if (target) {
      target.scrollIntoView({ block: "nearest" });
      target.focus({ preventScroll: true });
    } else root.focus({ preventScroll: true });
    return () => observer.disconnect();
  }, [back]);
  return (
    <div
      className="pv-map-cards"
      ref={pane}
      tabIndex={0}
      role="region"
      aria-label="图表所在页缩览"
    >
      {index.hits.map((row) => (
        <button
          key={row.page}
          type="button"
          data-sheet={row.page}
          aria-label={"从第 " + row.page + " 页看图表"}
          onClick={() => choose(row.page)}
        >
          <span className="pv-map-preview">
            {visible.has(row.page) && (
              <Thumbnail pdf={index.pdf} row={row} reserve={reserve} />
            )}
          </span>
          <span className="pv-map-line">
            <strong>第 {row.page} 页</strong>
            <span>{row.kind}</span>
          </span>
        </button>
      ))}
    </div>
  );
}

export default function FigureGallery({
  source,
  visit,
  close,
  back,
}: {
  source: Source;
  visit: (run: FigureRun) => void;
  close: () => void;
  back?: number;
}) {
  const access = useContext(PdfAccess);
  const root = useRef<HTMLElement>(null);
  const [index, loaded] = useState<Group>();
  const [error, fail] = useState("");
  const url = fileUrl(source),
    hash = source.source_sha256,
    total = validateSource(source);
  useEffect(() => {
    const ctrl = new AbortController();
    const study = root.current!.closest<HTMLElement>(".pv-study");
    if (study && getComputedStyle(study).flexDirection === "column")
      study.scrollTop = study.scrollHeight;
    root.current!.focus({ preventScroll: true });
    async function scan() {
      const pdf = await access(url, ctrl.signal, hash, total);
      ctrl.signal.throwIfAborted();
      if (pdf.numPages !== total) throw Error("source_mismatch");
      const result = await figurePages(pdf, ctrl.signal);
      if (!ctrl.signal.aborted) loaded({ pdf, ...result });
    }
    scan().catch((e) => {
      if (!ctrl.signal.aborted)
        fail(
          e instanceof Error && e.message === "link_capacity"
            ? "原件的链接较多，已停止整理。可返回按原词查页。"
            : originalError(e),
        );
    });
    return () => ctrl.abort();
  }, [access, url, hash, total]);
  function choose(target: number) {
    if (index?.hits.some((r) => r.page === target))
      visit({
        hits: index.hits,
        target,
        linked: true,
        incomplete: index.incomplete,
      });
  }
  const count = index?.hits.length ?? 0;
  return (
    <section
      className="pv-sheet-map"
      tabIndex={-1}
      ref={root}
      aria-label="图表页"
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          close();
        }
      }}
    >
      <header>
        <strong>
          <Images size={16} /> 图表页{" "}
          {index && (
            <span>
              · {count} / {total} 页
            </span>
          )}
        </strong>
        {index && count > 0 && (
          <button
            className="pv-map-go"
            type="button"
            onClick={() => choose(index.hits[0].page)}
          >
            <GalleryVertical size={14} /> 连读图表页
          </button>
        )}
        <button type="button" onClick={close}>
          <ArrowUpLeft size={15} /> 返回原页
        </button>
      </header>
      {error ? (
        <p role="alert">{error}</p>
      ) : !index ? (
        <p role="status">正在核对原件中的图表链接…</p>
      ) : count === 0 ? (
        <p role="status">
          没有识别到可用的图表链接。仍可能有图表，可返回查图题、表题或手动翻页。
        </p>
      ) : (
        <>
          <p>
            {index.incomplete && "部分链接不可用。"}按 PDF
            内部链接列出，可能有遗漏。点缩览查看原页和引用它的段落。
          </p>
          <Cards index={index} choose={choose} back={back} />
        </>
      )}
    </section>
  );
}
