import { describe, it, expect } from "vitest";
import { originalHash, type Brief } from "./service";
import type { Material, Topic } from "./research-data";
import {
  boundsOf,
  continuePage,
  unscale,
  verifyAreaTopic,
  verifyArea,
  type Place,
} from "./pdf-area-data";

const file = "a".repeat(64);
const page = {
  format: "PDF",
  version_id: "b",
  source_sha256: file,
  canonical_sha256: "c".repeat(64),
  review_pages: 22,
};
const b = {
  kb_id: "a",
  thread_id: "t",
  id: "2",
  request: { expected_head: "1", version_ids: ["b"] },
  documents: [{ source: page }],
} as Brief;
const last: Place = {
  kb: "a",
  thread: "t",
  turn: "1",
  version: "b",
  file,
  page: 6,
};

describe("bounded viewport", () => {
  it("resumes a physical page on direct continuation, without carrying a quote", () => {
    expect(continuePage(b, last)).toBe(6);
    expect(continuePage(b)).toBe(1);
    expect(
      continuePage(
        { ...b, request: { ...b.request, reply_to: last.turn } },
        last,
      ),
    ).toBe(1);
  });
  it.each([
    { version: "other" },
    { file: "d".repeat(64) },
    { turn: "9" },
    { thread: "9" },
    { kb: "9" },
    { page: 23 },
    { page: 2.4 },
  ])("drops out-of-scope viewport %o", (patch) => {
    expect(continuePage(b, { ...last, ...patch })).toBe(1);
  });
  it("projects back to the same region regardless of drag direction or zoom", () => {
    const area = boundsOf(1.01, 0.81342, -0.01, 0.04286);
    expect(area).toEqual(boundsOf(0, 0.04286, 1, 0.81342));
    expect(unscale(area)).toEqual({
      left: 0,
      top: 0.0429,
      right: 1,
      bottom: 0.8134,
    });
  });
});
async function marked() {
  const area = {
    bottom: 9600,
    left: 0,
    page: 4,
    right: 7600,
    source_sha256: file,
    top: 4100,
    version_id: page.version_id,
  };
  const key = "area-" + (await originalHash(JSON.stringify(area)));
  const source = {
    canonical_sha256: page.canonical_sha256,
    format: page.format,
    review_pages: page.review_pages,
    sequence: 1,
    source_sha256: file,
    version_id: page.version_id,
  };
  const group = { area, key, labels: [key], role: "pdf_area", source };
  return {
    reading_id: "2",
    groups: [group],
    originals: [],
    evidence_digest: await originalHash(JSON.stringify(["2", [group], []])),
  } as unknown as Material;
}
describe("a manually marked original is not a text citation", () => {
  it("checks the original version, position, group, receipt and marker", async () => {
    const m = await marked();
    expect(await verifyArea(m)).toBe(m.groups[0]);
    const topic = {
      pdf_areas: true,
      pins: 1,
      entries: [{ id: "3", material: m, updates: [] }],
      marker: { pin_id: "3", label: m.groups[0].key },
    } as unknown as Topic;
    await verifyAreaTopic(topic);
    const source = m.groups[0].source;
    const misplaced = {
      ...topic.entries[0],
      updates: [
        {
          version_id: source.version_id,
          sequence: source.sequence,
          latest_sequence: 2,
          selected_version_id: "absent",
        },
      ],
    };
    await expect(
      verifyAreaTopic({ ...topic, entries: [misplaced] }),
    ).rejects.toThrow("invalid_pdf_update");
    await expect(
      verifyAreaTopic({ ...topic, pdf_areas: false }),
    ).rejects.toThrow();
    await expect(
      verifyAreaTopic({ ...topic, marker: { ...topic.marker, pin_id: "2" } }),
    ).rejects.toThrow();
    await expect(verifyArea({ ...m, reading_id: "1" })).rejects.toThrow();
    await expect(
      verifyArea({ ...m, originals: [{} as Material["originals"][number]] }),
    ).rejects.toThrow();
    for (const change of [
      { version_id: "other" },
      { page: 2 },
      { left: 10 },
      { right: 8.3 },
      { bottom: 0 },
      { source_sha256: "x".repeat(64) },
    ]) {
      const g = m.groups[0];
      await expect(
        verifyArea({
          ...m,
          groups: [{ ...g, area: { ...g.area!, ...change } }],
        }),
      ).rejects.toThrow();
    }
  });
});
