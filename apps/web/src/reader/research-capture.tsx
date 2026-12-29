import { useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, BookMarked, Check, Plus } from "lucide-react";

import {
  previewExcerpt,
  researchError,
  type Change,
  type Location,
  type SourceRow,
  type Topic,
} from "./research-data";
import { Words } from "./research-words";
import "./research-capture.css";

type Props = {
  topic: Topic;
  pos: Location;
  seen: SourceRow;
  center?: number;
  back: () => void;
  busy: boolean;
  mutate: (action: Change) => void;
};

export function CapturePreview({
  topic,
  pos,
  center,
  seen,
  mutate,
  busy,
  back,
}: Props) {
  const first = useRef<HTMLButtonElement>(null);
  const active = useRef<HTMLParagraphElement>(null);
  const q = useQuery({
    queryKey: [
      "sourceExcerpt",
      topic.topic_id,
      topic.revision_id,
      pos.pin_id,
      pos.label,
      center,
      seen.ordinal,
    ],
    queryFn: ({ signal }) => previewExcerpt(topic, pos, center, seen, signal),
    retry: false,
    refetchOnWindowFocus: false,
    gcTime: 0,
  });
  const pick = q.isError || q.isFetching ? undefined : q.data;
  useEffect(() => {
    first.current?.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    if (pick) active.current?.scrollIntoView({ block: "center" });
  }, [pick]);
  const saved =
    pick &&
    topic.entries.some((e) =>
      e.material.groups.some(
        (g) =>
          g.key === pick.group.key &&
          g.source.version_id === pick.span.version_id,
      ),
    );
  const rows = pick?.rows;
  const file = pick?.group.source;

  return (
    <div
      className="rq-page rc-preview"
      role="region"
      aria-label="确认收录范围"
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          back();
        }
      }}
    >
      <div className="rq-line rc-line">
        <button className="rq-btn" ref={first} onClick={back}>
          <ArrowLeft size={15} />
          继续阅读
        </button>
        <strong>
          <BookMarked size={16} />
          收录到当前议题
        </strong>
        <small aria-live="polite">
          {rows && file && (
            <>
              {rows[0][0].ref.location}
              {rows.length > 1 && " – " + rows[rows.length - 1][0].ref.location}
              {" · " + rows.length + " 段"}
            </>
          )}
        </small>
      </div>
      <div className="rq-paper rc-body">
        {q.isError ? (
          <div role="alert">{researchError(q.error)}</div>
        ) : !pick ? (
          <p role="status">正在核对文件版本与原文范围…</p>
        ) : (
          pick.rows.map((parts) => {
            const lead = parts[0].ref;
            const current = lead.ordinal === seen.ordinal;
            return (
              <p
                key={lead.ordinal}
                ref={current ? active : undefined}
                data-observed={current}
              >
                <small>
                  {lead.location}
                  {current && <b>选中位置</b>}
                </small>
                {parts.map((o) => (
                  <Words key={o.ref.label} source={o} />
                ))}
              </p>
            );
          })
        )}
      </div>
      <footer className="rq-line rc-end">
        <div>
          <strong>
            {file ? (
              <>
                <span title={file.filename}>{file.filename}</span>
                <span>
                  入库版本 {file.sequence} · {file.source_sha256.slice(0, 8)}
                </span>
              </>
            ) : (
              "正在阅读的出处"
            )}
          </strong>
          <small>
            {saved
              ? "这组原文已在当前议题中。"
              : "保留整组原文和选中位置，不改动判断或书签。"}
          </small>
        </div>
        {pick && (
          <button
            className="rq-primary"
            disabled={busy || saved}
            onClick={() =>
              mutate({
                kind: "excerpt",
                reading_id: pick.material.reading_id,
                kb_id: pick.material.kb_id,
                slots: [pick.group.key],
                span: pick.span,
                focus_label: pick.focus,
                evidence_digest: pick.material.evidence_digest,
              })
            }
          >
            {saved ? (
              <>
                <Check size={15} />
                已收录
              </>
            ) : (
              <>
                <Plus size={15} />
                {pick.rows.length === 1
                  ? "收录这一段"
                  : "收录这 " + pick.rows.length + " 段"}
              </>
            )}
          </button>
        )}
      </footer>
    </div>
  );
}
