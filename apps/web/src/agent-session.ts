import type { components } from "./generated/api";

export type PendingAgent = {
  key: string;
  body: components["schemas"]["AgentRequest"];
};

export function readPendingAgent(kbId: string): PendingAgent | null {
  try {
    const value = JSON.parse(
      sessionStorage.getItem(`cw-agent-pending:${kbId}`) ?? "null",
    ) as PendingAgent | null;
    if (
      !value ||
      typeof value.key !== "string" ||
      !value.key ||
      typeof value.body.goal !== "string" ||
      value.body.scope.kb_id !== kbId ||
      !Array.isArray(value.body.scope.version_ids) ||
      !value.body.scope.version_ids.every((v) => typeof v === "string")
    )
      return null;
    return value;
  } catch {
    return null;
  }
}

export function savePendingAgent(kbId: string, value: PendingAgent | null) {
  if (value)
    sessionStorage.setItem(`cw-agent-pending:${kbId}`, JSON.stringify(value));
  else sessionStorage.removeItem(`cw-agent-pending:${kbId}`);
}
