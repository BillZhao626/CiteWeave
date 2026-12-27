import { describe, expect, it } from "vitest";
import { inlineClaims } from "./inline-claims";
import { kindName, type Result } from "./service";

function record() {
  const actors = ["北门馆", "西门馆"];
  const text = "提议：仅在周二开放。";
  const documents = actors.map((label, i) => ({
    source: { label, identity: "H" + i, version_id: "V" + i },
    points: [
      {
        labels: ["E" + i],
        summary: text,
        category: "proposal",
        continuation: [],
      },
    ],
  }));
  const claims = actors.map((label, i) => ({
    text: label + " · 提议",
    quotes: ["E" + i],
    labels: ["H" + i, "E" + i],
    options: [],
    marks: [],
    assignments: [],
  }));
  const references = actors.flatMap((_, i) =>
    claims[i].labels.map((label) => ({ label, version_id: "V" + i })),
  );
  return {
    reading: { focus: {}, documents, claims, references },
    excerpts: references.map(({ label }) => ({
      label,
      text: label.startsWith("E") ? text : actors[Number(label[1])],
    })),
  } as unknown as Result;
}

describe("inline claims", () => {
  it("keeps two equally worded proposals separate and preserves the full original chains", () => {
    const data = record();
    const plan = inlineClaims(data);
    expect(plan?.size).toBe(2);
    data.reading.documents.forEach((doc, i) =>
      expect(plan?.get(doc.points[0])).toBe(data.reading.claims[i]),
    );
    expect(kindName("VENDOR_CONTRIBUTION")).toBe("署名提案");
  });
  const incompatible: Record<string, (data: Result) => void> = {
    "same text, wrong version": (d) => {
      d.reading.references[1].version_id = "V1";
    },
    "wrong author": (d) => {
      d.reading.claims[0].text = d.reading.claims[1].text;
    },
    "different condition": (d) => {
      d.reading.documents[0].points[0].summary = "提议：每天开放。";
    },
    "missing source": (d) => {
      d.excerpts.shift();
    },
    "repeated label": (d) => {
      d.reading.references.push(d.reading.references[1]);
    },
    "repeated quote": (d) => {
      d.reading.claims.push(d.reading.claims[0]);
    },
    "duplicate role": (d) => {
      d.reading.documents[0].points.push({
        ...d.reading.documents[0].points[0],
      });
    },
    "another passage": (d) => {
      d.reading.documents[0].points[0].continuation = ["H0"];
    },
    "unrelated author": (d) => {
      d.reading.claims[1].labels[0] = "H0";
    },
    "changed order": (d) => {
      d.reading.claims.reverse();
    },
    "specialized reading": (d) => {
      d.reading.focus.target = "originals";
    },
    "only one eligible quote": (d) => {
      d.reading.claims[0].quotes = [];
    },
    "unrepresented context": (d) => {
      d.reading.documents[0].points[0].labels.unshift("H1");
    },
    "unquoted lead": (d) => {
      d.reading.claims[0].labels.pop();
    },
    "multiple cited passages": (d) => {
      d.reading.claims[0].quotes.push("H0");
    },
  };
  for (const [name, change] of Object.entries(incompatible)) {
    it("leaves both presentations intact for " + name, () => {
      const data = record();
      change(data);
      expect(inlineClaims(data)).toBeUndefined();
    });
  }
});
