import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import type { components } from "./generated/api";
import { api, unwrap, message, type Citation } from "./api";

type ReadingContext = components["schemas"]["EvidenceReadingContext"];

export function passageSegments(
  context: ReadingContext,
  selected: Citation,
  citations: Citation[],
) {
  if (
    context.document_version_id !== selected.document_version_id ||
    context.evidence_id !== selected.evidence_id ||
    context.block_id !== selected.span.block_id ||
    context.canonical_text_sha256 !== selected.span.canonical_text_sha256 ||
    context.source_sha256 !== selected.span.source_sha256 ||
    context.normalizer_revision !== selected.span.normalizer_revision
  )
    throw new Error("原文身份与引用不一致");
  // Source offsets count Unicode codepoints; JS string.slice counts UTF-16 units.
  const points = Array.from(context.canonical_text);
  const related = citations.filter(
    (c) =>
      c.document_version_id === context.document_version_id &&
      c.span.block_id === context.block_id &&
      c.span.canonical_text_sha256 === context.canonical_text_sha256 &&
      c.span.source_sha256 === context.source_sha256 &&
      c.span.normalizer_revision === context.normalizer_revision,
  );
  if (
    !related.some(
      (c) =>
        c.evidence_id === selected.evidence_id && c.label === selected.label,
    )
  )
    throw new Error("当前引用未包含在此答案中");
  for (const c of related) {
    if (
      c.span.start_offset < 0 ||
      c.span.end_offset > points.length ||
      c.span.end_offset <= c.span.start_offset ||
      points.slice(c.span.start_offset, c.span.end_offset).join("") !==
        c.span.quote
    )
      throw new Error("引用逐字范围无法核验");
  }
  const boundaries = [
    ...new Set([
      0,
      points.length,
      ...related.flatMap((c) => [c.span.start_offset, c.span.end_offset]),
    ]),
  ].sort((a, b) => a - b);
  const segments = boundaries.slice(0, -1).map((start, i) => ({
    start,
    end: boundaries[i + 1],
    text: points.slice(start, boundaries[i + 1]).join(""),
    citations: related.filter(
      (c) =>
        c.span.start_offset <= start && c.span.end_offset >= boundaries[i + 1],
    ),
  }));
  return { related, segments };
}

export function readingPassages(
  context: ReadingContext,
  selected: Citation,
  citations: Citation[],
) {
  passageSegments(context, selected, citations); // Verify the requested anchor first.
  const blocks = context.blocks?.length ? context.blocks : [context];
  if (
    !blocks.some(
      (b) =>
        b.block_id === selected.span.block_id &&
        b.canonical_text_sha256 === selected.span.canonical_text_sha256,
    )
  )
    throw new Error("原文成员缺少当前引用");
  const related = new Map<string, Citation>();
  const segments: (ReturnType<typeof passageSegments>["segments"][number] & {
    key: string;
    block_id: string;
  })[] = [];
  blocks.forEach((block, index) => {
    const matches = citations.filter(
      (c) =>
        c.document_version_id === context.document_version_id &&
        c.span.block_id === block.block_id &&
        c.span.canonical_text_sha256 === block.canonical_text_sha256 &&
        c.span.source_sha256 === block.source_sha256 &&
        c.span.normalizer_revision === block.normalizer_revision,
    );
    const local = matches.length
      ? passageSegments(
          { ...context, ...block, evidence_id: matches[0].evidence_id },
          matches[0],
          matches,
        )
      : {
          related: [],
          segments: [
            {
              start: 0,
              end: Array.from(block.canonical_text).length,
              text: block.canonical_text,
              citations: [],
            },
          ],
        };
    local.related.forEach((c) => related.set(`${c.label}:${c.evidence_id}`, c));
    if (index)
      segments.push({
        key: `separator:${index}`,
        block_id: "",
        start: 0,
        end: 0,
        text: "\n",
        citations: [],
      });
    local.segments.forEach((s) =>
      segments.push({
        ...s,
        key: `${index}:${s.start}`,
        block_id: block.block_id,
      }),
    );
  });
  return { related: [...related.values()], segments };
}

