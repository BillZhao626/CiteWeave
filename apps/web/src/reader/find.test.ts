import { expect, it, vi } from "vitest";
import {
  type Brief,
  type Ref,
  type ReaderWindow,
  type TextHit,
  findText,
  openText,
  originalHash,
} from "./service";

const { post } = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("../api", () => ({
  api: { POST: post },
  unwrap: (raw: unknown) => raw,
}));

const text = "📗 开 放。";
const sha = "d462e00fe882f3fb622cbcc1c8a9cac4bbf19a8d1a5912cfa226958ee144a238";
const ref: Ref = {
  label: "F2-2",
  version_id: "vB",
  ordinal: 1,
  location: "¶2",
  section: "",
  block_id: "p2",
  text_sha256: sha,
  evidence_ids: ["chunk1", "chunk2"],
};
const hit: TextHit = {
  source: ref,
  label: "E3",
  excerpted: true,
  before: "📗 ",
  match: "开 放",
  after: "。",
  more: false,
  location: {
    version_id: "vB",
    ordinal: 1,
    text_sha256: sha,
    start: 2,
    end: 5,
  },
};
const req = {
  query: "开放",
  offset: 0,
  match_case: false,
  ignore_spaces: true,
  not_excerpted: false,
};
const reading = {
  id: "t",
  kb_id: "r",
  request: { version_ids: ["vA", "vB"] },
  references: [{ ...ref, label: "E3" }],
  claims: [{ quotes: ["E3"] }],
  documents: [{ source: { version_id: "vB" } }],
} as unknown as Brief;
const target: ReaderWindow = {
  reference: ref,
  blocks: [
    { text, location: "¶2", selected: true, heading: false, ordinal: 1 },
  ],
  skipped: 0,
  previous: null,
  next: null,
  boxes: [],
};

