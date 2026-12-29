import { researchParagraphs } from "./find-window";
import { api, unwrap, ApiError } from "../api";
import type { components } from "../generated/api";
import { categories, originalHash, samePosition } from "./service";

type Schema = components["schemas"];
export type Topic = Schema["ResearchTopic"];
export type Heading = Schema["TopicHeading"];
export type Change = Schema["UpdateTopic"]["change"];
export type Mutation = { topic: string; body: Schema["UpdateTopic"] };
export type Entry = Schema["Collected"];
export type Material = Entry["material"];
export type Group = Schema["EvidenceGroup"];
export type Quote = Schema["Original"];
export type Location = Schema["Cursor"];
export const researchNames: Record<Group["role"], string> = {
  ...categories,
  source_table: "原表与上下文",
  decision: "记录中的约定",
  passage: "原文段落",
  sheet: "原始表格",
  register: "文件关系",
};
export function evidence(m: Material, label: string) {
  const item = m.originals.find((x) => x.ref.label === label);
  if (!item) throw Error("invalid_topic");
  return item;
}
// Paragraph membership comes from the service's complete_run checks.
// Independently reject separated physical parents, coordinates or versions on display.
export function paragraph(items: Quote[]) {
  if (items.length < 2 || items.length > 6) return;
  const head = items[0].ref;
  let parent = "",
    end = 0,
    text = "";
  for (const [i, { ref, text: t, notation }] of items.entries()) {
    const parts = /^(.+)#representation\[(\d+):(\d+)\]$/u.exec(ref.block_id);
    if (
      ref.cell ||
      !!notation?.length ||
      ref.section !== head.section ||
      !parts ||
      ref.version_id !== head.version_id ||
      ref.location !== head.location ||
      ref.ordinal !== head.ordinal + i ||
      (i && parts[1] !== parent) ||
      Number(parts[2]) !== end ||
      Number(parts[3]) !== end + Array.from(t).length ||
      !t.trim()
    )
      return;
    parent = parts[1];
    end = Number(parts[3]);
    text += t;
  }
  return text;
}
// Search and saved excerpts are server-built from complete native paragraphs.
// One excerpt can contain a heading and several independent paragraphs.
// Never repair, reorder or infer missing pieces in the browser.
const parentPattern =
  /^(word\/document\.xml:\/document\/body\/p\[[1-9]\d*\])#representation\[(\d+):(\d+)\]$/u;
export function readingRows(items: Quote[], passage: boolean) {
  const rows: Quote[][] = [];
  if (!passage) return items.map((q) => [q]);
  for (let i = 0; i < items.length;) {
    const parent = parentPattern.exec(items[i].ref.block_id)?.[1];
    let after = i + 1;
    while (
      parent &&
      after < items.length &&
      parentPattern.exec(items[after].ref.block_id)?.[1] === parent
    )
      after++;
    const row = items.slice(i, after);
    if (parent && paragraph(row)) rows.push(row);
    else rows.push(...row.map((q) => [q]));
    i = after;
  }
  return rows;
}
export function researchError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 403 || error.status === 404 || error.status === 401)
      return "无法访问这条记录。请重新核对工作区与资料权限。";
    if (error.message === "research_revision_changed")
      return "另一处已改动议题。本次修改未提交，下方仍是打开时的内容。先复制未保存的判断，再读取最新记录。";
    if (error.message === "research_anchor_in_use")
      return "仍有判断引用这份材料。请先解除关联或撤回对应判断。";
    if (error.message === "research_already_selected")
      return "所选依据已收录，请检查议题。";
    if (error.status === 413)
      return "这次选的材料过多。请减少选项或分为两个议题。";
    if (error.status === 422) return "请检查标题、判断和已选原文。";
    if (error.status === 409)
      return "记录或原文已变化，本次未提交。请重新读取后核对。";
  }
  return "无法核实当前内容，请检查连接后重新读取。";
}
const base = "/v1/research-topics/{topic_id}";
const config = { cache: "no-store" as const };
export async function listTopics(offset: number, signal: AbortSignal) {
  return unwrap(
    await api.GET("/v1/research-topics", {
      ...config,
      params: { query: { offset } },
      signal,
    }),
  );
}
export async function readTopic(topic_id: string, signal: AbortSignal) {
  const topic = unwrap(
    await api.GET(base, { ...config, params: { path: { topic_id } }, signal }),
  );
  if (topic.topic_id !== topic_id) throw Error("topic_mismatch");
  return topic;
}
export async function choices(
  kb_id: string,
  turn_id: string,
  signal: AbortSignal,
) {
  const items = unwrap(
    await api.GET("/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research", {
      ...config,
      params: { path: { kb_id, turn_id } },
      signal,
    }),
  );
  if (items.reading_id !== turn_id || items.kb_id !== kb_id)
    throw Error("reading_mismatch");
  return items;
}
export async function revise({ topic, body }: Mutation) {
  const data = unwrap(
    await api.PUT(base, {
      ...config,
      params: { path: { topic_id: topic } },
      body,
    }),
  );
  if (data.topic_id !== topic) throw Error("topic_mismatch");
  return data;
}
export async function rememberProgress(then: Topic) {
  const data = unwrap(
    await api.PUT("/v1/research-topics/{topic_id}/progress", {
      ...config,
      params: { path: { topic_id: then.topic_id } },
      body: { revision_id: then.revision_id },
    }),
  );
  if (
    data.topic_id !== then.topic_id ||
    data.revision_id !== then.revision_id ||
    !data.brief?.marked_here ||
    !data.brief.marked_at
  )
    throw Error("unexpected_research_progress");
  return data;
}

