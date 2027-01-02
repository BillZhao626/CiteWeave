import { useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as Pointer } from "react";
import {
  Bookmark,
  BookmarkCheck,
  ExternalLink,
  Trash2,
  PanelsTopLeft,
  Pin,
} from "lucide-react";
import { PdfPage } from "../pdf-page";
import { useRuntimeCapabilities } from "../readerMode";
import { openPdf } from "../pdf-original";
import { PdfAccess, openStudy } from "../pdf-session";
import { updateLabel } from "./review-state";
import { containsDetail } from "../pdf-ink";
import {
  boundsOf,
  unscale,
  validateSource,
  type Source,
  type Area,
  type Bounds,
} from "./pdf-area-data";
import type { Topic, Change } from "./research-data";
import type { Review } from "./reading-math";
import "./pdf-frame.css";

import { SavedLocations, SavedPages } from "./saved-locations";
import { StudyNote } from "./study-note";
import { fileUrl, selections, retiredLabels } from "./pdf-strips";
import { ComparePages, startComparison, type Display } from "./pdf-compare";

function Mark({ box }: { box: Bounds }) {
  const { left, top, right, bottom } = unscale(box);
  return (
    <div
      className="pv-mark"
      style={{
        left: left * 100 + "%",
        top: top * 100 + "%",
        width: (right - left) * 100 + "%",
        height: (bottom - top) * 100 + "%",
      }}
    />
  );
}

export type Editor = {
  area?: Area;
  select: (v?: Bounds) => void;
  locked: boolean;
  active: boolean;
  fail: (msg: string) => void;
};
type Point = { x: number; y: number };

export function Overlay({ area, select, locked, active, fail }: Editor) {
  const origin = useRef<(Point & { pointer: number }) | null>(null);
  const [draft, paint] = useState<Bounds>();
  function position(e: Pointer<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left) / rect.width,
      y: (e.clientY - rect.top) / rect.height,
    };
  }
  function extent(e: Pointer<HTMLDivElement>) {
    const a = origin.current;
    if (!a || a.pointer !== e.pointerId) return;
    const { x, y } = position(e);
    return boundsOf(a.x, a.y, x, y);
  }
  function reset() {
    origin.current = null;
    paint(undefined);
  }
  function finish(node: HTMLElement, box: Bounds) {
    if (locked) return;
    const paper = node
      .closest(".pdf-page, .pv-result-space")
      ?.querySelector("canvas");
    const ctx = paper?.getContext("2d");
    if (
      box.right - box.left < 50 ||
      box.bottom - box.top < 50 ||
      !paper ||
      !ctx ||
      !containsDetail(
        paper.width,
        paper.height,
        [unscale(box)],
        (x, y, w, h) => ctx.getImageData(x, y, w, h).data,
      )
    ) {
      select();
      fail("这处太小或没有可辨认的内容。请连同上方条件重新框选。");
      return;
    }
    select(box);
  }
  return (
    <>
      <div
        className="pv-layer"
        data-active={active && !locked}
        aria-hidden="true"
        onPointerDown={(e) => {
          if (!active || locked || !e.isPrimary || e.button !== 0) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          origin.current = { ...position(e), pointer: e.pointerId };
        }}
        onPointerMove={(e) => {
          const next = extent(e);
          if (next) paint(next);
        }}
        onPointerCancel={reset}
        onLostPointerCapture={reset}
        onPointerUp={(e) => {
          const next = extent(e);
          reset();
          if (next && active) finish(e.currentTarget, next);
        }}
      >
        {draft ? <Mark box={draft} /> : area ? <Mark box={area} /> : null}
      </div>
      {active && !locked && (
        <button
          className="pv-whole"
          type="button"
          onClick={(e) => finish(e.currentTarget, boundsOf(0, 0, 1, 1))}
        >
          选整页
        </button>
      )}
    </>
  );
}

export function PageFrame({
  source,
  page,
  go,
  queuedPage,
  editor,
  pin,
  fitMark,
  landing,
  pointer,
  returnTo,
}: {
  returnTo?: React.Ref<() => void>;
  pointer?: { page: number; y: number };
  landing?: number;
  source: Source;
  page: number;
  go: (n: number) => void;
  queuedPage?: number;
  editor?: Editor;
  pin?: Area;
  fitMark?: boolean;
}) {
  const ranges = useMemo(
    () => (pin ? [{ page_index: pin.page - 1, ...unscale(pin) }] : []),
    [pin],
  );
  return (
    <section
      className="pv-paper"
      data-framed={fitMark || undefined}
      aria-label="查看原页"
    >
      <PdfPage
        identity={source.version_id}
        contentUrl={fileUrl(source)}
        expectedHash={source.source_sha256}
        ranges={ranges}
        review={{
          page,
          returnTo,
          total: validateSource(source),
          pointer: pin ? undefined : pointer,
          landing: pin ? undefined : landing,
          zoomArea: fitMark && pin?.page === page ? pin : undefined,
          go,
          queuedPage,
          layer: editor && <Overlay key={page} {...editor} />,
        }}
      />
    </section>
  );
}
export function FileLink({
  source: s,
  children,
}: {
  source: Source;
  children?: React.ReactNode;
}) {
  return (
    <div className="pv-file">
      {children}
      <span title={s.filename}>{s.filename}</span>
      <small title={"SHA-256  " + s.source_sha256}>
        v{s.sequence} · {s.source_sha256.slice(0, 8)}
      </small>
      <a href={fileUrl(s)} target="_blank" rel="noopener noreferrer">
        原件 <ExternalLink size={12} />
      </a>
    </div>
  );
}

