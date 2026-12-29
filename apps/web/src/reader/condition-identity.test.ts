import { createHash } from "node:crypto";
import { expect, it } from "vitest";
import type { Result } from "./service";
import { checkConditionLines } from "./condition-identity";

async function hash(text: string) {
  return createHash("sha256").update(text).digest("hex");
}
async function fixture() {
  const text = "channel name and a formatted label";
  const line = {
    label: "Q1",
    text,
    notation: [
      { kind: "symbol", value: "b" },
      { kind: "sub", value: "in" },
    ],
  };
  const version = "b56cde80-c2a5-49c5-b0b8-8025c123342d";
  const source = { version_id: version, format: "DOCX", kind: "UNCLASSIFIED" };
  const ref = {
    label: line.label,
    ordinal: 1,
    block_id: "body/2",
    version_id: version,
    section: "Data",
    location: "正文 ¶2",
    evidence_ids: ["id1"],
    text_sha256: await hash(text),
  };
  const expr = "5 kW";
  const rows = [
    [
      1,
      [
        [
          "Q1",
          version,
          1,
          "body/2",
          "正文 ¶2",
          "Data",
          ["id1"],
          ref.text_sha256,
        ],
      ],
    ],
  ];
  const digest = await hash(
    JSON.stringify([
      "quantity-context-v2",
      "at 5 kW",
      [version],
      "Power",
      ["Power"],
      expr,
      rows,
      [
        [
          "Q1",
          [
            ["symbol", "b"],
            ["sub", "in"],
          ],
        ],
      ],
    ]),
  );
  const proof = {
    method: "quantity-context-v2",
    expression: expr,
    groups: [{ anchor: 1, references: [ref] }],
    view_sha256: digest,
  };
  return {
    reading: {
      focus: { topic: "Power", terms: ["Power"] },
      request: { question: "at 5 kW", version_ids: [version] },
      documents: [{ source }],
      references: [],
      condition_passages: proof,
    },
    excerpts: [],
    condition_lines: [line],
  };
}
type Fixture = Awaited<ReturnType<typeof fixture>>;
const verify = (f: Fixture) =>
  checkConditionLines(f as unknown as Result, hash);
it("accepts a scoped, ordered receipt", async () => {
  await verify(await fixture());
  await expect(
    checkConditionLines({ reading: {} } as Result, hash),
  ).resolves.toBeUndefined();
});
const edits: [string, (f: Fixture) => void][] = [
  ["different topic", (f) => (f.reading.focus.topic = "Transfer")],
  ["altered expression", (f) => (f.reading.request.question = "at 15 kW")],
  [
    "different edition",
    (f) => (f.reading.documents[0].source.version_id = "other"),
  ],
  [
    "different paragraph",
    (f) => f.reading.condition_passages.groups[0].references[0].ordinal++,
  ],
  [
    "different block",
    (f) =>
      (f.reading.condition_passages.groups[0].references[0].block_id = "new"),
  ],
  [
    "new membership",
    (f) =>
      (f.reading.condition_passages.groups[0].references[0].evidence_ids[0] =
        "stale"),
  ],
  ["mislabeled reference", (f) => (f.condition_lines[0].label = "Q2")],
  ["different formula", (f) => (f.condition_lines[0].notation[1].kind = "sup")],
  ["modified body", (f) => (f.condition_lines[0].text = "other")],
  ["missing line", (f) => f.condition_lines.pop()],
  [
    "ordinary label collision",
    (f) => {
      Object.assign(f.reading, { references: [{ label: "Q1" }] });
    },
  ],
  [
    "unbound display",
    (f) => {
      Reflect.deleteProperty(f.reading, "condition_passages");
    },
  ],
];
it.each(edits)("rejects %s before displaying text", async (_, edit) => {
  const f = await fixture();
  edit(f);
  await expect(verify(f)).rejects.toThrow("reading_identity_invalid");
});
