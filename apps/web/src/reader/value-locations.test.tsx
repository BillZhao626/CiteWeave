// @vitest-environment jsdom
import { createHash } from "node:crypto";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { checkConditionLines } from "./condition-identity";
import { ValueLocations } from "./value-locations";
import type { Result } from "./service";

afterEach(cleanup);
const hash = async (s: string) => createHash("sha256").update(s).digest("hex");

const start = "Bench report. 🟦 Load disconnected. The input is ";
const value = "2.75 mA";
const parent =
  start + value + " only in standby. Excludes the fan. Other inputs differ.";
async function fixture() {
  const v = "edition-a",
    block = "word/document.xml:/document/body/p[3]";
  const split = start.length + 2;
  const lines = [
    { label: "Q1", text: parent.slice(0, split) },
    { label: "Q2", text: parent.slice(split) },
  ];
  const first = Array.from(lines[0].text).length;
  const end = Array.from(parent).length;
  const references = await Promise.all(
    lines.map(async ({ label, text }, i) => ({
      label,
      version_id: v,
      ordinal: 4 + i,
      location: "正文 ¶3",
      section: "Bench",
      evidence_ids: ["source-" + i],
      text_sha256: await hash(text),
      block_id:
        block +
        "#representation[" +
        (i ? first : 0) +
        ":" +
        (i ? end : first) +
        "]",
    })),
  );
  const offset = Array.from(start).length;
  const span = [offset, offset + value.length];
  const question = "ADC 的 " + value + " 是怎么算的？";
  const method = "value-locations-v1";
  const rows = [
    [
      4,
      references.map((r) => [
        r.label,
        v,
        r.ordinal,
        r.block_id,
        r.location,
        r.section,
        r.evidence_ids,
        r.text_sha256,
      ]),
    ],
  ];
  const key = await hash(
    JSON.stringify([
      method,
      question,
      [v],
      "ADC",
      ["ADC"],
      2,
      [span],
      value,
      rows,
      [
        ["Q1", []],
        ["Q2", []],
      ],
    ]),
  );
  return {
    reading: {
      references: [],
      request: { question, version_ids: [v] },
      focus: { topic: "ADC", terms: ["ADC"] },
      documents: [
        {
          source: {
            format: "DOCX",
            kind: "UNCLASSIFIED",
            version_id: v,
            filename: "draft.docx",
            sequence: 1,
          },
        },
      ],
      condition_passages: {
        expression: value,
        method,
        matched_paragraphs: 2,
        groups: [{ anchor: 4, references, match_span: span }],
        view_sha256: key,
      },
    },
    condition_lines: lines,
  } as unknown as Result;
}
it("keeps the measured value, neighboring qualification, original and complete pin together", async () => {
  const result = await fixture();
  await checkConditionLines(result, hash);
  const show = vi.fn();
  const { container } = render(
    <ValueLocations
      result={result}
      show={show}
      collect={(key) => <button>{key}</button>}
    />,
  );
  expect(container.querySelector("mark")?.textContent).toBe(value);
  const paragraph = container.querySelector("article p")!;
  expect(paragraph.textContent).toContain("Load disconnected.");
  expect(paragraph.textContent).toContain("Excludes the fan.");
  expect(paragraph.textContent).not.toContain("Other inputs");
  fireEvent.click(screen.getByText("展开整段"));
  expect(paragraph.textContent).toBe(parent);
  expect(screen.getByText("condition-Q1")).toBeTruthy();
  expect(screen.getByText(/有 1 段未列出/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /核对 draft/ }));
  expect(show).toHaveBeenCalledWith({ label: "Q1", group: ["Q1"] });
});
const invalid: [string, (r: Result) => void][] = [
  [
    "parent",
    (r) => {
      r.reading.condition_passages!.groups[0].references[1].block_id = "p[5]";
    },
  ],
  [
    "mark",
    (r) => {
      r.reading.condition_passages!.groups[0].match_span![0]++;
    },
  ],
  [
    "offset",
    (r) => {
      r.reading.condition_passages!.groups[0].match_span = [-3, 2];
    },
  ],
  [
    "count",
    (r) => {
      r.reading.condition_passages!.matched_paragraphs = 1;
    },
  ],
  [
    "question",
    (r) => {
      r.reading.request.question += "另外一个源";
    },
  ],
  [
    "body",
    (r) => {
      r.condition_lines![1].text = "unverified";
    },
  ],
  [
    "scope",
    (r) => {
      r.reading.request.expected_head = "other";
    },
  ],
  [
    "type",
    (r) => {
      r.reading.condition_passages!.method = "quantity-context-v2";
    },
  ],
  [
    "lost continuation",
    (r) => {
      r.reading.condition_passages!.groups[0].references.pop();
      r.condition_lines!.pop();
    },
  ],
];
it.each(invalid)("rejects altered %s", async (_, mutate) => {
  const result = await fixture();
  mutate(result);
  await expect(checkConditionLines(result, hash)).rejects.toThrow(
    "reading_identity_invalid",
  );
});