export function CitationPassage({
  citation,
  citations,
  onSelect,
}: {
  citation: Citation;
  citations: Citation[];
  onSelect?: (citation: Citation) => void;
}) {
  const region = useRef<HTMLElement>(null);
  const query = useQuery({
    queryKey: [
      "reading-context",
      citation.document_version_id,
      citation.evidence_id,
    ],
    queryFn: async () =>
      unwrap(
        await api.GET(
          "/v1/document-versions/{version_id}/evidence/{evidence_id}/reading-context",
          {
            params: {
              path: {
                version_id: citation.document_version_id,
                evidence_id: citation.evidence_id,
              },
            },
          },
        ),
      ),
  });
  useEffect(() => {
    requestAnimationFrame(() => {
      const pane = region.current?.closest<HTMLElement>(".research-evidence");
      const target = Array.from(
        region.current?.querySelectorAll<HTMLElement>("[data-evidence-ids]") ??
          [],
      ).find((el) =>
        el.dataset.evidenceIds?.split(" ").includes(citation.evidence_id),
      );
      if (pane && target)
        pane.scrollTop +=
          target.getBoundingClientRect().top -
          pane.getBoundingClientRect().top -
          pane.clientHeight / 3;
    });
  }, [query.data, citation.evidence_id]);
  let passage: ReturnType<typeof readingPassages> | undefined;
  let invalid = "";
  if (query.data) {
    try {
      passage = readingPassages(query.data, citation, citations);
    } catch (error) {
      invalid = error instanceof Error ? error.message : "无法核验原文";
    }
  }
  return (
    <section
      ref={region}
      className="citation-passage"
      aria-label="连续原文段落"
    >
      <h4>{citation.filename}</h4>
      <p className="passage-legend">
        高亮是本答案的实际引用；其余文字是阅读上下文。
        {query.data &&
          query.data.boundary !== "block" &&
          " 按已发布的原文成员顺序展示，引用身份各自保留。"}
        {query.data?.boundary === "published_parent_window" &&
          " 当前为有界窗口，可打开完整原始文档继续阅读。"}
      </p>
      {query.isPending && <p role="status">正在读取同一版本的完整原文段落…</p>}
      {(query.error || invalid) && (
        <p role="alert">{invalid || message(query.error)}</p>
      )}
      {passage && (
        <>
          <nav className="passage-citations" aria-label="本段独立引用">
            {passage.related.map((c) => (
              <button
                key={`${c.label}:${c.evidence_id}`}
                aria-pressed={c.label === citation.label}
                onClick={() => onSelect?.(c)}
                title={`字符 ${c.span.start_offset}–${c.span.end_offset}`}
              >
                {c.label}
              </button>
            ))}
          </nav>
          <div className="passage-text">
            {passage.segments.map((s) =>
              s.citations.length ? (
                <mark
                  key={s.key}
                  data-block-id={s.block_id}
                  data-evidence-ids={s.citations
                    .map((c) => c.evidence_id)
                    .join(" ")}
                  title={s.citations.map((c) => c.label).join(" · ")}
                  role="button"
                  tabIndex={0}
                  aria-label={`定位引用 ${s.citations.map((c) => c.label).join("、")}`}
                  onClick={() => onSelect?.(s.citations[0])}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      onSelect?.(s.citations[0]);
                    }
                  }}
                >
                  {s.text}
                </mark>
              ) : (
                <span key={s.key} data-block-id={s.block_id || undefined}>
                  {s.text}
                </span>
              ),
            )}
          </div>
          <details className="source-details">
            <summary>逐项引用的原文与身份 · {passage.related.length}</summary>
            {passage.related.map((c) => (
              <div key={`${c.label}:${c.evidence_id}`}>
                <strong>{c.label}</strong>
                <blockquote>{c.span.quote}</blockquote>
                <p className="version-meta">
                  {c.evidence_id} · 字符 {c.span.start_offset}–
                  {c.span.end_offset} · {c.span.boxes.length} 个独立原文坐标
                </p>
              </div>
            ))}
          </details>
        </>
      )}
      <p className="version-meta">固定版本 {citation.document_version_id}</p>
      <a href={citation.content_url} target="_blank" rel="noreferrer">
        打开完整原始文档 ↗
      </a>
    </section>
  );
}
