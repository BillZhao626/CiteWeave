import { LiteralFile } from "./literal-file";
import { PdfPage } from "../pdf-page";
import { visibleParagraphs } from "./find-window";
import { Words } from "./research-words";
import { Printed } from "./printed";
import { useEffect, useRef, useState } from "react";
import { TableWindow, cellRole, cellName, groupAt, citationFor } from "./grid";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Copy,
  Check,
  X,
  Link2,
  FileText,
  ShieldCheck,
} from "lucide-react";
import {
  explain,
  passage,
  primary,
  samePosition,
  originalHash,
  type Result,
  type Ref,
  type Source,
  type Point,
  type ReaderWindow,
  type TextHit,
} from "./service";

export type Target = { label: string; group: string[] };

export function Pill({
  label,
  show,
  group,
  description,
}: {
  label: string;
  show: (t: Target) => void;
  group?: string[];
  description?: string;
}) {
  return (
    <button
      className="rd-cite"
      aria-label={`核对原文 ${label}`}
      title={description || "打开引用与连续原文"}
      onClick={() => show({ label, group: group ?? [label] })}
    >
      {label}
      <ArrowUpRight size={12} />
    </button>
  );
}

export function QuoteDialog({
  result,
  target,
  choose,
  close,
}: {
  result: Result;
  target: Target;
  choose: (v: Target) => void;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [pageView, setPageView] = useState(false);
  const initial = useRef(document.activeElement);
  useEffect(() => {
    const el = dialog.current;
    const elem = initial.current;
    if (!el) return;
    el.showModal();
    return () => {
      el.close();
      if (elem instanceof HTMLElement && elem.isConnected)
        elem.focus({ preventScroll: true });
    };
  }, []);
  const b = result.reading;
  const rejected = b.excluded?.find((r) => r.label === target.label);
  const conditioned = b.condition_passages?.groups
    .flatMap((g) => g.references)
    .find((r) => r.label === target.label);
  const ref =
    conditioned ??
    rejected ??
    b.references.find((r) => r.label === target.label);
  const title = conditioned
    ? "条件与原文"
    : rejected
      ? "核对已排除的段落"
      : "回答与原文";
  const doc = b.documents.find((d) => d.source.version_id === ref?.version_id);
  const group = target.group;
  const i = group.indexOf(target.label);
  return (
    <dialog
      className="rd-dialog"
      ref={dialog}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === dialog.current) close();
      }}
    >
      <div className="rd-verify">
        <div className="rd-verify-head">
          <div>
            <BookOpen size={18} />
            <strong>{title}</strong>
          </div>
          <div>
            {group.length > 1 && (
              <>
                <button
                  className="rd-icon"
                  aria-label="上一个引用"
                  disabled={i < 1}
                  onClick={() => choose({ group, label: group[i - 1] })}
                >
                  <ChevronLeft size={17} />
                </button>
                <span className="rd-numbers">
                  {i + 1} / {group.length}
                </span>
                <button
                  className="rd-icon"
                  aria-label="下一个引用"
                  disabled={i < 0 || i >= group.length - 1}
                  onClick={() => choose({ group, label: group[i + 1] })}
                >
                  <ChevronRight size={17} />
                </button>
              </>
            )}
            <button className="rd-icon" aria-label="关闭对读" onClick={close}>
              <X size={19} />
            </button>
          </div>
        </div>
        {!ref || !doc ? (
          <p role="alert">当前回答没有对应的引用。</p>
        ) : (
          <Compare
            key={ref.label}
            pageView={pageView}
            setPageView={setPageView}
            from={group}
            result={result}
            index={ref}
            doc={doc}
            select={(label) =>
              choose({
                label,
                group: group.includes(label)
                  ? group
                  : b.references.map((item) => item.label),
              })
            }
          />
        )}
      </div>
    </dialog>
  );
}

