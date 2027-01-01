import { useEffect, useRef, useState } from "react";
import { BookOpen, ListTree } from "lucide-react";
import type { Side } from "./page-originals";
import { localChapters } from "./pdf-links";
import { paintRegions } from "./pdf-strips";
import type { Area } from "./pdf-area-data";

const documentFor = (side: Side, signal: AbortSignal) =>
  side.open(side.url, signal, side.file.source_sha256, side.file.page_count);

type Directory = Awaited<ReturnType<typeof localChapters>>;

export function ChapterList({
  side,
  page,
  move,
  disabled,
}: {
  side: Side;
  page: number;
  move: (p: number) => void;
  disabled: boolean;
}) {
  const [items, list] = useState<Directory>();
  const [unavailable, fail] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    void documentFor(side, ctrl.signal)
      .then((doc) => localChapters(doc, ctrl.signal))
      .then((outline) => {
        if (!ctrl.signal.aborted) list(outline);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) fail(true);
      });
    return () => ctrl.abort();
  }, [side]);
  const chapters = items?.chapters;
  const current = chapters?.reduce(
    (best, v, i) =>
      v.page <= page && (best < 0 || v.page > chapters[best].page) ? i : best,
    -1,
  );
  return (
    <nav className="du-chapters" aria-label="文档内目录">
      <div>
        <ListTree size={16} />
        原件目录
      </div>
      {chapters?.length ? (
        <>
          <ol>
            {chapters.map(({ page: n, title, depth }, i) => (
              <li key={i}>
                <button
                  type="button"
                  onClick={() => move(n)}
                  disabled={disabled}
                  aria-current={i === current ? "location" : undefined}
                  style={{ paddingInlineStart: 10 + Math.min(depth, 4) * 10 }}
                >
                  <bdi>{title}</bdi>
                  <span>{n}</span>
                </button>
              </li>
            ))}
          </ol>
          <small>
            页码从 PDF 首页算起。{items?.limited && "仅列出部分书签。"}
          </small>
        </>
      ) : (
        <small>
          {unavailable || items
            ? "没有可用的页内书签，可以输入页码翻阅。"
            : "正在读取书签…"}
        </small>
      )}
    </nav>
  );
}

type Pending = { side: Side; area: Area };
type Slice = { mark: Pending; image: HTMLCanvasElement; density: number };

// This is a preview of the actual two rectangles, drawn from this modal's
// authorized document. It has no topic, reading, or durable state of its own.
export function ReviewPositions({
  a,
  b,
  left,
  right,
  verified,
}: {
  a: Side;
  b: Side;
  left: Area;
  right: Area;
  verified: (ready: boolean) => void;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const [strips, show] = useState<Slice[]>();
  const [problem, fail] = useState("");
  const [native, enlarge] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    async function draw() {
      const { signal } = ctrl;
      const pair = [
        { side: a, area: left },
        { side: b, area: right },
      ];
      const box = panel.current!;
      const aspects = await Promise.all(
        pair.map(async ({ side, area }) => {
          const doc = await documentFor(side, signal);
          signal.throwIfAborted();
          const page = await doc.getPage(area.page);
          const rect = page.getViewport({ scale: 1 });
          return rect.height / rect.width;
        }),
      );
      signal.throwIfAborted();
      const tallest = pair.reduce(
        (h, p, i) => h + (aspects[i] * (p.area.bottom - p.area.top)) / 10000,
        0,
      );
      const widest = Math.max(
        ...pair.map((p) => (p.area.right - p.area.left) / 10000),
      );
      const width = Math.max(
        560,
        Math.min(
          1450,
          Math.floor((box.clientWidth - 156) / widest),
          Math.floor((box.clientHeight - 83) / tallest),
        ),
      );
      const data = await paintRegions(pair, width, signal, ({ side }) => ({
        id: side.file.id,
        hash: side.file.source_sha256,
        pages: side.file.page_count,
        open: side.open,
      }));
      signal.throwIfAborted();
      show(data);
      verified(true);
    }
    void draw().catch((err: unknown) => {
      if (ctrl.signal.aborted) return;
      fail(
        err instanceof Error && err.message === "selection_blank"
          ? "框中没有可辨认的内容。请调整选区，带上表头或图例。"
          : "无法同时核实这两处原件，请调整选区或逐页查看。",
      );
    });
    return () => {
      ctrl.abort();
      verified(false);
    };
  }, [a, b, left, right, verified]);
  return (
    <section className="du-preview" aria-label="两处原件预览" ref={panel}>
      <h3>
        <BookOpen size={16} />
        核对选区
        <span>
          {a.file.filename} · v{a.file.sequence}
        </span>
        {strips && (
          <button
            type="button"
            aria-pressed={native}
            onClick={() => enlarge((value) => !value)}
          >
            {native ? "适应屏宽" : "展开细看"}
          </button>
        )}
      </h3>
      {problem ? (
        <p role="alert">{problem}</p>
      ) : !strips ? (
        <p role="status">正在核实原件…</p>
      ) : (
        <div className="du-slips" data-native={native}>
          {strips.map(({ mark, image }, i) => (
            <figure key={i}>
              <figcaption>
                <b>{i ? "B" : "A"}</b>
                <span>第 {mark.area.page} 页</span>
              </figcaption>
              <div
                ref={(node) => {
                  if (node && node !== image.parentNode)
                    node.replaceChildren(image);
                }}
              />
            </figure>
          ))}
        </div>
      )}
    </section>
  );
}
