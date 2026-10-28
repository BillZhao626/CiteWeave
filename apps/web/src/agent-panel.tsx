import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, message, unwrap, type Citation, type Doc } from "./api";
import { Button } from "./components/ui/button";
import { CitationText } from "./citation-text";
import { PdfEvidence } from "./pdf-evidence";
import "./agent.css";
import { NativeCandidateInspector } from "./native-candidate";
import type { components } from "./generated/api";
import {
  readPendingAgent,
  savePendingAgent,
  type PendingAgent,
} from "./agent-session";

type AgentView = components["schemas"]["AgentView"];

export function AgentPanel({
  kbId,
  docs,
  selected,
  onSelect,
}: {
  kbId: string;
  docs: Doc[];
  selected: Citation | null;
  onSelect: (c: Citation) => void;
}) {
  const [goal, setGoal] = useState(
    () => readPendingAgent(kbId)?.body.goal ?? "",
  );
  const [runId, setRunId] = useState(
    () => sessionStorage.getItem(`cw-agent:${kbId}`) ?? "",
  );
  const [operation, setOperation] = useState<PendingAgent | null>(() =>
    readPendingAgent(kbId),
  );
  const versions = docs.flatMap((d) =>
    d.versions
      .filter(
        ({ version: v }) =>
          v.status === "READY" && v.id === d.active_version_id,
      )
      .map(({ version: v }) => v.id),
  );
  const run = useQuery({
    queryKey: ["agent", runId],
    enabled: !!runId,
    queryFn: async () =>
      unwrap(
        await api.GET("/v1/agent-runs/{run_id}", {
          params: { path: { run_id: runId } },
        }),
      ),
    refetchInterval: (q) => (q.state.data?.status === "RUNNING" ? 1000 : false),
  });
  const start = useMutation({
    retry: false,
    mutationFn: async () => {
      const intent = operation ?? {
        key: crypto.randomUUID(),
        body: { goal, scope: { kb_id: kbId, version_ids: versions } },
      };
      savePendingAgent(kbId, intent);
      setOperation(intent);
      return unwrap(
        await api.POST("/v1/agent-runs", {
          params: { header: { "Idempotency-Key": intent.key } },
          body: intent.body,
        }),
      );
    },
    onSuccess: (view: AgentView) => {
      setRunId(view.id);
      sessionStorage.setItem(`cw-agent:${kbId}`, view.id);
      setOperation(null);
      savePendingAgent(kbId, null);
    },
  });
  const stop = useMutation({
    retry: false,
    mutationFn: async () =>
      unwrap(
        await api.POST("/v1/agent-runs/{run_id}/terminate", {
          params: { path: { run_id: runId } },
        }),
      ),
    onSuccess: () => {
      void run.refetch();
    },
  });
  const view = run.data;
  const busy = start.isPending || view?.status === "RUNNING";
  return (
    <section className="chat-panel agent-panel" aria-label="只读 Agent">
      <div className="section-heading">
        <h3>只读 Agent</h3>
        <span role="status">
          {view?.status ?? "就绪"} · {view?.stage ?? "等待任务"}
        </span>
      </div>
      <p className="muted">
        实验能力 ·
        默认关闭。可在授权文档内检索、查看元数据和读取精确证据；运行需要单独配置有界授权。
        自主多文档研究的完整性与来源支持仍需验证。
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          start.mutate();
        }}
      >
        <label htmlFor="agent-goal">用户目标</label>
        <textarea
          id="agent-goal"
          value={goal}
          maxLength={2000}
          disabled={busy || !!operation}
          onChange={(e) => setGoal(e.target.value)}
        />
        <Button
          type="submit"
          disabled={busy || !goal.trim() || !versions.length}
        >
          {operation ? "读取同一请求" : "运行只读 Agent"}
        </Button>
      </form>
      {(start.error || run.error || stop.error) && (
        <p role="alert" className="error">
          {message(start.error || run.error || stop.error)}
        </p>
      )}
      {view && (
        <>
          <p className="question-bubble">{view.request.goal}</p>
          {view.error_code && <p role="alert">{view.error_code}</p>}
          <NativeCandidateInspector origin="agent" runId={view.id} />
          {view.final_answer && (
            <div className="answer-text">
              <CitationText
                text={view.final_answer}
                citations={view.citations ?? []}
                selected={selected}
                onSelect={onSelect}
              />
            </div>
          )}
          {(view.citations ?? []).map((c) => (
            <button
              type="button"
              className="citation-card"
              key={c.evidence_id}
              onClick={() => onSelect(c)}
            >
              <strong>
                {c.label} · {c.filename}
              </strong>
              <p>{c.span.quote}</p>
            </button>
          ))}
          {selected &&
            (view.citations ?? []).some(
              (c) => c.evidence_id === selected.evidence_id,
            ) && (
              <aside aria-label="Agent 原文证据">
                <h4>原文证据 · {selected.label}</h4>
                <PdfEvidence key={selected.evidence_id} citation={selected} />
              </aside>
            )}
          <ol>
            {view.trace
              .filter((e) => e.kind === "tool_result")
              .map((e, i) => (
                <li key={i}>
                  <pre>{JSON.stringify(e.result, null, 2)}</pre>
                </li>
              ))}
          </ol>
          <details>
            <summary>完整 Trace · {view.id}</summary>
            <pre>{JSON.stringify(view, null, 2)}</pre>
          </details>
          <p className="muted">
            语义支持尚未人工评价。引用定位通过不代表完整支持。
          </p>
          <Button onClick={() => void run.refetch()}>读取持久结果</Button>
          {view.status === "RUNNING" &&
            Date.parse(view.deadline) <= Date.now() && (
              <Button onClick={() => stop.mutate()}>安全终止已过期运行</Button>
            )}
          {view.status !== "RUNNING" && (
            <Button
              onClick={() => {
                setRunId("");
                sessionStorage.removeItem(`cw-agent:${kbId}`);
                setGoal("");
              }}
            >
              新任务
            </Button>
          )}
        </>
      )}
    </section>
  );
}
