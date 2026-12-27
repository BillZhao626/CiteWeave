import { describe, expect, it } from "vitest";
import { recordSides } from "./source-proof";
import type { Result } from "./service";

// Deliberately reversed uploads, repeated words, and a physically adjacent
// out-of-scope clause. Names and text must not determine the attachment.
function fixture() {
  const point = {
    labels: ["E3", "E4", "E5", "E6", "E7", "E8"],
    continuation: ["E5", "E6", "E7", "E8"],
    record_role: "评估候选",
    category: "decision",
    note: {
      text: "比较两种防护箱。",
      methods: [{ text: "同一试验室。", text_sha256: "hash-E5" }],
    },
  };
  const older = {
    labels: ["E1", "E2"],
    continuation: [],
    record_role: "待定",
    category: "open",
  };
  const labels = ["E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9"];
  return {
    reading: {
      documents: [
        {
          source: {
            version_id: "second",
            kind: "MEETING_RECORD",
            label: "委员会",
          },
          points: [
            point,
            { labels: ["E3", "E9"], continuation: [], record_role: "范围说明" },
          ],
        },
        {
          source: {
            version_id: "first",
            kind: "MEETING_RECORD",
            label: "委员会",
          },
          points: [older],
        },
      ],
      claims: [
        {
          labels: point.labels.slice(),
          text: point.note.text,
          options: ["E6", "E7"],
        },
        { labels: older.labels.slice(), text: "尚未确定。", options: [] },
      ],
      record_digest: {
        order: [1, 0],
        findings: [
          { subject: "包装", anchors: ["E2", "E4", "E6"], kind: "pair" },
        ],
      },
      references: labels.map((label, i) => ({
        label,
        version_id: i < 2 ? "first" : "second",
        location: "正文",
        text_sha256: "hash-" + label,
      })),
    },
    excerpts: labels.map((label) => ({ label, text: "同一试验室。" })),
  } as unknown as Result;
}
const check = (r: Result) =>
  recordSides(r, r.reading.record_digest!.findings[0]);

describe("A finding and the original conditions of its own record", () => {
  it("keeps the literal lead, ordered continuations and claim ownership, excluding headers and neighbours", () => {
    const r = fixture(),
      prior = structuredClone(r);
    const sides = check(r);
    expect(sides.map((d) => d.source.version_id)).toEqual(["first", "second"]);
    expect(sides.map((d) => d.passages.map((p) => p.label))).toEqual([
      ["E2"],
      ["E4", "E5", "E6", "E7", "E8"],
    ]);
    expect(
      sides[1].passages.filter((p) => p.direct).map((p) => p.label),
    ).toEqual(["E4", "E6"]);
    expect(sides[1].passages[1].group).toEqual(r.reading.claims[0].labels);
    expect(sides.map((s) => s.evaluation)).toEqual([false, true]);
    expect(
      sides[1].passages.filter((p) => p.method).map((p) => p.label),
    ).toEqual(["E5"]);
    expect(sides[1].note).toBe("比较两种防护箱。");
    expect(r).toEqual(prior);
  });
  it("keeps exact raw conditions even when there is no translated note", () => {
    const r = fixture();
    r.reading.record_digest!.findings[0].anchors = ["E4"];
    r.reading.documents[0].points[0].note = null;
    const rows = check(r);
    expect(rows).toHaveLength(1);
    expect(rows[0].note).toBeUndefined();
    expect(rows[0].passages.some((t) => t.method)).toBe(false);
    expect(rows[0].passages).toHaveLength(5);
  });
  it.each<[string, (r: Result) => void]>([
    [
      "cross-version continuation",
      (r) => {
        r.reading.references[4].version_id = "first";
      },
    ],
    [
      "truncated suffix",
      (r) => {
        r.reading.documents[0].points[0].continuation.pop();
      },
    ],
    [
      "foreign anchor",
      (r) => {
        r.reading.record_digest!.findings[0].anchors.push("E9");
      },
    ],
    [
      "missing lead",
      (r) => {
        r.reading.record_digest!.findings[0].anchors = ["E5", "E6"];
      },
    ],
    [
      "boundary containing a lead",
      (r) => {
        r.reading.record_digest!.findings[0].kind = "boundary";
      },
    ],
    [
      "bibliographic mention",
      (r) => {
        r.reading.documents[0].points[0].category = "mention";
      },
    ],
    [
      "not a meeting record",
      (r) => {
        r.reading.documents[0].source.kind = "VENDOR_CONTRIBUTION";
      },
    ],
    [
      "duplicate point",
      (r) => {
        const d = r.reading.documents[0];
        d.points.push(structuredClone(d.points[0]));
      },
    ],
    [
      "duplicate claim",
      (r) => {
        r.reading.claims.push(structuredClone(r.reading.claims[0]));
      },
    ],
    [
      "duplicate source",
      (r) => {
        r.reading.record_digest!.order = [0, 0];
      },
    ],
    [
      "duplicated version",
      (r) => {
        r.reading.documents[1].source.version_id = "second";
      },
    ],
    [
      "missing raw line",
      (r) => {
        r.excerpts.splice(6, 1);
      },
    ],
    [
      "reused label",
      (r) => {
        r.excerpts.push({ ...r.excerpts[0] });
      },
    ],
    [
      "two candidate captions",
      (r) => {
        r.reading.claims[0].options.push("E9");
      },
    ],
    [
      "detached translation",
      (r) => {
        r.reading.claims[0].text = "已获通过。";
      },
    ],
    [
      "method moved",
      (r) => {
        r.reading.documents[0].points[0].note!.methods[0].text_sha256 =
          "hash-E6";
      },
    ],
    [
      "only a prior short record",
      (r) => {
        r.reading.record_digest!.findings[0].anchors = ["E2"];
      },
    ],
  ])("withholds the extra view for %s", (_, edit) => {
    const r = fixture();
    edit(r);
    expect(check(r)).toEqual([]);
  });
});
