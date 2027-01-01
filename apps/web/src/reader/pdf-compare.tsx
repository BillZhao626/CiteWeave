import {
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  useMemo,
} from "react";
import {
  ArrowUpRight,
  ChevronLeft,
  ListChecks,
  Pin,
  PinOff,
} from "lucide-react";
import { originalError } from "../pdf-original";
import { PdfAccess } from "../pdf-session";
import {
  compareLimit,
  paintSelections,
  type MarkedPage,
  type Strip,
} from "./pdf-strips";
import "./pdf-compare.css";

export type Display =
  { mode: "page" } | { mode: "choose" | "compare"; ids: string[] };

const firstId = (g: MarkedPage) => g.entries[0].id;
export function startComparison(
  groups: MarkedPage[],
  current: string,
): Display {
  if (groups.length <= compareLimit)
    return { mode: "compare", ids: groups.map(firstId) };
  return {
    mode: "choose",
    ids: groups
      .filter((g) => g.entries.some((e) => e.id === current))
      .map(firstId),
  };
}

type Actions = { marks: MarkedPage[]; open: (id: string) => void };

export function Originals({
  marks,
  open,
  width,
  verified,
}: { width: number; verified?: () => void } & Actions) {
  const openPdf = useContext(PdfAccess);
  const [ready, display] = useState<Strip[]>();
  const [error, fail] = useState("");
  useEffect(() => {
    const ctrl = new AbortController();
    void paintSelections(marks, width, ctrl.signal, openPdf)
      .then((s) => {
        if (!ctrl.signal.aborted) {
          display(s);
          verified?.();
        }
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        fail(
          e instanceof Error && e.message === "compare_capacity"
            ? "本组原页超出显示容量，请减少选区或逐页查看。"
            : e instanceof Error && e.message === "selection_blank"
              ? "选区里没有可辨认的内容，请打开原页核实。"
              : originalError(e),
        );
      });
    return () => ctrl.abort();
  }, [marks, width, openPdf, verified]);
  if (error) return <p role="alert">{error} 已停止显示这组对照。</p>;
  if (!ready) return <p role="status">正在核对原件与标记…</p>;
  const widest = Math.max(...ready.map((s) => s.image.width / s.density));
  return (
    <div
      className="pc-strips"
      style={{
        gridTemplateColumns: `minmax(70px, 1fr) minmax(${Math.ceil(widest) + 10}px, 5fr)`,
      }}
    >
      {ready.map(({ mark: m, image }) => {
        const title =
          m.source.filename +
          " · v" +
          m.source.sequence +
          " · 第 " +
          m.area.page +
          " 页";
        return (
          <button
            key={firstId(m)}
            className="pc-strip"
            type="button"
            aria-label={`查看原页 ${m.badge} · ${title}`}
            title={
              title +
              " · " +
              m.source.source_sha256.slice(0, 12) +
              " · " +
              m.entries.map((e) => e.material.question).join(" / ")
            }
            onClick={() => open(firstId(m))}
          >
            <span className="pc-tag">
              <b>
                {m.badge}
                <ArrowUpRight size={13} />
              </b>
              <span>第 {m.area.page} 页</span>
              <small>
                v{m.source.sequence} · {m.source.source_sha256.slice(0, 6)}
              </small>
            </span>
            <span
              className="pc-slice"
              ref={(el) => {
                if (el && image.parentNode !== el) el.replaceChildren(image);
              }}
            />
          </button>
        );
      })}
    </div>
  );
}

function Picker({
  marks,
  selected,
  change,
}: {
  marks: MarkedPage[];
  selected: string[];
  change: (x: Display) => void;
}) {
  const [ids, choose] = useState(selected);
  return (
    <div className="pc-picker">
      <div>
        <b>选择 2 至 {compareLimit} 处原文</b>
        <button
          type="button"
          disabled={ids.length < 2}
          onClick={() => change({ mode: "compare", ids })}
        >
          对照 {ids.length} 处
        </button>
      </div>
      {marks.map((m) => {
        const id = firstId(m),
          checked = ids.includes(id);
        return (
          <label key={id}>
            <input
              type="checkbox"
              checked={checked}
              disabled={!checked && ids.length >= compareLimit}
              onChange={() =>
                choose(checked ? ids.filter((k) => k !== id) : [...ids, id])
              }
            />
            <span>
              <b>
                {m.badge} · {m.source.filename} · v{m.source.sequence} · 第{" "}
                {m.area.page} 页
              </b>
              {m.entries.map((e) => (
                <span key={e.id}>{e.material.question}</span>
              ))}
            </span>
          </label>
        );
      })}
    </div>
  );
}

