// @vitest-environment jsdom
import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { components } from "./generated/api";
import { QualityAnswer } from "./quality-answer";

afterEach(cleanup);

const first: components["schemas"]["QualityEvidenceView"] = {
  label: "E1",
  evidence_id: "original-evidence-a",
  document_version_id: "immutable-version-a",
  filename: "original-fixture.txt",
  block_id: "paragraph-1",
  start: 4,
  end: 41,
  quote: " Original source\nwith exact whitespace. ",
  sha256: "a".repeat(64),
};

it("preserves answer text and only links uniquely bound positive ASCII labels", () => {
  const answer =
    "First [E1][E1]. Unknown [E999], ambiguous [E2], malformed [E01][E１].\nSecond line.";
  const { container } = render(
    <QualityAnswer
      detailKey="run-a"
      answer={answer}
      evidence={[
        first,
        { ...first, label: "E2" },
        { ...first, label: "E2", evidence_id: "other" },
      ]}
    />,
  );
  expect(container.querySelector("pre.quality-answer")?.textContent).toBe(
    answer,
  );
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([
    "[E1]",
    "[E1]",
  ]);
});

it("opens the exact current source and restores keyboard focus to the clicked citation", () => {
  render(
    <QualityAnswer detailKey="run-a" answer="Answer [E1]" evidence={[first]} />,
  );
  const button = screen.getByRole("button", { name: "查看本 Run 引用 E1" });
  fireEvent.click(button);
  const region = screen.getByRole("region", { name: "引用 E1 的原文片段" });
  expect(document.activeElement).toBe(region);
  expect(region.textContent).toContain("immutable-version-a");
  expect(region.textContent).toContain("paragraph-1 [4:41]");
  expect(region.querySelector("pre")?.textContent).toBe(first.quote);
  expect(button.getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "返回答案" }));
  expect(screen.queryByRole("region")).toBeNull();
  expect(document.activeElement).toBe(button);
});

it("does not carry an E1 selection into another Run with the same label", () => {
  const { rerender } = render(
    <QualityAnswer
      detailKey="batch-a/run-a/hash-a"
      answer="Answer [E1]"
      evidence={[first]}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "查看本 Run 引用 E1" }));
  const second = {
    ...first,
    document_version_id: "immutable-version-b",
    evidence_id: "original-evidence-b",
    quote: "Different exact source.",
  };
  rerender(
    <QualityAnswer
      detailKey="batch-b/run-b/hash-b"
      answer="Other [E1]"
      evidence={[second]}
    />,
  );
  expect(screen.queryByRole("region")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查看本 Run 引用 E1" }));
  const region = screen.getByRole("region");
  expect(region.textContent).toContain("immutable-version-b");
  expect(region.textContent).not.toContain("immutable-version-a");
  expect(region.querySelector("pre")?.textContent).toBe(second.quote);
});

it("does not display a stale target after its label becomes ambiguous or missing", () => {
  const { rerender } = render(
    <QualityAnswer detailKey="run-a" answer="[E1]" evidence={[first]} />,
  );
  fireEvent.click(screen.getByRole("button", { name: "查看本 Run 引用 E1" }));
  rerender(
    <QualityAnswer
      detailKey="run-a"
      answer="[E1]"
      evidence={[first, { ...first, evidence_id: "duplicate" }]}
    />,
  );
  expect(screen.queryByRole("region")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  rerender(<QualityAnswer detailKey="run-a" answer="[E1]" evidence={[]} />);
  expect(screen.queryByRole("region")).toBeNull();
});

it("preserves missing final answers and renders untrusted source text without HTML execution", () => {
  const { rerender, container } = render(
    <QualityAnswer detailKey="missing" answer={null} evidence={[]} />,
  );
  expect(container.textContent).toContain("MISSING · 未产生可接受的最终答案");
  const literal = '<img src="external.invalid" onerror="alert(1)">';
  rerender(
    <QualityAnswer
      detailKey="run-a"
      answer={literal + " [E1]"}
      evidence={[{ ...first, quote: literal }]}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "查看本 Run 引用 E1" }));
  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByRole("region").querySelector("pre")?.textContent).toBe(
    literal,
  );
});
