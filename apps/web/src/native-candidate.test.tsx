// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "./api";
import type { components } from "./generated/api";
import { NativeCandidateInspector } from "./native-candidate";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
type Receipt = components["schemas"]["NativeCandidateReadback"];
const receipt = (run = "run-a"): Receipt => ({
  run_id: run,
  origin: "conversation",
  run_status: "UNKNOWN",
  candidate: {
    revision: "native-candidate-read-v1",
    id: "candidate-" + run,
    run_id: run,
    origin: "conversation",
    created_at: "2026-10-29T00:00:00Z",
    original_question: "Original authored question",
    text: "Unverified native text " + run,
    citations: [],
    provider_phase_id: "phase-" + run,
    request_sha256: "a".repeat(64),
    raw_output_sha256: "b".repeat(64),
    candidate_sha256: "b".repeat(64),
    representation: "EXACT_NATIVE_TEXT",
    citation_status: "NO_LABELS",
    publication: "DIAGNOSTIC_ONLY_NOT_FINAL",
    semantic_support: "NOT_ASSESSED",
    validations: [],
  },
});
function page(runId = "run-a") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const tree = (id: string) => (
    <QueryClientProvider client={client}>
      <NativeCandidateInspector origin="conversation" runId={id} />
    </QueryClientProvider>
  );
  const value = render(tree(runId));
  return { ...value, change: (id: string) => value.rerender(tree(id)) };
}
function open() {
  const node = screen.getByText("查看原生候选（仅诊断）").closest("details")!;
  node.open = true;
  fireEvent(node, new Event("toggle"));
}

it("reads only on explicit disclosure and never treats native text as a final", async () => {
  const get = vi.spyOn(api, "GET").mockResolvedValue({
    data: receipt(),
    response: new Response("", { status: 200 }),
  } as never);
  const post = vi.spyOn(api, "POST");
  page();
  expect(get).not.toHaveBeenCalled();
  open();
  await screen.findByText("Unverified native text run-a");
  expect(screen.getByText("原生草稿 · 非最终答案")).toBeTruthy();
  expect(screen.queryByText("实际最终答案")).toBeNull();
  expect(get).toHaveBeenCalledTimes(1);
  expect(post).not.toHaveBeenCalled();
});

it("clears a previous candidate and ignores late responses after a Run change", async () => {
  let resolve!: (value: unknown) => void;
  const old = new Promise((r) => {
    resolve = r;
  });
  vi.spyOn(api, "GET").mockImplementation(async (_path, options) => {
    const run = (options as { params: { path: { run_id: string } } }).params
      .path.run_id;
    return (
      run === "run-a"
        ? await old
        : { data: receipt(run), response: new Response("", { status: 200 }) }
    ) as never;
  });
  const view = page();
  open();
  await screen.findByRole("status");
  view.change("run-b");
  expect(screen.queryByText("Unverified native text run-a")).toBeNull();
  open();
  await screen.findByText("Unverified native text run-b");
  resolve({
    data: receipt("run-a"),
    response: new Response("", { status: 200 }),
  });
  await waitFor(() =>
    expect(screen.queryByText("Unverified native text run-a")).toBeNull(),
  );
});

it("refuses mismatched candidate identity or publication authority", async () => {
  const value = receipt("other-run");
  vi.spyOn(api, "GET").mockResolvedValue({
    data: value,
    response: new Response("", { status: 200 }),
  } as never);
  page();
  open();
  await screen.findByRole("alert");
  expect(screen.queryByText("Unverified native text other-run")).toBeNull();
});

it("retains a missing historical receipt instead of substituting another answer", async () => {
  vi.spyOn(api, "GET").mockResolvedValue({
    data: { ...receipt(), candidate: null },
    response: new Response("", { status: 200 }),
  } as never);
  page();
  open();
  await screen.findByText(
    "此 Run 没有持久候选记录；未从最终答案或历史附件补造。",
  );
  expect(screen.queryByText("Unverified native text run-a")).toBeNull();
});