function contextLabel(ref: Ref, p: Point | undefined, doc: Source) {
  if (ref.label === doc.source.identity) return "标题与资料身份";
  if (doc.grid) return cellRole(doc.grid, ref.label);
  if (!p) return "原文位置";
  if (primary(p) === ref.label) return "对应正文";
  if (p.continuation.includes(ref.label)) return "同组条款与注释";
  if (
    p.continuation.length &&
    p.labels.at(-1 - p.continuation.length) === ref.label
  )
    return "适用对象与范围";
  return p.labels[0] === ref.label && ref.section ? "所属章节" : "上文和限定";
}

function Compare({
  pageView,
  setPageView,
  from,
  result,
  index,
  doc,
  select,
}: {
  result: Result;
  index: Ref;
  pageView: boolean;
  setPageView: (open: boolean) => void;
  from: string[];
  doc: Source;
  select: (label: string) => void;
}) {
  const b = result.reading;
  const matched = b.condition_passages?.groups.find((g) =>
    g.references.some((r) => r.label === index.label),
  );
  const line = result.condition_lines?.find((p) => p.label === index.label);
  const located = matched?.match_span;
  const whole =
    located &&
    matched.references
      .map(
        (r) => result.condition_lines?.find((x) => x.label === r.label)?.text,
      )
      .join("");
  const excerpts = result.excerpts;
  const excluded = b.excluded?.some((r) => r.label === index.label);
  const [center, setCenter] = useState<number>();
  const query = useQuery({
    queryKey: ["reader", b.kb_id, "anchors", b.id, index.label, center],
    queryFn: async ({ signal }) => {
      const data = await passage(b, index.label, center, signal);
      if (excluded) {
        const text = data.blocks.find((v) => v.selected)?.text;
        if (text !== undefined) {
          if ((await originalHash(text)) !== index.text_sha256)
            throw new Error("reading_identity_invalid");
        } else if (center === undefined) {
          throw new Error("reading_identity_invalid");
        }
      }
      return data;
    },
    retry: false,
    gcTime: 0,
  });
  const source = query.data;
  const selected = source?.blocks.find((v) => v.selected);
  const quote = excluded
    ? selected?.text
    : (line?.text ?? excerpts.find((e) => e.label === index.label)?.text);
  const matches =
    source &&
    source.reference.label === index.label &&
    samePosition(source.reference, index) &&
    ((center !== undefined && !selected) ||
      (!!quote &&
        selected?.text === quote &&
        JSON.stringify(line?.notation ?? []) ===
          JSON.stringify(selected.notation ?? [])));
  const same = (left: string[], right: string[]) =>
    left.length === right.length && left.every((k, i) => right[i] === k);
  const within = from.filter((k) => k !== doc.source.identity);
  const preview = doc.agenda_examples?.find(
    (p) => p.labels.includes(index.label) && same(p.labels, from),
  );
  const point =
    preview ??
    doc.points.find(
      (p) =>
        p.labels.includes(index.label) &&
        (same(p.labels, from) || same(p.labels, within)),
    ) ??
    doc.points.find((p) => primary(p) === index.label) ??
    doc.points.find((p) => p.labels.includes(index.label));
  const selectedClaim = b.claims.find((c) => same(from, c.labels));
  const claim =
    selectedClaim ??
    b.claims.find(
      (c) =>
        c.labels.includes(index.label) &&
        (!point || point.labels.every((k) => c.labels.includes(k))),
    );
  const methodIndex = point?.continuation.indexOf(index.label) ?? -1;
  const method = point?.note?.methods?.[methodIndex];
  const option = claim?.options?.includes(index.label) && quote;
  const finding = b.record_digest?.findings.find((x) => same(from, x.anchors));
  const derived = [
    b.calculation,
    ...(b.compared ?? []).map((p) => p.calculation),
  ].find((c) => c?.measures.some((m) => m.label === index.label));
  const paired =
    !!(b.compared?.length || derived) &&
    b.documents.length === 2 &&
    from.length === 2 &&
    from.every(
      (label, i) =>
        b.claims.some((c) => c.quotes.includes(label)) &&
        b.references.some(
          (r) =>
            r.label === label &&
            r.version_id === b.documents[i].source.version_id,
        ),
    );
  // A claim can include the title, signer or another qualifying passage.
  // Keep its ordered chain while navigating it. A page-wide walkthrough
  // or a point on its own still gets the local links for the current passage.
  const explicitGroup =
    (selectedClaim || b.study_proof) &&
    from.every((k) =>
      b.references.some(
        (r) => r.label === k && r.version_id === doc.source.version_id,
      ),
    );
  const group = matched
    ? matched.references.map((r) => r.label)
    : doc.grid
      ? from.length === b.references.length && from.length > 4
        ? groupAt(doc.grid, index.label)
        : from
      : paired || finding || explicitGroup
        ? from
        : (point?.labels ?? claim?.labels ?? [index.label]);
  const chain = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const list = chain.current;
    if (!matches || !list) return;
    if (
      doc.grid ||
      paired ||
      matched ||
      finding ||
      point?.record_role ||
      list.scrollWidth > list.clientWidth
    )
      list
        .querySelector('[aria-pressed="true"]')
        ?.scrollIntoView?.({ block: "nearest", inline: "center" });
  }, [
    doc.grid,
    paired,
    matched,
    finding,
    point?.record_role,
    index.label,
    matches,
  ]);
  const url = "/v1/document-versions/" + doc.source.version_id + "/content";
  return (
    <div className="rd-compare">
      <section className="rd-question">
        <div className="rd-kicker">本轮问题</div>
        <h2>{b.request.question}</h2>
        {line && (
          <>
            <strong className="rd-aim">
              {located ? "数值出处" : b.focus.topic} ·{" "}
              {b.condition_passages?.expression}
            </strong>
            <p className="rd-quoted">
              {located && whole ? (
                <Printed
                  text={whole}
                  target={null}
                  marks={[
                    { start: located[0], end: located[1], label: index.label },
                  ]}
                />
              ) : (
                <Words source={line} />
              )}
            </p>
          </>
        )}
        {excluded && (
          <div className="rd-exclusion">
            <strong>已排除 · 仅供核查</strong>
            <span>
              这段提到了金额，但未在同一分句确认所问费用及其金额或处理方式。请结合完整上下文核对。
            </span>
          </div>
        )}
        {derived && <strong className="rd-aim">{derived.result}</strong>}
        {preview?.record_role === "评估候选" && (
          <p className="rd-direct">{preview.summary}</p>
        )}
        {finding && (
          <p className="rd-direct">
            <b>{finding.subject}</b>
            {"\u3000"}
            {finding.text}
          </p>
        )}
        {option && <strong className="rd-aim">评估名单 · {option}</strong>}
        {method && (
          <p className="rd-direct">
            <b>评估条件 {methodIndex + 1}</b>
            {"\u3000"}
            {method.text}
          </p>
        )}
        {!paired && !finding && !method && claim && (
          <p className="rd-direct">{claim.text}</p>
        )}
        {!paired &&
          claim?.quotes.map((label) => {
            const value = excerpts.find((e) => e.label === label)?.text;
            return (
              value && (
                <p key={label} className="rd-quoted">
                  <Printed
                    text={value}
                    target={b.focus.target}
                    marks={
                      b.focus.amount_terms?.length
                        ? claim.marks.filter((m) => m.label === label)
                        : undefined
                    }
                  />
                </p>
              )
            );
          })}
        {point &&
          !(preview?.record_role === "评估候选" && !point.note) &&
          !claim?.quotes.length &&
          (!claim ||
            !claim.text.includes(point.note?.text ?? point.summary)) && (
            <strong className="rd-aim">
              {point.note?.text ?? point.summary}
            </strong>
          )}
        {point?.note && (
          <details className="rd-facts">
            <summary>
              <ShieldCheck size={15} />
              本机译注记录
            </summary>
            <p>
              本机模型依据本组段落生成。原文位置、数字与部分条件由程序检查，语义仍需对照原文。
            </p>
            <p>
              {point.note.model} ·{" "}
              {point.note.pipeline === "reading-scope-v4"
                ? "适用对象与待定条款分开复核"
                : point.note.pipeline === "reading-parallel-v1"
                  ? "逐句核对例外"
                  : point.note.pipeline === "reading-editor-v3"
                    ? "条件复核后修订"
                    : "逐段译述"}
            </p>
            <p>
              原文组 SHA-256
              <br />
              {point.note.source_key}
            </p>
            <p>
              模型输入 SHA-256
              <br />
              {point.note.request_sha256}
            </p>
            <p>
              模型回包 SHA-256
              <br />
              {point.note.response_sha256}
            </p>
          </details>
        )}
        <div
          ref={chain}
          className="rd-chain"
          data-table={!!doc.grid}
          data-paired={paired || !!finding}
          hidden={excluded}
          aria-label={excluded ? "排除记录" : "这条结论的依据"}
        >
          {group.map((label, column) => {
            const reference = (matched?.references ?? b.references).find(
              (r) => r.label === label,
            );
            if (!reference) return null;
            const source = b.documents.find(
              (d) => d.source.version_id === reference.version_id,
            );
            return (
              <button
                className="rd-chain-link"
                key={label}
                onClick={() => select(label)}
                aria-pressed={index.label === label}
              >
                <span>{doc.grid ? cellName(reference) : label}</span>
                {finding ? (
                  <>
                    <b>{source?.source.label}</b>
                    <span className="rd-pair-body">
                      {excerpts.find((e) => e.label === label)?.text}
                    </span>
                  </>
                ) : paired ? (
                  <>
                    <b>
                      {column ? "B" : "A"} · {source?.source.filename}
                    </b>
                    <span className="rd-pair-body">
                      {excerpts.find((e) => e.label === label)?.text}
                    </span>
                  </>
                ) : matched ? (
                  reference.location
                ) : (
                  contextLabel(reference, point, source ?? doc)
                )}
                {doc.grid && (
                  <b>{excerpts.find((e) => e.label === label)?.text}</b>
                )}
              </button>
            );
          })}
        </div>
        <details className="rd-facts">
          <summary>
            <Link2 size={15} /> 原文身份与范围
          </summary>
          <p>
            {doc.source.filename} · v{doc.source.sequence}
          </p>
          <p>{index.block_id}</p>
          {point?.marker &&
            point.labels.at(-1 - point.continuation.length) === index.label && (
              <p>
                自动编号模板 {point.marker.template} · 列表{" "}
                {point.marker.number_id} · 定义 {point.marker.definition}
                <br />
                编号部件 SHA-256
                <br />
                {point.marker.sha256}
              </p>
            )}
          <p>
            文件 SHA-256
            <br />
            {doc.source.source_sha256}
          </p>
          <p>
            正文 SHA-256
            <br />
            {index.text_sha256}
          </p>
          <p>
            已绑定 {index.evidence_ids.length} 个原文片段。邻近段落只供阅读。
          </p>
        </details>
        <a className="rd-inline" href={url} target="_blank" rel="noreferrer">
          <FileText size={15} />
          打开原件 <ArrowUpRight size={15} />
        </a>
      </section>
      <OriginalPage
        index={index}
        doc={doc}
        excerpts={excerpts}
        query={query}
        verified={!!matches}
        center={center}
        setCenter={setCenter}
        pageView={pageView}
        setPageView={setPageView}
        excluded={excluded}
        lookup={!!b.study_proof}
        located={located ?? undefined}
        quote={
          whole ??
          (line?.notation?.length
            ? line.notation
                .map((p) =>
                  p.kind === "sub"
                    ? "_{" + p.value + "}"
                    : p.kind === "sup"
                      ? "^{" + p.value + "}"
                      : p.value,
                )
                .join("")
            : quote)
        }
      />
    </div>
  );
}

