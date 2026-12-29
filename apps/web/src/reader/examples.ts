import { api, unwrap } from "../api";

import type { paths } from "../generated/api";

type ExampleQuery = NonNullable<
  paths["/v1/reading-examples"]["get"]["parameters"]["query"]
>;
export type ExampleSet = NonNullable<ExampleQuery["collection"]>;

// Both optional parts of the field study use the existing library identity.
// The selected versions for the next question still come from this upload only.
const windhaven = {
  name: "风港无线 · 会议与提案",
  blurb: "虚构的无线试验，两份报告草案和两份提案。",
  key: "reading-original-briefing-1",
} as const;

export const trials = {
  library: {
    size: 2,
    name: "河岸书房 · 试读",
    blurb: "两份虚构会议纪要，用于核对文档变化。",
    key: "reading-original-examples-1",
    title: "试读两次会议纪要",
    intro: "预填问题 · 开始对读后可编辑",
    question: "这次跟上次比，主要改了什么？",
  },
  project: {
    size: 4,
    name: "岛站通信 · 试读",
    blurb: "虚构的试点会议报告和两份署名提案。",
    key: "reading-original-project-1",
    title: "试读会议报告与提案",
    intro: "下一步核对分组，先选第 18 次报告 · 问题可编辑",
    question: "这次会议主要定了什么？还有什么没定？",
  },
  reports: {
    size: 2,
    name: "风港无线 · 报告试读",
    blurb: "虚构的园区无线工作组两次例会草案。",
    key: "reading-original-reports-1",
    title: "告警回传，会上定了什么？",
    intro: "先读第 8 次报告 · 追问时可加选第 7 次",
    question: "这次会议主要讨论了哪些告警回传问题？",
  },
  positions: {
    size: 2,
    name: "风港无线 · 提案试读",
    blurb: "虚构的园区试验中两家不同的意见。",
    key: "reading-original-positions-1",
    title: "两方意见，依据在哪里？",
    intro: "先比较两家 · 再选一家追问原因",
    question: "两家对告警重传的建议有什么不同？",
  },
  briefing: {
    size: 4,
    ...windhaven,
    title: "两家怎么提，会里怎么定？",
    intro: "先核对四份原稿，再选公司和会议 · 每一问都可编辑",
    question: "这几份材料的署名和用途分别是什么？",
  },
  field: {
    ...windhaven,
    size: 2,
    title: "多重发两次，值得吗？",
    intro: "在同一示例库添加场测表 · 试读时先点「比较原表」，自行选择记录",
    question: "早班多重发两次，送达率和时延各差多少？这两组能直接比吗？",
  },
  forum: {
    size: 3,
    name: "夜读提案 · 试读",
    blurb: "三份虚构的社区提案，用于比较各方建议。",
    key: "reading-original-forum-1",
    title: "试读三份署名提案",
    intro: "开始对读后，先按原文核对三家署名 · 问题可编辑",
    question: "这几家分别提了什么建议？",
  },
} as const satisfies Record<
  ExampleSet,
  {
    size: number;
    name: string;
    blurb: string;
    key: string;
    title: string;
    intro: string;
    question: string;
  }
>;

function isExampleSet(value: unknown): value is ExampleSet {
  return (
    typeof value === "string" &&
    Object.prototype.hasOwnProperty.call(trials, value)
  );
}

// Carry version identities, never an answer or assumed source roles. Resolve
// current READY status in the reader before allowing these selections.
export function firstPair(state: unknown, kb: string) {
  if (
    !state ||
    typeof state !== "object" ||
    !("exampleKb" in state) ||
    state.exampleKb !== kb ||
    !("exampleIds" in state)
  )
    return null;
  const ids = state.exampleIds;
  const collection = "exampleSet" in state ? state.exampleSet : "library";
  if (!isExampleSet(collection)) return null;
  if (
    !Array.isArray(ids) ||
    ids.length !== trials[collection].size ||
    new Set(ids).size !== ids.length ||
    !ids.every((id): id is string => typeof id === "string" && !!id)
  )
    return null;
  return {
    turn: "",
    ids: collection === "reports" ? ids.slice(0, 1) : ids,
    order: ids,
    trial: true,
    collection,
  };
}

