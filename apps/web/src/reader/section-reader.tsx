import { useLayoutEffect, useRef, useState } from "react";
import type { SkimLink } from "./skim";
import { inContext } from "./skim-data";
import { useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  BookmarkPlus,
  Check,
  ChevronLeft,
  ChevronRight,
  ListTree,
  ChevronDown,
} from "lucide-react";
import type { Reading } from "./evolution-data";
import { researchError, type Change, type Topic } from "./research-data";
import { Words } from "./research-words";
import { fetchSections, sectionLabel } from "./section-data";
import "./section-reader.css";

type Props = {
  reading: Reading;
  topic?: Topic;
  start?: SkimLink;
  title: string;
  busy: boolean;
  save: (change: Change) => void;
  finish: () => void;
};

export function SectionReader({
  reading,
  topic,
  start,
  title,
  busy,
  save,
  finish,
}: Props) {
  const [cursor, move] = useState<{
    previous: number[];
    offset: number;
    opened: number | null;
  }>({
    previous: [],
    offset: start?.row.offset ?? 0,
    opened: start?.row.entry ?? null,
  });
  const [focus, choose] = useState<string>();
  const { offset, opened, previous } = cursor;
  const selected = useRef<HTMLButtonElement>(null),
    body = useRef<HTMLElement>(null);
  const query = useQuery({
    queryKey: [
      "reader",
      "sections",
      reading.kb_id,
      reading.id,
      reading.request.version_ids[0],
      offset,
      opened,
    ],
    queryFn: ({ signal }) => fetchSections(reading, { opened, offset }, signal),
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const page = query.isError || query.isFetching ? undefined : query.data;
  const entry = page?.entry,
    data = page?.data;
  const part = page?.groups.find((p) => p.group.labels.includes(focus ?? ""));
  const saved = (key: string) =>
    topic?.entries.find(
      (e) =>
        e.material.reading_id === reading.id &&
        e.material.groups.some((g) => g.key === key),
    );
  const confirmed = part && saved(part.group.key)?.focus_label;
  const markedPlace =
    confirmed &&
    part?.rows.find((row) => row[0].ref.label === confirmed)?.[0].ref.location;
  const mark =
    part && !saved(part.group.key)
      ? part.rows.find((row) => row[0].ref.label === focus)?.[0].ref
      : undefined;
  const destination =
    entry && start?.row.entry === entry.index ? start.row : undefined;
  const mismatched =
    !!destination &&
    !inContext(destination, page?.groups.flatMap((g) => g.rows) ?? []);
  const arrival = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (entry && !mismatched) {
      selected.current?.scrollIntoView({ block: "nearest" });
      body.current?.focus({ preventScroll: true });
      arrival.current?.scrollIntoView({ block: "center" });
    }
  }, [entry, mismatched]);
  if (mismatched)
    return (
      <p role="alert" className="sr-status">
        这处原文与速读时的位置不一致，已停止显示。请重新打开资料。
      </p>
    );
  if (!data)
    return (
      <div className="sr-status">
        {query.isError ? (
          <>
            <p role="alert">{researchError(query.error)}</p>
            <button className="rq-btn" onClick={() => void query.refetch()}>
              重新读取
            </button>
          </>
        ) : (
          <p role="status">
            正在核对当前文件的{opened === null ? "正文目录" : "原文位置"}…
          </p>
        )}
      </div>
    );
  if (!data.total)
    return (
      <p className="sr-status">
        当前版本没有可按章节读取的完整正文。表格请在「原表与条件」核对。
      </p>
    );
  const next = offset + data.entries.length;
  function visit(index: number | null, start = offset) {
    choose(undefined);
    move({
      offset: start,
      opened: index,
      previous:
        start < offset
          ? previous.slice(0, -1)
          : start > offset
            ? [...previous, offset]
            : previous,
    });
  }
  const priorOffset = start
    ? Math.max(0, offset - start.pageSize)
    : previous.at(-1);
  function step(n: number) {
    visit(n, n < offset ? priorOffset : n >= next ? next : offset);
  }
  const series = data.entries;
  return (
    <section className="sr" aria-label="按章节浏览" data-open={!!entry}>
      <div className="sr-meta">
        <span>
          <ListTree size={16} />
          {data.paragraphs} 段可收录正文 · 按原文顺序
        </span>
        <small>
          {data.omitted > 0 && <>另有 {data.omitted} 段无法整组显示。</>}
          表格和未能解析的内容不在此列。
        </small>
      </div>
      <div className="sr-grid">
        <nav className="sr-list" aria-label="正文目录">
          {series.map((e) => (
            <button
              ref={e.index === opened ? selected : null}
              aria-current={e.index === opened ? "location" : undefined}
              disabled={busy}
              key={e.index}
              onClick={() => visit(e.index)}
            >
              <span>
                <b dir="auto">{e.heading || "无标题正文"}</b>
                {e.continuation && <em>续</em>}
              </span>
              <small>
                {e.first}
                {e.first !== e.last ? " – " + e.last : ""} · {e.paragraphs} 段
              </small>
              <ChevronRight size={15} />
            </button>
          ))}
          {!!(offset || next < data.total) && (
            <div className="sr-pages">
              <button
                disabled={busy || !offset}
                aria-label="上一批目录"
                onClick={() => visit(null, priorOffset)}
              >
                <ChevronLeft size={15} />
              </button>
              <small>
                {offset + 1} – {next} / {data.total}
              </small>
              <button
                disabled={busy || next >= data.total}
                aria-label="下一批目录"
                onClick={() => visit(null, next)}
              >
                <ChevronRight size={15} />
              </button>
            </div>
          )}
        </nav>
        {entry && (
          <div className="sr-view">
            <div className="sr-place">
              <button
                className="sr-index"
                disabled={busy}
                onClick={() => visit(null)}
              >
                <ListTree size={16} />
                目录
              </button>
              <strong dir="auto">
                {sectionLabel(entry)}
                {entry.continuation ? " · 续" : ""}
              </strong>
              <span>
                {entry.index + 1} / {data.total}
              </span>
              <button
                aria-label="上一部分"
                disabled={busy || entry.index === 0}
                onClick={() => step(entry.index - 1)}
              >
                <ChevronLeft size={16} />
              </button>
              <button
                aria-label="下一部分"
                disabled={busy || entry.index === data.total - 1}
                onClick={() => step(entry.index + 1)}
              >
                <ChevronRight size={16} />
              </button>
            </div>
            <article
              className="sr-text"
              aria-label="章节原文"
              tabIndex={-1}
              ref={body}
            >
              {page.groups.map(({ group, rows }, i) => {
                const stored = saved(group.key);
                const done = !!stored;
                return (
                  <section
                    key={group.key}
                    data-range={part?.group.key === group.key && !!mark}
                    aria-label={"原文组 " + (i + 1)}
                  >
                    {i > 0 && (
                      <small className="sr-break">
                        分组收录 · 与上方原文不合并
                      </small>
                    )}
                    {rows.map((row) => {
                      const head = row[0].ref,
                        cameFrom =
                          head.ordinal === destination?.pieces[0].ref.ordinal,
                        active = mark?.label === head.label,
                        priority = stored?.focus_label === head.label;
                      return (
                        <div
                          className="sr-row"
                          ref={cameFrom ? arrival : undefined}
                          data-arrival={cameFrom || undefined}
                          key={head.label}
                          data-current={active}
                          data-saved={priority || undefined}
                        >
                          <button
                            disabled={busy || done}
                            aria-pressed={active}
                            onClick={() =>
                              choose(active ? undefined : head.label)
                            }
                            aria-label={
                              (done
                                ? stored?.focus_label && !priority
                                  ? "同组已存 "
                                  : "已收录 "
                                : active
                                  ? "取消选中 "
                                  : "选中 ") + head.location
                            }
                          >
                            {done || active ? (
                              <Check size={14} />
                            ) : (
                              <BookmarkPlus size={14} />
                            )}{" "}
                            {head.location}
                            <span>
                              {priority
                                ? "已存重点"
                                : done
                                  ? stored?.focus_label
                                    ? "同组已存"
                                    : "已收录"
                                  : active
                                    ? "已选中"
                                    : "选这段"}
                            </span>
                          </button>
                          <p dir="auto">
                            {row.map((o) => (
                              <Words key={o.ref.label} source={o} />
                            ))}
                          </p>
                        </div>
                      );
                    })}
                  </section>
                );
              })}
              <div className="sr-tail">
                <button
                  disabled={busy || entry.index === data.total - 1}
                  onClick={() => step(entry.index + 1)}
                >
                  {entry.index === data.total - 1 ? (
                    "已到正文末尾"
                  ) : (
                    <>
                      接着读
                      <ChevronDown size={14} />
                    </>
                  )}
                </button>
              </div>
            </article>
            <footer className="sr-footer">
              {part && mark ? (
                <>
                  <div>
                    <strong>重点 · {mark.location}</strong>
                    <small>
                      收录{" "}
                      {part.rows.length > 1
                        ? part.rows[0][0].ref.location +
                          " – " +
                          part.rows[part.rows.length - 1][0].ref.location +
                          " 整组"
                        : mark.location}{" "}
                      原文
                    </small>
                  </div>
                  <button
                    className="rq-primary"
                    disabled={busy || (!topic && !title.trim())}
                    onClick={() =>
                      save({
                        kind: "excerpt",
                        kb_id: part.material.kb_id,
                        reading_id: part.material.reading_id,
                        span: part.span,
                        evidence_digest: part.material.evidence_digest,
                        slots: [part.group.key],
                        focus_label: mark.label,
                        title: topic ? undefined : title.trim(),
                      })
                    }
                  >
                    <BookmarkPlus size={15} />
                    {topic ? "加入议题" : "创建并收录"}
                  </button>
                </>
              ) : (
                <>
                  <span role="status">
                    {markedPlace ? (
                      <>
                        <strong>已收录 · {markedPlace}</strong>
                        重点和同组原文已保存，可以继续读。
                      </>
                    ) : page.groups.every((p) => saved(p.group.key)) ? (
                      "这部分已收录，可以继续读其他章节。"
                    ) : (
                      "点段落旁的标记，收录时保留同组上下文。"
                    )}
                  </span>
                  {topic && (
                    <button className="rq-btn" disabled={busy} onClick={finish}>
                      <BookOpen size={15} />
                      查看议题
                    </button>
                  )}
                </>
              )}
            </footer>
          </div>
        )}
      </div>
    </section>
  );
}
