import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api";
import { deliver, UnconfirmedReading } from "./delivery";
import { UnverifiedReceipt, originalHash } from "./service";

const { post, get } = vi.hoisted(() => ({ post: vi.fn(), get: vi.fn() }));
vi.mock("../api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api")>();
  return { ...actual, api: { ...actual.api, POST: post, GET: get } };
});
const kb = "library",
  id = "4065ac74-3316-409f-96bb-33cf16eb1bc7";
const attempt = {
  key: "request",
  body: {
    version_ids: ["a"],
    question: "What was decided?",
    thread_id: null,
    expected_head: null,
  },
};
const ok = (data: unknown) => ({ data, response: { ok: true } });
const reading = {
  id,
  kb_id: kb,
  thread_id: id,
  request: attempt.body,
  documents: [{ source: { version_id: "a" }, found: [] }],
  references: [],
};
const good = { reading, excerpts: [] };
const failed = () => new TypeError("network unavailable");
describe("idempotent delivery", () => {
  beforeEach(() => {
    post.mockReset();
    get.mockReset();
  });
  it("adds no lookup on an ordinary receipt", async () => {
    post.mockResolvedValueOnce(ok(good));
    expect((await deliver(kb, attempt)).recovered).toBe(false);
    expect(post).toHaveBeenCalledTimes(1);
  });
  it.each([failed(), new ApiError(502, "gateway_failed")])(
    "looks up the same identity without another create after %s",
    async (error) => {
      post
        .mockRejectedValueOnce(error)
        .mockResolvedValueOnce(ok({ result: good }));
      expect((await deliver(kb, attempt)).result.reading.id).toBe(id);
      expect(post).toHaveBeenCalledTimes(2);
      const [[first, body], [second, repeat]] = post.mock.calls;
      expect(second).toBe(first + "/receipt");
      expect(repeat).toEqual(body);
      expect(body.params.header["idempotency-key"]).toBe(attempt.key);
    },
  );
  it("does not confuse an unknown delivery with a missing row or a different workspace", async () => {
    post.mockRejectedValueOnce(failed()).mockRejectedValueOnce(failed());
    const uncertain = await deliver(kb, attempt).catch((e) => e);
    expect(uncertain).toBeInstanceOf(UnconfirmedReading);
    expect(uncertain.checked).toBe(false);
    await expect(deliver("other", uncertain)).rejects.toThrow(
      "reading_identity_invalid",
    );
    expect(post).toHaveBeenCalledTimes(2);
    post
      .mockResolvedValueOnce(ok({ result: null }))
      .mockResolvedValueOnce(ok({ result: good }));
    const missing = await deliver(kb, uncertain).catch((e) => e);
    expect(missing.checked).toBe(true);
    expect((await deliver(kb, missing)).recovered).toBe(true);
    expect(
      post.mock.calls.slice(1).every(([path]) => path.endsWith("/receipt")),
    ).toBe(true);
  });
  it("does not treat a terminal rejection as a network fault", async () => {
    for (const status of [401, 403, 404, 409, 422]) {
      const e = new ApiError(status, "refusal");
      post.mockRejectedValueOnce(e);
      await expect(deliver(kb, attempt)).rejects.toBe(e);
    }
    expect(post).toHaveBeenCalledTimes(5);
    expect(post.mock.calls.every(([path]) => path.endsWith("/readings"))).toBe(
      true,
    );
  });
  it("refuses a stored result with stale versions or a different question", async () => {
    for (const request of [
      { ...attempt.body, question: "Changed" },
      { ...attempt.body, version_ids: ["b"] },
    ]) {
      post
        .mockRejectedValueOnce(failed())
        .mockResolvedValueOnce(
          ok({ result: { ...good, reading: { ...reading, request } } }),
        );
      await expect(deliver(kb, attempt)).rejects.toThrow(
        "reading_identity_invalid",
      );
    }
    expect(post).toHaveBeenCalledTimes(4);
  });
  it.each([
    ["question", { ...attempt.body, question: "some other request" }],
    ["versions", { ...attempt.body, version_ids: ["b"] }],
    [
      "group",
      {
        ...attempt.body,
        header_checks: [{ version_id: "a", digest: "wrong" }],
      },
    ],
    ["parent", { ...attempt.body, expected_head: "different" }],
    ["reply", { ...attempt.body, reply_to: "different" }],
  ] as const)(
    "reconciles a changed %s without using the response id",
    async (_, request) => {
      const wrong = {
        ...good,
        reading: { ...reading, id: crypto.randomUUID(), request },
      };
      post
        .mockResolvedValueOnce(ok(wrong))
        .mockResolvedValueOnce(ok({ result: good }));
      const restored = await deliver(kb, attempt);
      expect(restored).toMatchObject({ recovered: true, result: good });
      expect(post).toHaveBeenCalledTimes(2);
      expect(post.mock.calls[1][0]).toBe(post.mock.calls[0][0] + "/receipt");
      expect(post.mock.calls[1][1]).toEqual(post.mock.calls[0][1]);
      expect(get).not.toHaveBeenCalled();
    },
  );
  it("uses the same identity for an explicit old reply after head advancement", async () => {
    const thread = crypto.randomUUID();
    const body = {
      ...attempt.body,
      thread_id: thread,
      expected_head: crypto.randomUUID(),
      reply_to: thread,
    };
    const right = {
      ...good,
      reading: { ...reading, thread_id: thread, request: body },
    };
    const wrong = {
      ...good,
      reading: { ...right.reading, request: { ...body, reply_to: undefined } },
    };
    post
      .mockResolvedValueOnce(ok(wrong))
      .mockResolvedValueOnce(ok({ result: right }));
    const r = await deliver(kb, { ...attempt, body });
    expect(r.result.reading.request).toEqual(body);
    expect(post.mock.calls[1][1].body).toEqual(body);
    expect(get).not.toHaveBeenCalled();
  });
  it("requires a new explicit same-key action even after an empty result", async () => {
    post
      .mockRejectedValueOnce(new ApiError(409, "reading_identity_invalid"))
      .mockResolvedValueOnce(ok({ result: null }))
      .mockResolvedValueOnce(ok({ result: good }));
    const uncertain = await deliver(kb, attempt).catch((e) => e);
    expect(uncertain).toBeInstanceOf(UnconfirmedReading);
    expect(uncertain).toMatchObject({
      checked: true,
      integrity: true,
      attempt,
    });
    expect(post).toHaveBeenCalledTimes(2);
    expect((await deliver(kb, uncertain)).recovered).toBe(true);
    expect(post.mock.calls.map((c) => c[0].endsWith("/receipt"))).toEqual([
      false,
      true,
      true,
    ]);
    expect(post.mock.calls.every((c) => c[1].body === attempt.body)).toBe(true);
  });
  it("preserves the original intent through more than one rejected lookup", async () => {
    const changed = { ...good, reading: { ...reading, kb_id: "different" } };
    post
      .mockResolvedValueOnce(ok(changed))
      .mockRejectedValueOnce(new ApiError(409, "reading_identity_invalid"))
      .mockResolvedValueOnce(ok({ result: changed }))
      .mockResolvedValueOnce(ok({ result: good }));
    const first = await deliver(kb, attempt).catch((e) => e);
    expect(first).toBeInstanceOf(UnconfirmedReading);
    expect(first).toMatchObject({ checked: false, integrity: true, attempt });
    const second = await deliver(kb, first).catch((e) => e);
    expect(second).toBeInstanceOf(UnconfirmedReading);
    expect(second).toMatchObject({ checked: false, integrity: true, attempt });
    expect((await deliver(kb, second)).recovered).toBe(true);
    expect(
      post.mock.calls.slice(1).every((c) => c[0].endsWith("/receipt")),
    ).toBe(true);
    expect(get).not.toHaveBeenCalled();
  });
  it.each([
    new ApiError(403, "reading_identity_invalid"),
    new ApiError(409, "reading_stale_head"),
    new ApiError(409, "reading_key_conflict"),
    new ApiError(422, "reading_identity_invalid"),
  ])("keeps refusal %s terminal and never probes it", async (error) => {
    post.mockRejectedValueOnce(error);
    await expect(deliver(kb, attempt)).rejects.toBe(error);
    expect(post).toHaveBeenCalledTimes(1);
  });
  it("ignores a corrupt response on repeated, turn-bound reads", async () => {
    const seen = new UnverifiedReceipt(kb, id, attempt.body);
    get
      .mockResolvedValueOnce(
        ok({ ...good, reading: { ...reading, id: crypto.randomUUID() } }),
      )
      .mockRejectedValueOnce(new ApiError(409, "reading_identity_invalid"))
      .mockResolvedValueOnce(ok(good));
    await expect(deliver("different", seen)).rejects.toThrow(
      "reading_identity_invalid",
    );
    await expect(deliver(kb, seen)).rejects.toBe(seen);
    await expect(deliver(kb, seen)).rejects.toBe(seen);
    expect((await deliver(kb, seen)).recovered).toBe(true);
    expect(get).toHaveBeenCalledTimes(3);
    expect(post).not.toHaveBeenCalled();
  });
  it("checks an empty success response exactly once", async () => {
    post
      .mockResolvedValueOnce({ response: { ok: true, status: 200 } })
      .mockResolvedValueOnce(ok({ result: good }));
    expect((await deliver(kb, attempt)).recovered).toBe(true);
    expect(post).toHaveBeenCalledTimes(2);
  });
  it("blocks corrupt excerpts on both paths; recovery by known id is read-only", async () => {
    const bad = {
      reading: {
        ...reading,
        references: [
          {
            version_id: "a",
            label: "E1",
            text_sha256: await originalHash("exact"),
          },
        ],
      },
      excerpts: [{ label: "E1", text: "changed" }],
    };
    post.mockResolvedValueOnce(ok(bad));
    await expect(deliver(kb, attempt)).rejects.toBeInstanceOf(
      UnverifiedReceipt,
    );
    expect(post).toHaveBeenCalledTimes(1);
    post
      .mockRejectedValueOnce(failed())
      .mockResolvedValueOnce(ok({ result: bad }));
    const denied = await deliver(kb, attempt).catch((e) => e);
    expect(denied).toBeInstanceOf(UnverifiedReceipt);
    get.mockResolvedValueOnce(
      ok({ ...bad, excerpts: [{ label: "E1", text: "exact" }] }),
    );
    expect((await deliver(kb, denied)).result.excerpts[0].text).toBe("exact");
    expect(get).toHaveBeenCalledTimes(1);
    get.mockRejectedValueOnce(failed());
    await expect(deliver(kb, denied)).rejects.toBe(denied);
    const invalid = new ApiError(403, "unauthorized");
    get.mockRejectedValueOnce(invalid);
    await expect(deliver(kb, denied)).rejects.toBe(invalid);
    expect(get).toHaveBeenCalledTimes(3);
    expect(post).toHaveBeenCalledTimes(3);
  });
});

