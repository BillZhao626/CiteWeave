import { SourceProof } from "./source-proof-view";
import { findingSides, recordSides } from "./source-proof";
import { RecordContext, evaluationNotice } from "./record-context";
import { useState } from "react";
import {
  ArrowUpRight,
  BookOpen,
  Columns2,
  Info,
  ChevronUp,
  CircleCheck,
  CircleDashed,
  FileText,
} from "lucide-react";
import type { Result, Brief, Point, Source } from "./service";
import type { Target } from "./quote";
import "./proceedings.css";

type Entry = {
  claim: Brief["claims"][number];
  point: Point;
  source: Source["source"];
};
type Show = (target: Target) => void;
function groupEntries(b: Brief) {
  const groups = new Map<string, Entry[]>();
  for (const claim of b.claims) {
    const d = b.documents.find((d) =>
      d.points.some((p) => p.labels[0] === claim.labels[0]),
    );
    const point = d?.points.find(
      (p) =>
        p.labels.length === claim.labels.length &&
        p.labels.every((k, i) => claim.labels[i] === k),
    );
    if (!point || !d) throw new Error("Missing statement binding");
    const key = claim.axis ?? "议题记录";
    const group = groups.get(key) ?? [];
    group.push({ claim, point, source: d.source });
    groups.set(key, group);
  }
  return [...groups];
}

const digestTitle = {
  comparison: "两次会议的记录",
  progress: "进展摘要",
  status: "已明确与待确认",
  authority: "是否具有约束力",
} as const;
function ComparedOutline({ proof, show }: { proof: Result; show: Show }) {
  const b = proof.reading;
  if (b.focus.report_view !== "overview-v2") return null;
  const text = new Map(proof.excerpts.map((e) => [e.label, e.text.trim()]));
  const pair = (b.record_digest?.order ?? [0, 1]).map((i) => b.documents[i]);
  const lists = pair.map((d) =>
    d.chapters.filter((c) => c.parent === d.chapters[0].label),
  );
  const key = (label: string) => text.get(label)?.toLocaleLowerCase();
  const common = lists[0].filter((c) =>
    lists[1].some((o) => key(o.label) === key(c.label)),
  );
  const first = pair[0].chapters[0].label;
  const anchors = pair.flatMap((d) => d.chapters.map((c) => c.label));
  function cite(k: string) {
    return (
      <button
        type="button"
        key={k}
        onClick={() => show({ label: k, group: anchors })}
        title={"核查目录 " + k}
      >
        {text.get(k)} <sup>{k}</sup>
      </button>
    );
  }
  return (
    <section className="rd-mapdelta" aria-label="按原目录核对">
      <p>
        两份报告中篇幅最多的章节都是 {cite(first)}。该章有 {common.length}{" "}
        个同名子节，下面只比较直接子节的标题。
      </p>
      <div className="rd-maprows">
        {pair.map((d, i) => {
          const changes = lists[i].filter(
            (c) => !common.some((o) => key(o.label) === key(c.label)),
          );
          const visible = changes.length <= 3;
          return (
            <div key={d.source.version_id}>
              <strong>{d.source.label}</strong>
              <span>{lists[i].length} 个子节</span>
              {changes.length ? (
                <>
                  仅此处列出
                  {visible
                    ? changes.map((c) => cite(c.label))
                    : changes.length + " 项"}
                </>
              ) : (
                "标题均能对上"
              )}
            </div>
          );
        })}
      </div>
      <details>
        <summary>核对两次目录，标题变化不等于新增或取消议题</summary>
        {pair.map((d, i) => (
          <div className="rd-maplist" key={d.source.version_id}>
            {cite(d.chapters[0].label)}
            {lists[i].map((c) => cite(c.label))}
          </div>
        ))}
      </details>
      <h2>正文对照 · {b.focus.topic}</h2>
    </section>
  );
}

function ShortAnswer({ proof, show }: { proof: Result; show: Show }) {
  const b = proof.reading;
  const d = b.record_digest;
  if (!d) return null;
  const index = new Map(b.references.map((r) => [r.label, r]));
  return (
    <section className="rd-keylines" aria-label={digestTitle[d.mode]}>
      {b.focus.report_view !== "overview-v2" && <h2>{digestTitle[d.mode]}</h2>}
      {d.mode === "authority" && <p className="rd-limit">{b.guidance}</p>}
      {d.findings.map((fact, i) => (
        <div className="rd-keyline" key={i} data-kind={fact.kind}>
          <strong>
            {fact.subject}
            {fact.kind === "boundary" &&
              fact.anchors.some((label) =>
                b.documents.some((d) =>
                  d.points.some(
                    (p) => p.record_role === "题录" && p.labels.includes(label),
                  ),
                ),
              ) &&
              " · 本节"}
          </strong>
          <div>
            <span>{fact.text}</span>{" "}
            <span className="rd-keyrefs">
              {fact.anchors.map((label) => {
                const ref = index.get(label);
                const doc = b.documents.find(
                  (x) => x.source.version_id === ref?.version_id,
                );
                const name = doc?.source.version_label || doc?.source.label;
                return (
                  <button
                    key={label}
                    type="button"
                    title={name + " · " + ref?.location}
                    aria-label={"核查摘要 " + label + " · " + name}
                    onClick={() => show({ label, group: fact.anchors })}
                  >
                    {label}
                  </button>
                );
              })}
            </span>{" "}
            <SourceProof
              sides={findingSides(proof, fact)}
              show={show}
              subject={fact.subject}
            />{" "}
            <RecordContext
              sides={recordSides(proof, fact)}
              show={show}
              subject={fact.subject}
            />
          </div>
        </div>
      ))}
    </section>
  );
}

