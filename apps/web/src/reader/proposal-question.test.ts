import { describe, expect, it } from "vitest";
import {
  allReasons,
  choicesFor,
  pinQuestion,
  proposalSource,
  stillBound,
} from "./proposal-question";
import type { Brief, ReadRequest, Result, Version } from "./service";

function setup() {
  const source = {
    version_id: "Edition",
    sequence: 2,
    source_sha256: "signed file",
    kind: "VENDOR_CONTRIBUTION",
    filename: "station.txt",
    publisher: "Station A",
  };
  const point = {
    category: "proposal",
    labels: ["E1", "E2", "E3", "E4"],
    continuation: ["E4"],
    qualifications: [],
  };
  const result = {
    reading: {
      id: "original",
      kb_id: "library",
      thread_id: "thread",
      request: { version_ids: ["Edition", "Another"] },
      focus: { target: "submissions", purpose: "find" },
      documents: [
        {
          source,
          points: [
            point,
            {
              ...point,
              category: "observation",
              labels: ["E5"],
              continuation: [],
            },
          ],
        },
      ],
      references: ["E1", "E2", "E3", "E4", "E5"].map((label) => ({
        label,
        version_id: source.version_id,
        location: label,
      })),
    },
    excerpts: ["Author", "Title", "Statement", "Condition", "Observation"].map(
      (text, i) => ({ label: "E" + (i + 1), text }),
    ),
  } as unknown as Result;
  const file = {
    id: source.version_id,
    status: "READY",
    filename: source.filename,
    sequence: source.sequence,
    source_sha256: source.source_sha256,
    source_metadata: {
      registration: "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
      kind: source.kind,
      publisher: source.publisher,
    },
  } as unknown as Version;
  const b = result.reading;
  const clarify = {
    ...b,
    id: "clarification",
    request: { ...b.request, expected_head: "last", reply_to: b.id },
    documents: [],
    references: [],
    focus: { purpose: "clarify" },
    choice: { state: "unclear" },
  } as unknown as Brief;
  return { result, b, file, clarify };
}

describe("Choosing a proposal from a verified answer", () => {
  it("offers only the leading statement, retaining complete conditional text", () => {
    const { b, result, file } = setup();
    expect(allReasons(b)).toBe(true);
    expect(choicesFor(b, result, [file])).toEqual([
      {
        label: "E3",
        location: "E3",
        version: "Edition",
        document: "station.txt · v2",
        publisher: "Station A",
        quote: "Statement\nCondition",
      },
    ]);
  });

  it.each([
    { marker: {} },
    { proposal_heading: {} },
    { record_role: "draft" },
    { chapter: {} },
    { local_heading: {} },
    { rationale: "unlinked" },
    { qualifications: ["清单未完整解析"] },
  ])("does not bypass unsupported structures %o", (fields) => {
    const { b, result, file } = setup();
    Object.assign(b.documents[0].points[0], fields);
    expect(choicesFor(b, result, [file])).toEqual([]);
    expect(allReasons(b)).toBe(false);
  });

  it("will not cross a version, author, scope, workspace, or conversation boundary", () => {
    const { b, result, file, clarify } = setup();
    for (const mismatch of [
      { id: "v3" },
      { sequence: 1 },
      { source_sha256: "changed" },
      { status: "STALE" },
      { source_metadata: { ...file.source_metadata, publisher: "Station B" } },
    ]) {
      expect(
        choicesFor(b, result, [{ ...file, ...mismatch } as Version]),
      ).toEqual([]);
    }
    for (const patch of [
      { thread_id: "other" },
      { kb_id: "other" },
      { request: { ...clarify.request, reply_to: "wrong" } },
      {
        request: {
          ...clarify.request,
          version_ids: [...b.request.version_ids].reverse(),
        },
      },
      {
        request: {
          ...clarify.request,
          header_checks: [{ version_id: "Edition", digest: "changed" }],
        },
      },
    ]) {
      expect(
        choicesFor({ ...clarify, ...patch } as Brief, result, [file]),
      ).toEqual([]);
    }
    b.focus.origin = "cleared";
    expect(choicesFor(b, result, [file])).toEqual([]);
  });

  it("rejects missing or ambiguous labels and spliced continuations", () => {
    for (const defect of ["quote", "source", "order", "duplicate"]) {
      const { b, result, file } = setup();
      if (defect === "quote") result.excerpts.splice(3, 1);
      if (defect === "source") b.references[3].version_id = "Another";
      if (defect === "order") b.documents[0].points[0].continuation = ["E3"];
      if (defect === "duplicate")
        b.documents[0].points.push(b.documents[0].points[0]);
      expect(choicesFor(b, result, [file])).toEqual([]);
    }
  });

  it("a clarification honors a deliberate reference even with a newer answer", () => {
    const { b, result, file, clarify } = setup();
    expect(proposalSource(clarify)).toBe(b.id);
    const [item] = choicesFor(clarify, result, [file]);
    const pick = pinQuestion(clarify, b, clarify.id, item);
    const body = {
      ...b.request,
      expected_head: clarify.id,
      thread_id: b.thread_id,
      reply_to: b.id,
      question: "E3 这条建议是出于什么考虑？",
    } as ReadRequest;
    expect(stillBound(pick, clarify, body)).toBe(true);
    for (const patch of [
      { reply_to: "last" },
      { expected_head: "newer" },
      { question: "E1" },
      { thread_id: "other" },
      { reply_to: null },
      { version_ids: ["Edition"] },
    ]) {
      expect(stillBound(pick, clarify, { ...body, ...patch })).toBe(false);
    }
    expect(stillBound(pick, b, body)).toBe(false);
    expect(choicesFor({ ...clarify, choice: null }, result, [file])).toEqual(
      [],
    );
  });
});