export function locate(topic: Topic, pos: Location) {
  const entry = topic.entries.find((e) => e.id === pos.pin_id);
  if (!entry) throw Error("topic_position_missing");
  const cover = entry.openings
    ?.flatMap((x) => x.lines)
    .find((x) => x.ref.label === pos.label);
  const item = cover ?? evidence(entry.material, pos.label);
  const group = entry.material.groups.find(
    (g) =>
      g.source.version_id === item.ref.version_id &&
      (cover || g.labels.includes(pos.label) || g.identity.includes(pos.label)),
  );
  if (!group) throw Error("topic_group_missing");
  return { entry, item, group };
}
export async function contextAt(
  topic: Topic,
  pos: Location,
  center: number | undefined,
  signal: AbortSignal,
) {
  const { item } = locate(topic, pos);
  const window = unwrap(
    await api.GET("/v1/research-topics/{topic_id}/sources/{pin_id}/{label}", {
      ...config,
      params: {
        path: {
          topic_id: topic.topic_id,
          pin_id: pos.pin_id,
          label: pos.label,
        },
        query: { revision_id: topic.revision_id, center },
      },
      signal,
    }),
  );
  const { ref, text } = item;
  const selected = window.blocks.filter((b) => b.selected);
  if (
    window.reference.label !== ref.label ||
    !samePosition(window.reference, ref) ||
    (await originalHash(text)) !== ref.text_sha256 ||
    (center === undefined && selected.length !== 1) ||
    selected.length > 1 ||
    selected.some(
      (b) =>
        b.ordinal !== ref.ordinal ||
        b.text !== text ||
        JSON.stringify(b.notation ?? []) !==
          JSON.stringify(item.notation ?? []) ||
        b.location !== ref.location,
    ) ||
    window.blocks.some((b) => b.ordinal === ref.ordinal && !b.selected)
  )
    throw Error("topic_position_invalid");
  return { ...window, display: await researchParagraphs(window, originalHash) };
}

export function tableReading(entry: Entry, group: Group) {
  const exact = (id: string | null) =>
    id ? evidence(entry.material, id).text : "";
  const rows = group.cells.slice(1).map(([label, ...values]) => ({
    label: label!,
    name: exact(label),
    values,
    role: entry.roles.find((r) => r.label === label)?.kind,
    different: new Set(values.map(exact)).size > 1,
  }));
  const conditions = rows.filter((r) => r.role === "condition");
  const metrics = rows.filter((r) => r.role === "metric");
  const differ = conditions.filter((c) => c.different);
  const warning = differ.length
    ? "所选条件中，" +
      differ.map((c) => c.name).join("、") +
      " 的原文值不同。核对归一化口径后再比较指标。"
    : conditions.length
      ? "选中条件的文字一致。仍需核实单位、测试方法和其他条件。"
      : "请标出测试条件与结果指标。仅凭数值大小无法判断优劣。";
  return { rows, conditions, metrics, warning };
}
