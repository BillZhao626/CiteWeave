import type { Brief } from "./service";

type Mode = Brief["focus"]["target"];
type Mark = Brief["claims"][number]["marks"][number];

function originalClauses(text: string, marks: Mark[]) {
  const chars = Array.from(text);
  const segments = [];
  let i = 0;
  for (const v of marks) {
    if (
      !Number.isInteger(v.start) ||
      !Number.isInteger(v.end) ||
      v.start < i ||
      v.start >= v.end ||
      v.end > chars.length
    )
      return text;
    segments.push(
      chars.slice(i, v.start).join(""),
      <mark key={v.start}>{chars.slice(v.start, v.end).join("")}</mark>,
    );
    i = v.end;
  }
  segments.push(chars.slice(i).join(""));
  return segments;
}

const values =
  /((?:前\s*(?:半\s*小时|[一二三四五六七八九十两\d]+\s*(?:分钟|小时))|\d{1,2}\s*[:：]\s*\d{2}|\d+(?:\.\d+)?\s*(?:个?百分点|%|％|人(?:次)?|名|位|美元|元|工作日|时(?!间)|点(?:半|钟)?|小时|分钟|天|个?月|年|周|次|日)))/u;

// Highlight printed values without replacing the sentence or implying
// which record supersedes another. All characters come from one excerpt.
export function Printed({
  text,
  target,
  marks,
}: {
  text: string;
  target: Mode;
  marks?: Mark[];
}) {
  if (marks) return originalClauses(text, marks);
  if (!target) return text;
  return text
    .split(values)
    .map((part, index) => (index % 2 ? <mark key={index}>{part}</mark> : part));
}

export function labelFor(target: Mode) {
  switch (target) {
    case "clock":
      return "时间";
    case "people":
      return "人数";
    case "duration":
      return "时长";
    case "money":
      return "金额";
    case "ratio":
      return "比例";
    case "study":
      return "研究设计与结论";
    default:
      return "";
  }
}
