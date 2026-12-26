// @vitest-environment jsdom
import { webcrypto } from "node:crypto";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import { LiteralFile } from "./literal-file";
import { originalHash, type Ref } from "./service";

const line = "保留缩进与尾空格 📎  ";
const original =
  "\ufeff# Unit\r\n\n" +
  line +
  "\r<img src='/unexpected'>\r\n" +
  "extra\n".repeat(30);

beforeEach(() => {
  vi.stubGlobal("crypto", webcrypto);
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(original)),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function input() {
  const index: Ref = {
    label: "E1",
    version_id: "one",
    block_id: "source.md:/line[3]",
    location: "第 3 行",
    evidence_ids: ["unit"],
    text_sha256: await originalHash(line),
    ordinal: 1,
    section: "# Unit",
    cell: null,
  };
  return { index, expected: await originalHash(original) };
}

it("checks the original bytes before rendering markup as literal text", async () => {
  const props = await input();
  const { container, rerender } = render(<LiteralFile {...props} />);
  await screen.findByLabelText("原文件逐行核查");
  expect(container.querySelector("mark")?.textContent).toBe(line);
  expect(container.querySelector("img")).toBeNull();
  expect(container.textContent).toContain("<img src='/unexpected'>");
  fireEvent.click(screen.getByRole("button", { name: "后文" }));
  expect(container.querySelector("mark")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "回到引用" }));
  expect(container.querySelector("mark")?.textContent).toBe(line);
  expect(fetch).toHaveBeenCalledTimes(1);
  rerender(<LiteralFile {...props} expected={"0".repeat(64)} />);
  expect(container.querySelector("mark")).toBeNull();
  await screen.findByRole("alert");
});
it.each(["file", "position", "content"])(
  "never displays a different %s",
  async (what) => {
    const props = await input();
    if (what === "file") props.expected = "1".repeat(64);
    if (what === "position") props.index.location = "第 1 行";
    if (what === "content") props.index.text_sha256 = "0".repeat(64);
    const { container } = render(<LiteralFile {...props} />);
    await screen.findByRole("alert");
    expect(container.textContent).not.toContain(line);
    expect(container.querySelector("mark")).toBeNull();
  },
);
