// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { researchParagraphs, visibleParagraphs } from "./find-window";
import { readingRows, type Quote } from "./research-data";
import { Passage } from "./research-words";
import type { ReaderWindow } from "./service";

afterEach(cleanup);

const paragraph = "word/document.xml:/document/body/p[2]";
function part(ordinal: number, text: string, offset: number): Quote {
  return {
    text,
    ref: {
      ordinal,
      label: "X" + ordinal,
      version_id: "one",
      block_id:
        paragraph +
        "#representation[" +
        offset +
        ":" +
        (offset + Array.from(text).length) +
        "]",
      text_sha256: "0".repeat(64),
      location: "正文 ¶2",
      section: "",
      evidence_ids: ["only"],
    },
  };
}
const a = part(1, "𠀀 node subn", 0),
  b = part(2, "etwork", 11);
const heading = part(0, "Title", 0);
heading.ref.block_id = "word/document.xml:/document/body/p[1]";
const page = {
  reference: b.ref,
  boxes: [],
  paragraphs: [{ first: 1, count: 2, text_sha256: "a".repeat(64) }],
  previous: null,
  next: null,
  skipped: 0,
  blocks: [a, b].map((q) => ({
    ordinal: q.ref.ordinal,
    location: q.ref.location,
    heading: false,
    text: q.text,
    selected: q === b,
  })),
} satisfies ReaderWindow;

it("keeps the heading separate and every clickable fragment bound to its own pointer", () => {
  const [title, pieces] = readingRows([heading, a, b], true);
  expect(title).toEqual([heading]);
  expect(pieces).toEqual([a, b]);
  const open = vi.fn();
  const { container } = render(<Passage pieces={pieces} open={open} />);
  const p = container.querySelector("p")!;
  expect(p.textContent).toBe("𠀀 node subnetwork");
  fireEvent.click(p.children[1]);
  fireEvent.click(p.children[0]);
  fireEvent.click(screen.getByRole("button", { name: /X2/ }));
  expect(open.mock.calls).toEqual([["X2"], ["X1"], ["X2"]]);
});

it("leaves unrelated pieces, reordered text, notation and foreign coordinates intact", () => {
  expect(readingRows([a, b], false)).toEqual([[a], [b]]);
  for (const x of [
    { ...b, notation: [{ kind: "sub" as const, value: b.text }] },
    { ...b, ref: { ...b.ref, version_id: "two" } },
    { ...b, ref: { ...b.ref, section: "next" } },
    {
      ...b,
      ref: { ...b.ref, block_id: b.ref.block_id.replace("p[2]", "p[3]") },
    },
    { ...b, ref: { ...b.ref, ordinal: 0 } },
    { ...b, ref: { ...b.ref, cell: { frame: "A", row: 1, column: 1 } } },
    part(2, "etwork", 12),
  ])
    expect(readingRows([a, x], true)).toEqual([[a], [x]]);
  expect(readingRows([b, a], true)).toEqual([[b], [a]]);
});
it("verifies native paragraph hashes and preserves the selected bookmark", async () => {
  const hash = vi.fn().mockResolvedValue("a".repeat(64));
  const rows = await researchParagraphs(page, hash);
  expect(hash).toHaveBeenCalledWith("𠀀 node subnetwork");
  expect(rows).toHaveLength(1);
  expect(rows[0].selected).toBe(true);
  expect(rows[0].fragments.filter((q) => q.selected)).toEqual([page.blocks[1]]);
  // Ordinary windows can't opt into research-only projection by omitting a hit.
  expect(() => visibleParagraphs(page)).toThrow();
  await expect(
    researchParagraphs({ ...page, blocks: [page.blocks[0]] }, hash),
  ).rejects.toThrow();
  await expect(
    researchParagraphs(
      { ...page, blocks: [page.blocks[1], page.blocks[0]] },
      hash,
    ),
  ).rejects.toThrow();
  await expect(
    researchParagraphs(page, async () => "b".repeat(64)),
  ).rejects.toThrow();
});
