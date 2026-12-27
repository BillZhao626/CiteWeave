import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Columns3, CornerDownRight, LoaderCircle, X } from "lucide-react";
import { explain, sharedTopics, type Brief } from "./service";
import "./topic-picker.css";

type TopicProps = {
  b: Brief;
  choose: (question: string) => void;
  drafting: boolean;
};

export function TopicButton(props: TopicProps) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="rd-topic-action"
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        <Columns3 size={14} /> 找共同议题
      </button>
      {open && <TopicPicker {...props} close={() => setOpen(false)} />}
    </>
  );
}

function TopicPicker({
  b,
  choose,
  close,
  drafting,
}: TopicProps & { close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const box = ref.current!;
    box.showModal();
    return () => box.close();
  }, []);
  const query = useQuery({
    queryKey: ["reading-proposal-topics", b.kb_id, b.id],
    queryFn: ({ signal }) => sharedTopics(b, signal),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const select = (q: string) => {
    if (drafting || !ref.current?.open) return;
    ref.current.close();
    close();
    choose(q);
  };
  const message =
    query.error instanceof Error && query.error.message === "reading_stale_head"
      ? "已有更新的回答。请先回到最新一轮。"
      : explain(query.error);
  return (
    <dialog
      ref={ref}
      className="rd-pick rd-topics"
      aria-label="共同议题"
      onCancel={(ev) => {
        ev.preventDefault();
        close();
      }}
    >
      <div>
        <header className="rd-section-head">
          <h2>
            <Columns3 size={20} /> 共同议题
          </h2>
          <button
            type="button"
            aria-label="关闭共同议题"
            className="rd-icon"
            onClick={close}
          >
            <X size={18} />
          </button>
        </header>
        <p>
          按同一条建议里的条件查找，至少两份提案有匹配。
          {drafting
            ? "保留当前草稿，清空后可填入追问。"
            : "点击议题填入追问，确认后再发送。"}
        </p>
        {query.isPending ? (
          <p role="status">
            <LoaderCircle size={16} className="rd-spin" /> 正在核对署名与提案…
          </p>
        ) : query.isError ? (
          <p role="alert">{message}</p>
        ) : !query.data.length ? (
          <p role="status">
            没有找到可直接并列的搜索条件。仍可用「查找原文」分别核对。
          </p>
        ) : (
          <>
            <div
              className="rd-topic-table"
              tabIndex={0}
              role="region"
              aria-label="各方提案中的匹配位置"
            >
              <table aria-label="议题与署名方">
                <thead>
                  <tr>
                    <th scope="col">议题</th>
                    {b.documents.map(({ source: s }, i) => (
                      <th key={s.version_id} scope="col">
                        <span className="rd-topic-author">
                          {String.fromCharCode(65 + i)}
                        </span>{" "}
                        {s.publisher}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {query.data.map((row) => (
                    <tr key={row.question}>
                      <th scope="row">
                        <button
                          type="button"
                          aria-label={"填入追问 · " + row.terms.join(" ")}
                          title={row.question}
                          onClick={() => select(row.question)}
                          disabled={drafting}
                        >
                          <CornerDownRight size={14} />
                          {row.terms.join(" · ")}
                        </button>
                      </th>
                      {row.counts.map((count, i) => (
                        <td key={b.documents[i].source.version_id}>
                          {count ? (
                            <span>{count} 处</span>
                          ) : (
                            <span className="rd-topic-missing">未定位</span>
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="rd-topic-caption">
              按原文位置计数，重复表述可能多次出现。未定位不代表反对。提案是否获采纳，需另查会议记录。
            </p>
          </>
        )}
      </div>
    </dialog>
  );
}