it("requires a member of the effective scope and keeps the original A/B order on a sole B", async () => {
  post.mockResolvedValueOnce({ hits: [hit] });
  await expect(findText(reading, req)).resolves.toEqual({ hits: [hit] });
  const [route, params] = post.mock.calls[0];
  expect(route).not.toContain(req.query);
  expect(params.body).toEqual(req);
  for (const v of [
    { ...hit, source: { ...ref, label: "F1-2" } },
    { ...hit, source: { ...ref, evidence_ids: ["chunk2", "chunk1"] } },
    { ...hit, label: null },
    { ...hit, excerpted: false },
    { ...hit, location: { ...hit.location, version_id: "vA" } },
    { ...hit, source: { ...ref, section: "another" } },
  ]) {
    post.mockResolvedValueOnce({ hits: [v] });
    await expect(findText(reading, req)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
  post.mockResolvedValueOnce({ hits: [hit] });
  await expect(
    findText(reading, { ...req, not_excerpted: true }),
  ).rejects.toThrow("reading_identity_invalid");
});
it("checks selected text, Unicode offsets, both ends and the block on open", async () => {
  expect(await originalHash(text)).toBe(sha);
  post.mockResolvedValueOnce(target);
  await expect(openText(reading, req, hit)).resolves.toEqual(target);
  for (const wrong of [
    { ...hit, match: "开　放" },
    { ...hit, before: "" },
    { ...hit, after: "！" },
    { ...hit, location: { ...hit.location, start: 3 } },
  ]) {
    post.mockResolvedValueOnce(target);
    await expect(openText(reading, req, wrong)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
  for (const bad of [
    { ...target, blocks: [] },
    { ...target, blocks: [{ ...target.blocks[0], text: text + "!" }] },
    { ...target, reference: { ...ref, text_sha256: "other" } },
    { ...target, blocks: [...target.blocks, ...target.blocks] },
  ]) {
    post.mockResolvedValueOnce(bad);
    await expect(openText(reading, req, hit)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
});

it("binds both condition marks to the same saved source, even in reverse phrase order", async () => {
  const b = {
    ...reading,
    focus: {
      target: "submissions",
      facets: [
        { name: "放", alternatives: ["放"] },
        { name: "开", alternatives: ["开"] },
      ],
    },
  } as unknown as Brief;
  const all = {
    version_id: "vB",
    all_facets: true as const,
    offset: 0,
    not_excerpted: false,
  };
  const joined = {
    ...hit,
    before: "📗 开 ",
    match: "放",
    location: { ...hit.location, start: 4 },
    spans: [
      { start: 4, end: 5 },
      { start: 2, end: 3 },
    ],
  };
  post.mockResolvedValueOnce({ hits: [joined] });
  await expect(findText(b, all)).resolves.toEqual({ hits: [joined] });
  expect(post.mock.calls.at(-1)?.[1].body).toEqual(all);
  post.mockResolvedValueOnce(target);
  await expect(openText(b, all, joined)).resolves.toEqual(target);
  expect(post.mock.calls.at(-1)?.[1].body).toEqual({
    location: joined.location,
    spans: joined.spans,
  });
  for (const v of [
    hit,
    { ...joined, spans: joined.spans.slice(0, 1) },
    { ...joined, spans: [joined.spans[0], joined.spans[0]] },
    { ...joined, spans: [...joined.spans].reverse() },
  ]) {
    post.mockResolvedValueOnce({ hits: [v] });
    await expect(findText(b, all)).rejects.toThrow("reading_identity_invalid");
  }
  post.mockResolvedValueOnce({ hits: [joined] });
  await expect(findText(b, req)).rejects.toThrow("reading_identity_invalid");
  const wrong = { ...joined, spans: [joined.spans[0], { start: 0, end: 1 }] };
  post.mockResolvedValueOnce(target);
  await expect(openText(b, all, wrong)).rejects.toThrow(
    "reading_identity_invalid",
  );
});

it("opens a verified title without accepting a nearby word, a new subject or a different target", async () => {
  const value = "GX7";
  const digest = await originalHash(value);
  const first = { ...ref, text_sha256: digest };
  const found = {
    ...hit,
    source: first,
    label: null,
    excerpted: false,
    match: value,
    before: "",
    after: "",
    location: { ...hit.location, text_sha256: digest, start: 0, end: 3 },
  };
  const search = {
    section_opening: true as const,
    offset: 0,
    not_excerpted: false,
  };
  const b = {
    ...reading,
    focus: {
      target: "submissions",
      topic: "gx7",
      origin: "explicit",
      facets: [{ name: "gx7", alternatives: ["gx7"] }],
    },
    documents: ["vA", "vB"].map((version_id) => ({
      source: { version_id, format: "DOCX" },
      points: [],
    })),
    references: [],
    claims: [],
  } as unknown as Brief;
  post.mockResolvedValueOnce({ hits: [found] });
  await expect(findText(b, search)).resolves.toEqual({ hits: [found] });
  const rows = {
    ...target,
    reference: first,
    blocks: [{ ...target.blocks[0], text: value }],
  };
  post.mockResolvedValueOnce(rows);
  await expect(openText(b, search, found)).resolves.toEqual(rows);
  expect(post.mock.calls.at(-1)?.[1].body).toEqual({
    section_opening: true,
    location: found.location,
  });
  for (const v of [
    { ...found, match: "GX8" },
    { ...found, before: "X" },
    { ...found, after: "0" },
  ]) {
    post.mockResolvedValueOnce({ hits: [v] });
    await expect(findText(b, search)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
  post.mockResolvedValueOnce({ hits: [found] });
  await expect(
    findText({ ...b, focus: { ...b.focus, origin: "matched" } }, search),
  ).rejects.toThrow("reading_identity_invalid");
  const longer = "GX7 again";
  const bad = await originalHash(longer);
  const altered = {
    ...found,
    location: { ...found.location, text_sha256: bad },
    source: { ...first, text_sha256: bad },
  };
  post.mockResolvedValueOnce({
    ...rows,
    reference: altered.source,
    blocks: [{ ...rows.blocks[0], text: longer }],
  });
  await expect(openText(b, search, altered)).rejects.toThrow(
    "reading_identity_invalid",
  );
});

it("keeps the exact block-local offsets when a Word term crosses the split", async () => {
  const second = "放。";
  const first = "📗 开 ";
  const origin = await originalHash(first);
  const rest = {
    version_id: "vB",
    ordinal: 2,
    text_sha256: await originalHash(second),
    start: 0,
    end: 1,
  };
  const half = {
    ...hit,
    source: { ...ref, text_sha256: origin },
    location: { ...hit.location, text_sha256: origin, end: 4 },
    label: null,
    excerpted: false,
    continuation: [rest],
  };
  const base = { ...reading, references: [], claims: [] };
  const page = {
    ...target,
    reference: half.source,
    paragraphs: [{ first: 1, count: 2, text_sha256: sha }],
    blocks: [
      { ...target.blocks[0], text: first },
      { ...target.blocks[0], text: second, ordinal: 2, selected: false },
    ],
  };
  post.mockResolvedValueOnce({ hits: [half] });
  await expect(findText(base, req)).resolves.toEqual({ hits: [half] });
  post.mockResolvedValueOnce(page);
  await expect(openText(base, req, half)).resolves.toEqual(page);
  expect(post.mock.calls.at(-1)?.[1].body.continuation).toEqual([rest]);
  const { visibleParagraphs } = await import("./find-window");
  const rows = visibleParagraphs(page, half);
  expect(rows).toHaveLength(1);
  expect(rows[0].text).toBe(text);
  expect(rows[0].marks).toEqual([
    { start: 2, end: 4 },
    { start: 4, end: 5 },
  ]);
  for (const p of [
    [],
    [{ first: 1, count: 2, text_sha256: origin }],
    [{ first: 2, count: 2, text_sha256: sha }],
  ]) {
    post.mockResolvedValueOnce({ ...page, paragraphs: p });
    await expect(openText(base, req, half)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
  for (const bad of [
    [],
    [{ ...rest, ordinal: 3 }],
    [{ ...rest, version_id: "vA" }],
    [{ ...rest, start: 1 }],
  ]) {
    post.mockResolvedValueOnce({ hits: [{ ...half, continuation: bad }] });
    await expect(findText(base, req)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
  for (const blocks of [
    [page.blocks[0]],
    [page.blocks[0], { ...page.blocks[1], text: "放。+1" }],
  ]) {
    post.mockResolvedValueOnce({ ...page, blocks });
    await expect(openText(base, req, half)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
});
