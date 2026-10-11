// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import { readPendingAgent, savePendingAgent } from "./agent-session";

describe("Agent recovery intent", () => {
  beforeEach(() => sessionStorage.clear());
  it("retains the same key, question and immutable scope across a lost response and reload", () => {
    const intent = {
      key: "stable-operation",
      body: {
        goal: "Original question",
        scope: { kb_id: "kb", version_ids: ["v1"] },
      },
    };
    savePendingAgent("kb", intent);
    expect(readPendingAgent("kb")).toEqual(intent);
    expect(readPendingAgent("other")).toBeNull();
    savePendingAgent("kb", null);
    expect(readPendingAgent("kb")).toBeNull();
  });
  it("rejects corrupt or mismatched stored authorization metadata", () => {
    sessionStorage.setItem("cw-agent-pending:kb", "broken");
    expect(readPendingAgent("kb")).toBeNull();
    sessionStorage.setItem(
      "cw-agent-pending:kb",
      JSON.stringify({
        key: "k",
        body: { goal: "g", scope: { kb_id: "other", version_ids: ["v"] } },
      }),
    );
    expect(readPendingAgent("kb")).toBeNull();
  });
});
