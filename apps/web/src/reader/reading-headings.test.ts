import { describe, expect, it } from "vitest";
import { type Brief, type History, type Version, readingSets } from "./service";
import {
  bindTags,
  canInspect,
  checkedKind,
  displayInfo,
  headerChecks,
  headerIdentity,
  reopenTags,
  type ReadingTag,
} from "./reading-headings";
import { scopeOffer } from "./scope-offer";

const raw = (id: string) =>
  ({
    id,
    filename: "meeting.docx",
    document_id: "doc-" + id,
    status: "READY",
    sequence: 1,
  }) as Version;
const tag = (version_id: string): ReadingTag => ({
  version_id,
  digest: version_id.repeat(64),
  kind: "MEETING_RECORD",
  publisher: null,
  title: "第" + version_id + "次工作会议报告",
});
const checked = [tag("b"), tag("a")];

describe("confirmed source roles for a local reading", () => {
  it("sends selected proofs in request order without sending a classification or changing the originals", () => {
    const plain = [raw("a"), raw("b"), raw("c")];
    const docs = bindTags(plain, checked);
    expect(checkedKind(plain[0])).toBeUndefined();
    expect(checkedKind(docs[0])).toBe("MEETING_RECORD");
    expect(displayInfo(docs[0])?.version_label).toBe(checked[1].title);
    expect(headerChecks(["a", "c", "b"], docs)).toEqual({
      header_checks: [
        { version_id: "a", digest: "a".repeat(64) },
        { version_id: "b", digest: "b".repeat(64) },
      ],
    });
    expect(headerChecks(["c"], docs)).toEqual({});
    const req = { version_ids: ["a", "b"], question: "开会了吗？" };
    expect(headerIdentity(req)).toBe("");
    expect(
      headerIdentity({ ...req, ...headerChecks(req.version_ids, docs) }),
    ).not.toBe(headerIdentity({ ...req, ...headerChecks(["b"], docs) }));
    expect(readingSets(docs, [])).toMatchObject([
      { source: "headings", ids: ["a", "b"] },
    ]);
  });
  it("does not combine manifest registrations with suggestions or reassign a different version", () => {
    const registered = {
      ...raw("b"),
      source_metadata: {
        kind: "MEETING_RECORD",
        registration: "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
        publisher: "Dawn",
      },
    } as Version;
    const approved = bindTags([raw("a"), registered, raw("d")], checked);
    expect(readingSets(approved, [])).toEqual([]);
    expect(approved[1]).toBe(registered);
    expect(headerChecks(["b", "d"], approved)).toEqual({});
    expect(checkedKind({ ...raw("a"), readingTag: tag("b") })).toBeUndefined();
    expect(canInspect({ ...raw("a"), filename: "report.pdf" })).toBe(false);
    expect(canInspect({ ...raw("a"), status: "PENDING" } as Version)).toBe(
      false,
    );
    expect(
      canInspect({
        ...raw("a"),
        source_metadata: { kind: "UNCLASSIFIED", publisher: "old" },
      } as Version),
    ).toBe(false);
  });
  it("restores only a role verified for an effective document of that answer", () => {
    const req = headerChecks(
      ["a", "b"],
      bindTags([raw("a"), raw("b")], checked),
    );
    const brief = {
      request: req,
      documents: [
        {
          source: {
            version_id: "b",
            kind: "MEETING_RECORD",
            publisher: null,
            version_label: checked[0].title,
          },
        },
      ],
    } as Brief;
    expect(reopenTags(brief)).toEqual([checked[0]]);
    expect(reopenTags()).toEqual([]);
  });
  it("suggests a return only after the confirmed pair was read in this thread", () => {
    const versions = bindTags([raw("a"), raw("b"), raw("c")], checked);
    const head = {
      thread_id: "t",
      id: "head",
      source_count: 1,
      version_ids: ["c"],
    } as History;
    const older = {
      ...head,
      id: "earlier",
      source_count: 2,
      version_ids: ["a", "b"],
    };
    const request = (past: History[]) =>
      scopeOffer(
        "回看那两份会议报告",
        ["c"],
        versions,
        [head, ...past],
        "t",
        "head",
      );
    expect(request([])).toBeNull();
    expect(request([{ ...older, thread_id: "other" }])).toBeNull();
    expect(request([older])?.source).toBe("thread");
    expect(
      scopeOffer(
        "不要换回会议报告",
        ["c"],
        versions,
        [head, older],
        "t",
        "head",
      ),
    ).toBeNull();
  });
});
