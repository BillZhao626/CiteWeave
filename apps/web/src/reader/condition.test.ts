import { describe, expect, test } from "vitest";
import { resolveCondition } from "./condition";
import type { Result } from "./service";

function receipt() {
  const text = "📎 Optional: inspection for the following rooms";
  // Original character offsets count the paper clip as a single code point.
  const data = {
    reading: {
      request: { expected_head: "turn", question: "湿度 25% 呢？" },
      focus: { origin: "continued", purpose: "find" },
      references: [{ label: "E4", version_id: "v", location: "¶12" }],
      documents: [
        {
          source: { version_id: "v", label: "Workshop" },
          points: [
            {
              category: "decision",
              labels: ["E3", "E4"],
              continuation: ["E4"],
            },
          ],
        },
      ],
      claims: [{ labels: ["E2", "E3", "E4"] }],
      condition_check: {
        revision: "reading-condition-1",
        action: { label: "E4", start: 12, end: 22 },
        scope: { label: "E4", start: 27, end: 46 },
        outcome: "inside",
        explanation: "只核对数值。",
        terms: [],
      },
    },
    excerpts: [{ label: "E4", text }],
  };
  return data as unknown as Result;
}

describe("a condition requires an original in the displayed claim", () => {
  test("relative ranges use Unicode code points", () => {
    const p = resolveCondition(receipt());
    expect(p?.action).toBe("inspection");
    expect(p?.range).toBe("the following rooms");
    expect(p?.group).toEqual(["E2", "E3", "E4"]);
  });
  test("foreign scope, overlaps, changed references and unproved hints fail closed", () => {
    const edits: ((r: Result) => void)[] = [
      (r) => {
        r.reading.condition_check!.scope.label = "E2";
      },
      (r) => {
        r.reading.condition_check!.scope.end = 600;
      },
      (r) => {
        r.reading.condition_check!.scope.start = 20;
      },
      (r) => {
        r.reading.condition_check!.action.start = -1;
      },
      (r) => {
        r.reading.condition_check!.terms = [["库存", "rooms"]];
      },
      (r) => {
        r.reading.condition_check!.terms = [["湿度", "visits"]];
      },
      (r) => {
        r.reading.documents[0].source.version_id = "v2";
      },
      (r) => {
        r.reading.claims[0].labels = ["E2", "E3"];
      },
      (r) => {
        r.reading.documents[0].points[0].continuation = [];
      },
      (r) => {
        r.reading.request.expected_head = null;
      },
      (r) => {
        r.excerpts = [];
      },
    ];
    for (const edit of edits) {
      const wire = receipt();
      edit(wire);
      expect(() => resolveCondition(wire)).toThrow("reading_identity_invalid");
    }
  });
  test("original replies without the new field require no proof", () => {
    const wire = receipt();
    delete wire.reading.condition_check;
    expect(resolveCondition(wire)).toBeUndefined();
  });
});
