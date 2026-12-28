// @vitest-environment jsdom
// Synthetic control of delayed and incompatible responses. No documents are uploaded.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  render,
  screen,
  fireEvent,
  cleanup,
  waitFor,
  act,
} from "@testing-library/react";
import { type Version } from "./service";
import { CoverBar, ShelfTitle } from "./cover-shelf";
import { type FileCover, useFileCovers, verifyCovers } from "./file-covers";

const { post } = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  api: { POST: post },
}));

const raw = (id: string) =>
  ({
    id,
    filename: "packet.docx",
    sequence: 1,
    status: "READY",
    source_sha256: id.repeat(64),
  }) as Version;
const make = (id: string): FileCover => ({
  version_id: id,
  source_sha256: id.repeat(64),
  byline: { text: "Source: Group " + id, location: "para-2" },
  title: { text: "Title: Draft minutes of workshop #17a", location: "para-3" },
  purpose: { text: "Document for: discussion", location: "para-4" },
});
const files = ["a", "b", "c", "d", "e"].map(raw);
const response = (...ids: string[]) => ({
  data: ids.map(make),
  response: { ok: true },
});
function Harness({
  kb = "one",
  rows = files,
  enabled = true,
}: {
  kb?: string;
  rows?: Version[];
  enabled?: boolean;
}) {
  const shelf = useFileCovers(kb, rows, enabled);
  return (
    <>
      <CoverBar shelf={shelf} filtered={rows} busy={false} />
      {rows.map((v) => {
        const card = shelf.current?.items.get(v.id);
        return card ? <ShelfTitle key={v.id} card={card} /> : null;
      })}
    </>
  );
}
const click = (s: string) =>
  fireEvent.click(screen.getByRole("button", { name: s }));
const waitPending = async () =>
  waitFor(() => expect(post).toHaveBeenCalledTimes(1));

describe("reading the opening before choosing a file", () => {
  beforeEach(() => {
    post.mockReset();
  });
  afterEach(cleanup);
  it("binds every row to the requested version and source, including omissions", () => {
    const result = verifyCovers(files.slice(0, 3), [make("a"), make("c")]);
    expect(result.get("a")?.byline.text).toBe("Source: Group a");
    expect(result.get("b")).toBeNull();
    expect(result.get("c")?.title.location).toBe("para-3");
    for (const rows of [
      [make("c"), make("a")],
      [make("a"), make("a")],
      [make("e")],
      [{ ...make("a"), source_sha256: "f".repeat(64) }],
      [{ ...make("a"), title: { text: "", location: "p" } }],
    ]) {
      expect(() => verifyCovers(files.slice(0, 3), rows)).toThrow(
        "reading_identity_invalid",
      );
    }
    expect(() => verifyCovers(files, [make("a")])).toThrow();
    expect(() =>
      verifyCovers(
        [{ ...raw("a"), status: "FAILED_FINAL" } as Version],
        [make("a")],
      ),
    ).toThrow();
  });
  it("asks only on demand and reads the next batch only with another click", async () => {
    post
      .mockResolvedValueOnce(response("a", "c", "d"))
      .mockResolvedValueOnce(response("e"));
    render(<Harness />);
    expect(post).not.toHaveBeenCalled();
    click("核对题名");
    await screen.findByText("Group a");
    expect(post).toHaveBeenCalledTimes(1);
    expect(post.mock.calls[0][1].body).toEqual({
      version_ids: ["a", "b", "c", "d"],
    });
    expect(screen.queryByText("Group b")).toBeNull();
    click("再看 1 份");
    await screen.findByText("Group e");
    expect(post.mock.calls[1][1].body).toEqual({ version_ids: ["e"] });
    expect(screen.queryByText("Group a")).not.toBeNull();
    click("收起题名");
    expect(screen.queryByText("Group a")).toBeNull();
  });
  it("does not retain an earlier page when the server refuses access", async () => {
    post
      .mockResolvedValueOnce(response("a"))
      .mockResolvedValueOnce({ response: { ok: false, status: 403 } });
    render(<Harness />);
    click("核对题名");
    await screen.findByText("Group a");
    click("再看 1 份");
    await screen.findByRole("alert");
    expect(screen.queryByText("Group a")).toBeNull();
    expect(post).toHaveBeenCalledTimes(2);
  });
  it.each(["cancel", "scope", "revoke"])(
    "rejects late responses after %s",
    async (action) => {
      let finish!: (x: unknown) => void;
      post.mockReturnValueOnce(
        new Promise((r) => {
          finish = r;
        }),
      );
      const { rerender } = render(<Harness />);
      click("核对题名");
      await waitPending();
      if (action === "cancel") click("取消");
      else if (action === "scope") rerender(<Harness kb="two" />);
      else rerender(<Harness enabled={false} />);
      await act(async () => {
        finish(response("a", "b"));
      });
      rerender(<Harness />);
      expect(screen.queryByText("Group a")).toBeNull();
      expect(screen.queryByRole("status")).toBeNull();
      expect(post).toHaveBeenCalledTimes(1);
    },
  );
  it("drops completed cards when temporarily leaving a library or changing the source", async () => {
    post.mockResolvedValue(response("a"));
    const { rerender } = render(<Harness />);
    click("核对题名");
    await screen.findByText("Group a");
    rerender(<Harness kb="two" />);
    rerender(<Harness />);
    expect(screen.queryByText("Group a")).toBeNull();
    click("核对题名");
    await screen.findByText("Group a");
    rerender(
      <Harness rows={[{ ...raw("a"), source_sha256: "b".repeat(64) }]} />,
    );
    expect(screen.queryByText("Group a")).toBeNull();
  });
});