export function OriginalPage({
  doc,
  index,
  excerpts,
  query,
  verified,
  center,
  setCenter,
  pageView,
  setPageView,
  excluded = false,
  quote: supplied,
  hit,
  lookup = false,
  located,
}: {
  doc: Source;
  index: Ref;
  excerpts: Result["excerpts"];
  query: {
    data?: ReaderWindow;
    isPending: boolean;
    isError: boolean;
    error: unknown;
  };
  verified: boolean;
  center: number | undefined;
  setCenter: (v: number | undefined) => void;
  pageView: boolean;
  setPageView: (open: boolean) => void;
  excluded?: boolean;
  quote?: string;
  hit?: TextHit;
  lookup?: boolean;
  located?: [number, number];
}) {
  const matches = verified && !!query.data;
  const source = query.data;
  const lines = source ? visibleParagraphs(source, located ? null : hit) : [];
  const selected = lines.find((v) => v.selected);
  const quote = hit ? selected?.text : supplied;
  const focus = useRef<HTMLParagraphElement>(null);
  const [copy, setCopy] = useState("");
  const viewText =
    doc.source.format === "TEXT" || doc.source.format === "MARKDOWN";
  const viewPdf = !!(doc.source.format === "PDF" && source?.boxes?.length);
  const isGrid =
    (!lookup || !!hit) &&
    !!index.cell &&
    !!source?.blocks.some(
      (x) =>
        x.cell && x.cell.frame === index.cell?.frame && (!hit || x.heading),
    );
  const side = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!matches) return;
    const pane = side.current;
    const goal =
      hit || located ? focus.current?.querySelector("mark") : focus.current;
    if (!pane) return;
    if (isGrid) {
      const active = pane.querySelector("td[data-active=true]");
      active?.scrollIntoView?.({ block: "nearest", inline: "center" });
    } else if (goal) {
      pane.scrollTop = Math.max(
        0,
        goal.getBoundingClientRect().top -
          pane.getBoundingClientRect().top +
          pane.scrollTop -
          Math.min(pane.clientHeight / 3, 148),
      );
    } else pane.scrollTop = 0;
  }, [matches, center, source, isGrid, pageView, hit, located]);
  const url = "/v1/document-versions/" + doc.source.version_id + "/content";

  return (
    <section className="rd-page">
      <header>
        <div>
          <strong>{doc.source.label}</strong>
          <p>
            {doc.source.version_label && doc.source.version_label + " · "}v
            {doc.source.sequence} · {index.location}
            {index.section && " · " + index.section}
          </p>
        </div>
        {matches && (
          <span className="rd-proof">
            <ShieldCheck size={15} />
            {viewPdf && pageView
              ? "已核对段落"
              : hit
                ? "已核对原段"
                : "已核对位置"}
          </span>
        )}
      </header>
      {query.isPending ? (
        <div className="rd-loading" role="status">
          正在核对原文与版本…
        </div>
      ) : query.isError || !matches || !source ? (
        <p role="alert">
          原文未显示。
          {query.isError ? explain(query.error) : "引用与当前版本未能匹配。"}
        </p>
      ) : (
        <>
          {(viewText || viewPdf) && (
            <nav className="rd-page-switch" aria-label="原文阅读方式">
              <button
                type="button"
                aria-pressed={!pageView}
                onClick={() => setPageView(false)}
              >
                连续原文
              </button>
              <button
                type="button"
                aria-pressed={pageView}
                onClick={() => setPageView(true)}
              >
                {viewText ? "原文件行" : "PDF 原页"}
              </button>
            </nav>
          )}
          {viewText && pageView ? (
            <LiteralFile
              key={index.version_id + "-" + index.block_id}
              index={index}
              expected={doc.source.source_sha256}
            />
          ) : viewPdf && pageView ? (
            <div className="rd-pdf-view">
              <PdfPage
                contentUrl={url}
                identity={index.evidence_ids[0]}
                expectedHash={doc.source.source_sha256}
                ranges={source.boxes}
              />
            </div>
          ) : (
            <>
              <div
                className="rd-prose"
                ref={side}
                tabIndex={0}
                aria-label="连续原文"
              >
                {isGrid ? (
                  <TableWindow
                    rows={source.blocks}
                    refItem={index}
                    excel={doc.source.format === "XLSX"}
                    match={hit?.location}
                  />
                ) : (
                  lines.map((row) => (
                    <p
                      data-active={row.selected}
                      data-heading={row.heading}
                      ref={row.selected ? focus : undefined}
                      key={row.ordinal}
                    >
                      <span className="rd-loc">
                        {row.selected
                          ? (hit ? "查找位置" : index.label) + " · "
                          : ""}
                        {row.location}
                      </span>
                      {located && row.selected ? (
                        <Printed
                          text={row.text}
                          target={null}
                          marks={[
                            {
                              start: located[0],
                              end: located[1],
                              label: index.label,
                            },
                          ]}
                        />
                      ) : hit && row.selected ? (
                        <Printed
                          text={row.text}
                          target={null}
                          marks={row.marks
                            .map(({ start, end }) => ({
                              start,
                              end,
                              label: index.label,
                            }))
                            .sort((a, b) => a.start - b.start)}
                        />
                      ) : row.selected ? (
                        <mark>
                          <Words source={row} />
                        </mark>
                      ) : (
                        <Words source={row} />
                      )}
                    </p>
                  ))
                )}
                {!source.blocks.length && <p>此处没有可连续展示的正文。</p>}
              </div>
              <footer>
                <div className="rd-page-nav">
                  <button
                    disabled={source.previous == null}
                    onClick={() => setCenter(source.previous ?? undefined)}
                  >
                    <ChevronLeft size={15} />
                    {isGrid ? "前几行" : "前文"}
                  </button>
                  <button
                    disabled={center === undefined}
                    onClick={() => setCenter(undefined)}
                  >
                    {hit || lookup
                      ? "回到命中"
                      : excluded
                        ? "回到排除位置"
                        : "回到引用"}
                  </button>
                  <button
                    disabled={source.next == null}
                    onClick={() => setCenter(source.next ?? undefined)}
                  >
                    {isGrid ? "后几行" : "后文"}
                    <ChevronRight size={15} />
                  </button>
                </div>
                {source.skipped > 0 && (
                  <span
                    className="rd-gap"
                    title={
                      viewText
                        ? "包含引用、预格式文本或未纳入的行，可切换到原文件行"
                        : "包含公式、附件或未能完整解析的内容"
                    }
                  >
                    {isGrid
                      ? "未核实 " + source.skipped + " 格"
                      : "跳过 " + source.skipped + " 块"}
                  </span>
                )}
                <button
                  className="rd-inline"
                  disabled={excluded || !quote || (isGrid && !selected)}
                  onClick={async () => {
                    try {
                      if (excluded || !quote) return;
                      await navigator.clipboard.writeText(
                        doc.grid && !hit && !lookup
                          ? citationFor(doc.grid, index, doc.source, excerpts)
                          : quote,
                      );
                      setCopy("已复制");
                    } catch {
                      setCopy("请手动复制");
                    }
                  }}
                >
                  {copy === "已复制" ? <Check size={15} /> : <Copy size={15} />}{" "}
                  {excluded
                    ? "未用作引用"
                    : copy ||
                      (doc.grid && !hit && !lookup
                        ? "复制并带出处"
                        : hit && index.cell
                          ? "复制本格"
                          : "复制本段")}
                </button>
              </footer>
            </>
          )}
        </>
      )}
    </section>
  );
}
