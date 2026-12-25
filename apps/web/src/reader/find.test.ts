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
