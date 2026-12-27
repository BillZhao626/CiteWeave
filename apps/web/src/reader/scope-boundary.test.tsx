// @vitest-environment jsdom
import { render, fireEvent } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { Proceedings } from "./proceedings";
import { readResult } from "./service";

function report() {
  return {
    reading: {
      request: { version_ids: ["first", "later"] },
      focus: {
        target: "proceedings",
        origin: "continued",
        refinements: ["培训"],
      },
      documents: [
        {
          found: [],
          source: {
            version_id: "first",
            label: "报告甲",
            kind: "MEETING_RECORD",
          },
          points: [
            {
              record_role: "范围说明",
              labels: ["E3", "E4", "E5"],
              continuation: ["E5"],
            },
          ],
        },
        {
          found: [],
          source: {
            version_id: "later",
            label: "报告乙",
            kind: "MEETING_RECORD",
          },
          points: [],
        },
      ],
      references: ["E3", "E4", "E5"].map((label, n) => ({
        version_id: "first",
        label,
        location: "¶" + (13 + n),
      })),
      claims: [] as unknown[],
      scope_notice: "只找到讨论范围。",
      guidance: "记录不等于规范。",
    },
    excerpts: ["E3", "E4", "E5"].map((label) => ({ label, text: label })),
  };
}
const parse = (data: ReturnType<typeof report>) =>
  readResult(data as unknown as Parameters<typeof readResult>[0]);
it("shows a boundary and opens the first body of the scope lead, not its title or its caveat", () => {
  const proof = parse(report());
  const show = vi.fn();
  const ui = render(
    <Proceedings result={proof} show={show} expanded={false} />,
  );
  const box = ui.getByRole("complementary", { name: "本轮依据不足" });
  expect(box.textContent).toContain(proof.reading.scope_notice);
  fireEvent.click(
    ui.getByRole("button", { name: "核对范围说明 E4 · 报告甲 · ¶14" }),
  );
  expect(show).toHaveBeenCalledWith({ label: "E4", group: ["E3", "E4", "E5"] });
});
it("rejects a lead with mixed roles, no aligned body or a competing conclusion", () => {
  for (let n = 0; n < 5; n++) {
    const x = report();
    if (n === 0) x.reading.documents[0].points[0].record_role = "共识";
    if (n === 1) x.reading.claims.push({ labels: ["E4"] });
    if (n === 2) x.reading.references[1].version_id = "later";
    if (n === 3) x.reading.focus.origin = "explicit";
    if (n === 4) x.excerpts.splice(1, 1);
    expect(() => parse(x)).toThrow("reading_identity_invalid");
  }
});
