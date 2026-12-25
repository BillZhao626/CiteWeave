import { describe, expect, it } from "vitest";
import {
  type Brief,
  type History,
  type Version,
  primary,
  readingSets,
  inReadingOrder,
  withReceipt,
} from "./service";

const previous: History = {
  id: "one",
  thread_id: "start",
  parent_id: null,
  title: "开启",
  question: "我先读哪一份？",
  source_count: 1,
  created_at: "2026-10-01T00:00:00Z",
};
const answer = {
  id: "two",
  thread_id: "start",
  title: "资料对照",
  documents: [{}, {}],
  created_at: "2026-10-01T00:00:01Z",
  request: { question: "这次有什么不同？", expected_head: "one" },
} as Brief;

describe("document desk", () => {
  it("keeps sidebar A and B in reading order without mutating history or assigning missing versions", () => {
    const raw = ["new", "b", "other", "a"].map((id) => ({ id }) as Version);
    const selected = ["a", "b", "missing"];
    expect(inReadingOrder(raw, selected).map((v) => v.id)).toEqual([
      "a",
      "b",
      "new",
      "other",
    ]);
    expect(raw.map((d) => d.id)).toEqual(["new", "b", "other", "a"]);
    expect(inReadingOrder(raw)).toBe(raw);
  });
  it("places the accepted head in both views before the history refetch", () => {
    const entries = withReceipt([previous], answer, true);
    expect(entries.map((x) => x.id)).toEqual(["two", "one"]);
    expect(entries[0].parent_id).toBe(previous.id);
    expect(entries[0].question).toBe(answer.request.question);
    expect(entries[0].source_count).toBe(2);
    expect(withReceipt(entries, answer, true)).toEqual(entries);
    expect(withReceipt([previous], answer, false)).toEqual(entries.slice(0, 1));
    const other = { ...previous, id: "else", thread_id: "else" };
    expect(withReceipt([other, previous], answer, false)).toEqual([
      entries[0],
      other,
    ]);
  });
  it("keeps a newer server-confirmed head on a delayed response", () => {
    const newer = { ...previous, id: "newer", parent_id: "two" };
    expect(withReceipt([newer, previous], answer, true)).toEqual([
      newer,
      previous,
    ]);
    expect(withReceipt([newer], answer, false)).toEqual([newer]);
  });
  it("opens the first condition of a list before its subsequent note", () => {
    const p = {
      labels: ["E1", "E2", "E3", "E4"],
      continuation: ["E3", "E4"],
      category: "decision" as const,
      qualifications: [],
      topics: [],
      matches: [],
      summary: "details",
      note: null,
    };
    expect(primary(p)).toBe("E3");
    expect(primary({ ...p, continuation: [] })).toBe("E4");
  });
});

function version(
  id: string,
  label: string,
  extra: Partial<Version> = {},
): Version {
  return {
    id,
    document_id: "d" + id,
    status: "READY",
    sequence: 1,
    filename: "meeting.docx",
    source_metadata: {
      kind: "MEETING_RECORD",
      registration: "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
      version_label: label,
    },
    ...extra,
  } as Version;
}

describe("explicit source selection", () => {
  it("offers only a complete registered set with reproducible order", () => {
    const a = version("a", "report 2"),
      b = version("b", "report 12");
    expect(readingSets([b, a], [])[0].ids).toEqual(["a", "b"]);
    expect(readingSets([a, { ...b, document_id: a.document_id }], [])).toEqual(
      [],
    );
    expect(readingSets([a, { ...b, source_metadata: undefined }], [])).toEqual(
      [],
    );
    expect(
      readingSets([a, b, ...["c", "d", "e"].map((x) => version(x, x))], []),
    ).toEqual([]);
  });
  it("never completes a missing history scope from a substitute version", () => {
    const past = { ...previous, source_count: 2, version_ids: ["b", "a"] };
    const versions = [
      version("a", "a", { source_metadata: undefined }),
      version("b", "b", { source_metadata: undefined }),
    ];
    expect(readingSets(versions, [past], "other")).toEqual([]);
    const prior = readingSets(versions, [past, past], past.thread_id);
    expect(prior).toHaveLength(1);
    expect(prior[0].ids).toEqual(["b", "a"]);
    expect(
      readingSets(
        [{ ...versions[0], id: "x" }, versions[1]],
        [past],
        past.thread_id,
      ),
    ).toEqual([]);
    expect(
      readingSets(
        [{ ...versions[0], status: "PENDING" }, versions[1]],
        [past],
        past.thread_id,
      ),
    ).toEqual([]);
  });
});
