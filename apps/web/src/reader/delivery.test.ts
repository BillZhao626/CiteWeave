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
