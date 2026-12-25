import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  FileSearch,
  Search,
  X,
} from "lucide-react";
import { OriginalPage } from "./quote";
import {
  explain,
  findText,
  openText,
  type Brief,
  type TextHit,
  type SearchRequest,
} from "./service";
import "./find.css";

type Props = { b: Brief; close: () => void };

// Match the list-only breakpoint in find.css. A hidden preview has no
// viewport in which to place the first highlight. Do not fetch it early.
const narrow = "(max-width: 800px)";
function watchWidth(onChange: () => void) {
  const media = window.matchMedia(narrow);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}
const listOnly = () => window.matchMedia(narrow).matches;

function fileLetter(b: Brief, version: string) {
  return String.fromCharCode(65 + b.request.version_ids.indexOf(version));
}

function Finding({
  b,
  scope,
  item,
}: {
  b: Brief;
  scope: SearchRequest;
  item: TextHit;
}) {
  const [center, setCenter] = useState<number>();
  const [paper, setPaper] = useState(false);
  const doc = b.documents.find(
    (d) => d.source.version_id === item.location.version_id,
  );
  const detail = useQuery({
    queryKey: ["reader", b.kb_id, b.id, "locate", scope, item.location, center],
    queryFn: ({ signal }) => openText(b, scope, item, center, signal),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  if (!doc) return <p role="alert">无法核对这份资料。</p>;
  return (
    <OriginalPage
      doc={doc}
      excerpts={[]}
      query={detail}
      verified={!!detail.data}
      center={center}
      setCenter={setCenter}
      pageView={paper}
      setPageView={setPaper}
      index={item.source}
      quote={detail.data?.blocks.find((x) => x.selected)?.text}
      hit={item}
    />
  );
}

function Hit({
  item,
  b,
  on,
  open,
}: {
  item: TextHit;
  b: Brief;
  on: boolean;
  open: () => void;
}) {
  const l = item.location;
  const s = b.documents.find(
    (doc) => doc.source.version_id === l.version_id,
  )?.source;
  return (
    <button
      className="rd-find-hit"
      type="button"
      onClick={open}
      aria-pressed={on}
    >
      <span className="rd-found-loc">
        <b>{fileLetter(b, l.version_id)}</b>
        <span title={s?.label}>
          {item.source.location}
          {item.source.section ? " · " + item.source.section : ""}
        </span>
        <span className="rd-found-type" data-shown={item.excerpted}>
          {item.excerpted
            ? "已摘录"
            : item.label?.startsWith("X")
              ? "本轮已排除"
              : item.label
                ? "相关原段"
                : "其他位置"}
          {item.label && " " + item.label}
        </span>
      </span>
      <span className="rd-found-sentence">
        {l.start > Array.from(item.before).length ? "…" : ""}
        {item.before}
        <mark>{item.match}</mark>
        {l.end - l.start > Array.from(item.match).length ? "…" : ""}
        {item.after}
        {item.more ? "…" : ""}
      </span>
    </button>
  );
}

export function FindInReading({ b, close }: Props) {
  const panel = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const hits = useRef<HTMLDivElement>(null);
  const initial = useRef(document.activeElement);
  const [input, setInput] = useState("");
  const [scope, setScope] = useState<SearchRequest>({
    query: "",
    ignore_spaces: false,
    match_case: false,
    version_id: null,
    not_excerpted: false,
    offset: 0,
  });
  const [index, setIndex] = useState(0);
  const [detail, setDetail] = useState(false);
  const compact = useSyncExternalStore(watchWidth, listOnly);
  useEffect(() => {
    const el = panel.current;
    const prior = initial.current;
    if (!el) return;
    el.showModal();
    field.current?.focus();
    return () => {
      el.close();
      if (prior instanceof HTMLElement && prior.isConnected)
        prior.focus({ preventScroll: true });
    };
  }, []);
  const lookup = useQuery({
    queryKey: ["reader", b.kb_id, b.id, "find", scope],
    queryFn: ({ signal }) => findText(b, scope, signal),
    enabled: !!scope.query,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  const result = lookup.data;
  const item = result?.hits[index];
  const update = (next: Partial<SearchRequest>) => {
    setScope({ ...scope, offset: 0, ...next });
    setIndex(0);
    setDetail(false);
    if (hits.current) hits.current.scrollTop = 0;
  };
  const mobile = detail && !!item;
  const active = scope.query.length > 0 && input.trim() === scope.query;
  const suggestions = Array.from(
    new Set([b.focus.topic, ...b.focus.terms, ...b.focus.aspects]),
  )
    .filter((t) => t && t.length <= 48)
    .slice(0, 4);
  const multiple = b.documents.length > 1;
  return (
    <dialog
      className="rd-dialog rd-find-modal"
      ref={panel}
      aria-label="查找原文"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === panel.current) close();
      }}
    >
      <div className="rd-find" data-detail={mobile}>
        <header className="rd-verify-head">
          <div>
            <FileSearch size={18} />
            <strong>查找原文</strong>
            <span className="rd-find-question" title={b.request.question}>
              {b.request.question}
            </span>
          </div>
          <button
            type="button"
            className="rd-icon"
            aria-label="关闭查找"
            onClick={close}
          >
            <X size={18} />
          </button>
        </header>
        <form
          className="rd-find-controls"
          onSubmit={(e) => {
            e.preventDefault();
            if (input.trim()) update({ query: input.trim() });
          }}
        >
          <div className="rd-find-bar">
            <label>
              <Search size={17} aria-hidden="true" />
              <input
                ref={field}
                type="search"
                aria-label="原文关键词"
                placeholder="输入原文中的词或短句"
                maxLength={96}
                autoComplete="off"
                value={input}
                onChange={(e) => {
                  setInput(e.currentTarget.value);
                  if (scope.query) update({ query: "" });
                }}
              />
            </label>
            <button type="submit" disabled={!input.trim()}>
              查找
            </button>
          </div>
          <select
            disabled={!multiple}
            aria-label="查找文件范围"
            value={scope.version_id ?? ""}
            onChange={(e) => update({ version_id: e.target.value || null })}
          >
            {multiple && (
              <option value="">本轮全部 {b.documents.length} 份资料</option>
            )}
            {b.documents.map(({ source: s }) => (
              <option key={s.version_id} value={multiple ? s.version_id : ""}>
                {fileLetter(b, s.version_id)} · {s.label}
              </option>
            ))}
          </select>
          <div className="rd-find-toggles">
            <label>
              <input
                type="checkbox"
                checked={scope.match_case}
                onChange={(e) => update({ match_case: e.target.checked })}
              />
              区分英文大小写
            </label>
            <label>
              <input
                type="checkbox"
                checked={scope.ignore_spaces}
                onChange={(e) => update({ ignore_spaces: e.target.checked })}
              />
              忽略空白
            </label>
            <label>
              <input
                type="checkbox"
                checked={scope.not_excerpted}
                onChange={(e) => update({ not_excerpted: e.target.checked })}
              />
              只看未摘录
            </label>
          </div>
        </form>
        {!active || lookup.isPending || lookup.isError || !result || !item ? (
          <div className="rd-find-info" role="status">
            <FileSearch size={30} />
            {!active ? (
              <>
                <h2>在本轮的 {b.documents.length} 份资料里查找</h2>
                <p>
                  逐段查找原词，也能查表格中的可读单元格。不会调用模型、新增对话或修改答案。
                </p>
                {suggestions.length > 0 && (
                  <div>
                    {suggestions.map((q) => (
                      <button
                        key={q}
                        type="button"
                        className="rd-small"
                        onClick={() => {
                          setInput(q);
                          update({ query: q });
                        }}
                      >
                        {q}
                        <ArrowUpRight size={12} />
                      </button>
                    ))}
                  </div>
                )}
              </>
            ) : lookup.isPending ? (
              <h2>正在核对原文…</h2>
            ) : lookup.isError ? (
              <p role="alert">
                {explain(lookup.error)}
                <button
                  className="rd-small"
                  type="button"
                  onClick={() => void lookup.refetch()}
                >
                  重新查找
                </button>
              </p>
            ) : (
              <>
                <h2>
                  {result?.matched ? "匹配位置都已摘录" : "可读文字中没有匹配"}
                </h2>
                <p>
                  检查了 {result?.blocks} 个可读位置。
                  {result?.matched
                    ? "取消「只看未摘录」可查看已展示的段落。"
                    : "可尝试更短的词或忽略空白，分属不同段落的文字不会拼接。"}
                  {!!result?.gaps &&
                    "另有 " + result.gaps + " 项内容未能解析。"}
                </p>
              </>
            )}
          </div>
        ) : (
          <div className="rd-find-body">
            <section className="rd-find-list" aria-label="匹配位置">
              <div className="rd-find-count" role="status">
                <strong>{result.total} 个位置</strong>
                <span>
                  {result.matched} 个匹配 · {result.excerpted} 已摘录
                </span>
              </div>
              <div className="rd-find-hits" ref={hits} key={scope.offset}>
                {result.hits.map((h, j) => (
                  <Hit
                    key={h.source.label}
                    b={b}
                    item={h}
                    on={index === j}
                    open={() => {
                      setIndex(j);
                      setDetail(true);
                    }}
                  />
                ))}
              </div>
              <footer>
                <div>
                  <span>
                    {scope.offset + 1}–{scope.offset + result.hits.length} /{" "}
                    {result.total}
                  </span>
                  <div>
                    <button
                      type="button"
                      className="rd-icon"
                      aria-label="上一页匹配"
                      disabled={result.previous_offset == null}
                      onClick={() =>
                        update({ offset: result.previous_offset ?? 0 })
                      }
                    >
                      <ChevronLeft size={16} />
                    </button>
                    <button
                      type="button"
                      className="rd-icon"
                      aria-label="下一页匹配"
                      disabled={result.next_offset == null}
                      onClick={() =>
                        update({ offset: result.next_offset ?? 0 })
                      }
                    >
                      <ChevronRight size={16} />
                    </button>
                  </div>
                </div>
                <p>
                  每段或单元格列出首个匹配。查找不会增补答案引用。
                  {result.gaps > 0 && "另有 " + result.gaps + " 项未能解析。"}
                </p>
              </footer>
            </section>
            <section className="rd-find-original" aria-label="查找位置与上下文">
              <div className="rd-find-return">
                <button
                  className="rd-small"
                  type="button"
                  onClick={() => {
                    setDetail(false);
                    requestAnimationFrame(() =>
                      hits.current
                        ?.querySelector<HTMLButtonElement>(
                          "[aria-pressed=true]",
                        )
                        ?.focus(),
                    );
                  }}
                >
                  <ArrowLeft size={14} />
                  匹配列表
                </button>
              </div>
              {(!compact || detail) && (
                <Finding
                  key={item.source.label}
                  b={b}
                  scope={scope}
                  item={item}
                />
              )}
            </section>
          </div>
        )}
      </div>
    </dialog>
  );
}
