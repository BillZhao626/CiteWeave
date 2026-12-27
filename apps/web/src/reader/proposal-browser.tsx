import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  ListTree,
  X,
} from "lucide-react";
import { OriginalPage } from "./quote";
import { explain, type Result, type Brief, type Source } from "./service";
import {
  proposalPage,
  proposalUse,
  proposalCounts,
  openProposal,
  type ProposalLine,
} from "./proposal-sources";
import { useListOnly } from "./use-list-only";
import "./find.css";
import "./proposal-browser.css";

const lookup = {
  retry: false,
  gcTime: 0,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
} as const;

function Context({
  b,
  doc,
  line,
}: {
  b: Brief;
  doc: Source;
  line: ProposalLine;
}) {
  const [center, setCenter] = useState<number>();
  const [paper, setPaper] = useState(false);
  const detail = useQuery({
    queryKey: ["reader", b.kb_id, b.id, "proposal", line.source, center],
    queryFn: ({ signal }) => openProposal(b, line, center, signal),
    ...lookup,
  });
  return (
    <OriginalPage
      doc={doc}
      index={line.source}
      excerpts={[]}
      query={detail}
      verified={!!detail.data && !detail.isError}
      center={center}
      setCenter={setCenter}
      pageView={paper}
      setPageView={setPaper}
      quote={detail.data?.blocks.find((r) => r.selected)?.text}
      lookup
    />
  );
}

