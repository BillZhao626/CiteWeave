import { describe, expect, it } from "vitest";
import type { Result } from "./service";
import { annotationSides, findingSides } from "./source-proof";

function record() {
  const fact = {
    kind: "pair",
    subject: "读者证",
    text: "试验方案",
    anchors: ["B", "C", "D", "G"],
  };
  const ids = ["B", "C", "D", "E", "F", "G", "H"];
  const result = {
    reading: {
      id: "read",
      record_digest: { order: [1, 0], findings: [fact] },
      documents: [
        {
          source: { version_id: "v2", label: "第二次" },
          points: [
            { labels: ids.slice(1, 6), continuation: ids.slice(2, 6) },
            { labels: ["H"], continuation: [] },
          ],
        },
        {
          source: { version_id: "v1", label: "第一次" },
          points: [{ labels: ["B"], continuation: [] }],
        },
      ],
      references: ids.map((label, i) => ({
        label,
        version_id: i ? "v2" : "v1",
        location: "¶" + i,
      })),
      claims: [
        { labels: ids.slice(1, 6), options: ["D", "E", "F"] },
        { labels: ["H"], options: [] },
      ],
    },
    excerpts: ids.map((label) => ({ label, text: "保留原句" })),
  } as unknown as Result;
  return result;
}
const display = (r: Result) =>
  findingSides(r, r.reading.record_digest!.findings[0]);

describe("Originals grouped by signed finding", () => {
  it("keeps report order, the exact shortlist and the original citation groups", () => {
    const r = record();
    const before = structuredClone(r);
    const sides = display(r);
    expect(sides.map((x) => x.source.label)).toEqual(["第一次", "第二次"]);
    expect(sides[1].passages.map((p) => p.label)).toEqual([
      "C",
      "D",
      "E",
      "F",
      "G",
    ]);
    expect(
      sides[1].passages.filter((p) => p.direct).map((p) => p.label),
    ).toEqual(["C", "D", "G"]);
    expect(sides[1].passages[1].group).toEqual(["B", "C", "D", "G"]);
    expect(sides[1].passages[2].group).toEqual(["C", "D", "E", "F", "G"]);
    expect(r).toEqual(before);
  });
  it("does not borrow a list from a nearby line with the same wording", () => {
    const r = record();
    r.reading.record_digest!.findings[0].anchors = ["B", "C"];
    expect(
      display(r)
        .flatMap((s) => s.passages)
        .map((x) => x.label),
    ).toEqual(["B", "C"]);
    r.reading.record_digest!.findings[0].anchors = ["C", "G"];
    expect(display(r)).toEqual([]);
  });
  it("calls a list a single-source list if only the later source is cited", () => {
    const r = record();
    r.reading.record_digest!.findings[0].anchors = ["C", "D", "F", "G"];
    const sides = display(r);
    expect(sides).toHaveLength(1);
    expect(sides[0].passages.map((p) => p.label)).toEqual([
      "C",
      "D",
      "E",
      "F",
      "G",
    ]);
  });
  it.each([
    [
      "different version",
      (r: Result) => {
        r.reading.references[3].version_id = "v1";
      },
    ],
    [
      "unknown paragraph",
      (r: Result) => {
        r.excerpts.splice(3, 1);
      },
    ],
    [
      "missing condition",
      (r: Result) => {
        r.reading.documents[0].points[0].continuation.shift();
      },
    ],
    [
      "repeated label",
      (r: Result) => {
        r.reading.references.push(r.reading.references[0]);
      },
    ],
    [
      "duplicate original",
      (r: Result) => {
        r.excerpts.push(r.excerpts[0]);
      },
    ],
    [
      "ambiguous list",
      (r: Result) => {
        r.reading.claims.push(r.reading.claims[0]);
      },
    ],
    [
      "duplicate entry",
      (r: Result) => {
        r.reading.claims[0].options.push("D");
      },
    ],
    [
      "unknown order",
      (r: Result) => {
        r.reading.record_digest!.order = [3, 0];
      },
    ],
    [
      "missing source",
      (r: Result) => {
        r.reading.record_digest!.order = [0];
      },
    ],
  ] as const)("does not extend a finding with %s", (_, damage) => {
    const r = record();
    damage(r);
    expect(display(r)).toEqual([]);
  });
});

function parallel() {
  const names = ["湖滨", "湖滨北"];
  const entries = names.map((name, i) => ({
    source: { label: name, publisher: name, version_id: "v" + i },
    points: [
      {
        labels: ["P" + i, "Q" + i],
        continuation: ["Q" + i],
        note: { text: "应暂缓试行。" },
      },
    ],
  }));
  const ids = entries.flatMap((x) => x.points[0].labels);
  return {
    reading: {
      documents: entries,
      claims: entries.map((d) => ({
        text: d.source.label + " · 建议　应暂缓试行。",
        labels: [...d.points[0].labels],
      })),
      references: ids.map((label) => ({
        label,
        version_id: "v" + label[1],
        location: "¶2",
      })),
    },
    excerpts: ids.map((label) => ({ label, text: "提议原句" })),
  } as unknown as Result;
}
it("uses source identity and keeps dependencies even for identical translations", () => {
  const r = parallel();
  expect(
    annotationSides(r).map((side) => side.passages.map((p) => p.label)),
  ).toEqual([
    ["P0", "Q0"],
    ["P1", "Q1"],
  ]);
  r.reading.documents[0].points.push(r.reading.documents[0].points[0]);
  expect(annotationSides(r)).toEqual([]);
});
it("withholds incomplete, unattributed or cross-version translations", () => {
  const r = parallel();
  r.reading.claims[0].labels.pop();
  expect(annotationSides(r)).toEqual([]);
  const copy = parallel();
  copy.reading.claims[0].labels.push("Q1");
  expect(annotationSides(copy)).toEqual([]);
  const unknown = parallel();
  unknown.reading.documents[0].source.publisher = null;
  expect(annotationSides(unknown)).toEqual([]);
});