// The walkthrough is an optional prompt sheet. IDs come from the ordinary
// upload flow. Only a reader's explicit submission can create a new turn.
const firstAuthor = "第一家为什么这么建议？";
const practice = {
  briefing: [
    {
      select: [2, 3],
      scope: "比较两份提案",
      question: trials.positions.question,
    },
    { select: [2], scope: "只看苔桥无线", question: firstAuthor },
    {
      select: [0],
      scope: "换到第 8 次草案",
      question: "会上已经同意重发三次了吗？",
    },
  ],
  reports: [
    {
      select: [0],
      scope: "保留本次草案",
      question: "短的 ACK 怎么处理，定了吗？",
    },
    {
      select: [0, 1],
      scope: "加选上次草案",
      question: "上次也提过这个问题吗？",
    },
  ],
  positions: [
    { select: [0], scope: "只选第一家", question: firstAuthor },
    { select: [0, 1], scope: "选回两家", question: "这些建议已经被采纳了吗？" },
  ],
} as const;

// Keep optional navigation hints in this browser history entry only. No
// example marker, role, step number or suggested answer goes to the reader.
export function practiceStep(state: unknown, kb: string, turn: string) {
  const start = firstPair(state, kb);
  if (!start || typeof state !== "object" || !state) return null;
  const { collection, order } = start;
  if (
    collection !== "reports" &&
    collection !== "positions" &&
    collection !== "briefing"
  )
    return null;
  const steps = practice[collection];
  const at = "practiceIndex" in state ? state.practiceIndex : 0;
  if (
    typeof at !== "number" ||
    !Number.isInteger(at) ||
    at < 0 ||
    at > steps.length
  )
    return null;
  if (
    at === 0
      ? !!turn
      : !turn || !("practiceTurn" in state) || state.practiceTurn !== turn
  )
    return null;
  const item = at === 0 ? null : steps[at - 1];
  const ids = item ? item.select.map((i) => order[i]) : start.ids;
  return {
    item,
    ids,
    order,
    // A changed question leaves the practice flow, even on the same files.
    // This compares the saved request with the editable suggestion only in the UI.
    after(id: string, submitted: string[], question: string) {
      if (
        !id ||
        id === turn ||
        at === steps.length ||
        question !== (item?.question ?? trials[collection].question) ||
        ids.length !== submitted.length ||
        !ids.every((v, i) => submitted[i] === v)
      )
        return undefined;
      return {
        exampleKb: kb,
        exampleSet: collection,
        exampleIds: order,
        practiceIndex: at + 1,
        practiceTurn: id,
      };
    },
  };
}

export async function exampleFiles(
  { signal }: { signal: AbortSignal },
  collection: ExampleSet = "library",
) {
  const data = unwrap(
    await api.GET("/v1/reading-examples", {
      signal,
      params: { query: { collection } },
    }),
  );
  if (
    data.length !== trials[collection].size ||
    new Set(data.map((d) => d.source_sha256)).size !== data.length ||
    new Set(data.map((d) => d.filename)).size !== data.length
  )
    throw Error("incomplete_examples");
  return Promise.all(
    data.map(async (original) => {
      if (
        !/^[^/\\]+\.docx$/iu.test(original.filename) ||
        !original.content_base64 ||
        original.content_base64.length > 65536
      )
        throw Error("invalid_example");
      const bytes = Uint8Array.from(atob(original.content_base64), (s) =>
        s.charCodeAt(0),
      );
      const hash = await crypto.subtle.digest("SHA-256", bytes);
      const sha = Array.from(new Uint8Array(hash), (v) =>
        v.toString(16).padStart(2, "0"),
      ).join("");
      if (sha !== original.source_sha256) throw Error("example_mismatch");
      const file = new File([bytes], original.filename, {
        type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      });
      return { file, sha };
    }),
  );
}
