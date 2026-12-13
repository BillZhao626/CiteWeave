import { describe, expect, it } from "vitest";
import type { Citation } from "./api";
import { passageSegments, readingPassages } from "./citation-passage";

const text = "  😀 条件甲。接着条件乙。\n未引用例外。  ";
function cite(label: string, quote: string): Citation {
  const start = Array.from(text.slice(0, text.indexOf(quote))).length;
  return {
    label,
    evidence_id: label,
    document_version_id: "v1",
    filename: "original.pdf",
    content_url: "/original",
    span: {
      id: label,
      scope: { workspace_id: "w", kb_id: "k", revision_id: "v1" },
      block_id: "p1",
      source_sha256: "source",
      canonical_text_sha256: "text",
      normalizer_revision: "literal-codepoints-v1",
      start_offset: start,
      end_offset: start + Array.from(quote).length,
      quote,
      quote_sha256: label,
      locator_kind: "paragraph",
      boxes: [],
      support_status: "not_assessed",
    },
  };
}
const first = cite("E1", "条件甲。");
const second = cite("E2", "接着条件乙。");
const context = {
  boundary: "block" as const,
  role: "reading_context_not_additional_support" as const,
  document_version_id: "v1",
  evidence_id: "E1",
  block_id: "p1",
  canonical_text: text,
  canonical_text_sha256: "text",
  source_sha256: "source",
  normalizer_revision: "literal-codepoints-v1",
};

describe("immutable reading context", () => {
  it("reads consecutive published blocks without merging their offsets or identities", () => {
    const next = {
      ...second,
      span: {
        ...second.span,
        block_id: "p2",
        canonical_text_sha256: "second-text",
        start_offset: 0,
        end_offset: Array.from(second.span.quote).length,
      },
    };
    const a = { ...context, canonical_text: "  😀 条件甲。" };
    const b = {
      ...context,
      block_id: "p2",
      canonical_text_sha256: "second-text",
      canonical_text: next.span.quote + "\n未引用例外。",
    };
    const result = readingPassages(
      { ...a, boundary: "published_parent", blocks: [a, b] },
      first,
      [first, next],
    );
    expect(result.segments.map((s) => s.text).join("")).toBe(
      a.canonical_text + "\n" + b.canonical_text,
    );
    expect(result.related).toEqual([first, next]);
    expect(result.related[1].span.start_offset).toBe(0);
    expect(result.related[1].span).toBe(next.span);
    expect(
      result.segments.find((s) => s.text.includes("未引用例外"))?.citations,
    ).toEqual([]);
  });
  it("keeps the whole paragraph including uncited text and codepoint identities after emoji", () => {
    const foreign = {
      ...cite("E3", "未引用例外。"),
      document_version_id: "v2",
    };
    const result = passageSegments(context, first, [first, second, foreign]);
    expect(result.segments.map((s) => s.text).join("")).toBe(text);
    expect(
      result.segments
        .filter((s) => s.citations.length)
        .map((s) => s.text)
        .join(""),
    ).toBe("条件甲。接着条件乙。");
    expect(result.related).toEqual([first, second]);
    expect(
      result.segments.find((s) => s.text.includes("未引用例外"))?.citations,
    ).toEqual([]);
  });
  it("preserves overlapping citations as independent identities", () => {
    const overlap = cite("E4", "条件甲。接着条件乙。");
    const result = passageSegments(context, first, [first, overlap]);
    expect(
      result.segments
        .find((s) => s.text === "条件甲。")
        ?.citations.map((c) => c.label),
    ).toEqual(["E1", "E4"]);
    expect(result.related[1].span).toBe(overlap.span);
  });
  it("does not paint a corrupted quote or a substituted version", () => {
    expect(() =>
      passageSegments(context, first, [
        { ...first, span: { ...first.span, quote: "invented" } },
      ]),
    ).toThrow("逐字范围");
    expect(() =>
      passageSegments({ ...context, document_version_id: "v2" }, first, [
        first,
      ]),
    ).toThrow("身份");
  });
});
