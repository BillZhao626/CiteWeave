// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { QuoteDialog } from "./quote";
import type { Result } from "./service";

vi.mock("../pdf-page", () => ({ PdfPage: () => null }));

// Both copies of the same sentence can be eligible. The control used to open
// the dialog determines whether we are walking a full claim or a local point.
function labels(group: string[], label = "E3") {
  const ids = ["E1", "E2", "E3", "E4"];
  const result = {
    reading: {
      id: "turn-a",
      kb_id: "kb",
      request: { question: "这次决定了什么？" },
      focus: {},
      claims: [
        { text: "第九次 · 共识", labels: ids.slice(0, 3), quotes: ["E3"] },
      ],
      documents: [
        {
          source: {
            identity: "E1",
            version_id: "foo",
            format: "DOCX",
            label: "第九次",
          },
          points: [
            { labels: ["E2", "E3"], continuation: [], summary: "开放时段" },
          ],
        },
      ],
      references: ids.map((k) => ({
        label: k,
        version_id: "foo",
        evidence_ids: ["doc"],
      })),
    },
    excerpts: ids.map((k) => ({ label: k, text: "开放时段" })),
  } as unknown as Result;
  const html = renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <QuoteDialog
        result={result}
        target={{ label, group }}
        choose={() => {}}
        close={() => {}}
      />
    </QueryClientProvider>,
  );
  const dialog = new DOMParser().parseFromString(html, "text/html");
  return Array.from(
    dialog.querySelectorAll(".rd-chain-link > span:first-child"),
    (el) => el.textContent,
  );
}

it("retains the original title and scope when navigating from the body of the claim", () => {
  const claim = ["E1", "E2", "E3"];
  for (const label of claim) expect(labels(claim, label)).toEqual(claim);
});
it("does not give the entire reference list to one statement", () => {
  const point = ["E2", "E3"];
  expect(labels(point)).toEqual(point);
  expect(labels(["E1", "E2", "E3", "E4"])).toEqual(point);
});
