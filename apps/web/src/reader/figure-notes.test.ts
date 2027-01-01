import { expect, it } from "vitest";
import { example } from "./evolution.fixture";
import {
  assertIdentity,
  hasUpdates,
  type PairRequest,
  type ReadingPair,
} from "./figure-notes-data";

function entry() {
  const text: ReadingPair["text"] = example(),
    figures: ReadingPair["text"] = example();
  text.pins = text.entries.length;
  figures.topic_id = "other";
  figures.pdf_areas = true;
  figures.entries[0].id = "plot";
  for (const e of [...text.entries, ...figures.entries]) e.updates = [];
  const value: ReadingPair = {
    text,
    figures,
    status: "recorded",
    revision_id: "saved",
    note: "Different configurations.",
    checked: true,
    selections: ["plot"],
    updated: "2026-04-02T19:05:00Z",
  };
  const request: PairRequest = {
    text_revision_id: text.revision_id,
    operation_id: "saved",
    expected: null,
    change: {
      kind: "pair",
      note: value.note!,
      checked: true,
      figure_topic_id: figures.topic_id,
      figure_revision_id: figures.revision_id,
      selections: ["plot"],
    },
  };
  return { text, figures, value, request };
}
it("binds a saved judgment to both revisions and the exact ordered selection", () => {
  const { text, figures, value, request } = entry();
  expect(() => assertIdentity(text.topic_id, value, request)).not.toThrow();
  for (const selections of [[], ["other"], ["plot", "plot"]]) {
    expect(() =>
      assertIdentity(text.topic_id, { ...value, selections }, request),
    ).toThrow();
  }
  expect(() =>
    assertIdentity(text.topic_id, { ...value, note: "different" }, request),
  ).toThrow();
  expect(() =>
    assertIdentity(text.topic_id, { ...value, checked: false }, request),
  ).toThrow();
  expect(() =>
    assertIdentity(
      text.topic_id,
      { ...value, figures: { ...figures, revision_id: "replacement" } },
      request,
    ),
  ).toThrow();
  expect(() =>
    assertIdentity(
      text.topic_id,
      { ...value, text: { ...text, revision_id: "replacement" } },
      request,
    ),
  ).toThrow();
});
it("accepts a withdrawal that overtook a retry without leaking the prior decision", () => {
  const { text, value, request } = entry();
  const after: ReadingPair = {
    ...value,
    status: "empty",
    figures: null,
    note: null,
    selections: [],
    checked: false,
    revision_id: "later",
  };
  expect(() => assertIdentity(text.topic_id, after, request)).not.toThrow();
  expect(() =>
    assertIdentity(text.topic_id, { ...after, note: "removed" }, request),
  ).toThrow();
  expect(() =>
    assertIdentity(
      text.topic_id,
      { ...after, status: "unavailable", figures: value.figures },
      request,
    ),
  ).toThrow();
});
it("does not carry a confirmation forward when a selected version changes", () => {
  const { text, figures, value } = entry();
  figures.entries[0].updates.push({
    version_id: "original",
    sequence: 1,
    latest_sequence: 2,
  });
  expect(hasUpdates(text, figures, [])).toBe(false);
  expect(hasUpdates(text, figures, ["plot"])).toBe(true);
  expect(() => assertIdentity(text.topic_id, value)).toThrow();
  expect(() =>
    assertIdentity(text.topic_id, { ...value, status: "recheck" }),
  ).toThrow();
  expect(() =>
    assertIdentity(text.topic_id, {
      ...value,
      status: "recheck",
      checked: false,
    }),
  ).not.toThrow();
});
