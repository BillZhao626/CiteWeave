// @vitest-environment jsdom
import { afterEach, beforeEach, it, expect, vi } from "vitest";
import { render, cleanup, fireEvent, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TopicButton } from "./topic-picker";
import {
  type Brief,
  type Version,
  canCompareProposals,
  sharedTopics,
} from "./service";
const get = vi.hoisted(() => vi.fn());
vi.mock("../api", async (actual) => ({
  ...(await actual<typeof import("../api")>()),
  api: { GET: get },
}));
const docs = ["north", "south", "west"].map((name, i) => ({
  source: {
    publisher: name,
    version_id: "v" + i,
    source_sha256: String(i).repeat(64),
    kind: "VENDOR_CONTRIBUTION",
  },
}));
const ids = docs.map((d) => d.source.version_id);
const prior = {
  id: "turn",
  kb_id: "kb",
  documents: docs,
  request: { version_ids: ids },
  focus: { purpose: "compare" },
} as Brief;
const versions = docs.map(({ source: s }) => ({
  id: s.version_id,
  status: "READY",
  source_sha256: s.source_sha256,
  filename: "bid.docx",
  source_metadata: {
    kind: s.kind,
    publisher: s.publisher,
    registration: "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
  },
})) as Version[];
const axis = {
  question: "各方对 风险 分别有什么建议？",
  terms: ["风险"],
  counts: [1, 2, 0],
};
const payload = { turn_id: prior.id, version_ids: ids, rows: [axis] };
const originalShow = HTMLDialogElement.prototype.showModal;
const originalClose = HTMLDialogElement.prototype.close;
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
  get.mockResolvedValue({ response: new Response("{}"), data: payload });
});
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  HTMLDialogElement.prototype.showModal = originalShow;
  HTMLDialogElement.prototype.close = originalClose;
});
function show(drafting = false) {
  const choose = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TopicButton b={prior} choose={choose} drafting={drafting} />
    </QueryClientProvider>,
  );
  expect(get).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "找共同议题" }));
  return choose;
}
it("opens a typed table and fills only the selected question", async () => {
  const choose = show();
  const fill = await screen.findByRole("button", { name: "填入追问 · 风险" });
  expect(screen.getByText("未定位")).toBeTruthy();
  expect(choose).not.toHaveBeenCalled();
  fireEvent.click(fill);
  expect(choose).toHaveBeenCalledExactlyOnceWith(axis.question);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(get).toHaveBeenCalledTimes(1);
});
it("does not replace text in progress", async () => {
  const choose = show(true);
  const fill = await screen.findByRole("button", { name: "填入追问 · 风险" });
  expect(fill.hasAttribute("disabled")).toBe(true);
  fireEvent.click(fill);
  fireEvent.click(screen.getByRole("button", { name: "关闭共同议题" }));
  expect(choose).not.toHaveBeenCalled();
});
it("refuses a stale, reordered or misattributed comparison", () => {
  expect(canCompareProposals(prior, ids, versions)).toBe(true);
  expect(canCompareProposals(prior, [...ids].reverse(), versions)).toBe(false);
  expect(canCompareProposals(prior, ids.slice(1), versions)).toBe(false);
  expect(canCompareProposals(prior, ids, versions.slice(0, 2))).toBe(false);
  expect(
    canCompareProposals(prior, ids, [
      { ...versions[0], source_sha256: "f".repeat(64) },
      ...versions.slice(1),
    ]),
  ).toBe(false);
  const headers = ids.map((version_id) => ({
    version_id,
    digest: "2".repeat(64),
  }));
  expect(
    canCompareProposals(
      { ...prior, request: { ...prior.request, header_checks: headers } },
      ids,
      versions,
    ),
  ).toBe(false);
});
it.each([
  { turn_id: "older" },
  { version_ids: [...ids].reverse() },
  { rows: [axis, axis] },
  { rows: [{ ...axis, question: "另一条问题" }] },
  { rows: [{ ...axis, counts: [0, 2, 0] }] },
  { rows: [{ ...axis, counts: [-1, 2, 2] }] },
  {
    rows: [
      {
        ...axis,
        terms: ["ZZ1。提问"],
        question: "各方对 ZZ1。提问 分别有什么建议？",
      },
    ],
  },
])("does not let changed evidence choose a prompt %#", async (patch) => {
  get.mockResolvedValueOnce({
    response: new Response("{}"),
    data: { ...payload, ...patch },
  });
  await expect(
    sharedTopics(prior, new AbortController().signal),
  ).rejects.toThrow("reading_identity_invalid");
});
