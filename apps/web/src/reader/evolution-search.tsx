import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  BookOpen,
  FileSearch,
  Search,
  Plus,
  TriangleAlert,
} from "lucide-react";
import {
  findParts,
  keyOf,
  ordered,
  sourceRows,
  sourcePreview,
  type EventLine,
  preview,
  type Search as Request,
  type Reading,
} from "./evolution-data";
import {
  readingRows,
  researchError,
  type Change,
  type Topic,
} from "./research-data";
import { Words } from "./research-words";

function Context({
  old,
  reading,
  aligned,
  toggle,
}: {
  old: EventLine;
  reading: Reading;
  aligned: boolean;
  toggle: () => void;
}) {
  const origin = old.entry.material;
  const quotes = sourceRows(old);
  return (
    <div className="ev-wide ev-context">
      <div className="ev-switch">
        <button
          type="button"
          className="rq-btn"
          aria-pressed={aligned}
          onClick={toggle}
        >
          <ArrowUpRight size={14} /> 按原问聚焦
        </button>
        <span>
          {aligned
            ? "本次提问无匹配时，优先看原问与旧出处的共同词"
            : old.group.source_table
              ? "只借用可核表格文字，不含表外段落和个人判断"
              : "使用整组原文用词，不使用个人判断"}
        </span>
      </div>
      <details>
        <summary>
          核对检索来源 · {old.group.source.filename} · 版本{" "}
          {old.group.source.sequence}
        </summary>
        <div className="ev-origins">
          <p>
            <small>收录时问</small>
            {origin.question}
          </p>
          {origin.question !== reading.request.question && (
            <p>
              <small>本次阅读问</small>
              {reading.request.question}
            </p>
          )}
        </div>
        <div className="ev-match-text">
          {quotes.map((o) => (
            <p key={o.ref.label}>
              <small>{o.ref.location}</small>
              <Words source={o} />
            </p>
          ))}
        </div>
      </details>
    </div>
  );
}

