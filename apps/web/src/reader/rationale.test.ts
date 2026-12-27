import { describe, expect, it } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { readResult, primary } from "./service";
import { RationaleView } from "./rationale";

function fixture() {
  const references = [
    ["E10", 1],
    ["E3", 2],
    ["E5", 7],
    ["E11", 8],
    ["E12", 9],
    ["E13", 15],
    ["E14", 16],
    ["E9", 17],
  ].map(([tag, ordinal]) => ({
    label: String(tag),
    ordinal: Number(ordinal),
    version_id: "v2",
    location: "p" + ordinal,
  }));
  const first = {
    category: "proposal",
    labels: ["E10", "E3", "E5", "E11", "E12"],
    continuation: ["E11", "E12"],
    rationale: "benefits_after",
  };
  const second = {
    category: "proposal",
    labels: ["E10", "E3", "E13", "E14", "E9"],
    continuation: ["E14", "E9"],
    rationale: "criteria_before",
  };
  const points = [first, second];
  return {
    reading: {
      request: {
        version_ids: ["v2"],
        expected_head: "latest",
        reply_to: "original",
      },
      focus: {
        target: "rationale",
        origin: "continued",
        turn_id: "original",
        purpose: "find",
      },
      documents: [
        {
          source: {
            kind: "VENDOR_CONTRIBUTION",
            version_id: "v2",
            identity: "E10",
            publisher: "Garden",
            label: "Garden",
          },
          points,
          found: [],
        },
      ],
      references,
      claims: points.map((p) => ({
        text: "Design",
        labels: [...p.labels],
        quotes: p.labels.slice(2),
      })),
    },
    excerpts: references.map((r) => ({
      label: r.label,
      text: "Exact passage " + r.label,
    })),
  };
}
type Input = ReturnType<typeof fixture>;
const read = (x: Input) =>
  readResult(x as unknown as Parameters<typeof readResult>[0]);
describe("Proposal explanations and their verified source review", () => {
  it("keeps the original anchor on both sides of a list even after a different turn", () => {
    const x = fixture(),
      result = read(x);
    expect(result.reading.documents[0].points.map(primary)).toEqual([
      "E5",
      "E9",
    ]);
    const html = renderToStaticMarkup(
      createElement(RationaleView, { result, show() {} }),
    );
    for (const r of x.excerpts)
      expect(html).toContain('data-ref="' + r.label + '"');
    for (const r of x.excerpts.slice(2)) expect(html).toContain(r.text);
    x.reading.focus.target = "originals";
    expect(read(x).reading.claims).toEqual(x.reading.claims);
  });
  const bad: [string, (x: Input) => void][] = [
    ["stale reply", (x) => (x.reading.request.reply_to = "another")],
    ["missing receipt", (x) => (x.reading.request.expected_head = "")],
    [
      "unsupported role",
      (x) => (x.reading.documents[0].points[0].rationale = "invented"),
    ],
    [
      "wrong scope",
      (x) => (x.reading.documents[0].source.kind = "MEETING_RECORD"),
    ],
    ["wrong author", (x) => (x.reading.documents[0].source.identity = "E3")],
    [
      "observation",
      (x) => (x.reading.documents[0].points[0].category = "observation"),
    ],
    ["unknown purpose", (x) => (x.reading.focus.purpose = "compare")],
    ["another version", (x) => (x.reading.references[5].version_id = "v1")],
    ["list gap", (x) => (x.reading.references[3].ordinal = 30)],
    ["lost condition", (x) => x.reading.claims[0].quotes.pop()],
    [
      "declaration cannot migrate to a reason reply",
      (x) => {
        Object.assign(x.reading.documents[0], {
          declaration: "authored-list-1",
        });
      },
    ],
    ["borrowed body", (x) => (x.reading.claims[1].quotes[0] = "E5")],
    ["reordered excerpts", (x) => x.excerpts.reverse()],
    ["missing byline", (x) => (x.reading.documents[0].source.publisher = "")],
    [
      "unexpected run",
      (x) => (x.reading.documents[0].points[1].rationale = "purpose"),
    ],
    [
      "invalid role for an ordinary response",
      (x) => (x.reading.focus.target = "submissions"),
    ],
    [
      "unknown target",
      (x) => (x.reading.documents[0].points[1].rationale = ""),
    ],
    [
      "source without role",
      (x) => {
        x.reading.focus.target = "originals";
        x.reading.documents[0].points[1].rationale = "";
      },
    ],
  ];
  it.each(bad)("rejects %s", (_, edit) => {
    const x = fixture();
    edit(x);
    expect(() => read(x)).toThrow(/identity/);
  });
});
