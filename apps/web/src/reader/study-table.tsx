import {
  ArrowUpRight,
  ChevronDown,
  Equal,
  FileText,
  Info,
  MoveHorizontal,
} from "lucide-react";
import type { components } from "../generated/api";
import type { Result } from "./service";
import type { Target } from "./quote";
import "./study.css";

type Value = components["schemas"]["StudyValue"];
type Pair = components["schemas"]["StudyPair"];
type Side = "subject" | "baseline";

const gaps = {
  format: "含特殊格式，需核原件",
  blank: "原格空白",
  shared: "跨列合并，需核原件",
};
const badges = {
  same: "原文相同",
  different: "原文不同",
  gap: "待核对",
  unpaired: "未配对",
};

export function StudyTable({
  result,
  show,
  locators,
}: {
  result: Result;
  show: (t: Target) => void;
  locators: boolean;
}) {
  const b = result.reading,
    proof = b.study_proof,
    choice = b.request.study;
  if (!choice || !proof) return null;
  const refs = new Map(b.references.map((x) => [x.label, x]));
  const texts = new Map(result.excerpts.map((x) => [x.label, x.text]));
  const sources = b.documents.map((d) => d.source);
  function literal(v: Value, links: string[]) {
    if (v.gap) return <span className="st-gap">{gaps[v.gap]}</span>;
    const remaining = v.text;
    let off = 0;
    return v.labels.map((k, i) => {
      const f = refs.get(k)!;
      const group = [...new Set(links)].filter(
        (l) => refs.get(l)?.version_id === f.version_id,
      );
      const t = texts.get(k)!.trim();
      const separator =
        i > 0 ? (remaining.startsWith("\n", off) ? "\n" : " / ") : "";
      off += t.length + separator.length;
      return (
        <span key={k}>
          {separator}
          <button
            type="button"
            data-label={k}
            title={f.location + " · " + k}
            className="st-original"
            onClick={() => show({ label: k, group })}
            aria-label={"核对 " + k + " · " + f.location + " · " + t}
          >
            {t}
            {locators && <small>{k}</small>}
          </button>
        </span>
      );
    });
  }
  const cross =
    choice.subject.table !== choice.baseline.table ||
    choice.subject.version_id !== choice.baseline.version_id;
  const corner = (s: Side) => {
    const { table, version_id } = choice[s];
    const entry = proof.corners?.find(
      (h) => h.table === table && h.version_id === version_id,
    );
    if (!entry) return null;
    const h = entry.heading;
    return (
      <div className="st-corner">
        <small>原表左上角</small>
        <strong>
          {literal(h, [
            ...h.labels,
            ...proof[s].labels,
            ...(cross ? [] : proof.baseline.labels),
          ])}
        </strong>
      </div>
    );
  };
  const side = (s: Side) => {
    const r = choice[s],
      v = proof[s],
      f = sources.find((d) => d.version_id === r.version_id)!;
    return (
      <div className="st-source">
        <small>
          {s === "subject" ? "关注" : "参照"} ·{" "}
          {choice.context ? "文件第 " + r.table + " 张表" : "表 " + r.table} ·
          第 {r.position} {r.axis === "row" ? "行" : "列"}
        </small>
        <strong>{v.labels.length ? literal(v, v.labels) : f.filename}</strong>
        <span title={f.filename}>
          <FileText size={12} />
          {!!v.labels.length && f.filename + " · "}v{f.sequence}
        </span>
        {cross && corner(s)}
      </div>
    );
  };
  function item(row: Pair, i: number) {
    const { subject: a, baseline: z } = row;
    const ids = (["subject", "baseline"] as const).flatMap((s) => [
      ...proof![s].labels,
      ...(proof!.corners ?? [])
        .filter(
          (c) =>
            c.version_id === choice![s].version_id &&
            c.table === choice![s].table,
        )
        .flatMap((c) => c.heading.labels),
      ...(row[s]?.heading.labels ?? []),
      ...(row[s]?.value.labels ?? []),
    ]);
    const measured = !!a && choice!.measures.includes(a.position);
    const field = a ?? z!;
    const linked =
      a && z && a.heading.labels.join() !== z.heading.labels.join();
    return (
      <tr key={i} data-kind={row.match} data-measure={measured}>
        <th scope="row">
          {literal(field.heading, ids)}
          {linked && (
            <button
              type="button"
              className="st-verify"
              title="参照原表中的字段"
              data-label={z.heading.labels[0]}
              onClick={() =>
                show({ label: z.heading.labels[0], group: z.heading.labels })
              }
            >
              参照表头
              <ArrowUpRight size={12} />
            </button>
          )}
        </th>
        {[a, z].map((f, n) => (
          <td key={n} data-side={n ? "参照" : "关注"}>
            {f ? (
              literal(f.value, ids)
            ) : (
              <span className="st-gap" aria-label="没有唯一对应字段">
                —
              </span>
            )}
          </td>
        ))}
        <td data-side="核对" className="st-result">
          {row.change ? (
            <>
              <strong>{row.change}</strong>
              {row.percent && <span>相对差 {row.percent}</span>}
            </>
          ) : (
            <span className="st-badge">
              {row.match === "same" && <Equal size={13} />}
              {badges[row.match]}
            </span>
          )}
          {row.reason && <small>{row.reason}</small>}
        </td>
      </tr>
    );
  }
  const outcomes = proof.rows.filter(
    (r) => !!r.subject && choice.measures.includes(r.subject.position),
  );
  const conditions = proof.rows.filter(
    (r) => r.subject && choice.basis?.conditions.includes(r.subject.position),
  );
  const rest = proof.rows.filter(
    (r) => !outcomes.includes(r) && !conditions.includes(r),
  );
  function heading(title: string, n: number) {
    return (
      <tr className="st-strip">
        <th colSpan={4} scope="rowgroup">
          {title} <span>{n}</span>
        </th>
      </tr>
    );
  }
  const leftKey = !cross && corner("subject");
  return (
    <section
      className="st-proof"
      data-review={!!choice.basis}
      aria-label="原表与计算依据"
    >
      <div className="st-sources" data-corner={!!leftKey}>
        {leftKey}
        {side("subject")}
        <MoveHorizontal size={17} />
        {side("baseline")}
      </div>
      {(proof.above ?? []).map((block) => {
        const subject =
          choice.subject.table === block.table &&
          choice.subject.version_id === block.version_id;
        const ids = block.lines.flatMap((line) => line.labels);
        return (
          <div className="st-above" key={block.version_id + "/" + block.table}>
            <small>{cross && (subject ? "关注 · " : "参照 · ")}表前原文</small>
            <div>
              {block.lines.map((line) => (
                <span key={line.labels[0]}>{literal(line, ids)} </span>
              ))}
            </div>
          </div>
        );
      })}
      <p className="st-summary">{b.guidance}</p>
      <div className="st-frame">
        <table aria-label="逐项对照">
          <thead>
            <tr>
              <th scope="col">原表字段</th>
              <th scope="col">关注</th>
              <th scope="col">参照</th>
              <th scope="col">{outcomes.length ? "差值或核对" : "核对"}</th>
            </tr>
          </thead>
          {!!conditions.length && (
            <tbody className="st-limits" aria-label="我选择的比较前提">
              {heading("我选择的比较前提", conditions.length)}
              {conditions.map(item)}
            </tbody>
          )}
          {outcomes.length > 0 && (
            <tbody>
              {!!conditions.length &&
                heading(
                  cross ? "跨表差值 · 关注减参照" : "表内差值 · 关注减参照",
                  outcomes.length,
                )}
              {outcomes.map(item)}
            </tbody>
          )}
          {!!rest.length && (
            <tbody>
              {!!conditions.length && heading("其余原表字段", rest.length)}
              {rest.map(item)}
            </tbody>
          )}
        </table>
      </div>
      <div className="st-caveat">
        <Info size={14} />
        <span>
          点击字段或数值回看原文。
          {cross && "未配对表示没有唯一同名项，不代表对方未研究。"}
          {sources.some((s) => s.kind === "VENDOR_CONTRIBUTION")
            ? "提案中的设置不能代替会议结论或正式规范。"
            : "这里只核对所选原表，不判定结论是否生效。"}
          合并单元格沿用原表共同值。
        </span>
      </div>
      {!!outcomes.length && (
        <details>
          <summary>
            <ChevronDown size={14} />
            如何复算
          </summary>
          <p>
            差值按关注值减参照值，单位见原表。百分数的差用百分点表示。
            {choice.relative &&
              "相对差按差值除以参照值再乘 100%，保留两位小数。"}
            只使用原表显示精度，不校正实验环境。
          </p>
          {outcomes.map(
            (r) =>
              r.change && (
                <p key={r.subject!.position}>
                  {r.subject!.heading.text} · {r.subject!.value.text} −{" "}
                  {r.baseline!.value.text} = {r.change}
                </p>
              ),
          )}
        </details>
      )}
    </section>
  );
}
