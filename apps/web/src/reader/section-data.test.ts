import { expect, it } from "vitest";
import { checkSections, sectionLabel } from "./section-data";
import type { Reading } from "./evolution-data";
import { example } from "./evolution.fixture";
import { originalHash } from "./service";

async function fixture() {
  const material = example().entries[0].material;
  const source = material.groups[0].source;
  const quote = material.originals[0];
  quote.ref.block_id = "word/document.xml:/document/body/p[1]";
  quote.ref.text_sha256 = await originalHash(quote.text);
  const reading = {
    kb_id: material.kb_id,
    id: material.reading_id,
    request: { question: material.question, version_ids: [source.version_id] },
    documents: [{ source }],
  } as Reading;
  const cursor = { offset: 0, opened: 0 };
  const span = { version_id: source.version_id, first: 1, last: 1 };
  const data = {
    ...cursor,
    reading_id: reading.id,
    kb_id: reading.kb_id,
    version: structuredClone(source),
    total: 1,
    omitted: 0,
    paragraphs: 1,
    entries: [
      {
        index: 0,
        heading: null,
        first: "1",
        last: "1",
        paragraphs: 1,
        continuation: false,
      },
    ],
    excerpts: [{ span, material }],
  };
  return { reading, cursor, data };
}

it("shows a verified body without a heading and keeps the directory out of evidence", async () => {
  const { reading, cursor, data } = await fixture();
  const page = await checkSections(reading, cursor, data);
  expect(sectionLabel(page.entry!)).toContain("无标题");
  expect(page.groups[0].rows[0][0].text).toBe(
    data.excerpts[0].material.originals[0].text,
  );
  const home = { offset: 0, opened: null };
  expect(
    (await checkSections(reading, home, { ...data, ...home, excerpts: [] }))
      .groups,
  ).toEqual([]);
  await expect(
    checkSections(reading, home, { ...data, ...home }),
  ).rejects.toThrow();
});

it("rejects stale pages, a different source, broken spans, edits and duplicates", async () => {
  const { reading, cursor, data } = await fixture();
  for (const patch of [
    { opened: 1 },
    { offset: 1 },
    { reading_id: "later" },
    { kb_id: "other" },
    { version: { ...data.version, canonical_sha256: "9".repeat(64) } },
    { entries: [{ ...data.entries[0], first: "another" }] },
    { entries: [{ ...data.entries[0], last: "elsewhere" }] },
    {
      entries: [{ ...data.entries[0], paragraphs: 2 }],
      excerpts: [...data.excerpts, ...data.excerpts],
    },
    { excerpts: [] },
  ])
    await expect(
      checkSections(reading, cursor, { ...data, ...patch }),
    ).rejects.toThrow();
  const doc = data.excerpts[0].material;
  doc.originals[0].text += " unrelated";
  await expect(checkSections(reading, cursor, data)).rejects.toThrow();
});

it("requires one explicit version even if a continued reading resolved to one file", async () => {
  const { reading, cursor, data } = await fixture();
  reading.request.version_ids.push("other");
  await expect(checkSections(reading, cursor, data)).rejects.toThrow();
});