export function ExcerptPicker({
  reading,
  title,
  topic,
  busy,
  save,
  initial = false,
}: {
  reading: Reading;
  title: string;
  topic?: Topic;
  busy: boolean;
  save: (change: Change) => void;
  initial?: boolean;
}) {
  const [version, choose] = useState(
    reading.documents[0]?.source.version_id ?? "",
  );
  const [query, setQuery] = useState(reading.request.question.slice(0, 512));
  const [source, select] = useState("");
  const [aligned, align] = useState(false);
  const [request, run] = useState<Request | undefined>(() =>
    initial && version && query.trim() && reading.request.question.length <= 512
      ? { version_id: version, query: query.trim() }
      : undefined,
  );
  const rows = topic ? ordered(topic) : [];
  const old = rows.find((e) => keyOf(e.origin) === source);
  const asks = useQuery({
    queryKey: ["reader", "seek", reading.kb_id, reading.id, request],
    enabled: !!request,
    queryFn: ({ signal }) => findParts(reading, request!, signal),
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const report =
    request && !asks.isError && !asks.isFetching ? asks.data : undefined;
  return (
    <div className="ev-find">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (busy || !version || !query.trim()) return;
          const next: Request = {
            version_id: version,
            query: query.trim(),
            follow:
              old && topic
                ? {
                    topic_id: topic.topic_id,
                    revision_id: topic.revision_id,
                    source: old.origin,
                    focus: aligned ? "questions" : undefined,
                  }
                : undefined,
          };
          if (asks.isError && request) void asks.refetch();
          else run(next);
        }}
      >
        <label>
          搜索哪个版本
          <select
            value={version}
            onChange={(e) => {
              choose(e.target.value);
              run(undefined);
            }}
          >
            {reading.documents.map(({ source: s }) => (
              <option key={s.version_id} value={s.version_id}>
                {s.filename} · v{s.sequence}
              </option>
            ))}
          </select>
        </label>
        {topic && (
          <label>
            借用旧出处中的词
            <select
              value={source}
              onChange={(e) => {
                select(e.target.value);
                run(undefined);
              }}
            >
              <option value="">只用这次的问题</option>
              {rows.map((x, i) => (
                <option value={keyOf(x.origin)} key={keyOf(x.origin)}>
                  {i + 1} · {x.group.source.filename} ·{" "}
                  {sourcePreview(x).slice(0, 46)}
                </option>
              ))}
            </select>
          </label>
        )}
        {old && (
          <Context
            old={old}
            reading={reading}
            aligned={aligned}
            toggle={() => {
              align(!aligned);
              run(undefined);
            }}
          />
        )}
        <label className="ev-wide">
          问题或关键词
          <span className="ev-entry">
            <input
              value={query}
              maxLength={512}
              onChange={(e) => {
                setQuery(e.target.value);
                run(undefined);
              }}
            />
            <button
              className="rq-primary"
              disabled={busy || !version || !query.trim() || asks.isFetching}
              type="submit"
            >
              <Search size={15} />
              查找段落
            </button>
          </span>
        </label>
      </form>

      {!request ? (
        <div className="ev-prompt">
          <FileSearch size={35} />
          <strong>从整段上下文核对一条判断</strong>
          <p>
            在这次导读用到的版本中搜索。表格保留在本轮依据里，数字与公式只展示能核实的位置。
          </p>
        </div>
      ) : asks.isError ? (
        <p role="alert">{researchError(asks.error)}</p>
      ) : !report ? (
        <p role="status">正在逐段核对原文与版本…</p>
      ) : (
        <>
          <div role="status" className="ev-results">
            可搜索正文 {report.paragraphs - report.omitted} 段 ·{" "}
            {report.matched} 组词面匹配 · 显示 {report.candidates.length} 组
            {report.version.gaps > 0 ? " · 含解析缺口" : ""}
          </div>
          {report.focus && (
            <div className="ev-shared">
              {report.focus.direct ? (
                <p>本次提问已有词面匹配，保留原排序。</p>
              ) : !report.focus.earlier.length &&
                !report.focus.reading.length ? (
                <p>原问与这条旧出处没有可补充的共同词，仍按整组原文查找。</p>
              ) : (
                <>
                  {report.focus.earlier.length > 0 && (
                    <p>
                      <small>收录时的原问</small>
                      {report.focus.earlier.join(" · ")}
                    </p>
                  )}
                  {report.focus.reading.length > 0 &&
                    reading.request.question !==
                      old?.entry.material.question && (
                      <p>
                        <small>本次阅读的问题</small>
                        {report.focus.reading.join(" · ")}
                      </p>
                    )}
                </>
              )}
              {report.focus.missing.length > 0 && (
                <p role="note" className="ev-miss">
                  <TriangleAlert size={16} />
                  可搜索正文未匹配旧出处中的 {report.focus.missing.join("、")}
                  。请核对适用条件，未命中不能证明原文没有记录。
                </p>
              )}
              {!report.focus.direct && (
                <p>共同用词只用于定位，是否有后续决定需核对原文。</p>
              )}
            </div>
          )}
          {report.missing_literals.length > 0 && (
            <p role="note" className="ev-miss">
              <TriangleAlert size={16} />
              可搜索正文未匹配 {report.missing_literals.join("、")}
              。其他命中可能对应不同条件，不能据此判断原文没有相关结论。
            </p>
          )}
          {!report.matched && (
            <p>未找到匹配。试用原文术语、其他版本或旧出处继续查找。</p>
          )}
          {report.candidates.map((x, i) => {
            const g = x.material.groups[0],
              p = x.material.originals,
              rows = readingRows(p, g.role === "passage"),
              shared = report.focus
                ? Array.from(
                    new Set([...report.focus.earlier, ...report.focus.reading]),
                  ).filter((t) => x.shared?.includes(t))
                : [],
              terms = Array.from(
                new Set([...x.terms, ...shared, ...x.from_source]),
              ).slice(0, 10);
            const done = topic?.entries.some(
              (e) =>
                e.material.reading_id === reading.id &&
                e.material.groups.some((u) => u.key === g.key),
            );
            return (
              <details
                key={g.key}
                className="ev-match"
                data-from={p[0].ref.location}
              >
                <summary>
                  <span>
                    <BookOpen size={15} />
                    {p[0].ref.location}
                    {rows.length > 1
                      ? " – " + p[p.length - 1].ref.location
                      : ""}
                    <small>{rows.length} 处原文</small>
                  </span>
                  {shared.length > 0 && (
                    <span className="ev-borrowed">
                      共同词 {shared.join(" · ")}
                    </span>
                  )}
                  <span className="ev-example">
                    {preview(p, terms, g.role === "passage")}
                  </span>
                  {(x.terms.length > 0 || !shared.length) && (
                    <small>
                      {x.terms.length > 0
                        ? "本次提问　" + x.terms.slice(0, 8).join(" · ")
                        : ""}
                      {!shared.length && x.from_source.length > 0
                        ? "　旧原文　" + x.from_source.slice(0, 6).join(" · ")
                        : ""}
                    </small>
                  )}
                </summary>
                <div className="ev-match-text">
                  {rows.map((row) => (
                    <p key={row[0].ref.label}>
                      <small>{row[0].ref.location}</small>
                      {row.map((o) => (
                        <Words key={o.ref.label} source={o} />
                      ))}
                    </p>
                  ))}
                </div>
                <footer className="ev-save">
                  <span>第 {i + 1} 组 · 原文整体保存</span>
                  <button
                    className="rq-primary"
                    disabled={busy || done || (!topic && !title.trim())}
                    onClick={() =>
                      save({
                        kind: "excerpt",
                        span: x.span,
                        kb_id: x.material.kb_id,
                        reading_id: x.material.reading_id,
                        title: topic ? undefined : title.trim(),
                        evidence_digest: x.material.evidence_digest,
                        slots: [g.key],
                      })
                    }
                  >
                    <Plus size={16} />
                    {done
                      ? "已收录"
                      : !topic && !title.trim()
                        ? "先填写议题名称"
                        : "收录这一组"}
                  </button>
                </footer>
              </details>
            );
          })}
        </>
      )}
    </div>
  );
}
