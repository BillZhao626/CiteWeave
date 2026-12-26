import { checkedKind, displayInfo } from "./reading-headings";
import { readingSets, type History, type Version } from "./service";

export type ScopeOffer = {
  title: string;
  source: "thread" | "catalog" | "headings";
  rows: Version[];
};

// Only a preview. Typing, Enter and navigation must not select sources or send
// this result. The exact ordered version IDs are allowed only on confirmation.
export function scopeOffer(
  raw: string,
  selected: string[],
  versions: Version[],
  trail: History[],
  thread: string,
  head: string,
): ScopeOffer | null {
  const q = raw.normalize("NFKC").replace(/\s+/gu, "");
  if (
    !q ||
    !selected.length ||
    !head ||
    trail[0]?.id !== head ||
    trail[0].thread_id !== thread ||
    /只[看读用按根据]|仅[限看用按根据]|不要|别[换回切看]|不[用想必看比换是要回]|无需|保持|不再|[这本该]份(?:资料|文档|报告|文件)[里中内]/u.test(
      q,
    )
  )
    return null;

  const returning = /回到|回看|翻回|切回|换回|再看(?:那|之前|先前|刚才)/u.test(
    q,
  );
  const comparison =
    /上一?[次回届场](?:会议|会|例会)?/u.test(q) &&
    /比|变化|不同|改动|区别|新增/u.test(q);
  const companies =
    /(?:(?:几|两|二|三|四|[234]|多)家|各)(?:公司|厂商|企业|机构|供应商)|各家|几家/u.test(
      q,
    ) && /提[案件议出了]|建议|主张|观点|看法|方案|意见|分别|对比|比较/u.test(q);
  const reports = /会议报告|会议记录|会议纪要|例会记录|纪要/u.test(q);
  if (
    (!returning && !comparison && !companies) ||
    (companies && (reports || comparison))
  )
    return null;

  const quantity = /([一二两三四五六七八九十]|\d+)(?:份|家|篇|个文件)/u.exec(
    q,
  )?.[1];
  const count = quantity
    ? Number(quantity) || "一二三四".indexOf(quantity.replace("两", "二")) + 1
    : 0;
  if (quantity && (!count || count < 2 || count > 4)) return null;
  const kind = companies
    ? "VENDOR_CONTRIBUTION"
    : reports || comparison
      ? "MEETING_RECORD"
      : null;
  if (!kind && (!count || !/资料|文档|材料|文件|原件|报告|文章/u.test(q)))
    return null;
  const ready = new Map(
    versions.filter((v) => v.status === "READY").map((v) => [v.id, v]),
  );
  if (!selected.every((id) => ready.has(id))) return null;
  const fits = (id: string) => {
    const item = ready.get(id);
    return !kind || (!!item && checkedKind(item) === kind);
  };
  if (!returning) {
    if (comparison && (selected.length !== 1 || !fits(selected[0])))
      return null;
    if (companies && selected.some(fits)) return null;
  }
  const choices = readingSets(versions, trail, thread).filter((group) => {
    if (returning ? !group.seenHere : group.source === "history") return false;
    if (
      (comparison && group.ids.length !== 2) ||
      (count && group.ids.length !== count)
    )
      return false;
    if (comparison && !returning && !group.ids.includes(selected[0]))
      return false;
    return group.ids.every(fits);
  });
  if (choices.length !== 1) return null;
  const ids = choices[0].ids;
  if (
    ids.length === selected.length &&
    ids.every((id) => selected.includes(id))
  )
    return null;
  const rows = ids.map((id) => ready.get(id)!);
  if (companies) {
    const authors = rows.map((v) => displayInfo(v)?.publisher?.trim());
    if (authors.some((a) => !a) || new Set(authors).size !== authors.length)
      return null;
  }
  return {
    source: returning
      ? "thread"
      : choices[0].source === "headings"
        ? "headings"
        : "catalog",
    title: returning
      ? "用回本次对话读过的这组资料？"
      : companies
        ? "改看这些公司的提案？"
        : "要对照这两份会议报告吗？",
    rows,
  };
}
