// @vitest-environment jsdom
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { checkRevision, revisionIdentity } from "./revision-data";
import { RevisionTrail } from "./revision-trail";
import type { Result } from "./service";

const frame = "b".repeat(64);
const options = {
  frame,
  kind: "revision" as const,
  previous: 2,
  following: 3,
  status: 4,
};
const step = { earlier: "E9", later: "E5", forward: "E11", backward: "E6" };
function rowData() {
  const values = [
    "Key",
    "From",
    "To",
    "State",
    "B2",
    "B1",
    null,
    "not passed",
    "B1",
    null,
    "B2",
    "0",
  ];
  const ids = values.map((v, i) => (v ? "E" + (i + 1) : null));
  const cells = values.flatMap((v, i) =>
    v
      ? [
          {
            label: ids[i],
            text: v,
            cell: { frame, row: Math.floor(i / 4) + 1, column: (i % 4) + 1 },
            location:
              "Sheet · " +
              String.fromCharCode(65 + (i % 4)) +
              (Math.floor(i / 4) + 1),
          },
        ]
      : [],
  );
  return {
    reading: {
      request: { version_ids: ["test"], revision_columns: options },
      focus: { target: "table", topic: "B1" },
      documents: [
        {
          source: { version_id: "test" },
          grid: {
            headers: ids.slice(0, 4),
            rows: [ids.slice(4, 8), ids.slice(8)],
          },
        },
      ],
      references: cells,
      revision_proof: { selected: "E9", steps: [{ ...step }] },
      guidance: "Only document status is shown.",
    },
    excerpts: cells,
  } as unknown as Result;
}

it("retains the two independent directions and the original status anchors", () => {
  const result = rowData();
  expect(() => checkRevision(result)).not.toThrow();
  const open = vi.fn();
  render(<RevisionTrail result={result} show={open} />);
  for (const [title, target] of [
    [/去向/, "E11"],
    [/来源/, "E6"],
    [/not passed/, "E8"],
    [/^0 /, "E12"],
  ] as const) {
    fireEvent.click(screen.getByRole("button", { name: title }));
    expect(open).toHaveBeenLastCalledWith(
      expect.objectContaining({
        label: target,
        group: expect.arrayContaining([target]),
      }),
    );
  }
});
it("refuses a different version, swapped direction, unrelated cell or absent step", () => {
  for (const step of [
    { forward: "E6" },
    { earlier: "E8" },
    { later: "E9" },
    { backward: "E8" },
  ]) {
    const result = rowData();
    Object.assign(result.reading.revision_proof!.steps[0], step);
    expect(() => checkRevision(result)).toThrow("reading_identity_invalid");
  }
  const missing = rowData();
  missing.reading.revision_proof!.steps = [];
  expect(() => checkRevision(missing)).toThrow("reading_identity_invalid");
  const flipped = rowData();
  flipped.reading.request.revision_columns = {
    ...options,
    following: 2,
    previous: 3,
  };
  expect(() => checkRevision(flipped)).toThrow("reading_identity_invalid");
  const req = rowData().reading.request;
  expect(revisionIdentity(flipped.reading.request)).not.toEqual(
    revisionIdentity(req),
  );
  const changed = rowData();
  changed.reading.request.version_ids = ["different"];
  expect(() => checkRevision(changed)).toThrow("reading_identity_invalid");
});