export function ComparePages({
  marks,
  view,
  open,
  revision,
  change,
  save,
  saved = [],
  locked,
}: Actions & {
  view: Exclude<Display, { mode: "page" }>;
  change: (x: Display) => void;
  revision: string;
  save?: (ids: string[]) => void;
  saved?: string[];
  locked?: boolean;
}) {
  const area = useRef<HTMLDivElement>(null);
  const [width, resize] = useState(0);
  useEffect(() => {
    const element = area.current;
    if (!element) return;
    element.focus({ preventScroll: true });
    if (window.matchMedia?.("(max-width: 760px)").matches)
      element.scrollIntoView({ block: "start" });
    let pending: number | undefined;
    let initial = true;
    const watch = new ResizeObserver(([e]) => {
      // Same page scale as the single-page view, including its two gutters.
      const w = Math.max(440, Math.floor(e.contentRect.width - 36));
      if (initial) {
        initial = false;
        resize(w);
        return;
      }
      window.clearTimeout(pending);
      pending = window.setTimeout(() => resize(w), 175);
    });
    watch.observe(element);
    return () => {
      watch.disconnect();
      window.clearTimeout(pending);
    };
  }, []);
  const visible = useMemo(
    () => marks.filter((m) => view.ids.includes(firstId(m))),
    [marks, view.ids],
  );
  const ok =
    view.mode === "compare" &&
    visible.length === view.ids.length &&
    visible.length > 0;
  const check = useMemo(
    () => ({ visible, width, revision, view }),
    [visible, width, revision, view],
  );
  const [painted, confirm] = useState<typeof check>();
  const verified = useCallback(() => confirm(check), [check]);
  const eligible =
    ok &&
    visible.length >= 2 &&
    !!save &&
    (marks.length > compareLimit || !!saved.length);
  const pinned =
    visible.length === saved.length &&
    visible.every((m) => saved.includes(firstId(m)));
  const active = visible.reduce((a, b) => a + b.entries.length, 0);
  const multiple = new Set(visible.map((m) => m.source.version_id)).size > 1;
  const leave = () => change({ mode: "page" });
  return (
    <section
      className="pv-filepane pc-view"
      aria-label="对照已收录的原文"
      ref={area}
      tabIndex={-1}
    >
      <header className="pc-top">
        <button type="button" onClick={leave}>
          <ChevronLeft size={16} />
          返回原页
        </button>
        <strong>原页对照</strong>
        {ok && (
          <span>
            {visible.length} 处
            {active > visible.length ? ` · ${active} 条标记` : ""} ·{" "}
            {multiple ? "不同原件或版本" : visible[0].source.filename}
          </span>
        )}
        {ok && <small>仅显示选区。点选区回原页核对表头和条件。</small>}
        {eligible && (
          <button
            type="button"
            className="pc-save"
            disabled={locked || painted !== check}
            title="在这个议题中保留一组快捷对照，不改变个人判断及重开位置"
            onClick={() => {
              if (!save || painted !== check) return;
              if (
                !pinned &&
                saved.length &&
                !window.confirm("替换之前保留的对照？原页标记和判断不会改变。")
              )
                return;
              save(pinned ? [] : visible.map(firstId));
            }}
          >
            {pinned ? <PinOff size={15} /> : <Pin size={15} />}
            {pinned ? "取消固定" : saved.length ? "改为这组" : "固定这组"}
          </button>
        )}
        {ok && marks.length > compareLimit && (
          <button
            type="button"
            onClick={() => change({ mode: "choose", ids: view.ids })}
          >
            <ListChecks size={15} />
            重新选择
          </button>
        )}
      </header>
      <div className="pc-body">
        {ok ? (
          width > 0 && (
            <Originals
              key={revision + "/" + width + "/" + view.ids.join(",")}
              marks={visible}
              verified={eligible ? verified : undefined}
              width={width}
              open={open}
            />
          )
        ) : (
          <Picker
            key={revision}
            marks={marks}
            selected={visible.map(firstId)}
            change={change}
          />
        )}
      </div>
    </section>
  );
}
