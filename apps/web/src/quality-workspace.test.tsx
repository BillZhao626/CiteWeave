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
import { QualityWorkspace } from "./quality-workspace";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: { GET: vi.fn() },
}));
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

type Batch = components["schemas"]["QualityBatchView"];
const artifact = {
  id: "original-engineering-fixture",
  version: "1",
  sha256: "a".repeat(64),
};
function batch(
  id: string,
  prefix: string,
  verdicts: ("PASS" | "FAIL")[],
): Batch {
  return {
    id,
    scope: "PARTIAL_EXPERIMENT",
    assessment: artifact,
    source_heads: [],
    planned: 2,
    task_counts: { PASS: 1, FAIL: 1 },
    aspect_counts: { PASS: 1, MISSING: 1 },
    aspect_denominator: 2,
    legal_terminals: 2,
    final_answers: 2,
    missing_assessments: 0,
    human_status: "HUMAN_PENDING",
    judge_status: "NOT_RUN",
    independent_test: "NOT_RUN",
    release: "NO_GO",
    assessment_origin: "AI_PROVISIONAL",
    claim_support: { scope: "NOT_MEASURED", comparable: false },
    tasks: verdicts.map((verdict, index) => ({
      id: prefix + (index + 1),
      instance: prefix.toUpperCase() + (index + 1),
      case_id: "same-original-question",
      verdict,
      runtime_status: "COMPLETED",
      legal_terminal: true,
      detail: artifact,
    })),
  };
}

it("keeps repeated-question instance pairs distinct when opening gained and lost PASS", async () => {
  vi.mocked(api.GET).mockRejectedValue(
    new Error("Synthetic unavailable detail"),
  );
  const before = batch("before", "q", ["PASS", "FAIL"]);
  const after = batch("after", "d", ["FAIL", "PASS"]);
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <QualityWorkspace
        data={{
          batches: [before, after],
          comparisons: [
            {
              id: "matched",
              baseline_id: "before",
              candidate_id: "after",
              comparison_kind: "DESCRIPTIVE_MATCHED_PARTIAL",
              comparable: false,
              causal_comparable: false,
              reasons: ["explicit_matched_partial_instances_observation_only"],
              matched_tasks: [
                { baseline_task_id: "q1", candidate_task_id: "d1" },
                { baseline_task_id: "q2", candidate_task_id: "d2" },
              ],
              new_pass: ["same-original-question"],
              lost_pass: ["same-original-question"],
              task_pass_delta: 0,
              aspect_pass_delta: 0,
              legal_terminal_delta: 0,
              decision: "NOT_ELIGIBLE",
            },
          ],
        }}
      />
    </QueryClientProvider>,
  );
  expect(screen.getByText("晋级决定：NOT_ELIGIBLE")).toBeTruthy();
  fireEvent.click(
    screen.getByRole("button", {
      name: "after · 实例 D2 · PASS · same-original-question",
    }),
  );
  await waitFor(() =>
    expect(api.GET).toHaveBeenCalledWith(
      "/v1/evaluation-workspace/quality-batches/{batch_id}/tasks/{task_id}",
      { params: { path: { batch_id: "after", task_id: "d2" } } },
    ),
  );
  fireEvent.click(
    screen.getByRole("button", {
      name: "before · 实例 Q1 · PASS · same-original-question",
    }),
  );
  await waitFor(() =>
    expect(api.GET).toHaveBeenCalledWith(
      "/v1/evaluation-workspace/quality-batches/{batch_id}/tasks/{task_id}",
      { params: { path: { batch_id: "before", task_id: "q1" } } },
    ),
  );
});
