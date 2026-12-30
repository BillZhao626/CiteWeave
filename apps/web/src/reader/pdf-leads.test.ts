import { describe, it, expect } from "vitest";
import { verifiedLeads, nextPlaces, shortcuts, type Lead } from "./pdf-leads";
import type { Brief } from "./service";

const hash = "f".repeat(64);
const brief = {
  id: "u",
  request: { version_ids: ["v"], question: "感应器 gain 21.7, gain, W / dB" },
  documents: [
    {
      source: {
        format: "PDF",
        version_id: "v",
        source_sha256: hash,
        canonical_sha256: "e".repeat(64),
        review_pages: 6,
      },
    },
  ],
} as Brief;
const place = { page: 4, y: 3204, label: "表2", terms: ["gain"] };
const reply = {
  reading_id: "u",
  version_id: "v",
  source_sha256: hash,
  locations: [place],
};

describe("local page suggestions", () => {
  it("limits suggestions to two additional pages without re-ranking when clicked", () => {
    const positions = [place, { ...place, page: 3 }, { ...place, page: 2 }];
    const same = verifiedLeads(brief, { ...reply, locations: positions });
    expect(nextPlaces(same, 4).map((v) => v.page)).toEqual([3, 2]);
    expect(nextPlaces(same, 1).map((v) => v.page)).toEqual([4, 3]);
    expect(same.map((v) => v.page)).toEqual([4, 3, 2]);
  });
  it("retains existing shortcuts and accepts independent numbered locations", () => {
    expect(shortcuts(brief.request.question)).toEqual(["gain", "21.7", "dB"]);
    expect(
      verifiedLeads(brief, {
        ...reply,
        locations: [{ ...place, label: "图7", terms: [] }],
      }),
    ).toHaveLength(1);
    expect(verifiedLeads(brief, { ...reply, locations: [] })).toEqual([]);
  });
  it.each([
    { reading_id: "other" },
    { version_id: "old" },
    { source_sha256: "1".repeat(64) },
    { locations: [place, place] },
  ])("refuses stale or duplicate locations", (change) => {
    expect(() => verifiedLeads(brief, { ...reply, ...change })).toThrow();
  });
  it.each([
    { page: 0 },
    { page: 7 },
    { y: 10001 },
    { y: -1 },
    { y: 5.3 },
    { label: "unverified result" },
    { label: null, terms: [] },
    { terms: ["not in the question"] },
    { terms: ["gain", "gain"] },
  ])("rejects unsafe context and unusable markers", (change) => {
    const bad: Lead = { ...place, ...change };
    expect(() =>
      verifiedLeads(brief, { ...reply, locations: [bad] }),
    ).toThrow();
  });
});
