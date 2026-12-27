import { api, unwrap } from "../api";

import type { paths } from "../generated/api";

type ExampleQuery = NonNullable<
  paths["/v1/reading-examples"]["get"]["parameters"]["query"]
>;
export type ExampleSet = NonNullable<ExampleQuery["collection"]>;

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
  return { turn: "", ids, order: ids, trial: true, collection };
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