function Positions({ result, close }: { result: Result; close: () => void }) {
  const b = result.reading;
  const panel = useRef<HTMLDialogElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const [version, setVersion] = useState(
    () =>
      (
        b.documents.find((d) => d.source.matched > d.points.length) ??
        b.documents.find((d) => d.source.matched > 0) ??
        b.documents[0]
      ).source.version_id,
  );
  const doc =
    b.documents.find((d) => d.source.version_id === version) ?? b.documents[0];
  const [offset, setOffset] = useState(0);
  const [selected, select] = useState<number>();
  const [detail, setDetail] = useState(false);
  const compact = useListOnly();
  const source = doc.source;
  const totals = proposalCounts(b, doc);
  const page = useQuery({
    queryKey: ["reader", b.kb_id, b.id, "proposals", source.version_id, offset],
    queryFn: ({ signal }) => proposalPage(result, doc, offset, signal),
    ...lookup,
  });
  const data = page.isError ? undefined : page.data;
  const item =
    selected === undefined
      ? data?.groups[0]?.lines[0]
      : data?.groups
          .flatMap((group) => group.lines)
          .find((row) => row.source.ordinal === selected);
  useEffect(() => {
    const node = panel.current!;
    const previous = document.activeElement;
    node.showModal();
    node
      .querySelector<HTMLButtonElement>(".rd-issuer[aria-pressed=true]")
      ?.focus({ preventScroll: true });
    return () => {
      node.close();
      if (previous instanceof HTMLElement && previous.isConnected)
        previous.focus({ preventScroll: true });
    };
  }, []);
  const navigate = (d: Source, next = 0) => {
    setVersion(d.source.version_id);
    setOffset(next);
    select(undefined);
    setDetail(false);
    if (pane.current) pane.current.scrollTop = 0;
  };
  const back = () => {
    setDetail(false);
    requestAnimationFrame(() =>
      pane.current
        ?.querySelector<HTMLButtonElement>("[aria-pressed=true]")
        ?.focus(),
    );
  };
  return (
    <dialog
      className="rd-dialog rd-find-modal rd-proposals"
      ref={panel}
      aria-label="本题提案原文"
      onCancel={(e) => {
        e.preventDefault();
        if (compact && detail) back();
        else close();
      }}
      onClick={(e) => {
        if (e.target === panel.current) close();
      }}
    >
      <div className="rd-find" data-detail={!!item && detail}>
        <header className="rd-verify-head">
          <div>
            <ListTree size={18} />
            <strong>本题提案原文</strong>
            <span className="rd-find-question" title={b.request.question}>
              {b.request.question}
            </span>
          </div>
          <button
            type="button"
            className="rd-icon"
            aria-label="关闭提案原文"
            onClick={close}
          >
            <X size={18} />
          </button>
        </header>
        <div className="rd-find-controls rd-issuers">
          <nav aria-label="选择署名材料">
            {b.documents.map((d) => {
              const s = d.source;
              const letter = String.fromCharCode(
                65 + b.request.version_ids.indexOf(s.version_id),
              );
              return (
                <button
                  className="rd-issuer"
                  key={s.version_id}
                  type="button"
                  title={s.filename}
                  aria-pressed={doc === d}
                  onClick={() => navigate(d)}
                >
                  <span>
                    {letter} · {s.label}
                  </span>
                  <b>{s.matched} 处</b>
                </button>
              );
            })}
          </nav>
          <p>
            按原文顺序列出同一条建议及其条件中同时匹配
            <b>{b.focus.facets?.map((f) => f.name).join("、")}</b>的位置。
            {source.gaps > 0 && "这份材料另有 " + source.gaps + " 块未能解析。"}
          </p>
        </div>
        <div className="rd-find-body">
          <section className="rd-find-list" aria-label="提案及从属条件">
            <div className="rd-find-count" aria-live="polite">
              <strong>{source.matched} 处</strong>
              <span>
                短答引用 {totals.answer} · 已摘录 {totals.excerpt} · 补充{" "}
                {totals.more}
              </span>
            </div>
            <div className="rd-find-hits" ref={pane} aria-busy={page.isPending}>
              {page.isPending && <p role="status">正在核对署名和原段…</p>}
              {page.isError && (
                <p role="alert">无法读取本题提案。{explain(page.error)}</p>
              )}
              {data && !data.total && (
                <p className="rd-no-proposal">
                  {doc.points.some((p) => p.proposal_heading)
                    ? "建议正文未直接出现所查主题。短答另列了小节标题与该节下的建议，可返回核对。"
                    : "在这份材料中未定位到同时满足条件的明确建议。观察记录不计入建议。"}
                </p>
              )}
              {data?.groups.map((group) => (
                <article
                  className="rd-proposal"
                  key={group.lines[0].source.label}
                >
                  {group.lines.map((line, j) => {
                    const ref = line.source;
                    return (
                      <button
                        key={ref.ordinal}
                        data-position={ref.label}
                        type="button"
                        aria-pressed={item === line}
                        className="rd-find-hit"
                        onClick={() => {
                          select(ref.ordinal);
                          setDetail(true);
                          if (compact)
                            requestAnimationFrame(() =>
                              panel.current
                                ?.querySelector<HTMLButtonElement>(
                                  ".rd-find-return button",
                                )
                                ?.focus(),
                            );
                        }}
                      >
                        <span className="rd-found-loc">
                          <span>
                            {j ? "条件 " + j : "建议"} ·{" "}
                            {ref.location.replace(/^正文 /, "")}
                          </span>
                          <span
                            className="rd-found-type"
                            data-shown={!!line.label}
                          >
                            {proposalUse(b, line)}
                            {line.label && " " + line.label}
                          </span>
                        </span>
                        {!j && !!ref.section && (
                          <span className="rd-position-section">
                            {ref.section}
                          </span>
                        )}
                        {!j && group.aid && (
                          <span className="rd-aid">
                            <b>本机译注</b>
                            <span>{group.aid.text}</span>
                          </span>
                        )}
                        <span className="rd-found-sentence">{line.text}</span>
                        {!j && group.repeated_from && (
                          <span className="rd-duplicate">
                            同文另见 {group.repeated_from}
                          </span>
                        )}
                        {!j && group.marker && (
                          <span
                            className="rd-duplicate"
                            title={group.marker.template}
                          >
                            Word 自动编号
                          </span>
                        )}
                      </button>
                    );
                  })}
                </article>
              ))}
            </div>
            <footer>
              {data && data.total > 0 && (
                <div>
                  <span>
                    {offset + 1}–{offset + data.groups.length} / {data.total} 处
                  </span>
                  {(data.previous_offset != null ||
                    data.next_offset != null) && (
                    <div>
                      <button
                        type="button"
                        className="rd-icon"
                        aria-label="上一页提案"
                        disabled={data.previous_offset == null}
                        onClick={() => navigate(doc, data.previous_offset ?? 0)}
                      >
                        <ChevronLeft size={16} />
                      </button>
                      <button
                        type="button"
                        className="rd-icon"
                        aria-label="下一页提案"
                        disabled={data.next_offset == null}
                        onClick={() => navigate(doc, data.next_offset ?? 0)}
                      >
                        <ChevronRight size={16} />
                      </button>
                    </div>
                  )}
                </div>
              )}
              <p>
                {data?.groups.some((g) => g.aid) &&
                  "译注来自本机模型，请核对原文。"}
                重复位置分别列出。补充原文未用于本轮回答，提案不代表会议结论。
              </p>
            </footer>
          </section>
          <section className="rd-find-original" aria-label="提案原文与上下文">
            <div className="rd-find-return">
              <button type="button" className="rd-small" onClick={back}>
                <ArrowLeft size={14} /> 提案列表
              </button>
            </div>
            {item && (!compact || detail) ? (
              <Context key={item.source.label} b={b} doc={doc} line={item} />
            ) : (
              <div className="rd-prompt-position">
                <BookOpen size={24} />
                选择一处建议或条件核对前后文
              </div>
            )}
          </section>
        </div>
      </div>
    </dialog>
  );
}

export function ProposalBrowser({ result }: { result: Result }) {
  const { reading: b } = result;
  const [open, setOpen] = useState(false);
  const all = b.documents.reduce((n, d) => n + d.source.matched, 0);
  const extra = b.documents.reduce((n, d) => n + proposalCounts(b, d).more, 0);
  if (!all) return null;
  return (
    <>
      <button
        type="button"
        className="rd-proposal-open"
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        <ListTree size={16} />{" "}
        {b.documents.some((d) => d.points.some((p) => p.proposal_heading))
          ? `查看 ${all} 处正文命中`
          : `查看 ${all} 处提案原文`}{" "}
        {extra > 0 && <span>含 {extra} 处未引用</span>}
        <ChevronRight size={15} />
      </button>
      {open && <Positions result={result} close={() => setOpen(false)} />}
    </>
  );
}
