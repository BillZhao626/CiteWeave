// @vitest-environment jsdom
// Authored UI controls, not actual answers or semantic-quality evidence.
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "./api";
import { AgentPanel } from "./agent-panel";
import { readPendingAgent, savePendingAgent } from "./agent-session";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: { GET: vi.fn(), POST: vi.fn() },
}));
vi.mock("./native-candidate", () => ({ NativeCandidateInspector: () => null }));
const id = "eb4570e8-25b2-4638-9663-3c272ff46591";
const select = vi.fn();
function setup(kb = "kb") {
  vi.mocked(api.GET).mockResolvedValue({
    data: {
      id,
      request: {
        goal: "Authored saved task",
        scope: { kb_id: kb, version_ids: [] },
      },
      status: "COMPLETED",
      stage: "terminal",
      final_answer: "Authored saved result",
      citations: [],
      trace: [],
      provider: [{ model: "cw-local-qwen3-4b-q4km" }],
    },
    response: new Response("{}"),
  } as never);
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <AgentPanel kbId="kb" docs={[]} selected={null} onSelect={select} />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("打开已有 Agent 运行"));
}
beforeEach(() => {
  sessionStorage.clear();
  vi.clearAllMocks();
});
afterEach(cleanup);

it("opens an existing run through authenticated GET without dispatch or clearing a pending intent", async () => {
  setup();
  fireEvent.change(screen.getByLabelText("运行 ID"), { target: { value: id } });
  fireEvent.click(screen.getByRole("button", { name: "打开运行记录" }));
  await screen.findByText("Authored saved result");
  expect(screen.getByText(/本次运行模型：cw-local-qwen3-4b-q4km/)).toBeTruthy();
  expect(api.POST).not.toHaveBeenCalled();
  expect(api.GET).toHaveBeenCalledWith("/v1/agent-runs/{run_id}", {
    params: { path: { run_id: id } },
  });
  expect(select).toHaveBeenCalledWith(null);
  expect(sessionStorage.getItem("cw-agent:kb")).toBe(id);
});

it("does not display an authorized run under the wrong knowledge base", async () => {
  setup("another-kb");
  fireEvent.change(screen.getByLabelText("运行 ID"), { target: { value: id } });
  fireEvent.click(screen.getByRole("button", { name: "打开运行记录" }));
  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toContain(
      "该运行不属于当前知识库",
    ),
  );
  expect(screen.queryByText("Authored saved result")).toBeNull();
  expect(api.POST).not.toHaveBeenCalled();
  expect(sessionStorage.getItem("cw-agent:kb")).toBeNull();
});

it("preserves a lost-response intent while another run is offered", () => {
  const intent = {
    key: "original-key",
    body: { goal: "Original task", scope: { kb_id: "kb", version_ids: ["v"] } },
  };
  savePendingAgent("kb", intent);
  setup();
  fireEvent.change(screen.getByLabelText("运行 ID"), { target: { value: id } });
  expect(
    (screen.getByRole("button", { name: "打开运行记录" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
  expect(readPendingAgent("kb")).toEqual(intent);
  expect(api.GET).not.toHaveBeenCalled();
  expect(api.POST).not.toHaveBeenCalled();
});
