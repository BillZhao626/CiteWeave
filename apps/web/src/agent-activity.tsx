import { Search, BookOpen, CircleAlert, CircleDot, Wrench } from "lucide-react";

export function AgentActivity({ trace }: { trace: Record<string, unknown>[] }) {
  const events = trace.filter((event) => event.kind === "tool_result");
  return (
    <section className="agent-activity" aria-label="实际工具活动">
      <h3>
        研究过程 <span>{events.length} 次已记录工具结果</span>
      </h3>
      {!events.length && <p className="muted">没有保存的工具结果。</p>}
      <ol>
        {events.map((event, index) => {
          const result =
            event.result && typeof event.result === "object"
              ? (event.result as Record<string, unknown>)
              : {};
          const name = String(
            event.tool ?? event.name ?? result.tool ?? "未记录工具名称",
          );
          const status =
            typeof result.status === "string"
              ? result.status
              : typeof event.status === "string"
                ? event.status
                : "结果已记录";
          const Icon = /search/.test(name)
            ? Search
            : /read/.test(name)
              ? BookOpen
              : Wrench;
          return (
            <li key={index}>
              <span className="activity-icon">
                <Icon size={16} />
              </span>
              <div>
                <strong>{name}</strong>
                <p>{status}</p>
                <details>
                  <summary>工具实际输入 / 结果</summary>
                  <pre>{JSON.stringify(event, null, 2)}</pre>
                </details>
              </div>
              <span className="activity-result">
                {/fail|error|invalid/i.test(status) ? (
                  <CircleAlert size={15} />
                ) : (
                  <CircleDot size={15} />
                )}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="muted">仅展示已记录的工具活动；工具完成不代表答案正确。</p>
    </section>
  );
}