// Fictional signed-in library scenario. The raw text lives only in the
// fixture and the relation is tested before any UI rendering.
describe("checking the originals of a paired guide", () => {
  const turn = "37edfc75-b79e-412a-b491-4ee449016061";
  const body = {
    question: "Show those sources",
    thread_id: id,
    expected_head: id,
    version_ids: ["a", "b"],
  };
  async function packets() {
    const excerpts = [
      "Improve lighting.",
      "Approved for the trial.",
      "Weekdays only.",
    ].map((text, i) => ({ label: "E" + (i + 1), text }));
    const refs = await Promise.all(
      excerpts.map(async ({ text, label }, i) => ({
        label,
        version_id: i ? "b" : "a",
        block_id: "b" + i,
        ordinal: i,
        location: "¶" + (i + 1),
        evidence_ids: ["w" + i],
        text_sha256: await originalHash(text),
      })),
    );
    const points = excerpts.map(({ label }, i) => ({
      category: ["proposal", "decision", "open"][i],
      labels: [label],
      continuation: [],
      summary: "Statement " + label,
    }));
    const documents = body.version_ids.map((version_id, i) => ({
      source: {
        version_id,
        kind: "UNCLASSIFIED",
        format: "DOCX",
        label: "record-" + version_id,
      },
      found: [],
      chapters: [],
      agenda_examples: [],
      agenda_sections: [],
      points: i ? points.slice(1) : points.slice(0, 1),
    }));
    const base = {
      ...reading,
      documents,
      request: { ...attempt.body, version_ids: ["a", "b"] },
      focus: {
        target: "section-guide-v1",
        origin: "explicit",
        topic: "trial",
        terms: ["trial"],
        purpose: "status",
        turn_id: id,
      },
      claims: points.map((p) => ({
        labels: p.labels,
        quotes: p.labels,
        text: p.summary,
      })),
      references: refs,
      revision: "document-brief-1",
      guide_revision: "contributions-v1",
    };
    const parent = { reading: structuredClone(base), excerpts };
    const child = {
      reading: {
        ...base,
        id: turn,
        request: body,
        guide_revision: undefined,
        focus: {
          ...base.focus,
          target: "originals",
          origin: "continued",
          purpose: "find",
        },
        claims: base.claims.map((c, i) => ({
          ...c,
          text: "record-" + (i ? "b" : "a"),
        })),
      },
      excerpts,
    };
    return { parent, child };
  }
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
  });
  it.each(["contributions-v1", "contributions-v2", "contributions-reply-v1"])(
    "confirms one %s parent with all qualifications",
    async (revision) => {
      const { parent, child } = await packets();
      parent.reading.guide_revision = revision;
      if (revision === "contributions-reply-v1") {
        const previous = "3d909baa-b7cb-49d2-ae86-19bf798e427b";
        Object.assign(parent.reading.request, {
          thread_id: id,
          expected_head: previous,
        });
        parent.reading.focus.origin = "continued";
        parent.reading.focus.turn_id = previous;
      }
      post.mockResolvedValueOnce(ok(child));
      get.mockResolvedValueOnce(ok(parent));
      const delivered = await deliver(kb, { key: "ref", body });
      expect(delivered.recovered).toBe(false);
      expect(get).toHaveBeenCalledTimes(1);
      expect(post).toHaveBeenCalledTimes(1);
    },
  );
  it.each([
    "wrong parent",
    "unsupported revision",
    "stale version",
    "replaced pointer",
    "lost condition",
    "rewritten label",
    "unavailable",
  ])("retains a safe unverified receipt on %s", async (fault) => {
    const { parent, child } = await packets();
    if (fault === "wrong parent") parent.reading.id = turn;
    if (fault === "unsupported revision")
      parent.reading.guide_revision = "future";
    if (fault === "stale version")
      parent.reading.documents[0].source.version_id = "c";
    if (fault === "replaced pointer") parent.reading.references[2].ordinal = 9;
    if (fault === "rewritten label")
      child.reading.documents[0].points[0].summary = "Accepted everywhere";
    if (fault === "lost condition") {
      child.reading.documents[1].points.pop();
      child.reading.claims.pop();
    }
    post.mockResolvedValueOnce(ok(child));
    if (fault === "unavailable") get.mockRejectedValueOnce(failed());
    else get.mockResolvedValueOnce(ok(parent));
    await expect(deliver(kb, { key: "ref", body })).rejects.toBeInstanceOf(
      UnverifiedReceipt,
    );
    expect(post).toHaveBeenCalledTimes(1);
    expect(get.mock.calls.length).toBeLessThanOrEqual(1);
  });
});
