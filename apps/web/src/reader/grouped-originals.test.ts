import { describe, expect, it } from "vitest";
import { readResult } from "./service";

function originalPair() {
  const refs = Array.from({ length: 8 }, (_, i) => ({
    label: "E" + (i + 1),
    version_id: i < 5 ? "a" : "b",
  }));
  const point = (labels: string[], continuation: string[] = []) => ({
    labels,
    category: "proposal",
    continuation,
  });
  const kind = "VENDOR_CONTRIBUTION";
  return {
    reading: {
      request: { version_ids: ["a", "b"], expected_head: "from" },
      focus: { target: "originals", turn_id: "from" },
      references: refs,
      documents: [
        {
          source: { identity: "E1", version_id: "a", kind },
          found: [],
          points: [point(["E2", "E3", "E4"], ["E4"]), point(["E2", "E5"])],
        },
        {
          source: { identity: "E6", version_id: "b", kind },
          found: [],
          points: [point(["E7", "E8"])],
        },
      ],
      claims: [
        { labels: ["E1", "E2", "E3", "E4"], quotes: ["E3", "E4"] },
        { labels: ["E1", "E2", "E5"], quotes: ["E5"] },
        { labels: ["E6", "E7", "E8"], quotes: ["E8"] },
      ],
    },
    excerpts: refs.map(({ label }) => ({ label, text: "Text " + label })),
  };
}

type Pair = ReturnType<typeof originalPair>;
const read = (wire: Pair) =>
  readResult(wire as unknown as Parameters<typeof readResult>[0]);

describe("verified originals from multiple signed points", () => {
  it("keeps a shared heading and byline but quotes each body and condition", () => {
    const input = originalPair();
    expect(read(input).reading.claims).toEqual(input.reading.claims);
  });

  const bad: [string, (r: Pair["reading"]) => void][] = [
    ["stale head", (r) => (r.request.expected_head = "new")],
    ["wrong document", (r) => (r.references[4].version_id = "b")],
    ["unrelated byline", (r) => (r.documents[0].source.identity = "E6")],
    ["missing claim", (r) => r.claims.splice(1, 1)],
    ["added claim", (r) => r.claims.push(r.claims[2])],
    ["reordered statements", (r) => r.claims.reverse()],
    ["missing condition", (r) => r.claims[0].quotes.pop()],
    [
      "condition moved",
      (r) => (r.documents[0].points[0].continuation = ["E5"]),
    ],
    ["heading used as a quote", (r) => (r.claims[1].quotes = ["E2"])],
    ["unrelated label", (r) => r.claims[1].labels.push("E4")],
    ["spare reference", (r) => r.references.push(r.references[0])],
    ["empty group", (r) => (r.documents[1].points = [])],
    ["wrong kind", (r) => (r.documents[0].source.kind = "MEETING_RECORD")],
    ["wrong role", (r) => (r.documents[1].points[0].category = "decision")],
    ["wrong order", (r) => r.request.version_ids.reverse()],
    [
      "same statement twice",
      (r) => {
        r.documents[0].points.push(r.documents[0].points[1]);
        r.claims.splice(2, 0, r.claims[1]);
      },
    ],
    [
      "byline used as a body",
      (r) => {
        r.documents[1].points[0].labels = ["E6"];
        r.claims[2] = { labels: ["E6"], quotes: ["E6"] };
        r.references.splice(6, 2);
      },
    ],
    [
      "more than three statements",
      (r) => {
        for (const label of ["E9", "E10"]) {
          r.references.push({ label, version_id: "a" });
          r.documents[0].points.push({
            category: "proposal",
            labels: [label],
            continuation: [],
          });
          r.claims.splice(-1, 0, { labels: ["E1", label], quotes: [label] });
        }
      },
    ],
  ];
  it.each(bad)("rejects %s", (_name, edit) => {
    const input = originalPair();
    edit(input.reading);
    expect(() => read(input)).toThrow("reading_identity_invalid");
  });
});

function singleBody() {
  const { reading } = originalPair();
  const first = reading.documents[0];
  const second = reading.documents[1];
  // The old proposal fixture used E7 as a heading. Here it is the
  // decision itself, followed by its condition E8.
  second.points[0].continuation = ["E8"];
  reading.claims.at(-1)!.quotes = ["E7", "E8"];
  return {
    reading: {
      ...reading,
      request: { ...reading.request, question: "原文是哪一句？" },
      focus: { ...reading.focus, origin: "continued", purpose: "find" },
      excluded: [] as string[],
      documents: [first, second].map((d, i) => ({
        ...d,
        source: { ...d.source, kind: "MEETING_RECORD" },
        points: i ? d.points : [],
        chapters: [] as string[],
        agenda_examples: [] as string[],
        agenda_sections: [] as string[],
        found: [] as [string, number][],
      })),
      references: reading.references.filter((_, i) => i === 0 || i >= 5),
      claims: reading.claims.slice(-1),
    },
  };
}

describe("one quotation and a separately checked source title", () => {
  type Body = ReturnType<typeof singleBody>;
  const parse = (input: Body) =>
    readResult(input as unknown as Parameters<typeof readResult>[0]);
  it("accepts the real group and preserves both documents", () => {
    const body = singleBody();
    expect(
      parse(body).reading.documents.map((d) => d.source.version_id),
    ).toEqual(["a", "b"]);
    expect(parse(body).reading.claims[0].quotes).toEqual(["E7", "E8"]);
  });
  const bad: [string, (r: Body["reading"]) => void][] = [
    [
      "wrong document",
      (r) => {
        r.references[0].version_id = "b";
      },
    ],
    [
      "partial quote",
      (r) => {
        r.claims[0].quotes.pop();
      },
    ],
    [
      "title missing",
      (r) => {
        r.references.shift();
      },
    ],
    [
      "title as quotation",
      (r) => {
        r.claims[0].quotes[0] = "E1";
      },
    ],
    [
      "crossed labels",
      (r) => {
        r.claims[0].labels.unshift("E1");
      },
    ],
    [
      "another claim",
      (r) => {
        r.claims.push(r.claims[0]);
      },
    ],
    [
      "unattributed excerpt",
      (r) => {
        r.references.push({ label: "E9", version_id: "a" });
      },
    ],
    [
      "chapter",
      (r) => {
        r.documents[0].chapters.push("E1");
      },
    ],
    [
      "another match",
      (r) => {
        r.documents[0].found.push(["decision", 1]);
      },
    ],
    [
      "omitted reference",
      (r) => {
        r.excluded.push("E8");
      },
    ],
    [
      "no body",
      (r) => {
        r.documents[1].points = [];
      },
    ],
    [
      "stale answer",
      (r) => {
        r.focus.turn_id = "other";
      },
    ],
    [
      "no prior",
      (r) => {
        r.focus.origin = "none";
      },
    ],
  ];
  it.each(bad)("rejects %s", (_, edit) => {
    const body = singleBody();
    edit(body.reading);
    expect(() => parse(body)).toThrow("reading_identity_invalid");
  });
});
