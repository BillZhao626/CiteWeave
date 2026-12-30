// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MarkedText, NumericLines } from "./numeric-lines";
import { numericView, passage } from "./numeric-view";
import type { Quote } from "./research-data";
import { figureMatches, figures } from "./source-rows";

afterEach(cleanup);

const base = "word/document.xml:/document/body/p[2]";
function original(text: string, ordinal = 1, start?: number): Quote {
  return {
    text,
    ref: {
      ordinal,
      label: "X" + ordinal,
      version_id: "one",
      location: "正文 ¶2",
      block_id:
        start === undefined
          ? base
          : base +
            "#representation[" +
            start +
            ":" +
            (start + Array.from(text).length) +
            "]",
      text_sha256: "0".repeat(64),
      section: "",
      evidence_ids: ["only"],
    },
  };
}

function search(query: string, ...originals: Quote[]) {
  return {
    version: { format: "DOCX" },
    request: { query },
    candidates: [
      {
        material: { groups: [{ role: "passage" }], originals },
        from_source: ["16", "24"],
      },
    ],
  } as Parameters<typeof numericView>[0];
}

const segmenter = new Intl.Segmenter("und", { granularity: "sentence" });
const windowFor = (text: string, q: string) =>
  passage(text, new Set(figures(q)), segmenter);

describe("reading the numbers in a single original paragraph", () => {
  it("keeps UTF-16 mark indices after a non-BMP glyph and the original spelling of each value", () => {
    const text = "🧪 X12-B7 · 0.080, −2.8, +1.3, 7E-2";
    const hits = Array.from(figureMatches(text));
    expect(hits.map((m) => text.slice(m.index, m.index + m[0].length))).toEqual(
      ["0.080", "−2.8", "+1.3", "7E-2"],
    );
    const p = windowFor(text, "+1.3 与 −2.8")!;
    const { container } = render(<MarkedText passage={p} />);
    expect(container.textContent).toBe(text);
    expect(
      Array.from(container.querySelectorAll("mark"), (v) => v.textContent),
    ).toEqual(["−2.8", "+1.3"]);
  });
  it.each([
    ["66 MHz or 74 MHz", "166 MHz and 74 MHz"],
    ["6 and 12", "6.5 and 12.6"],
    ["7 and 8", "−7 and 8"],
    ["7 and 8", "7E-3 and 8"],
    ["7.0 and 8", "7.00 and 8"],
    ["91 and 82", "AX91 and 82"],
    ["32 and 12", "32 and 1.12"],
    ["32 or 32", "32 or 32"],
  ])("matches both spellings for %s without treating %s as a hit", (q, t) => {
    expect(windowFor(t, q)).toBeUndefined();
  });
  it("shows the opening, previous sentence and selected sentence separately from the uncut text", () => {
    const text =
      "仅在室内测量。仪器处于静置状态。两种模式都未启用放大器。结果为 15 和 19 dB。其他测试中，15 dB 不再适用。";
    const p = windowFor(text, "19 与 15 dB")!;
    expect(p.more).toBe(true);
    const { container } = render(
      <NumericLines passage={p} location="正文 ¶2" />,
    );
    expect(container.querySelector(".ev-near")?.textContent).toBe(
      "两种模式都未启用放大器。结果为 15 和 19 dB。",
    );
    expect(container.querySelector(".ev-lead")?.textContent).toBe(
      "仅在室内测量。",
    );
    expect(container.querySelector(".ev-gap")).toBeTruthy();
    expect(container.textContent).toContain("省略处也有命中");
  });
  it("preserves adjacent conditions, shared units and exact negative phrases", () => {
    const text =
      "Not a field measurement. No change at 63 MHz. The estimate at 71 MHz was also unchanged.";
    const p = windowFor(text, "71 / 63")!;
    expect(p.start).toBe(0);
    expect(p.end).toBe(text.length);
    expect(p.more).toBe(false);
  });
  it("does not join material from two paragraphs, missing pieces, versions or cells", () => {
    const a = original("𠀀 16 ", 1, 0),
      b = original("和 24", 2, 5);
    const view = (...xs: Quote[]) => numericView(search("16 与 24", ...xs));
    expect(view(a, b)?.rows.get(a)?.text).toBe(a.text + b.text);
    expect(view(original("16"), original("24", 2))).toBeUndefined();
    expect(view(a, original(b.text, 2, 8))).toBeUndefined();
    expect(
      view(a, { ...b, ref: { ...b.ref, version_id: "two" } }),
    ).toBeUndefined();
    expect(view(original("16 and 24", 1, 0))).toBeUndefined();
    const combined = original("16 and 24");
    expect(
      view({
        ...combined,
        ref: {
          ...combined.ref,
          cell: { row: 1, column: 1, frame: "metadata" },
        },
      }),
    ).toBeUndefined();
    expect(
      view({ ...combined, notation: [{ kind: "sup", value: "24" }] }),
    ).toBeUndefined();
    expect(
      view({ ...combined, ref: { ...combined.ref, block_id: "pdf:p2" } }),
    ).toBeUndefined();
  });
  it("retains all matched paragraphs in source order, ignores any borrowed numbers, and never mutates a quote", () => {
    const a = original("16 and 24 mW");
    const b = original("24 mV then 16 mW", 2);
    b.ref.block_id = "word/document.xml:/document/body/p[3]";
    const data = search("16 and 24", a, b);
    const before = JSON.stringify(data);
    expect(Array.from(numericView(data)!.rows.keys())).toEqual([a, b]);
    expect(JSON.stringify(data)).toBe(before);
    expect(numericView(search("Which device?", a, b))).toBeUndefined();
    expect(numericView(search("16 at another site?", a, b))).toBeUndefined();
  });
});
