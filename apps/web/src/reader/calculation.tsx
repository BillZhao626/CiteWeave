import { ArrowUpRight, Calculator } from "lucide-react";
import type { Brief } from "./service";
import type { Target } from "./quote";

type Computed = NonNullable<Brief["calculation"]>;

function clock(n: number) {
  const two = (v: number) => String(v).padStart(2, "0");
  return two(Math.floor(n / 60)) + ":" + two(n % 60);
}
function duration(n: number) {
  const h = Math.floor(n / 60);
  const m = n % 60;
  return [h && h + " 小时", m && m + " 分钟"].filter(Boolean).join(" ");
}

export function CalculationView({
  calc,
  show,
}: {
  calc: Computed;
  show: (x: Target) => void;
}) {
  const schedule = calc.kind === "schedule";
  const single = calc.kind === "party";
  const values = calc.measures;
  const min = schedule
    ? Math.min(...values.map((v) => v.start_minute ?? 0))
    : 0;
  const max = schedule
    ? Math.max(...values.map((v) => v.end_minute ?? 0))
    : Math.max(...values.map((v) => v.value));
  const span = Math.max(1, max - min);
  const labels = values.map((m) => m.label);
  return (
    <section
      aria-label="按原文计算"
      className="rd-calculation"
      data-single={single}
    >
      <div className="rd-math-lead">
        <div>
          <Calculator size={14} />
          按原文计算
        </div>
        <h2>{calc.result}</h2>
        <p>{calc.detail}</p>
      </div>
      <div className="rd-operands" data-clock={schedule}>
        {values.map((m, i) => {
          const start = m.start_minute ?? 0;
          const end = m.end_minute ?? 0;
          const letter = single ? "上限" : i ? "B" : "A";
          return (
            <button
              key={m.label}
              type="button"
              className="rd-operand"
              title={"核对原文 " + m.label}
              onClick={() => show({ label: m.label, group: labels })}
            >
              <span className="rd-input-id">{letter}</span>
              {schedule && (
                <span className="rd-clock">
                  {clock(start)} – {clock(end)}
                </span>
              )}
              {!single && (
                <span className="rd-measure-track" aria-hidden="true">
                  <i
                    style={{
                      marginLeft: (100 * (start - min)) / span + "%",
                      width: (100 * m.value) / span + "%",
                    }}
                  />
                </span>
              )}
              <strong>{schedule ? duration(m.value) : m.value + " 人"}</strong>
              <span className="rd-sum-ref">
                {m.label} <ArrowUpRight size={12} />
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
