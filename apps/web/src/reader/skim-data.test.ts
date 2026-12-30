import { expect, it } from "vitest";
import { checkSkim, inContext } from "./skim-data";
import type { Reading } from "./evolution-data";
import { example } from "./evolution.fixture";
import type { Quote } from "./research-data";
import { originalHash } from "./service";

async function fixture() {
  const m = example().entries[0].material;
  const version = m.groups[0].source;
  const q: Quote = m.originals[0];
  q.ref.block_id = "word/document.xml:/document/body/p[1]";
  q.ref.evidence_ids = ["8dfb2a6e-d99e-42d6-9a35-fcffb329b643"];
  q.ref.text_sha256 = await originalHash(q.text);
  const reading = {
    kb_id: m.kb_id,
    id: m.reading_id,
    request: { question: m.question, version_ids: [version.version_id] },
    documents: [{ source: version }],
  } as Reading;
  const data = {
    kb_id: reading.kb_id,
    reading_id: reading.id,
    version: structuredClone(version),
    sections: 5,
    page_size: 40,
    paragraphs: 90,
    omitted: 1,
    rows: [{ entry: 42, offset: 40, pieces: [q] }],
  };
  return { q, reading, data };
}

it("keeps a skim out of the save path and requires a fresh matching original", async () => {
  const { q, reading, data } = await fixture();
  const sample = await checkSkim(reading, data);
  expect(inContext(sample.rows[0], [[structuredClone(q)]])).toBe(true);
  expect(sample.rows[0]).not.toHaveProperty("span");
  const twin = structuredClone(q);
  twin.ref.evidence_ids = ["another"];
  expect(inContext(sample.rows[0], [[twin]])).toBe(false);
  expect(inContext(sample.rows[0], [])).toBe(false);
});

it("rejects crossed libraries, versions, reading scopes and misplaced directory offsets", async () => {
  const { q, reading, data } = await fixture();
  for (const bad of [
    { ...data, kb_id: "x" },
    { ...data, reading_id: "x" },
    {
      ...data,
      version: { ...data.version, sequence: data.version.sequence + 1 },
    },
    { ...data, version: { ...data.version, canonical_sha256: "y" } },
    { ...data, rows: [{ ...data.rows[0], offset: 39 }] },
    { ...data, rows: [data.rows[0], data.rows[0]] },
    { ...data, rows: [{ ...data.rows[0], pieces: [] }] },
  ])
    await expect(checkSkim(reading, bad)).rejects.toThrow();
  q.text += " (revised)";
  await expect(checkSkim(reading, data)).rejects.toThrow();
});
it("requires continuous, authenticated fragments of the same physical paragraph", async () => {
  const { q, reading, data } = await fixture();
  const next = structuredClone(q),
    block = q.ref.block_id;
  q.text = "a";
  next.text = "b";
  q.ref.block_id = block + "#representation[0:1]";
  next.ref.block_id = block + "#representation[1:2]";
  next.ref.ordinal++;
  next.ref.label = "X2";
  for (const o of [q, next]) o.ref.text_sha256 = await originalHash(o.text);
  await expect(checkSkim(reading, data)).rejects.toThrow();
  data.rows[0].pieces = [q, next];
  expect((await checkSkim(reading, data)).rows).toHaveLength(1);
  next.ref.block_id = block + "#representation[2:3]";
  await expect(checkSkim(reading, data)).rejects.toThrow();
});
