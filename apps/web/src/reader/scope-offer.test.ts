import { describe, expect, it } from "vitest";
import type { History, Version } from "./service";
import { scopeOffer } from "./scope-offer";

function source(id: string, kind = "MEETING_RECORD", author = "Group " + id) {
  return {
    id,
    document_id: "doc" + id,
    status: "READY",
    filename: "report " + id + ".md",
    sequence: 1,
    source_metadata: {
      kind,
      publisher: author,
      version_label: "record " + id,
      registration: "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
    },
  } as Version;
}
const selected = source("b");
const a = source("a"),
  c = source("c");
const proposals = ["m", "n", "p"].map((x) => source(x, "VENDOR_CONTRIBUTION"));
const all = [selected, a, ...proposals];
const head = {
  id: "now",
  thread_id: "discussion",
  source_count: 1,
  version_ids: ["b"],
} as History;
const past = (...ids: string[]) => ({
  ...head,
  id: "before",
  source_count: ids.length,
  version_ids: ids,
});
function offer(
  question: string,
  chosen = ["b"],
  trail = [head],
  versions = all,
) {
  return scopeOffer(question, chosen, versions, trail, "discussion", "now");
}
describe("follow-up source suggestions", () => {
  it("uses the current record and one registered counterpart, never a guessed chronology", () => {
    const match = offer("和上次会议相比，有哪些变化？");
    expect(match?.source).toBe("catalog");
    expect(match?.rows.map((v) => v.id)).toEqual(["a", "b"]);
    for (const docs of [
      [...all, c],
      [selected, { ...a, document_id: selected.document_id }],
      [selected, { ...a, status: "PENDING" as const }],
      [selected, { ...a, source_metadata: undefined }],
    ]) {
      expect(offer("上次会和本次有什么不同", ["b"], [head], docs)).toBeNull();
    }
    expect(offer("跟上次比呢？", ["m"])).toBeNull();
    expect(offer("跟上次比呢？", ["b", "a"])).toBeNull();
  });
  it("presents a complete group of named contributions and checks the question's count", () => {
    const question = "各家供应商提了哪些建议？";
    expect(offer(question)?.rows).toEqual(proposals);
    expect(offer("三家公司分别提议了什么？")?.rows).toEqual(proposals);
    expect(offer("两家公司的观点有什么不同？")).toBeNull();
    expect(offer(question, ["m", "n"])).toBeNull();
    expect(
      offer(
        question,
        ["b"],
        [head],
        [
          a,
          selected,
          proposals[0],
          source("z", "VENDOR_CONTRIBUTION", "Group m"),
        ],
      ),
    ).toBeNull();
    expect(
      offer(
        question,
        ["b"],
        [head],
        [a, selected, proposals[0], source("z", "VENDOR_CONTRIBUTION", "")],
      ),
    ).toBeNull();
  });
  it("restores only a unique exact set from a verified thread, preserving its A/B order", () => {
    const q = "回到之前两份会议纪要，后面还有哪些事？";
    expect(offer(q, ["m"], [head, past("b", "a")])?.rows).toEqual([
      selected,
      a,
    ]);
    expect(offer(q, ["m"], [head, past("a", "b")])?.source).toBe("thread");
    expect(
      offer(q, ["m"], [head, past("b", "a"), past("a", "c")], [...all, c]),
    ).toBeNull();
    expect(offer(q, ["m"], [head, past("b", "a"), past("a", "b")])).toBeNull();
    expect(offer(q, ["m"], [head, past("a", "unavailable")])).toBeNull();
    expect(
      offer(q, ["m"], [head, { ...past("a", "b"), thread_id: "other" }]),
    ).toBeNull();
    expect(
      offer(q, ["m"], [head, { ...past("a", "b"), source_count: 3 }]),
    ).toBeNull();
    expect(offer(q, ["m"], [past("a", "b")])).toBeNull();
    expect(offer(q, ["m"], [head])).toBeNull();
  });
  it("can return to ordinary documents without relying on filenames or registration", () => {
    const plain = all.map((v) => ({ ...v, source_metadata: undefined }));
    const previous = past("n", "m");
    const q = "再看那两份文档，费用有变化吗？";
    expect(
      offer(q, ["b"], [head, previous], plain)?.rows.map((v) => v.id),
    ).toEqual(["n", "m"]);
    expect(offer(q, ["b"], [head, previous, past("a", "p")], plain)).toBeNull();
    expect(
      offer("回到两份会议报告", ["b"], [head, previous], plain),
    ).toBeNull();
    expect(
      offer(
        q,
        ["b"],
        [head, previous],
        [...plain.filter((v) => v.id !== "m"), { ...plain[2], id: "rev" }],
      ),
    ).toBeNull();
  });
  it.each([
    "只看本场，和上次相比怎么样？",
    "不用切换，跟上次比呢？",
    "先别换资料，几家公司的提案如何？",
    "这份报告里几家公司的观点一致吗？",
    "这次和上一版文档有什么不同？",
    "给我看看上一次记录",
    "两场会议报告中几家公司的提案分歧在哪？",
    "回到之前的议题",
    "换个话题",
    "上行有什么变化？",
    "上次是谁参加？",
    "这份报告叫什么？",
    "上周的变化是什么？",
    "这几项提案通过了吗？",
    "换成五家公司的方案比较",
    "几家公司参加？",
    "不想回到那两份资料",
  ])("keeps the current choice for %s", (q) => {
    expect(offer(q, ["b"], [head, past("m", "n")])).toBeNull();
  });
});
