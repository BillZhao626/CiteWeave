import { describe, expect, it } from "vitest";
import { groupFiles, matchesGroup } from "./saved-group";
import type { Version } from "./service";
import {
  bindTags,
  headerChecks,
  continuationChecks,
  type ReadingTag,
} from "./reading-headings";

const tag = (version_id: string): ReadingTag => ({
  version_id,
  digest: version_id.repeat(64),
  title: "Annual meeting",
  publisher: null,
  kind: "MEETING_RECORD",
});
const original = (id: string, sequence = 1) =>
  ({
    id,
    sequence,
    filename: "Notes.docx",
    status: "READY",
    document_id: id,
  }) as Version;
const checks = [tag("a"), tag("b")];
describe("a saved comparison group", () => {
  it("uses the exact versions in saved order and cannot fall back to a newer namesake", () => {
    const later = { ...original("c", 2), document_id: "a" };
    expect(
      groupFiles(checks, [original("b"), later, original("a")]).map(
        (f) => f.id,
      ),
    ).toEqual(["a", "b"]);
    expect(groupFiles(checks, [original("b"), later])).toEqual([]);
    expect(
      groupFiles(checks, [
        original("a"),
        { ...original("b"), status: "PARSING" } as Version,
      ]),
    ).toEqual([]);
    expect(groupFiles([tag("a"), tag("a")], [original("a")])).toEqual([]);
  });
  it("requires all openings in their original order and binds each digest to the same id", () => {
    expect(matchesGroup(checks, [tag("a"), tag("b")])).toBe(true);
    expect(matchesGroup(checks, [tag("b"), tag("a")])).toBe(false);
    expect(matchesGroup(checks, [tag("a")])).toBe(false);
    expect(
      matchesGroup(checks, [tag("a"), { ...tag("b"), digest: "a".repeat(64) }]),
    ).toBe(false);
  });
  it("never adds other documents to one selected source", () => {
    const files = bindTags(
      [original("a"), original("b"), original("c")],
      checks,
    );
    expect(headerChecks(["b"], files)).toEqual({
      header_checks: [{ version_id: "b", digest: "b".repeat(64) }],
    });
    expect(headerChecks(["c"], files)).toEqual({});
  });
  it("carries the selected opening checks, even where the last answer cited just one file", () => {
    const versions = bindTags([original("a"), original("b")], [tag("b")]);
    const request = {
      question: "Tell me about the second proposal",
      version_ids: ["a", "b"],
      header_checks: checks.map(({ version_id, digest }) => ({
        version_id,
        digest,
      })),
    };
    expect(
      continuationChecks(["a", "b"], versions, request).header_checks,
    ).toEqual(request.header_checks);
    for (const ids of [["b"], ["b", "a"], ["b", "c"]])
      expect(continuationChecks(ids, versions, request)).toEqual(
        headerChecks(ids, versions),
      );
    expect(continuationChecks(["a", "b"], versions)).toEqual(
      headerChecks(["a", "b"], versions),
    );
    const changed = bindTags(versions, [
      { ...tag("b"), digest: "d".repeat(64) },
    ]);
    expect(continuationChecks(["a", "b"], changed, request)).toEqual(
      headerChecks(["a", "b"], changed),
    );
    expect(continuationChecks(["a", "b"], versions.slice(1), request)).toEqual(
      headerChecks(["a", "b"], versions),
    );
  });
});
