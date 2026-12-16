// @vitest-environment jsdom
import { StrictMode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import {
  AcceptedAnswer,
  ConversationPanel,
  TraceInspector,
} from "./conversation-panel";
import {
  ConversationSession,
  type ConversationTrace,
  type PublicRun,
} from "./conversation-session";
import type { Citation, Doc } from "./api";
import { ApiError } from "./api";

vi.mock("./pdf-evidence", () => ({
  PdfEvidence: ({ citation }: { citation: Citation }) => (
    <div data-testid="pdf-location">
      {citation.content_url} · {citation.document_version_id} ·{" "}
      {citation.span.boxes[0].page_index}
    </div>
  ),
}));
afterEach(cleanup);
const citation: Citation = {
  label: "E1",
  evidence_id: "e1",
  document_version_id: "v1",
  filename: "original.pdf",
  content_url: "/v1/document-versions/v1/content",
  span: {
    id: "e1",
    scope: { workspace_id: "w", kb_id: "kb", revision_id: "v1" },
    block_id: "b",
    source_sha256: "a",
    canonical_text_sha256: "b",
    normalizer_revision: "n",
    start_offset: 0,
    end_offset: 4,
    quote: "Fact",
    quote_sha256: "c",
    locator_kind: "pdf_bbox",
    boxes: [{ page_index: 2, left: 0.1, top: 0.1, right: 0.5, bottom: 0.2 }],
    support_status: "not_assessed",
  },
};
const run: PublicRun = {
  revision: "conversation-api-v1",
  id: "r",
  conversation_id: "c",
  turn_id: "t",
  retry_of: null,
  expected_head: null,
  status: "ACCEPTED",
  created_at: "2026-09-30",
  completed_at: "2026-09-30",
  deadline_elapsed: false,
  accepted: {
    revision: "conversation-result-v1",
    acceptance_id: "a",
    conversation_id: "c",
    turn_id: "t",
    run_id: "r",
    created_at: "2026-09-30",
    result: {
      kind: "documentary_answer",
      text: "Answer [E1]",
      citations: [citation],
      documents: [{ document_id: "d", document_version_id: "v1" }],
    },
  },
};
const trace: ConversationTrace = {
  revision: "conversation-trace-v1",
  conversation_id: "c",
  turn_id: "t",
  run_id: "r",
  retry_of: null,
  input_head_id: null,
  acceptance_id: "a",
  output_state_id: "a",
  original_question: "Original question",
  scope: { kb_id: "kb", version_ids: ["v1"] },
  persistence_profile: "conversation-core-v1",
  status: "ACCEPTED",
  created_at: "2026-09-30",
  completed_at: "2026-09-30",
  metadata_availability: "control_bundle",
  semantic_support: "NOT_ASSESSED",
  reliability_events: [],
  reliability_truncated: false,
};
const doc: Doc = {
  id: "d",
  kb_id: "kb",
  title: "Original document",
  active_version_id: "v1",
  versions: [
    {
      version: {
        id: "v1",
        document_id: "d",
        kb_id: "kb",
        sequence: 1,
        filename: "original.pdf",
        license: "original",
        source_sha256: "a",
        status: "READY",
        chunk_count: 1,
        page_count: 3,
        source_format: "PDF",
        physical_pages_applicable: true,
        profile: {},
        index_collection: null,
        created_at: "2026-09-30",
      },
      job: {
        id: "j",
        document_version_id: "v1",
        status: "READY",
        kind: "ingest",
        attempt: 1,
        max_attempts: 1,
        created_at: "2026-09-30",
        started_at: null,
        finished_at: null,
        error_code: null,
        error_message: null,
        pipeline_version: "fixture",
        events: [],
      },
    },
  ],
};

describe("accepted product surfaces", () => {
  function restoredTransport() {
    const storage = {
      getItem: vi.fn(() =>
        JSON.stringify({
          revision: 1,
          createKey: "create-key",
          conversationId: "c",
          runIds: ["r"],
          versions: ["v1"],
        }),
      ),
      setItem: vi.fn(),
    };
    const transport = {
      create: vi.fn(async () => ({
        revision: "conversation-api-v1" as const,
        id: "new-conversation",
        head_id: null,
        active_run_id: null,
        active_turn_id: null,
      })),
      conversation: vi.fn(async () => ({
        revision: "conversation-api-v1" as const,
        id: "c",
        head_id: "a",
        active_run_id: null,
        active_turn_id: null,
      })),
      submit: vi.fn(async () => run),
      run: vi.fn<(conversationId: string, runId: string) => Promise<PublicRun>>(
        async () => run,
      ),
      trace: vi.fn<
        (conversationId: string, runId: string) => Promise<ConversationTrace>
      >(async () => trace),
    };
    return { storage, transport };
  }
  it.each([
    ["earlier acceptance", { expected_head: "earlier" }, "a"],
    ["newer acceptance", {}, "newer"],
    ["earlier attempt", { retry_of: "failed" }, "a"],
  ] as const)(
    "labels a view missing an %s without reading hidden runs",
    async (_, patch, head) => {
      const { storage, transport } = restoredTransport();
      transport.run.mockResolvedValue({ ...run, ...patch });
      transport.conversation.mockResolvedValue({
        revision: "conversation-api-v1",
        id: "c",
        head_id: head,
        active_turn_id: null,
        active_run_id: null,
      });
      const { container } = render(
        <ConversationPanel
          kbId="kb"
          docs={[doc]}
          selected={null}
          onSelect={vi.fn()}
          session={new ConversationSession("kb", storage, transport)}
        />,
      );
      await screen.findByText("文档答案");
      expect(screen.getByText("已载入 1 轮")).toBeTruthy();
      expect(screen.getByText("/ 部分记录")).toBeTruthy();
      expect(screen.getByText(/最近一次成功保存的设置/)).toBeTruthy();
      expect(container.querySelector(".turn-number")).toBeNull();
      expect(screen.queryByText("/ 第 1 轮")).toBeNull();
      expect(transport.run.mock.calls).toEqual([["c", "r"]]);
      expect(transport.trace.mock.calls).toEqual([["c", "r"]]);
      expect(transport.submit).not.toHaveBeenCalled();
    },
  );
  it.each([
    ["a", "ACCEPTED", "本轮会话设置 · 已保存 1 项、已更新 1 项、已撤回 1 项"],
    ["other", "ACCEPTED", null],
    ["a", "UNKNOWN", null],
  ] as const)(
    "binds the receipt to the displayed acceptance %s and status %s",
    async (acceptance_id, status, expected) => {
      const { storage, transport } = restoredTransport();
      transport.trace.mockResolvedValue({
        ...trace,
        acceptance_id,
        status,
        setting_changes: { saved: 1, updated: 1, withdrawn: 1 },
      });
      const { container } = render(
        <ConversationPanel
          kbId="kb"
          docs={[doc]}
          selected={null}
          onSelect={vi.fn()}
          session={new ConversationSession("kb", storage, transport)}
        />,
      );
      await screen.findByText("文档答案");
      expect(screen.queryByText(/本轮会话设置/)?.textContent ?? null).toBe(
        expected,
      );
      expect(
        container.querySelector(".answer-text")?.textContent,
      ).not.toContain("本轮会话设置");
      expect(transport.trace).toHaveBeenCalledTimes(1);
    },
  );
  it("counts retried Runs with the same Turn as one conversation round", async () => {
    const { storage, transport } = restoredTransport();
    storage.getItem.mockReturnValue(
      JSON.stringify({
        revision: 1,
        conversationId: "c",
        runIds: ["failed-run", "r"],
        versions: ["v1"],
      }),
    );
    const failedRun: PublicRun = {
      ...run,
      id: "failed-run",
      status: "FAILED",
      accepted: null,
    };
    transport.run.mockImplementation(async (_conversation, id) =>
      id === failedRun.id ? failedRun : { ...run, retry_of: failedRun.id },
    );
    transport.trace.mockImplementation(async (_conversation, id) => ({
      ...trace,
      run_id: id,
      status: id === failedRun.id ? "FAILED" : "ACCEPTED",
      acceptance_id: id === failedRun.id ? null : trace.acceptance_id,
    }));
    const { container } = render(
      <ConversationPanel
        kbId="kb"
        docs={[doc]}
        selected={null}
        onSelect={vi.fn()}
        session={new ConversationSession("kb", storage, transport)}
      />,
    );
    await waitFor(() => expect(screen.getByText("文档答案")).toBeTruthy());
    expect(screen.getByText("1 轮")).toBeTruthy();
    expect(screen.getByText("/ 第 1 轮")).toBeTruthy();
    expect(
      [...container.querySelectorAll(".turn-number")].map(
        (node) => node.textContent,
      ),
    ).toEqual(["01", "01"]);
    expect(screen.queryByText("/ 第 2 轮")).toBeNull();
    expect(transport.create).not.toHaveBeenCalled();
    expect(transport.submit).not.toHaveBeenCalled();
  });
  it("returns to the composer when starting a new conversation from the Trace view", async () => {
    const { storage, transport } = restoredTransport();
    const session = new ConversationSession("kb", storage, transport);
    render(
      <ConversationPanel
        kbId="kb"
        docs={[doc]}
        selected={null}
        onSelect={vi.fn()}
        session={session}
      />,
    );
    await waitFor(() => expect(screen.getByText("文档答案")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: /运行过程/ }));
    expect(screen.queryByLabelText("下一条问题或澄清回复")).toBeNull();
    fireEvent.click(screen.getByText("新会话"));
    await waitFor(() =>
      expect(session.getSnapshot().conversation?.id).toBe("new-conversation"),
    );
    expect(screen.getByLabelText("下一条问题或澄清回复")).toBeTruthy();
    expect(transport.create).toHaveBeenCalledTimes(1);
    expect(transport.submit).not.toHaveBeenCalled();
  });
  function recoverable() {
    const { storage, transport } = restoredTransport();
    const failed = {
      ...run,
      expected_head: "a",
      status: "UNKNOWN" as const,
      accepted: null,
    };
    const previous = {
      ...trace,
      status: failed.status,
      input_head_id: "a",
      acceptance_id: null,
      output_state_id: null,
      original_question: "Change the service signal to resume.",
    };
    const session = new ConversationSession("kb", storage, {
      ...transport,
      conversation: async () => ({
        ...(await transport.conversation()),
        review_unpublished_run_id: "r",
      }),
      run: async () => failed,
      trace: async () => previous,
    });
    render(
      <ConversationPanel
        kbId="kb"
        docs={[doc]}
        selected={null}
        onSelect={vi.fn()}
        session={session}
      />,
    );
    return { failed, previous, session, storage, transport };
  }

  it("lets the user edit a failed question without sending it or replacing an existing draft", async () => {
    const { previous, transport, storage } = recoverable();
    const restore = await screen.findByRole("button", { name: "编辑上一问" });
    const field = screen.getByLabelText(
      "下一条问题或澄清回复",
    ) as HTMLTextAreaElement;
    const check = screen.getByLabelText(/本次提问沿用/) as HTMLInputElement;
    fireEvent.change(field, { target: { value: "New question" } });
    fireEvent.click(restore);
    expect(field.value).toBe("New question");
    fireEvent.change(field, { target: { value: "" } });
    fireEvent.click(check);
    fireEvent.click(restore);
    expect(field.value).toBe(previous.original_question);
    expect(check.checked).toBe(false);
    fireEvent.click(check);
    fireEvent.change(field, {
      target: { value: previous.original_question + " " },
    });
    fireEvent.keyDown(field, { key: "Enter", ctrlKey: true });
    expect(transport.submit).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("取消编辑"));
    expect(field.value).toBe("");
    expect(check.checked).toBe(false);
    expect(JSON.stringify(storage.setItem.mock.calls)).not.toContain(
      previous.original_question,
    );
    fireEvent.click(restore);
    const changed = "For the service, save resume as my signal.";
    fireEvent.change(field, { target: { value: changed } });
    fireEvent.keyDown(field, { key: "Enter", ctrlKey: true });
    expect(transport.submit).not.toHaveBeenCalled();
    fireEvent.click(check);
    fireEvent.keyDown(field, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(transport.submit).toHaveBeenCalledTimes(1));
    expect(transport.submit).toHaveBeenCalledWith(
      "c",
      expect.any(String),
      {
        question: changed,
        expected_head: "a",
        scope: { kb_id: "kb", version_ids: ["v1"] },
      },
      "r",
    );
  });

  it.each(["scope", "head", "turn", "run", "status", "workspace", "accepted"])(
    "discards the edited question when the authorized %s changes",
    async (change) => {
      const { previous, failed, session, transport } = recoverable();
      fireEvent.click(await screen.findByText("编辑上一问"));
      const field = screen.getByLabelText(
        "下一条问题或澄清回复",
      ) as HTMLTextAreaElement;
      expect(field.value).toBe(previous.original_question);
      if (change === "scope")
        previous.scope = { ...previous.scope, version_ids: ["v2"] };
      if (change === "workspace")
        previous.scope = { ...previous.scope, kb_id: "kb2" };
      if (change === "turn") previous.turn_id = "other";
      if (change === "head") previous.input_head_id = "other";
      if (change === "run") previous.run_id = "other";
      if (change === "status") Object.assign(failed, { status: "FAILED" });
      if (change === "accepted")
        Object.assign(previous, { acceptance_id: "never" });
      await session.refresh();
      await waitFor(() => expect(field.value).toBe(""));
      expect(screen.queryByText("编辑上一问")).toBeNull();
      expect(transport.submit).not.toHaveBeenCalled();
    },
  );

  it("requires review of the specific unpublished turn before click or shortcut submission", async () => {
    const { storage, transport } = restoredTransport();
    let failed = "failure-1";
    const session = new ConversationSession("kb", storage, {
      ...transport,
      conversation: async (id) => ({
        ...(await transport.conversation()),
        id,
        review_unpublished_run_id: failed,
      }),
    });
    render(
      <ConversationPanel
        kbId="kb"
        docs={[doc]}
        selected={null}
        onSelect={vi.fn()}
        session={session}
      />,
    );
    const edit = await screen.findByLabelText("下一条问题或澄清回复");
    await screen.findByText(/上一轮没有发布/);
    const check = () => screen.getByLabelText(/本次提问沿用/);
    const send = () =>
      screen.getByRole("button", { name: "发送会话问题" }) as HTMLButtonElement;
    fireEvent.change(edit, {
      target: { value: "Correct the signal to resume." },
    });
    expect(send().disabled).toBe(true);
    fireEvent.keyDown(edit, { key: "Enter", ctrlKey: true });
    expect(transport.submit).not.toHaveBeenCalled();
    fireEvent.click(check());
    expect(send().disabled).toBe(false);
    failed = "failure-2";
    await session.refresh();
    await waitFor(() => expect(send().disabled).toBe(true));
    expect(transport.submit).not.toHaveBeenCalled();
    fireEvent.click(check());
    fireEvent.click(send());
    await waitFor(() => expect(transport.submit).toHaveBeenCalledTimes(1));
    expect(transport.submit.mock.calls[0]).toEqual([
      "c",
      expect.any(String),
      {
        question: "Correct the signal to resume.",
        expected_head: "a",
        scope: { kb_id: "kb", version_ids: ["v1"] },
      },
      "failure-2",
    ]);
    expect(
      storage.setItem.mock.calls.some((call) =>
        String(call[1]).includes("failure-2"),
      ),
    ).toBe(true);
  });
  it("keeps submission errors visible outside collapsed scope settings", async () => {
    const { storage, transport } = restoredTransport();
    transport.submit.mockRejectedValue(new ApiError(422, "invalid_scope"));
    const session = new ConversationSession("kb", storage, transport);
    const { container } = render(
      <ConversationPanel
        kbId="kb"
        docs={[doc]}
        selected={null}
        onSelect={vi.fn()}
        session={session}
      />,
    );
    await waitFor(() => expect(screen.getByText("文档答案")).toBeTruthy());
    const settings = container.querySelector<HTMLDetailsElement>(
      ".conversation-settings",
    )!;
    expect(settings.open).toBe(false);
    fireEvent.change(screen.getByLabelText("下一条问题或澄清回复"), {
      target: { value: "New question" },
    });
    fireEvent.click(screen.getByRole("button", { name: "发送会话问题" }));
    await waitFor(() =>
      expect(session.getSnapshot().notice).toContain("请求未被接受"),
    );
    const notice = screen.getByText(/请求未被接受，请检查问题与文档版本范围/);
    expect(notice.closest(".conversation-settings")).toBeNull();
    expect(settings.open).toBe(false);
    expect(transport.submit).toHaveBeenCalledTimes(1);
  });
  it("keeps missing-version admission failures visible outside collapsed settings", async () => {
    const { storage, transport } = restoredTransport();
    const session = new ConversationSession("kb", storage, transport);
    render(
      <ConversationPanel
        kbId="kb"
        docs={[]}
        selected={null}
        onSelect={vi.fn()}
        session={session}
      />,
    );
    await waitFor(() => expect(screen.getByText("文档答案")).toBeTruthy());
    const missing = screen.getByText(/已选版本不在当前可用列表中/);
    expect(missing.closest(".conversation-settings")).toBeNull();
    expect(
      (
        screen.getByRole("button", {
          name: "发送会话问题",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
    expect(transport.submit).not.toHaveBeenCalled();
  });
  it("shows durable UNKNOWN, retry, cancellation and fencing with absent usage distinct from zero", () => {
    render(
      <TraceInspector
        trace={{
          ...trace,
          status: "CANCELLED",
          operational: {
            revision: "operational-trace-v1",
            publication: "NOT_ACCEPTED",
            retry_decision: "BLOCKED_UNKNOWN",
            truncated: true,
            total: {
              phase: "total",
              availability: "CANCELLED",
              latency_ms: 0,
              measurement: "db_timestamp_difference",
            },
            durations: [
              {
                phase: "retrieval",
                availability: "UNAVAILABLE",
                latency_ms: null,
                measurement: "not_recorded",
              },
            ],
            provider_phases: [
              {
                provider_phase_id: "p",
                phase: "generation",
                state: "UNKNOWN",
                attempt: 1,
                attempt_limit: 2,
                dispatch: "MARKER_COMMITTED_SEND_UNCONFIRMED",
                retry_classification: "UNKNOWN",
                error_code: "cancel_requested",
                error_category: "provider_unknown",
                usage: null,
                estimated_yuan: null,
                price_revision: null,
              },
            ],
            timeline: [
              {
                id: "e",
                created_at: "2026-10-03T01:00:00Z",
                kind: "stale_result_rejected",
                phase: "generation",
                fence: 1,
                current_fence: 2,
                attempt: 1,
                from_state: "ADMITTED",
                to_state: "CANCELLED",
                retry_classification: "UNKNOWN",
                error_class: "stale_owner",
                error_code: "stale_owner",
                error_category: "stale_fenced",
                latency_ms: 0,
                usage: null,
              },
            ],
          },
        }}
      />,
    );
    expect(screen.getByRole("region", { name: "运行时间线" })).toBeTruthy();
    expect(screen.getByText(/发布：NOT_ACCEPTED/)).toBeTruthy();
    expect(screen.getByText(/总时长：0 ms/)).toBeTruthy();
    expect(screen.getByText(/仅显示最近 64/)).toBeTruthy();
    expect(screen.getByText(/stale_result_rejected/)).toBeTruthy();
    expect(screen.getByText(/当前 2/)).toBeTruthy();
    expect(screen.getByText(/usage：未记录/)).toBeTruthy();
    expect(screen.queryByText("Answer [E1]")).toBeNull();
  });
  it("separates pending conversation settings from the verified technical answer", () => {
    const original = run.accepted!.result;
    if (original.kind !== "documentary_answer") throw new Error("fixture");
    const pending = "Please supply a fresh setting.";
    const mixed = {
      ...run,
      accepted: {
        ...run.accepted!,
        result: { ...original, pending_clarification: pending },
      },
    };
    const onSelect = vi.fn();
    const { rerender } = render(
      <AcceptedAnswer run={mixed} selected={null} onSelect={onSelect} />,
    );
    expect(screen.getByText(pending).closest("aside")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "查看引用 E1" }));
    expect(onSelect).toHaveBeenCalledWith(citation);
    rerender(
      <AcceptedAnswer
        run={{ ...mixed, status: "FAILED" }}
        selected={null}
        onSelect={onSelect}
      />,
    );
    expect(screen.queryByText(pending)).toBeNull();
    rerender(
      <AcceptedAnswer
        run={{
          ...mixed,
          accepted: {
            ...mixed.accepted,
            result: {
              kind: "evidence_insufficient",
              text: "No supporting material",
              pending_clarification: pending,
            },
          },
        }}
        selected={null}
        onSelect={onSelect}
      />,
    );
    expect(screen.getByText(pending)).toBeTruthy();
    expect(screen.getByText("No supporting material")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "查看引用 E1" })).toBeNull();
  });
  it("renders documentary text with the existing citation parser and exact location", () => {
    const onSelect = vi.fn();
    render(<AcceptedAnswer run={run} selected={null} onSelect={onSelect} />);
    fireEvent.click(screen.getByRole("button", { name: "查看引用 E1" }));
    expect(onSelect).toHaveBeenCalledWith(citation);
    expect(screen.getByText("文档答案")).toBeTruthy();
    expect(screen.getByText(/第 3 页/)).toBeTruthy();
  });
  it.each(["clarification", "evidence_insufficient"] as const)(
    "renders %s with no documentary citations",
    (kind) => {
      render(
        <AcceptedAnswer
          run={{
            ...run,
            accepted: {
              ...run.accepted!,
              result: { kind, text: "Control response" },
            },
          }}
          selected={citation}
          onSelect={vi.fn()}
        />,
      );
      expect(screen.getByText("Control response")).toBeTruthy();
      expect(screen.queryByRole("button", { name: "查看引用 E1" })).toBeNull();
    },
  );
  it.each([
    "ADMITTED",
    "FAILED",
    "UNKNOWN",
    "CANCELLED",
    "INTERRUPTED",
    "STALE",
  ] as const)("never renders an answer as final for %s", (status) => {
    render(
      <AcceptedAnswer
        run={{ ...run, status }}
        selected={null}
        onSelect={vi.fn()}
      />,
    );
    expect(screen.queryByText("文档答案")).toBeNull();
    expect(screen.getByText("尚无此 Run 的已接受结果。")).toBeTruthy();
  });
  it("displays null Trace fields as unavailable and keeps the physical/semantic distinction", () => {
    const { rerender } = render(<TraceInspector trace={trace} />);
    expect(screen.getAllByText("未记录 / 不可用").length).toBeGreaterThan(3);
    expect(screen.queryByText("CLARIFY")).toBeNull();
    rerender(
      <TraceInspector
        trace={{
          ...trace,
          interpretation_mode: "USE_ORIGINAL",
          selected_query: "Original question",
          validation: "CURRENT_PACK_PHYSICAL_ONLY",
        }}
      />,
    );
    expect(screen.getByText("USE_ORIGINAL")).toBeTruthy();
    expect(screen.getByText(/≠ semantic support/)).toBeTruthy();
  });
  it("creates and submits once under StrictMode, rerender and refresh; reload uses GETs", async () => {
    const storage = {
      getItem: vi.fn((): string | null => null),
      setItem: vi.fn(),
    };
    const transport = {
      create: vi.fn(async () => ({
        revision: "conversation-api-v1" as const,
        id: "c",
        head_id: null,
        active_run_id: null,
        active_turn_id: null,
      })),
      conversation: vi.fn(async () => ({
        revision: "conversation-api-v1" as const,
        id: "c",
        head_id: "a",
        active_run_id: null,
        active_turn_id: null,
      })),
      submit: vi.fn(async () => run),
      run: vi.fn(async () => run),
      trace: vi.fn(async () => trace),
    };
    const session = new ConversationSession("kb", storage, transport);
    const panel = (
      <StrictMode>
        <ConversationPanel
          kbId="kb"
          docs={[doc]}
          selected={null}
          onSelect={vi.fn()}
          session={session}
        />
      </StrictMode>
    );
    const view = render(panel);
    expect(transport.create).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("开始会话"));
    await waitFor(() => expect(screen.getByText("新会话")).toBeTruthy());
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.change(screen.getByLabelText("下一条问题或澄清回复"), {
      target: { value: "Original question" },
    });
    fireEvent.click(screen.getByRole("button", { name: "发送会话问题" }));
    await waitFor(() => expect(screen.getByText("文档答案")).toBeTruthy());
    view.rerender(panel);
    fireEvent.click(screen.getByText("刷新持久状态"));
    await waitFor(() => expect(session.getSnapshot().busy).toBe(false));
    expect(transport.create).toHaveBeenCalledTimes(1);
    expect(transport.submit).toHaveBeenCalledTimes(1);
    expect(transport.submit.mock.calls[0]).toEqual([
      "c",
      expect.any(String),
      {
        question: "Original question",
        expected_head: null,
        scope: { kb_id: "kb", version_ids: ["v1"] },
      },
    ]);
    const saved = storage.setItem.mock.calls.at(-1)!;
    storage.getItem.mockReturnValue(saved[1]);
    view.unmount();
    render(
      <StrictMode>
        <ConversationPanel
          kbId="kb"
          docs={[doc]}
          selected={citation}
          onSelect={vi.fn()}
          session={new ConversationSession("kb", storage, transport)}
        />
      </StrictMode>,
    );
    await waitFor(() => expect(screen.getByText("文档答案")).toBeTruthy());
    expect(screen.getByTestId("pdf-location").textContent).toContain(
      "/v1/document-versions/v1/content · v1 · 2",
    );
    expect(transport.submit).toHaveBeenCalledTimes(1);
  });
});