function ReturnTo({
  source,
  pin,
  fitMark,
  returnTo,
}: {
  source: Source;
  pin: Area;
  fitMark: boolean;
  returnTo: React.Ref<() => void>;
}) {
  const [page, go] = useState(pin.page);
  return (
    <PageFrame
      source={source}
      pin={pin}
      page={page}
      go={go}
      fitMark={fitMark}
      returnTo={returnTo}
    />
  );
}

function RegionLocation({ area }: { area: Area }) {
  return (
    <span className="pc-location" aria-hidden="true">
      <span
        style={{
          left: area.left / 100 + "%",
          top: area.top / 100 + "%",
          width: (area.right - area.left) / 100 + "%",
          height: (area.bottom - area.top) / 100 + "%",
        }}
      />
    </span>
  );
}

export function PageStudy({
  topic,
  mutate,
  locked,
  children,
}: {
  topic: Topic;
  mutate: (cmd: Change) => void;
  locked: boolean;
  children:
    | React.ReactNode
    | ((review?: Review, pagesAtSave?: React.ReactNode) => React.ReactNode);
}) {
  const [pos, show] = useState(topic.marker.pin_id);
  const returnTo = useRef<() => void>(null);
  const activeLink = useRef<HTMLButtonElement>(null);
  const back = useRef<HTMLButtonElement>(null);
  const features = useRuntimeCapabilities();
  const marks = useMemo(
    () => selections(topic.entries, topic.page_navigation),
    [topic.entries, topic.page_navigation],
  );
  const shared =
    // Two questions can refer to the same rectangle. It is still a
    // separate navigation even when the comparison paints one strip.
    topic.entries.length > 1 &&
    marks.length > 0 &&
    marks.every((m) => m.source.version_id === marks[0].source.version_id)
      ? marks[0].source.version_id
      : undefined;
  const session = useMemo(
    () => (shared ? openStudy(shared) : undefined),
    [shared],
  );
  useEffect(() => session?.release, [session]);
  const [view, change] = useState<
    Display & {
      origin?: { label: string; revision: string };
    }
  >({ mode: "page" });
  const trigger = useRef<HTMLButtonElement>(null);
  const origin =
    view.origin?.revision === topic.revision_id ? view.origin : undefined;
  const single = view.mode === "page";
  const entry =
    topic.entries.find((e) => e.id === pos) ??
    topic.entries.find((e) => e.id === topic.marker.pin_id)!;

  function open(id: string, button?: HTMLButtonElement, label = "回到算式") {
    // The same pin can still be showing a different page or scroll position.
    // Only an explicit visit should realign it. Keep the mounted PDF and zoom.
    if (single && entry.id === id) returnTo.current?.();
    else show(id);
    trigger.current = button ?? null;
    change({
      mode: "page",
      origin: button ? { label, revision: topic.revision_id } : undefined,
    });
    // The return button participates in layout only on stacked screens.
    requestAnimationFrame(() => {
      const link = back.current;
      if (!link?.getClientRects().length) return;
      link.scrollIntoView({ block: "start" });
      link.focus({ preventScroll: true });
    });
  }

  const g = entry.material.groups[0];
  const here = topic.marker.pin_id === entry.id;
  const guide = topic.page_navigation;
  const gaps = retiredLabels(guide);
  const first = topic.entries[0];
  const common =
    topic.entries.length > 1 &&
    !!shared &&
    topic.entries.every(
      (e) =>
        e.material.reading_id === first.material.reading_id &&
        e.material.question === first.material.question,
    );
  const saved = marks.filter((m) =>
    m.entries.some((e) => guide?.comparison.includes(e.id)),
  );
  const ids = saved.map((m) => m.entries[0].id);
  const keep = (pin_ids: string[]) =>
    mutate({ kind: "page_comparison", pin_ids });
  const resume = () => change({ mode: "compare", ids });

  return (
    <div className="pv-study">
      <aside className="pv-notebook">
        <div className="pv-kicker">
          <Bookmark size={15} /> 已收录的原页 <span>{topic.pins} / 24</span>
          {gaps && (
            <small className="pc-gaps" title="旧编号保留，不代表当前可用的原文">
              {gaps}
            </small>
          )}
        </div>
        {single && topic.entries.length > 1 && (
          <button
            type="button"
            className="pc-open"
            onClick={() => change(startComparison(marks, entry.id))}
          >
            <PanelsTopLeft size={16} /> 对照标记
          </button>
        )}
        {guide?.interrupted && (
          <div className="pc-lost" role="status">
            固定对照中的标记已移除。请重新选择要复查的原文。
            <button
              type="button"
              className="rq-link"
              disabled={locked}
              onClick={() => keep([])}
            >
              知道了
            </button>
          </div>
        )}
        {single && ids.length > 1 && (
          <button type="button" className="pc-open pc-resume" onClick={resume}>
            <Pin size={14} /> 复查 {saved.map((m) => m.badge).join(" · ")}
          </button>
        )}
        {common && (
          <div className="pc-shared">
            <strong>{first.material.question}</strong>
            <small>
              {g.source.filename} · v{g.source.sequence}
              {updateLabel(entry.updates)}
            </small>
          </div>
        )}
        <SavedLocations topic={topic} compact={common}>
          {({ id, material: m, updates }) => {
            const group = m.groups[0];
            const mark = marks.find((x) => x.entries.some((e) => e.id === id))!;
            return (
              <button
                key={id}
                aria-pressed={single && entry.id === id}
                data-comparing={
                  view.mode === "compare" &&
                  view.ids.includes(mark.entries[0].id)
                }
                onClick={(event) =>
                  open(id, event.currentTarget, "回到标记列表")
                }
              >
                {(topic.entries.length > 1 || (guide?.issued ?? 0) > 1) && (
                  <i className="pc-letter">{mark.badge}</i>
                )}
                {common ? (
                  <RegionLocation area={mark.area} />
                ) : (
                  <span>{m.question}</span>
                )}
                <small>
                  {topic.marker.pin_id === id && (
                    <BookmarkCheck aria-label="从这里继续" size={13} />
                  )}
                  <b>第 {group.area!.page} 页</b>
                  {!common && (
                    <>
                      {" "}
                      · {group.source.filename} · v{group.source.sequence}
                      {updateLabel(updates)}
                    </>
                  )}
                  {mark.entries.length > 1 && " · 共用选区"}
                </small>
              </button>
            );
          }}
        </SavedLocations>
        {single && (
          <div className="pv-actions">
            <button
              disabled={locked || here}
              onClick={() =>
                mutate({ kind: "bookmark", pin_id: entry.id, label: g.key })
              }
            >
              {here ? <BookmarkCheck size={15} /> : <Bookmark size={15} />}
              {here ? "重开时回到这里" : "设为重开位置"}
            </button>
            {topic.entries.length > 1 && (
              <button
                disabled={locked}
                onClick={() => {
                  if (
                    window.confirm(
                      "移除第 " +
                        g.area!.page +
                        " 页的这处标记？保留原件和先前的判断。",
                    )
                  )
                    mutate({ kind: "remove", pin_id: entry.id });
                }}
              >
                <Trash2 size={14} /> 移除
              </button>
            )}
          </div>
        )}
        {typeof children === "function"
          ? children(
              features.data?.reading_pdf_arithmetic && guide
                ? { marks, open }
                : undefined,
              features.data?.reading_pdf_pairs && guide && topic.note ? (
                <>
                  <SavedPages
                    topic={topic}
                    marks={marks}
                    activeLink={activeLink}
                    selected={single ? entry.id : undefined}
                    open={open}
                  />
                  {!locked && (
                    <StudyNote
                      key={topic.revision_id}
                      topic={topic}
                      marks={marks}
                    />
                  )}
                </>
              ) : undefined,
            )
          : children}
      </aside>
      <PdfAccess.Provider
        key={shared ?? "separate"}
        value={session?.read ?? openPdf}
      >
        {view.mode === "page" ? (
          <div className="pv-filepane">
            <FileLink source={g.source}>
              <button
                ref={back}
                type="button"
                className="pv-note-back"
                data-origin={origin && true}
                onClick={() => {
                  const link =
                    origin && trigger.current?.isConnected
                      ? trigger.current
                      : activeLink.current;
                  link?.scrollIntoView({ block: "center" });
                  link?.focus({ preventScroll: true });
                }}
              >
                {origin?.label ?? "回到判断"}
              </button>
            </FileLink>
            <ReturnTo
              key={entry.id}
              returnTo={returnTo}
              source={g.source}
              pin={g.area!}
              fitMark={
                !!features.data?.reading_pdf_pairs &&
                !shared &&
                marks.length > 1
              }
            />
            <small>绿色边框是你的选区。请对照图题、表头和脚注核实判断。</small>
          </div>
        ) : (
          <ComparePages
            marks={marks}
            revision={topic.revision_id}
            view={view}
            locked={locked}
            saved={ids}
            save={guide ? keep : undefined}
            change={change}
            open={open}
          />
        )}
      </PdfAccess.Provider>
    </div>
  );
}
