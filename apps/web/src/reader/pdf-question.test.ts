import { describe, expect, it } from "vitest";
import {
  afterReceipt,
  priorMark,
  visitFor,
  type NextMark,
} from "./pdf-question";
import type { Brief } from "./service";
import type { Topic } from "./research-data";

const mark: NextMark = {
  from: "before",
  topic: "33a56f20-7a9e-48d8-859e-0428ae3ff8ce",
  entry: "7642275d-7e3d-4bb8-8aad-11a426277f85",
  page: 3,
  version: "paper",
};
const source = {
  version_id: mark.version,
  review_pages: 5,
  source_sha256: "c".repeat(64),
};
const area = {
  version_id: mark.version,
  source_sha256: source.source_sha256,
  page: mark.page,
};
const b = {
  id: "next",
  kb_id: "kb",
  thread_id: "thread",
  request: { expected_head: mark.from, version_ids: [mark.version] },
  documents: [{ source }],
} as Brief;
const group = { source, role: "pdf_area", area };
const item = {
  id: mark.entry,
  material: { reading_id: mark.from, kb_id: b.kb_id, groups: [group] },
};
function topic(patch = {}) {
  return {
    topic_id: mark.topic,
    pdf_areas: true,
    entries: [item],
    ...patch,
  } as unknown as Topic;
}
const saved = afterReceipt(b, mark);
const visit = visitFor(b, saved)!;
describe("a reader-selected original across one question", () => {
  it("keeps only identifiers with the matching receipt, never an inferred selection", () => {
    expect(afterReceipt(b)).toBeUndefined();
    expect(saved).toEqual({
      compareArea: {
        from: mark.from,
        topic: mark.topic,
        entry: mark.entry,
        reading: b.id,
      },
    });
    expect(visit).toBeDefined();
    expect(priorMark(b, visit, topic())?.area).toEqual(area);
  });
  it("rejects a wrong parent, explicit reply, different reading or untrusted locator", () => {
    for (const request of [
      { expected_head: null },
      { expected_head: "other" },
      { reply_to: "somewhere" },
    ]) {
      const next = { ...b, request: { ...b.request, ...request } };
      expect(afterReceipt(next, mark)).toBeUndefined();
      expect(visitFor(next, saved)).toBeUndefined();
      expect(priorMark(next, visit, topic())).toBeUndefined();
    }
    for (const invalid of [
      null,
      {},
      12,
      { compareArea: {} },
      { compareArea: { ...visit, topic: "invalid" } },
      { compareArea: { ...visit, entry: 0 } },
      { compareArea: { ...visit, reading: "other" } },
    ])
      expect(visitFor(b, invalid)).toBeUndefined();
  });
  it("rejects replacements and cross-topic reuse even for equal coordinates", () => {
    for (const patch of [
      { pdf_areas: false },
      { entries: [] },
      { topic_id: "other" },
      { entries: [{ ...item, id: "new pin" }] },
    ])
      expect(priorMark(b, visit, topic(patch))).toBeUndefined();
    for (const replacement of [
      { reading_id: "older" },
      { kb_id: "different" },
      { groups: [{ ...group, role: "table" }] },
      { groups: [{ ...group, area: { ...area, version_id: "other" } }] },
      {
        groups: [
          { ...group, source: { ...source, source_sha256: "f".repeat(64) } },
        ],
      },
    ])
      expect(
        priorMark(
          b,
          visit,
          topic({
            entries: [
              { ...item, material: { ...item.material, ...replacement } },
            ],
          }),
        ),
      ).toBeUndefined();
  });
  it("does not keep a visual carry when the source version, file or scope changes", () => {
    for (const patch of [
      { version_id: "other" },
      { review_pages: 7 },
      { source_sha256: "f".repeat(64) },
    ])
      expect(
        priorMark(
          { ...b, documents: [{ source: { ...source, ...patch } }] } as Brief,
          visit,
          topic(),
        ),
      ).toBeUndefined();
    for (const version_ids of [["other"], [mark.version, "second"]]) {
      const next = { ...b, request: { ...b.request, version_ids } };
      expect(afterReceipt(next, mark)).toBeUndefined();
      expect(priorMark(next, visit, topic())).toBeUndefined();
    }
  });
});
