import { ArrowUpRight, Scale } from "lucide-react";
import { resolveCondition } from "./condition";
import type { Result } from "./service";
import type { Target } from "./quote";
import "./condition.css";

export function ConditionView({
  result,
  show,
}: {
  result: Result;
  show: (t: Target) => void;
}) {
  const proof = resolveCondition(result);
  if (!proof) return null;
  const { check, heading, action, range, label, where, name, group } = proof;
  return (
    <section
      className="rd-condition"
      data-state={check.outcome}
      aria-label="核对原文条件"
    >
      <header>
        <strong>
          <Scale size={16} />
          {heading}
        </strong>
        <button
          type="button"
          className="rd-condition-ref"
          onClick={() => show({ label, group })}
          aria-label={`核对条件原文 ${label}`}
        >
          {name} · {where}
          <b>
            {label}
            <ArrowUpRight size={13} />
          </b>
        </button>
      </header>
      <p>{check.explanation}</p>
      <dl>
        <div>
          <dt>可选事项</dt>
          <dd>{action}</dd>
        </div>
        <div>
          <dt>原文范围</dt>
          <dd>{range}</dd>
        </div>
      </dl>
    </section>
  );
}