function keyLabel(e: Entry, excerpts: Map<string, string>) {
  const direct = e.point.labels.slice(-1 - e.point.continuation.length);
  for (const k of direct) {
    const matches = e.point.matches ?? [];
    if (
      matches.some((token) =>
        excerpts.get(k)?.toLowerCase().includes(token.toLowerCase()),
      )
    )
      return k;
  }
  return direct[0];
}

function Passage({
  entry,
  proof,
  show,
  showProof,
}: {
  entry: Entry;
  proof: Result;
  show: Show;
  showProof: boolean;
}) {
  const { point: p, claim: c } = entry;
  const text = new Map(proof.excerpts.map((e) => [e.label, e.text]));
  const label = keyLabel(entry, text);
  const role = p.record_role ?? "会议记录";
  const pending = ["待定", "含未决项", "请求指导"].includes(role);
  const tentative = [
    "研究计划",
    "评估候选",
    "后续不再推进",
    "范围说明",
    "题录",
  ].includes(role);
  const anchor = proof.reading.references.find((r) => r.label === label);
  const where = anchor?.location
    .replace("正文 ", "")
    .replace(/ · 单元格 (\d+)$/, " · 列 $1");
  return (
    <div className="rd-rowfact">
      <div className="rd-rowline">
        <span
          className={
            pending ? "rd-rowpending" : tentative ? "rd-rowreview" : ""
          }
        >
          {pending ? (
            <CircleDashed size={13} />
          ) : tentative ? (
            <FileText size={13} />
          ) : (
            <CircleCheck size={13} />
          )}
          {role}
        </span>
        <button
          type="button"
          onClick={() => show({ label, group: c.labels })}
          title={"打开原文 " + label + " · " + anchor?.location}
          aria-label={entry.source.label + " " + role + " 原文 " + label}
        >
          {where ?? "核对原文"} · {label}
          <ArrowUpRight size={12} />
        </button>
      </div>
      {!!c.options?.length && (
        <p className="rd-methodstatus">{evaluationNotice}</p>
      )}
      <div className="rd-rowtext">
        {c.text === role && c.quotes.length > 0 ? null : c.text}
        {c.quotes.map((k) => (
          <span key={k} className="rd-rowquote">
            {text.get(k)}
          </span>
        ))}
      </div>
      {!!c.options?.length && (
        <div className="rd-roster" aria-label="原文列出的评估项">
          {c.options.map((k) => {
            const raw = text.get(k) ?? "";
            const hit = p.matches?.some((t) =>
              raw.toLowerCase().includes(t.toLowerCase()),
            );
            return (
              <button
                data-focus={!!hit}
                type="button"
                key={k}
                onClick={() => show({ label: k, group: c.labels })}
                title={"定位原文 " + k}
              >
                <span>{raw}</span>
                <b>{k}</b>
              </button>
            );
          })}
        </div>
      )}
      {!!p.note?.methods?.length && (
        <details className="rd-methods">
          <summary>核对 {p.note.methods.length} 项评估条件</summary>
          {p.note.methods.map((method, i) => {
            const key = p.continuation[i];
            return (
              <button
                type="button"
                key={key}
                title={"定位原文 " + key}
                onClick={() => show({ label: key, group: c.labels })}
              >
                <span>{method.text}</span>
                <b>
                  {key}
                  <ArrowUpRight size={12} />
                </b>
              </button>
            );
          })}
        </details>
      )}
      {showProof && (
        <div className="rd-roworigin">
          {p.labels.slice(-1 - p.continuation.length).map((k) => (
            <button key={k} onClick={() => show({ label: k, group: c.labels })}>
              <b>{k}</b>
              <span>{text.get(k)}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Axis({
  proof,
  name,
  items,
  expanded,
  show,
}: {
  proof: Result;
  name: string;
  items: Entry[];
  expanded: boolean;
  show: Show;
}) {
  const [opened, setOpened] = useState(false);
  const ids = Array.from(
    new Map(items.map((row) => [row.source.version_id, row.source])).values(),
  );
  const ranked = proof.reading.record_digest?.order;
  if (ranked) {
    const positions = ranked.map(
      (n) => proof.reading.documents[n].source.version_id,
    );
    ids.sort(
      (a, b) =>
        positions.indexOf(a.version_id) - positions.indexOf(b.version_id),
    );
  }
  const pair = ids.length > 1;
  const isHeading = name === "命中范围";
  const direct = pair && items.some((x) => x.point.note);
  return (
    <section
      className="rd-axisgroup"
      data-matched={pair}
      data-warning={isHeading}
    >
      <div className="rd-axishead">
        <h2>{name}</h2>
        <div className="rd-axisrule" />
        {direct && !expanded && (
          <button
            type="button"
            aria-expanded={opened}
            onClick={() => setOpened(!opened)}
          >
            {opened ? <ChevronUp size={14} /> : <Columns2 size={14} />}{" "}
            {opened ? "收起原文" : "对照原文"}
          </button>
        )}
      </div>
      <div className="rd-axisbody">
        {ids.map((source) => {
          const id = proof.reading.request.version_ids.indexOf(
            source.version_id,
          );
          return (
            <article key={source.version_id} data-color={id}>
              {!isHeading && (pair || proof.reading.documents.length > 1) && (
                <div className="rd-rowdoc">
                  <b>{String.fromCharCode(65 + id)}</b>
                  {source.label}
                  {source.identity && (
                    <button
                      type="button"
                      onClick={() =>
                        show({
                          label: source.identity!,
                          group: [source.identity!],
                        })
                      }
                    >
                      {source.version_label ?? "报告标题"}
                      <ArrowUpRight size={12} />
                    </button>
                  )}
                </div>
              )}
              {items
                .filter((row) => row.source.version_id === source.version_id)
                .map((entry) => (
                  <Passage
                    key={entry.point.labels.join("-")}
                    entry={entry}
                    proof={proof}
                    show={show}
                    showProof={expanded || opened}
                  />
                ))}
            </article>
          );
        })}
      </div>
    </section>
  );
}

function ScopeBoundary({ proof, show }: { proof: Result; show: Show }) {
  const b = proof.reading;
  if (!b.scope_notice) return null;
  const sources = new Map(b.references.map((ref) => [ref.label, ref]));
  return (
    <aside className="rd-scope-gap" aria-label="本轮依据不足">
      <strong>
        <Info size={16} aria-hidden />
        暂不能确认
      </strong>
      <p>{b.scope_notice}</p>
      {b.documents.flatMap((doc) =>
        doc.points.map((point) => {
          // The first body after any heading labels, never the file title.
          const label =
            point.labels[point.labels.length - point.continuation.length - 1];
          const ref = sources.get(label)!;
          return (
            <button
              key={label}
              type="button"
              aria-label={`核对范围说明 ${label} · ${doc.source.label} · ${ref.location}`}
              onClick={() => show({ label, group: point.labels })}
            >
              <BookOpen size={14} aria-hidden />
              <span>
                核对范围说明 {label} · {doc.source.label} · {ref.location}
              </span>
              <ArrowUpRight size={13} aria-hidden />
            </button>
          );
        }),
      )}
    </aside>
  );
}

export function Proceedings({
  result,
  show,
  expanded,
}: {
  result: Result;
  show: Show;
  expanded: boolean;
}) {
  const b = result.reading;
  const groups = groupEntries(b);
  const mode = b.record_digest?.mode;
  const compact = mode === "authority" || mode === "status";
  const panels = groups.map(([name, items]) => (
    <Axis
      key={name}
      name={name}
      items={items}
      proof={result}
      show={show}
      expanded={expanded}
    />
  ));
  const only = b.documents.length === 1 ? b.documents[0].source : null;
  return (
    <div className="rd-log">
      {only && (
        <div className="rd-logsource">
          <BookOpen size={15} />
          {only.label}
          {only.identity && (
            <button
              type="button"
              onClick={() =>
                show({ label: only.identity!, group: [only.identity!] })
              }
            >
              {only.version_label ?? "报告标题"}
              <ArrowUpRight size={12} />
            </button>
          )}
        </div>
      )}
      <ScopeBoundary proof={result} show={show} />
      <ComparedOutline proof={result} show={show} />
      <ShortAnswer key={b.id} proof={result} show={show} />
      {mode !== "authority" && (
        <div className="rd-lognotice">
          <Info size={15} />
          {b.guidance}
        </div>
      )}
      {compact && !expanded ? (
        <details className="rd-logmore">
          <summary>展开会议记录与条件</summary>
          {panels}
        </details>
      ) : (
        panels
      )}
    </div>
  );
}
