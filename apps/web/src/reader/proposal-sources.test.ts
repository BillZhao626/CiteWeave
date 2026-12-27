import { it, expect, vi } from "vitest";
import type { Result, Ref, ReaderWindow } from "./service";
import { originalHash } from "./service";
import {
  proposalCounts,
  proposalUse,
  proposalPage,
  openProposal,
  type ProposalLine,
  type ProposalPage,
} from "./proposal-sources";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../api", () => ({ api: { GET: get }, unwrap: (x: unknown) => x }));

const raw = [
  "提案：开放时间按工作日安排。",
  "条件 · 晚间只开西厅。",
  "提案：西厅周五延长一小时。",
  "提案：西厅最后半小时停止入场。",
];
const positions: ProposalLine[] = await Promise.all(
  raw.map(async (text, i) => {
    const source: Ref = {
      label: "F2-" + (i + 3),
      version_id: "B",
      ordinal: i + 2,
      block_id: "p" + i,
      location: "§" + (i + 3),
      section: "时间",
      evidence_ids: ["a" + i, "b" + i],
      text_sha256: await originalHash(text),
    };
    return { text, source, label: i < 3 ? "E" + (i + 4) : null };
  }),
);
const [head, condition, excerpt, extra] = positions;
const result = {
  reading: {
    kb_id: "workspace",
    id: "accepted",
    focus: { target: "submissions" },
    request: { version_ids: ["A", "B"] },
    documents: [
      {
        source: { version_id: "B", matched: 3 },
        points: [
          { labels: ["E2", "E4", "E5"], continuation: ["E5"] },
          { labels: ["E6"], continuation: [] },
        ],
      },
    ],
    references: positions
      .slice(0, 3)
      .map((line) => ({ ...line.source, label: line.label })),
    claims: [{ labels: ["E2", "E4", "E5"] }],
  },
  excerpts: positions.slice(0, 3).map(({ label, text }) => ({ label, text })),
} as unknown as Result;
const b = result.reading;
const doc = b.documents[0];
const answer: ProposalPage = {
  turn_id: b.id,
  version_id: "B",
  offset: 0,
  total: 3,
  previous_offset: null,
  next_offset: null,
  groups: [[head, condition], [excerpt], [extra]].map((lines) => ({
    lines,
    marker: null,
    repeated_from: null,
  })),
};
it("ties the list to its own saved question and distinguishes cited, excerpted and newly located text", async () => {
  get.mockResolvedValueOnce(answer);
  expect(await proposalPage(result, doc, 0)).toEqual(answer);
  expect(proposalCounts(b, doc)).toEqual({ answer: 1, excerpt: 1, more: 1 });
  expect(positions.map((x) => proposalUse(b, x))).toEqual([
    "短答引用",
    "短答引用",
    "已摘录",
    "补充 · 未引用",
  ]);
  expect(get.mock.calls[0][1].params).toEqual({
    path: { kb_id: "workspace", turn_id: "accepted", version_id: "B" },
    query: { offset: 0 },
  });
  await expect(
    proposalPage(
      result,
      { ...doc, source: { ...doc.source, version_id: "A" } },
      0,
    ),
  ).rejects.toThrow("reading_identity_invalid");
});
it("refuses wrong counts, mixed authors, unbound conditions or promotion to an E number", async () => {
  const reject = async (value: unknown) => {
    get.mockResolvedValueOnce(value);
    await expect(proposalPage(result, doc, 0)).rejects.toThrow(
      "reading_identity_invalid",
    );
  };
  for (const override of [
    { version_id: "A" },
    { turn_id: "another" },
    { total: 2 },
    { offset: 1 },
    { next_offset: 2 },
    { groups: answer.groups.slice(1) },
    { groups: [...answer.groups].reverse() },
  ]) {
    await reject({ ...answer, ...override });
  }
  for (const line of [
    { ...extra, label: "E7" },
    { ...extra, text: "提案：另一项建议。" },
    { ...extra, source: { ...extra.source, version_id: "A" } },
    { ...extra, source: { ...extra.source, label: "E9" } },
  ]) {
    await reject({
      ...answer,
      groups: [...answer.groups.slice(0, 2), { lines: [line] }],
    });
  }
  for (const lines of [
    [head],
    [head, { ...condition, label: null }],
    [
      head,
      { ...condition, source: { ...condition.source, evidence_ids: ["c"] } },
    ],
  ]) {
    await reject({ ...answer, groups: [{ lines }, ...answer.groups.slice(1)] });
  }
});
it("checks the exact source and selected paragraph again while reading the surrounding context", async () => {
  const ref = extra.source;
  const row = {
    ordinal: ref.ordinal,
    location: ref.location,
    text: extra.text,
    selected: true,
    heading: false,
  };
  const view: ReaderWindow = {
    reference: ref,
    blocks: [row],
    boxes: [],
    skipped: 0,
    previous: null,
    next: null,
  };
  for (const bad of [
    { reference: { ...ref, label: "E8" } },
    { reference: { ...ref, evidence_ids: ["b3", "a3"] } },
    { blocks: [] },
    { blocks: [row, row] },
    { blocks: [{ ...row, text: "another" }] },
    { blocks: [{ ...row, selected: false }] },
  ]) {
    get.mockResolvedValueOnce({ ...view, ...bad });
    await expect(openProposal(b, extra)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
  get.mockResolvedValueOnce(view);
  expect(await openProposal(b, extra)).toEqual(view);
  get.mockResolvedValueOnce({ ...view, blocks: [] });
  expect((await openProposal(b, extra, 100)).blocks).toEqual([]);
});

it("shows a local aid only on the version and ordered group it was bound to", async () => {
  const aid = {
    version_id: "B",
    ordinals: [2, 3],
    text: "开放时段按工作日安排，晚间限西厅。",
  };
  const withAid = (value: typeof aid) => ({
    ...answer,
    groups: [{ ...answer.groups[0], aid: value }, ...answer.groups.slice(1)],
  });
  get.mockResolvedValueOnce(withAid(aid));
  expect((await proposalPage(result, doc, 0)).groups[0].aid).toEqual(aid);
  for (const bad of [
    { ...aid, version_id: "A" },
    { ...aid, ordinals: [2] },
    { ...aid, ordinals: [3, 2] },
  ]) {
    get.mockResolvedValueOnce(withAid(bad));
    await expect(proposalPage(result, doc, 0)).rejects.toThrow(
      "reading_identity_invalid",
    );
  }
});
