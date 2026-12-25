import { describe, it, expect } from "vitest";
import { matchedParagraphs } from "./pair-excerpts";

describe("shortcuts to original paragraphs", () => {
  const a = { label: "E7", text: "维修站暂未安排值班。东侧入口仍在讨论。" };
  const b = { label: "E4", text: "东侧入口暂定周五开放。高温天气除外。" };
  it("retains both full paragraphs and source order when a shared start moves", () => {
    expect(matchedParagraphs([a], [b])).toEqual([a, b]);
    expect(matchedParagraphs([b], [a])).toEqual([b, a]);
  });
  it("does not pair identical lines, fragments or repeated boilerplate", () => {
    expect(matchedParagraphs([a], [a])).toBeUndefined();
    expect(
      matchedParagraphs([a], [{ ...b, text: "有条件开放东侧入口。" }]),
    ).toBeUndefined();
    expect(
      matchedParagraphs(
        [a],
        [b, { ...b, label: "E5", text: "东侧入口临时关闭。" }],
      ),
    ).toBeUndefined();
    expect(
      matchedParagraphs([a], [{ ...b, text: b.text + "规定".repeat(60) }]),
    ).toBeUndefined();
    expect(
      matchedParagraphs(
        [a],
        [{ ...b, text: "东侧入口仍在讨论。另一项目已结束。" }],
      ),
    ).toBeUndefined();
  });
  it("skips ambiguous pairs, preserves multiple matches in one paragraph", () => {
    const c = {
      label: "E9",
      text: "Access permits expire in 6 days. Holiday time is excluded.",
    };
    const d = {
      label: "E12",
      text: "Access permits expire in 4 days. Holiday time counts.",
    };
    expect(matchedParagraphs([a, c], [d, b])).toBeUndefined();
    expect(matchedParagraphs([a, c], [d])).toEqual([c, d]);
  });
});
