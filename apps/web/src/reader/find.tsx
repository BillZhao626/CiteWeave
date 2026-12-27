import { useEffect, useRef, useState } from "react";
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
  findOptions,
  openText,
  type Brief,
  type TextHit,
  type SearchRequest,
  type LiteralSearch,
} from "./service";
import { useListOnly } from "./use-list-only";
import "./find.css";

export type FindStart =
  | { version: string; term: string; section?: never }
  | { version?: never; term?: never; section?: true };
type Props = { b: Brief; close: () => void; start: FindStart };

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

export function FindInReading({ b, close, start }: Props) {
  const panel = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const hits = useRef<HTMLDivElement>(null);
  const initial = useRef(document.activeElement);
  const [input, setInput] = useState(start.term ?? "");
  const [mode, setMode] = useState<"term" | "together" | "section">(
    start.section ? "section" : "term",
  );
  const same = mode === "together";
  const section = mode === "section";
  const [scope, setScope] = useState<LiteralSearch>({
    query: start.term ?? "",
    ignore_spaces: false,
    match_case: false,
    version_id: start.version ?? null,
    not_excerpted: !!start.section,
    offset: 0,
  });
  const [index, setIndex] = useState(0);
  const [detail, setDetail] = useState(false);
  const compact = useListOnly();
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
  const params: SearchRequest = section
    ? {
        section_opening: true,
        version_id: scope.version_id,
        offset: scope.offset,
        not_excerpted: scope.not_excerpted,
      }
    : same && scope.version_id
      ? {
          all_facets: true,
          version_id: scope.version_id,
          offset: scope.offset,
          not_excerpted: scope.not_excerpted,
        }
      : scope;
  const lookup = useQuery({
    ...findOptions(b, params),
    enabled: section || same || !!scope.query,
    // The parent already verified the title list. Opening a location always
    // uses a separate, uncached request to check scope, version and source.
    refetchOnMount: !section,
  });
  const result = lookup.data;
  const item = result?.hits[index];
  const update = (
    next: Partial<LiteralSearch>,
    together = same && !("query" in next || "version_id" in next),
  ) => {
    setMode(
      together
        ? "together"
        : section && !("query" in next)
          ? "section"
          : "term",
    );
    setScope({
      ...scope,
      offset: 0,
      ...(section && "query" in next ? { not_excerpted: false } : {}),
      ...next,
    });
    setIndex(0);
    setDetail(false);
    if (hits.current) hits.current.scrollTop = 0;
  };
  const mobile = detail && !!item;
  const active =
    section || same || (scope.query.length > 0 && input.trim() === scope.query);
  const suggestions = Array.from(
    new Set([b.focus.topic, ...b.focus.terms, ...b.focus.aspects]),
  )
    .filter((t) => t && t.length <= 48)
    .slice(0, 4);
  const multiple = b.documents.length > 1;
  const checking = !!start.version && scope.version_id === start.version;
  const terms = checking ? (b.focus.facets ?? []) : [];
  const grouped = terms.length > 1 || (terms[0]?.alternatives.length ?? 0) > 1;
  const current = b.documents.find(
    (d) => d.source.version_id === scope.version_id,
  )?.source;
  return (
    <dialog
      className="rd-dialog rd-find-modal"
      ref={panel}
      aria-label="查找原文"
      onKeyDown={(event) => {
        // Chromium otherwise consumes Escape to clear a nonempty search.
        if (event.key === "Escape" && !event.nativeEvent.isComposing) {
          event.preventDefault();
          close();
        }
      }}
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
                placeholder={
                  same || section
                    ? "输入原词，改为单词查找"
                    : "输入原文中的词或短句"
                }
                maxLength={96}
                autoComplete="off"
                value={input}
                onChange={(e) => {
                  setInput(e.currentTarget.value);
                  if (section || same || scope.query) update({ query: "" });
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
            onChange={(e) => {
              const version_id = e.target.value || null;
              // Never broaden an issuer check automatically on a scope change.
              update(
                start.version ? { version_id, query: "" } : { version_id },
              );
            }}
          >
            {multiple && (
              <option value="">本轮全部 {b.documents.length} 份资料</option>
            )}
            {b.documents.map(({ source: s }) => (
              <option
                key={s.version_id}
                value={multiple || start.version ? s.version_id : ""}
              >
                {fileLetter(b, s.version_id)} · {s.label}
              </option>
            ))}
          </select>
          {grouped && (
            <div
              className="rd-find-terms"
              role="group"
              aria-label="本轮检索词，逐词查找"
            >
              {b.focus.target === "submissions" && terms.length > 1 && (
                <button
                  type="button"
                  className="rd-same"
                  aria-pressed={same}
                  onClick={() => {
                    setInput("");
                    update(
                      { query: "", match_case: false, ignore_spaces: false },
                      true,
                    );
                  }}
                >
                  同段查全部条件
                </button>
              )}
              {terms.map((f) => (
                <div key={f.name} role="group" aria-label={f.name}>
                  {f.alternatives.map((q) => (
                    <button
                      key={q}
                      type="button"
                      aria-pressed={active && scope.query === q}
                      onClick={() => {
                        setInput(q);
                        update({ query: q });
                      }}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              ))}
            </div>
          )}
          <div className="rd-find-toggles">
            <label>
              <input
                type="checkbox"
                disabled={section || same}
                checked={scope.match_case}
                onChange={(e) => update({ match_case: e.target.checked })}
              />
              区分英文大小写
            </label>
            <label>
              <input
                type="checkbox"
                disabled={section || same}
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
            {section && (
              <strong className="rd-together-note">
                只定位「{b.focus.topic}」标题。邻段可能讨论其他对象。
              </strong>
            )}
            {same && (
              <strong className="rd-together-note">
                每组取一词，高亮同一段内的提及。不能凭此认定为提案。
              </strong>
            )}
          </div>
        </form>
        {!active || lookup.isPending || lookup.isError || !result || !item ? (
          <div className="rd-find-info" role="status">
            <FileSearch size={30} />
            {!active ? (
              <>
                <h2>
                  {current
                    ? `在「${current.label}」里查找`
                    : `在本轮的 ${b.documents.length} 份资料里查找`}
                </h2>
                {checking ? (
                  <p>
                    {terms.length > 1
                      ? "点「同段查全部条件」查找各组词同时出现的段落。也可以单独查一个词，对照上下文。"
                      : "选择上方的一个词或输入原文用语。这里只查字面提及，分散在不同段落里的条件不能拼成一条建议。"}
                  </p>
                ) : (
                  <p>
                    逐段查找原词，也能查表格中的可读单元格。不会调用模型、新增对话或修改答案。
                  </p>
                )}
                {!checking && suggestions.length > 0 && (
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
                  {result?.matched
                    ? "匹配位置都已摘录"
                    : section
                      ? "没有找到可核对的同名小节"
                      : same
                        ? "没有找到同时包含全部条件的段落"
                        : "可读文字中没有匹配"}
                </h2>
                <p>
                  检查了 {result?.blocks} 个可读位置。
                  {result?.matched
                    ? "取消「只看未摘录」可查看已展示的段落。"
                    : section
                      ? "只查有唯一同名标题、紧接明确提案的 Word 小节。换个词可查普通段落。"
                      : same
                        ? "可以点选上方单个词，查看分散的提及或另一个写法。"
                        : checking && grouped
                          ? "只查了当前输入的词。可切换上方的其他写法，未匹配不能推断该方反对。"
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
                  {result.matched}{" "}
                  {section ? "个同名标题" : same ? "段同现" : "个匹配"} ·{" "}
                  {result.excerpted} 已摘录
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
                  {section
                    ? "核对标题、首段和后续条件。查找不会增补回答或改变引用。"
                    : same
                      ? "按本轮检索词查正文，每组标出首次匹配，范围重叠的结果不列出。查找不会增补引用。"
                      : checking
                        ? "匹配词不代表提出建议。请核对上下文，查找不会增补答案引用。"
                        : "每段或单元格列出首个匹配。查找不会增补答案引用。"}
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
                {section && (
                  <small className="rd-together-note">
                    标题命中，邻段仅供核对
                  </small>
                )}
              </div>
              {(!compact || detail) && (
                <Finding
                  key={item.source.label}
                  b={b}
                  scope={params}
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
