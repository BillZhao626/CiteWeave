import { expect, it } from "vitest";
import { example, note } from "./evolution.fixture";
import { compact, ordered } from "./evolution-data";
import {
  focusedRow,
  validateExcerpt,
  type Topic,
  type SourceRow,
} from "./research-data";
import { originalHash } from "./service";

async function bench() {
  const topic: Topic = example();
  const entry = topic.entries.find((e) => e.id === "d")!;
  const source = entry.material;
  const original = source.originals[0];
  source.question = "manual override";
  original.text = "The early prototype allows manual override.";
  original.ref.text_sha256 = await originalHash(original.text);
  original.ref.block_id = "word/document.xml:/document/body/p[1]";
  const text = "Not on a shared bus.";
  const row = {
    text,
    ref: {
      ...original.ref,
      ordinal: 2,
      label: "X2",
      location: "2",
      block_id: "word/document.xml:/document/body/p[2]",
      text_sha256: await originalHash(text),
    },
  };
  source.originals.push(row);
  source.groups[0].labels.push("X2");
  const block = {
    ordinal: 2,
    location: "2",
    selected: false,
    text,
    heading: false,
  };
  const seen = {
    ...block,
    fragments: [block],
    proof: undefined,
    marks: [],
  } satisfies SourceRow;
  const request = {
    material: source,
    span: { first: 1, last: 2, version_id: row.ref.version_id },
  };
  const cursor = { pin_id: entry.id, label: "X1" };
  return { topic, entry, request, seen, cursor };
}

it("keeps the chosen exception ahead of a matching neighbor without rewriting the quote", async () => {
  const { topic, entry, request, seen, cursor } = await bench();
  const row = ordered(topic).find((x) => x.entry.id === entry.id)!;
  expect(compact(row)).toMatch(/allows manual override/);
  const result = await validateExcerpt(request, topic, cursor, seen);
  entry.focus_label = result.focus;
  expect(result.focus).toBe("X2");
  expect(compact(row)).toBe(seen.text);
  expect(compact({ ...row, note: note(row.origin) })).toBe("interpretation");
  expect(focusedRow(row.entry)?.[0].text).toBe(seen.text);
  expect(() => focusedRow({ ...entry, focus_label: "X99" })).toThrow();
  expect(topic.marker).toEqual({ pin_id: "a", label: "X1" });
});
it("rejects misbound, edited and reordered previews before confirmation", async () => {
  const { topic, request, seen, cursor } = await bench();
  const copy = () => structuredClone(request);
  const swapped = copy(),
    reordered = copy(),
    edited = copy(),
    renamed = copy(),
    truncated = copy();
  swapped.material.groups[0].source.version_id = "foreign";
  reordered.material.originals.reverse();
  edited.material.originals[0].text += " extra";
  renamed.material.reading_id = "new";
  truncated.span.last = 1;
  for (const c of [swapped, reordered, edited, renamed, truncated]) {
    await expect(validateExcerpt(c, topic, cursor, seen)).rejects.toThrow();
  }
  await expect(
    validateExcerpt(request, topic, cursor, { ...seen, location: "elsewhere" }),
  ).rejects.toThrow();
});
