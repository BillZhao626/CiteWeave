import { useLayoutEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, ListTree } from "lucide-react";
import { Words } from "./research-words";
import { researchError } from "./research-data";
import type { Reading } from "./evolution-data";
import { fetchSkim, type SkimRow } from "./skim-data";
import "./section-reader.css";
import "./skim.css";

export type SkimLink = { row: SkimRow; pageSize: number };

export function Skim({
  reading,
  busy,
  open,
  returnTo,
}: {
  reading: Reading;
  busy: boolean;
  open: (start?: SkimLink) => void;
  returnTo?: SkimLink;
}) {
  const list = useRef<HTMLDivElement>(null);
  const marker = useRef<HTMLButtonElement>(null);
  const query = useQuery({
    queryKey: [
      "reader",
      "skim",
      reading.kb_id,
      reading.id,
      reading.request.version_ids[0],
    ],
    queryFn: ({ signal }) => fetchSkim(reading, signal),
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const page = query.isFetching || query.isError ? undefined : query.data;
  useLayoutEffect(() => {
    if (page && marker.current) {
      marker.current.scrollIntoView({ block: "center" });
      marker.current.focus({ preventScroll: true });
    }
  }, [page]);
  if (!page)
    return (
      <div className="sr-status">
        {query.isError ? (
          <>
            <p role="alert">{researchError(query.error)}</p>
            <button className="rq-btn" onClick={() => void query.refetch()}>
              重新核对
            </button>
          </>
        ) : (
          <p role="status">正在核对原段与资料版本…</p>
        )}
      </div>
    );
  const { rows, omitted, sections, paragraphs } = page;
  const stops = rows
    .map((row, index) => ({ row, index }))
    .filter(({ row, index }) => rows[index - 1]?.entry !== row.entry);
  return (
    <section className="sk" aria-label="首尾原文">
      <header>
        <div>
          <strong>
            选读 {rows.length} / {paragraphs} 段正文
          </strong>
          <span>
            {sections > 2
              ? "开头与最后两个小节"
              : sections > 1
                ? "开头与下一小节"
                : "正文开头"}
            各取至多两段，可能包含附录或漏掉条件。
          </span>
          <span>
            表格、图片另查。
            {omitted > 0 && <>另有 {omitted} 段无法完整显示。</>}
          </span>
        </div>
        <button className="rq-btn" disabled={busy} onClick={() => open()}>
          <ListTree size={15} />
          打开目录
        </button>
      </header>
      {stops.length > 1 && (
        <nav className="sk-stops" aria-label="跳到速读中的原段">
          {stops.map(({ row, index }) => {
            const { section, location } = row.pieces[0].ref;
            const title = section || "无标题正文";
            return (
              <button
                type="button"
                key={row.entry}
                title={title + " · " + location}
                onClick={() => {
                  const target = list.current?.children[index];
                  if (target instanceof HTMLElement) {
                    target.scrollIntoView({ block: "start" });
                    target.focus({ preventScroll: true });
                  }
                }}
              >
                <bdi>{title}</bdi>
                <span>{location.replace(/^正文 /u, "")}</span>
              </button>
            );
          })}
        </nav>
      )}
      {!rows.length ? (
        <p role="status">没有适合快速阅读的完整段落。可以从目录逐节查阅。</p>
      ) : (
        <div
          ref={list}
          className="sk-list"
          tabIndex={0}
          aria-label="按原文顺序阅读"
          role="region"
        >
          {rows.map((row) => {
            const ref = row.pieces[0].ref;
            const returning =
              returnTo?.row.pieces[0].ref.ordinal === ref.ordinal;
            return (
              <article
                key={ref.ordinal}
                tabIndex={-1}
                aria-label={ref.location}
                data-resumed={returning || undefined}
              >
                <header>
                  <strong>
                    <bdi>{ref.section || "无标题正文"}</bdi>
                  </strong>
                  <button
                    type="button"
                    ref={returning ? marker : null}
                    disabled={busy}
                    aria-label={"查看上下文 " + ref.location}
                    onClick={() => open({ row, pageSize: page.page_size })}
                  >
                    {ref.location} · 上下文 <ArrowUpRight size={15} />
                  </button>
                </header>
                <p dir="auto">
                  {row.pieces.map((o) => (
                    <Words key={o.ref.ordinal} source={o} />
                  ))}
                </p>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
