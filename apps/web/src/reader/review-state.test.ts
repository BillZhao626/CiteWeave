import { describe, it, expect } from "vitest";
import { pageReview, updateLabel } from "./review-state";
import type { Topic } from "./research-data";

const one = { version_id: "source-1", sequence: 1, latest_sequence: 2 };
const selected = { ...one, selected_version_id: "source-2" };
function sample(
  updates: (typeof one | typeof selected)[],
  opts: { checked?: boolean; changed?: boolean; pages?: boolean } = {},
) {
  return {
    pdf_areas: opts.pages ?? true,
    changed: opts.changed ?? false,
    entries: updates.map((u) => ({ updates: [u] })),
    note: { checked: opts.checked ?? true },
  } as unknown as Topic;
}
describe("version hints describe personal review and its limits", () => {
  it("keeps legacy text and single-edition PDF topics on their existing path", () => {
    expect(pageReview(sample([one], { pages: false }))).toBeUndefined();
    expect(pageReview(sample([]))).toBeUndefined();
    expect(updateLabel([])).toBe("");
  });
  it("an earlier check did not include the new edition", () => {
    expect(pageReview(sample([one]))).toMatchObject({
      missing: true,
      label: "仅核过原有选区",
    });
    expect(updateLabel([one])).toContain("有新版 v2");
    expect(pageReview(sample([one], { checked: false }))?.label).toBe(
      "待我核对",
    );
  });
  it("keeps selection, confirmation and the next update distinct", () => {
    expect(pageReview(sample([selected], { changed: true }))?.hint).toContain(
      "复核",
    );
    expect(pageReview(sample([selected], { checked: false }))?.hint).toContain(
      "各自的条件",
    );
    expect(updateLabel([selected])).toContain("另有标记 v2");
    const checked = pageReview(sample([selected, selected]));
    expect(checked).toEqual({
      missing: false,
      hint: "",
      label: "已核对所选原文 · v1、v2",
    });
    const changedAgain = { ...one, latest_sequence: 3 };
    expect(pageReview(sample([changedAgain]))?.hint).toContain("v3");
  });
  it("a numerically matching edition on a different document cannot cover an open update", () => {
    const another = { ...one, version_id: "other-1" };
    expect(pageReview(sample([selected, another]))).toMatchObject({
      missing: true,
    });
    expect(pageReview(sample([one], { changed: true }))?.label).toBe("原记录");
  });
});
