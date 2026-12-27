import { describe, expect, it } from "vitest";
import {
  type Brief,
  type History,
  type Version,
  primary,
  leadReference,
  readingSets,
  readResult,
  verifiedReceipt,
  UnverifiedReceipt,
  originalHash,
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
  it("opens the actual quotation before the other evidence in the same group", () => {
    const labels = ["E1", "E4", "E7", "E8"];
    const group = ["E7", "E8"];
    expect(leadReference({ labels, quotes: ["E8"] }, group)).toBe("E8");
    expect(leadReference({ labels, quotes: ["E9"] }, group)).toBe("E7");
    expect(leadReference({ labels, quotes: [] }, [])).toBe("E1");
    expect(group).toEqual(["E7", "E8"]);
    expect(labels).toEqual(["E1", "E4", "E7", "E8"]);
  });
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

describe("named proposal scope on the returned receipt", () => {
  function result(group: string[], returned = group, ref = group[0]) {
    const body = {
      reading: {
        ...answer,
        request: { ...answer.request, version_ids: ["a", "b", "c"] },
        choice: { state: "named", group },
        references: [{ version_id: ref }],
        documents: returned.map((version_id) => ({
          source: { kind: "VENDOR_CONTRIBUTION", version_id },
          found: [],
        })),
      },
    };
    return readResult(body as unknown as Parameters<typeof readResult>[0]);
  }
  it("accepts a proper ordered subset and refuses custom, reordered and out-of-scope references", () => {
    expect(result(["a", "c"]).reading.documents).toHaveLength(2);
    for (const group of [["a", "d"], ["c", "b"], ["b", "b"], ["a"]]) {
      expect(() => result(group)).toThrow("reading_identity_invalid");
    }
    expect(() => result(["b", "c"], ["c", "b"])).toThrow(
      "reading_identity_invalid",
    );
    expect(() => result(["a", "c"], ["a", "c"], "b")).toThrow(
      "reading_identity_invalid",
    );
  });
});

describe("verification of a successful response", () => {
  const id = "09cd7215-1b56-40fb-9a92-603f30b737be";
  const request = {
    question: "沿用之前那一份，结论改了吗？",
    expected_head: "one",
    thread_id: "start",
    version_ids: ["a", "b"],
  };
  it("binds the selected answer separately from the current write head", async () => {
    const earlier = "7026445c-459d-430e-937d-0f76839a38cd";
    const head = "d2486454-3f08-4fc8-aab8-574133bab974";
    const selected = {
      ...request,
      expected_head: head,
      reply_to: earlier,
    };
    const wire = {
      reading: {
        ...answer,
        id,
        kb_id: "library",
        request: selected,
        documents: ["a", "b"].map((version_id) => ({
          source: { version_id },
          found: [],
        })),
        references: [
          {
            label: "E1",
            version_id: "b",
            text_sha256: await originalHash("已提交"),
          },
        ],
      },
      excerpts: [{ label: "E1", text: "已提交" }],
    } as unknown as Parameters<typeof verifiedReceipt>[1];
    await expect(
      verifiedReceipt("library", wire, selected, id),
    ).resolves.toHaveProperty("reading.request.reply_to", earlier);
    await expect(
      verifiedReceipt("library", wire, { ...request, expected_head: head }, id),
    ).rejects.toThrow("reading_identity_invalid");
    for (const ref of [head, id, "not-a-turn", null]) {
      const changed = {
        ...wire,
        reading: {
          ...wire.reading,
          request: { ...selected, reply_to: ref },
        },
      };
      await expect(
        verifiedReceipt("library", changed, selected, id),
      ).rejects.toThrow("reading_identity_invalid");
    }
    await expect(
      verifiedReceipt("library", wire, { ...selected, expected_head: "stale" }),
    ).rejects.toThrow("reading_identity_invalid");
  });
  it("permits read-only recovery only after matching the complete submission", async () => {
    const w = {
      reading: {
        ...answer,
        id,
        kb_id: "library",
        request,
        documents: ["a", "b"].map((version_id) => ({
          source: { version_id },
          found: [],
        })),
        references: [
          {
            label: "E1",
            version_id: "b",
            text_sha256: await originalHash("已提交"),
          },
        ],
      },
      excerpts: [{ label: "E1", text: "已提交" }],
    } as unknown as Parameters<typeof verifiedReceipt>[1];
    expect((await verifiedReceipt("library", w, request, id)).reading.id).toBe(
      id,
    );
    w.excerpts[0].text = "通过";
    await expect(verifiedReceipt("library", w, request)).rejects.toBeInstanceOf(
      UnverifiedReceipt,
    );
    await expect(verifiedReceipt("library", w)).rejects.toThrow(
      "reading_identity_invalid",
    );
    await expect(verifiedReceipt("other", w, request)).rejects.toThrow(
      "reading_identity_invalid",
    );
    await expect(
      verifiedReceipt("library", w, request, "wrong"),
    ).rejects.toThrow("reading_identity_invalid");
    for (const drift of [
      { question: "其他问题" },
      { expected_head: "stale" },
      { thread_id: "other" },
      { version_ids: ["b", "a"] },
    ]) {
      await expect(
        verifiedReceipt("library", w, { ...request, ...drift }),
      ).rejects.toThrow("reading_identity_invalid");
    }
  });
});

describe("reopening the previous answer's cited passages", () => {
  it("carries a single checked selection after a failed citation without exposing evidence", () => {
    function sample() {
      return {
        reading: {
          ...answer,
          request: { ...answer.request, version_ids: ["v"] },
          choice: { state: "missing_reference", turn_id: "two" },
          focus: { purpose: "clarify" },
          documents: [],
          references: [],
          claims: [] as Array<{ labels: string[] }>,
        },
        excerpts: [],
      };
    }
    const run = (x: ReturnType<typeof sample>) =>
      readResult(x as unknown as Parameters<typeof readResult>[0]);
    expect(run(sample()).reading.documents).toHaveLength(0);
    const two = sample();
    two.reading.request.version_ids.push("w");
    expect(() => run(two)).toThrow("reading_identity_invalid");
    const answerable = sample();
    answerable.reading.focus.purpose = "find";
    expect(() => run(answerable)).toThrow("reading_identity_invalid");
    const leaked = sample();
    leaked.reading.claims.push({ labels: ["E1"] });
    expect(() => run(leaked)).toThrow("reading_identity_invalid");
    const stale = sample();
    stale.reading.choice.turn_id = "one";
    expect(() => run(stale)).toThrow("reading_identity_invalid");
  });
  function wire() {
    return {
      reading: {
        ...answer,
        request: { ...answer.request, version_ids: ["a", "b"] },
        choice: { state: "continued", version_id: "b" },
        focus: { target: "originals", turn_id: "one" },
        documents: [
          {
            found: [],
            source: { version_id: "b", identity: "E3" },
            points: [{ labels: ["E5", "E6", "E7"], continuation: ["E7"] }],
          },
        ],
        claims: [{ labels: ["E3", "E5", "E6", "E7"], quotes: ["E6", "E7"] }],
        references: ["E3", "E5", "E6", "E7"].map((label) => ({
          label,
          version_id: "b",
        })),
      },
      excerpts: ["E3", "E5", "E6", "E7"].map((label) => ({
        label,
        text: label + " text",
      })),
    };
  }
  const read = (b: ReturnType<typeof wire>) =>
    readResult(b as unknown as Parameters<typeof readResult>[0]);
  it("uses the accepted head and keeps the lead and its continuation in order", () => {
    expect(read(wire()).reading.claims[0].quotes).toEqual(["E6", "E7"]);
    for (const change of [
      (b: ReturnType<typeof wire>) => {
        b.reading.focus.turn_id = "outdated";
      },
      (b: ReturnType<typeof wire>) => {
        b.reading.claims[0].quotes.reverse();
      },
      (b: ReturnType<typeof wire>) => {
        b.reading.claims[0].quotes.pop();
      },
      (b: ReturnType<typeof wire>) => {
        b.reading.claims[0].labels.shift();
      },
      (b: ReturnType<typeof wire>) => {
        b.reading.references[1].version_id = "a";
      },
      (b: ReturnType<typeof wire>) => {
        b.reading.documents[0].points.length = 0;
      },
    ]) {
      const b = wire();
      change(b);
      expect(() => read(b)).toThrow("reading_identity_invalid");
    }
  });
});
