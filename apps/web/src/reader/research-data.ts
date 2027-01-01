import type { QueryClient } from "@tanstack/react-query";
import { verifyAreaTopic, sameArea } from "./pdf-area-data";
import { checkDiscussions } from "./source-grid";
import { researchParagraphs } from "./find-window";
import { paragraph } from "./source-paragraph";
export { paragraph } from "./source-paragraph";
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
  pdf_area: "原页标记",
};
export function evidence(m: Material, label: string) {
  const item = m.originals.find((x) => x.ref.label === label);
  if (!item) throw Error("invalid_topic");
  return item;
}
// A passage is one reader selection. Never attribute a mixed group to its
// first row, or treat the heading as a new statement about the whole file.
export function passageSection(m: Material, g: Group) {
  if (g.role !== "passage" || g.source.format !== "DOCX" || !g.labels.length)
    return;
  const rows = g.labels.map((k) => evidence(m, k).ref);
  const title = rows[0].section;
  if (
    title?.trim() &&
    rows.every(
      (r) =>
        r.version_id === g.source.version_id && !r.cell && r.section === title,
    )
  )
    return title;
}

export async function checkSourceHeading(
  w: Schema["ReadWindow"],
  center?: number,
) {
  const origin = w.source_heading;
  if (!origin) return;
  const { ref: h, text } = origin;
  const chars = Array.from(text.trim());
  const title =
    chars.length <= 160 ? chars.join("") : chars.slice(0, 159).join("") + "…";
  const cited = w.reference;
  const at = w.blocks.filter((b) => b.ordinal === h.ordinal);
  if (
    !title ||
    !Number.isSafeInteger(h.ordinal) ||
    h.ordinal < 0 ||
    h.ordinal >= cited.ordinal ||
    h.version_id !== cited.version_id ||
    h.block_id === cited.block_id ||
    !h.block_id ||
    !h.location ||
    h.label !== "H" + h.ordinal ||
    h.cell ||
    cited.cell ||
    !h.evidence_ids.length ||
    h.section !== title ||
    cited.section !== title ||
    (await originalHash(text)) !== h.text_sha256 ||
    at.length > 1 ||
    (center === h.ordinal && !at.length) ||
    at.some(
      (b) =>
        !b.heading ||
        b.selected ||
        b.cell ||
        b.location !== h.location ||
        b.text !== text,
    )
  )
    throw Error("topic_position_invalid");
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
    if (error.message === "research_excerpt_unavailable")
      return "这处原文不能组成可收录的完整段落。请继续阅读或回到议题查找。";
    if (error.message === "research_section_browse_disabled")
      return "当前工作台未启用章节浏览。请使用正文查找。";
    if (error.message === "research_source_capture_disabled")
      return "当前工作台未开启原文收录。请回到议题查找。";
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
export function focusedRow(entry: Entry) {
  if (!entry.focus_label) return;
  const { groups, originals } = entry.material;
  const g = groups[0];
  const row = readingRows(originals, true).find(
    (parts) => parts[0].ref.label === entry.focus_label,
  );
  if (
    !row ||
    groups.length !== 1 ||
    g.role !== "passage" ||
    row.some(
      (q) =>
        !g.labels.includes(q.ref.label) ||
        q.ref.version_id !== g.source.version_id ||
        q.ref.cell,
    )
  )
    throw Error("topic_focus_invalid");
  return row;
}

export async function verifiedTopic(topic: Topic) {
  await verifyAreaTopic(topic);
  for (const e of topic.entries) {
    for (const q of focusedRow(e) ?? []) {
      if ((await originalHash(q.text)) !== q.ref.text_sha256)
        throw Error("topic_focus_invalid");
    }
  }
  return checkDiscussions(topic);
}

export const topicListKey = ["reader", "research", "list"] as const;

// An initial list read may predate a successful write. Invalidating alone
// can reuse that in-flight request when there is no data yet. Retire it
// before refreshing active pages or marking a closed picker stale. Never
// cancel a write or infer the contents/order of a page from a single topic.
export async function refreshTopicLists(cache: QueryClient) {
  await cache.cancelQueries({ queryKey: topicListKey });
  await cache.invalidateQueries({ queryKey: topicListKey });
}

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
  return verifiedTopic(topic);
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
  if (
    body.change.kind === "excerpt" &&
    body.change.focus_label &&
    data.revision_id === body.operation_id
  ) {
    const added = data.entries.find((e) => e.id === body.operation_id);
    if (
      added?.focus_label !== body.change.focus_label ||
      added.material.evidence_digest !== body.change.evidence_digest
    )
      throw Error("topic_focus_mismatch");
  }
  if (
    body.change.kind === "pdf_area" &&
    data.revision_id === body.operation_id
  ) {
    const added = data.entries.find(
      (e) => e.id === body.operation_id,
    )?.material;
    if (
      !data.pdf_areas ||
      !added ||
      added.kb_id !== body.change.kb_id ||
      added.reading_id !== body.change.reading_id ||
      !sameArea(added.groups[0]?.area, body.change.area) ||
      added.evidence_digest !== body.change.evidence_digest
    )
      throw Error("unexpected_area_revision");
  }
  if (
    (body.change.kind === "pdf_pair" || body.change.kind === "pdf_spread") &&
    data.revision_id === body.operation_id
  ) {
    const pair = body.change;
    const entries = data.entries;
    if (
      !data.pdf_areas ||
      entries.length !== 2 ||
      entries[0].id !== body.operation_id ||
      data.title !== pair.title ||
      data.pins !== 2 ||
      data.changed ||
      (pair.kind === "pdf_spread"
        ? entries[0].material.reading_id !== entries[1].material.reading_id ||
          (!!pair.reading_id &&
            pair.reading_id !== entries[0].material.reading_id)
        : entries[0].material.reading_id === entries[1].material.reading_id) ||
      entries[0].id === entries[1].id ||
      (data.note?.text ?? null) !== (pair.note ?? null) ||
      data.note?.checked ||
      data.page_navigation?.comparison.length !== 2 ||
      entries.some(
        ({ id, material: m }, i) =>
          m.kb_id !== pair.kb_id ||
          m.question !== pair.question ||
          !sameArea(m.groups[0]?.area, pair.areas[i]) ||
          data.page_navigation?.comparison[i] !== id ||
          (data.note &&
            (data.note.basis.length !== 2 || data.note.basis[i] !== id)),
      )
    )
      throw Error("unexpected_page_pair");
  }
  return verifiedTopic(data);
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
  return verifiedTopic(data);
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
export type SourceRow = Awaited<
  ReturnType<typeof contextAt>
>["display"][number];
type Excerpt = Schema["SourceExcerpt"];

export async function checkPassage(
  candidate: Excerpt,
  source: Group["source"],
  kb: string,
  reading: string,
) {
  const { material: m, span } = candidate;
  const [g] = m.groups;
  if (
    kb !== m.kb_id ||
    reading !== m.reading_id ||
    m.groups.length !== 1 ||
    g.role !== "passage" ||
    span.version_id !== source.version_id ||
    g.source.version_id !== source.version_id ||
    g.source.source_sha256 !== source.source_sha256 ||
    g.source.canonical_sha256 !== source.canonical_sha256 ||
    g.source.sequence !== source.sequence ||
    g.source.filename !== source.filename ||
    g.labels.length !== m.originals.length ||
    g.labels.length !== span.last - span.first + 1 ||
    new Set(g.labels).size !== g.labels.length ||
    !m.originals.length
  )
    throw Error("topic_excerpt_mismatch");
  await Promise.all(
    m.originals.map(async (o, j) => {
      if (
        o.ref.version_id !== span.version_id ||
        o.ref.ordinal !== span.first + j ||
        o.ref.cell ||
        o.ref.label !== g.labels[j] ||
        (await originalHash(o.text)) !== o.ref.text_sha256
      )
        throw Error("topic_excerpt_position_invalid");
    }),
  );
  return { material: m, group: g, span, rows: readingRows(m.originals, true) };
}

// The body is restored on the server. Never trust a range copied from the DOM,
// the active reading, a search hit, or the latest edition of the file.
export async function validateExcerpt(
  candidate: Excerpt,
  topic: Topic,
  pos: Location,
  seen: SourceRow,
) {
  const { entry, group } = locate(topic, pos);
  if (seen.cell || seen.heading) throw Error("topic_excerpt_mismatch");
  const {
    material: m,
    span,
    group: g,
    rows,
  } = await checkPassage(
    candidate,
    group.source,
    entry.material.kb_id,
    entry.material.reading_id,
  );
  const marked = rows.find((r) => r[0].ref.ordinal === seen.ordinal);
  if (
    !marked ||
    marked.length !== seen.fragments.length ||
    marked.some(
      (o, i) =>
        o.ref.location !== seen.location ||
        o.text !== seen.fragments[i].text ||
        o.ref.ordinal !== seen.fragments[i].ordinal ||
        // A pin without formula layout can open the same canonical text
        // in a preview with a validated mathematical rendering.
        (!!seen.fragments[i].notation?.length &&
          JSON.stringify(o.notation ?? []) !==
            JSON.stringify(seen.fragments[i].notation)),
    )
  )
    throw Error("topic_excerpt_text_mismatch");
  return { material: m, span, group: g, rows, focus: marked[0].ref.label };
}

export async function previewExcerpt(
  topic: Topic,
  pos: Location,
  center: number | undefined,
  seen: SourceRow,
  signal: AbortSignal,
) {
  const { group } = locate(topic, pos);
  const result = unwrap(
    await api.POST(
      "/v1/research-topics/{topic_id}/sources/{pin_id}/{label}/excerpt",
      {
        ...config,
        signal,
        params: {
          path: {
            topic_id: topic.topic_id,
            pin_id: pos.pin_id,
            label: pos.label,
          },
        },
        body: {
          revision_id: topic.revision_id,
          version_id: group.source.version_id,
          center,
          ordinal: seen.ordinal,
          text_sha256: await originalHash(seen.text),
        },
      },
    ),
  );
  return validateExcerpt(result, topic, pos, seen);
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
  await checkSourceHeading(window, center);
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
