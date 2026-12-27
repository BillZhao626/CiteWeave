import { describe, expect, it } from "vitest";
import { readResult } from "./service";

function sample() {
  return {
    reading: {
      request: { version_ids: ["a", "b"] },
      focus: {
        target: "submissions",
        origin: "explicit",
        topic: "乘车登记",
        facets: [{ name: "乘车登记", alternatives: ["乘车登记"] }],
      },
      documents: [
        {
          source: {
            version_id: "a",
            kind: "VENDOR_CONTRIBUTION",
            format: "DOCX",
            identity: "E1",
            matched: 1,
          },
          found: [],
          points: [
            { category: "proposal", labels: ["E2"], continuation: [] },
            {
              category: "proposal",
              labels: ["E4", "E5"],
              continuation: [],
              proposal_heading: {
                label: "E4",
                level: 2,
                revision: "word-opening-v1",
                styles_sha256: "a".repeat(64),
              },
            },
          ],
        },
        {
          source: {
            version_id: "b",
            kind: "VENDOR_CONTRIBUTION",
            format: "DOCX",
            identity: "E3",
            matched: 0,
          },
          found: [],
          points: [],
        },
      ],
      references: [
        ["a", 1],
        ["a", 7],
        ["b", 1],
        ["a", 2],
        ["a", 3],
      ].map(([version_id, ordinal], i) => ({
        version_id,
        ordinal,
        label: "E" + (i + 1),
      })),
      claims: [
        { labels: ["E1", "E2"], quotes: ["E2"] },
        { labels: ["E1", "E4", "E5"], quotes: ["E5"] },
      ],
    },
    excerpts: [
      { label: "E4", text: "乘车登记" },
      { label: "E5", text: "建议：上车时只出示号码牌。" },
    ],
  };
}
function check(x: ReturnType<typeof sample>) {
  return readResult(x as unknown as Parameters<typeof readResult>[0]);
}

describe("verified section opener", () => {
  it("keeps a separate quote after a direct hit without changing the hit count", () => {
    expect(check(sample()).reading.documents[0].source.matched).toBe(1);
  });
  it("rejects stale offsets, a different title, an old heading mixed with direct hits or an unsupported count", () => {
    for (const mutate of [
      (v: ReturnType<typeof sample>) => {
        v.reading.references[4].ordinal = 6;
      },
      (v: ReturnType<typeof sample>) => {
        v.excerpts[0].text = "所有乘车登记方式";
      },
      (v: ReturnType<typeof sample>) => {
        v.reading.documents[0].points[1].proposal_heading!.revision =
          "word-outline-v1";
      },
      (v: ReturnType<typeof sample>) => {
        v.reading.documents[0].source.matched = 0;
      },
      (v: ReturnType<typeof sample>) => {
        v.reading.documents[0].points.reverse();
      },
      (v: ReturnType<typeof sample>) => {
        v.reading.focus.origin = "matched";
      },
      (v: ReturnType<typeof sample>) => {
        v.reading.claims[1].quotes = ["E4"];
      },
      (v: ReturnType<typeof sample>) => {
        v.reading.references[4].version_id = "b";
      },
    ]) {
      const value = sample();
      mutate(value);
      expect(() => check(value)).toThrow("reading_identity_invalid");
    }
  });
});
