import {
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { Pin, X, ArrowUpLeft } from "lucide-react";
import { openStudy, PdfAccess } from "../pdf-session";
import { originalError } from "../pdf-original";
import { sameArea, type Area } from "./pdf-area-data";
import { paintSelections, type MarkedPage } from "./pdf-strips";
import type { Topic } from "./research-data";
import type { Brief } from "./service";
import "./pdf-check.css";

// Only a confirmed mark, in this reading, can be used as a visual reference.
// A successful retry may return a newer revision with other people's changes.
export function referenceFor(
  reading: Brief,
  saved: Topic,
  area: Area,
): MarkedPage | undefined {
  const source = reading.documents[0].source;
  const entry = saved.entries.find((e) => {
    const m = e.material;
    const g = m.groups[0];
    return (
      m.reading_id === reading.id &&
      m.kb_id === reading.kb_id &&
      g.role === "pdf_area" &&
      sameArea(g.area, area) &&
      g.source.version_id === source.version_id &&
      g.source.source_sha256 === source.source_sha256 &&
      g.source.review_pages === source.review_pages
    );
  });
  if (
    !entry ||
    area.version_id !== source.version_id ||
    area.source_sha256 !== source.source_sha256
  )
    return;
  return { badge: "A", area, entries: [entry], source };
}

export function CheckPaper({
  version,
  children,
}: {
  version: string;
  children: ReactNode;
}) {
  const [expired, expire] = useState(false);
  const session = useMemo(
    () => openStudy(version, () => expire(true)),
    [version],
  );
  useEffect(() => session.release, [session]);
  if (expired)
    return <p role="alert">原件访问已中断，已停止对照。请重新打开这份资料。</p>;
  return (
    <PdfAccess.Provider value={session.read}>{children}</PdfAccess.Provider>
  );
}

export function Reference({
  mark,
  close,
  back,
  locked,
}: {
  mark: MarkedPage;
  close: () => void;
  back: () => void;
  locked: boolean;
}) {
  const [image, ready] = useState<HTMLCanvasElement>();
  const [error, fail] = useState("");
  const [box, bind] = useState<HTMLDivElement | null>(null);
  const open = useContext(PdfAccess);
  useEffect(() => {
    const ctrl = new AbortController();
    void paintSelections([mark], 900, ctrl.signal, open)
      .then(([one]) => {
        if (!ctrl.signal.aborted) ready(one.image);
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        fail(
          e instanceof Error && e.message === "compare_capacity"
            ? "这处选区超出对照容量，请在原页核对。"
            : e instanceof Error && e.message === "selection_blank"
              ? "选区缺少可辨认的内容，请查看原页。"
              : originalError(e),
        );
      });
    return () => ctrl.abort();
  }, [mark, open]);
  useEffect(() => {
    if (!box || !image) return;
    // The shared strip renderer also supplies a fixed height. This view
    // scales to its column and must keep the native aspect ratio.
    image.style.removeProperty("height");
    box.replaceChildren(image);
    return () => image.remove();
  }, [box, image]);
  const name = "第 " + mark.area.page + " 页";
  return (
    <section className="pv-reference" aria-label="留在上方的原文">
      <header>
        <span>
          <Pin size={14} />
          已收录 · {name}
        </span>
        <button type="button" disabled={locked || !image} onClick={back}>
          <ArrowUpLeft size={14} />
          回到这段
        </button>
        <button
          type="button"
          aria-label="收起对照原文"
          disabled={locked}
          onClick={close}
        >
          <X size={16} />
        </button>
      </header>
      {error ? (
        <p role="alert">{error}</p>
      ) : image ? (
        <div
          className="pv-reference-paper"
          ref={bind}
          role="img"
          tabIndex={0}
          aria-label={
            mark.source.filename +
            " · v" +
            mark.source.sequence +
            " · " +
            name +
            " 的已保存选区"
          }
        />
      ) : (
        <p role="status">核对已收录的原件…</p>
      )}
    </section>
  );
}
