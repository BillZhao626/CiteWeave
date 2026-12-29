import { ArrowRight, GitBranch } from "lucide-react";
import { groupAt } from "./grid";
import type { Target } from "./quote";
import type { Result } from "./service";

export function RevisionTrail({
  result,
  show,
}: {
  result: Result;
  show: (t: Target) => void;
}) {
  const b = result.reading;
  const opt = b.request.revision_columns;
  const proof = b.revision_proof;
  const grid = b.documents[0]?.grid;
  if (!opt || !proof || !grid) return null;
  const cells = new Map(b.references.map((r) => [r.label, r]));
  const val = new Map(result.excerpts.map((x) => [x.label, x.text]));
  const head = (col: number) =>
    grid.headers.find((h) => cells.get(h)?.cell?.column === col) ?? "";
  const index =
    opt.status == null ? -1 : grid.headers.indexOf(head(opt.status));
  const open = (label: string) => show({ label, group: groupAt(grid, label) });
  const badge = (label: string, caption?: string) => {
    const pos = cells.get(label)?.location;
    return (
      <button
        type="button"
        className="rv-ref"
        data-label={label}
        onClick={() => open(label)}
        title={"核对 " + pos + " · " + label}
        aria-label={(caption ?? val.get(label)) + " · 核对 " + pos}
      >
        {caption ?? val.get(label)}
        <small>{pos?.split(" · ").at(-1)}</small>
      </button>
    );
  };
  const node = (label: string) => {
    const row = grid.rows.find((r) => r[0] === label);
    const state = row?.[index];
    return (
      <div className="rv-node" data-active={label === proof.selected}>
        {badge(label)}
        {index >= 0 && (state ? badge(state) : <span>状态未核实</span>)}
      </div>
    );
  };
  const links = proof.steps;
  const compact = links.length === 2 && links[0].later === links[1].earlier;
  const join = (s: (typeof links)[number]) => (
    <div className="rv-join">
      <b>
        {opt.kind === "revision" ? "修订为" : "被后者取代"}
        <ArrowRight size={17} />
      </b>
      <div>
        {badge(s.forward, "去向")}
        {badge(s.backward, "来源")}
      </div>
    </div>
  );
  return (
    <section className="rv-summary" aria-label="文件关系">
      <div className="rv-proof-head">
        <GitBranch size={15} />
        <strong>
          {links.length
            ? grid.rows.length + " 份文件 · 前后记录相符"
            : proof.unverified?.length
              ? "只有单边记录"
              : "未查到前后记录"}
        </strong>
        <span>
          前身列 {val.get(head(opt.previous))} · 后继列{" "}
          {val.get(head(opt.following))}
        </span>
      </div>
      {compact ? (
        <div className="rv-edge rv-triple">
          {node(links[0].earlier)}
          {join(links[0])}
          {node(links[0].later)}
          {join(links[1])}
          {node(links[1].later)}
        </div>
      ) : links.length ? (
        links.map((s) => (
          <div className="rv-edge" key={s.earlier + "-" + s.later}>
            {node(s.earlier)}
            {join(s)}
            {node(s.later)}
          </div>
        ))
      ) : (
        node(proof.selected)
      )}
      {!!proof.unverified?.length && (
        <div className="rv-unverified">
          <span>待核实</span>
          {proof.unverified.map((label) => (
            <div key={label}>{badge(label)}</div>
          ))}
        </div>
      )}
      <p>{b.guidance}</p>
    </section>
  );
}
