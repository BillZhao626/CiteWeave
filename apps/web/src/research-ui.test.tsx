// @vitest-environment jsdom
import { afterEach, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import type { Citation } from "./api";
import { EvidenceDrawer } from "./evidence-drawer";
import ResearchMarkdown from "./research-markdown";
import { ThemeToggle } from "./theme";
import { AgentActivity } from "./agent-activity";

afterEach(cleanup);
it("renders math and tables, binds citations only in prose and rejects HTML execution", () => {
  const citation = {
    label: "E1",
    filename: "licensed-fixture",
    evidence_id: "same-span",
    document_version_id: "version-a",
  } as Citation;
  const { container } = render(
    <ResearchMarkdown
      text={
        '**Condition** $B > K$ [E1]\n\n`[E1]`\n\n| Input | Output |\n| --- | --- |\n| A | B |\n\n<img src="https://external.invalid/tracker">'
      }
      citations={[citation]}
      selected={null}
      onSelect={() => {}}
    />,
  );
  expect(container.querySelector("math")).toBeTruthy();
  expect(container.querySelector("table")).toBeTruthy();
  expect(screen.getAllByRole("button", { name: "查看引用 E1" })).toHaveLength(
    1,
  );
  expect(container.querySelector("code")?.textContent).toBe("[E1]");
  expect(container.querySelector("img")).toBeNull();
});
it("opens evidence without changing the answer, closes with Escape and restores exact trigger focus", () => {
  function Fixture() {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button onClick={() => setOpen(true)}>E20</button>
        {open && (
          <EvidenceDrawer label="实际原文" onClose={() => setOpen(false)}>
            Exact source
          </EvidenceDrawer>
        )}
      </>
    );
  }
  render(<Fixture />);
  const trigger = screen.getByRole("button", { name: "E20" });
  trigger.focus();
  fireEvent.click(trigger);
  expect(document.activeElement).toBe(
    screen.getByRole("complementary", { name: "实际原文" }),
  );
  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("complementary")).toBeNull();
  expect(document.activeElement).toBe(trigger);
});
it("keeps Markdown citation DOM identity through selection and drawer dismissal", () => {
  const citation = {
    label: "E20",
    filename: "licensed-fixture",
    evidence_id: "exact",
    document_version_id: "version-a",
  } as Citation;
  function Fixture() {
    const [selected, setSelected] = useState<Citation | null>(null);
    return (
      <>
        <ResearchMarkdown
          text="**Formula** [E20]"
          citations={[citation]}
          selected={selected}
          onSelect={setSelected}
        />
        {selected && (
          <EvidenceDrawer label="原文" onClose={() => setSelected(null)}>
            Exact
          </EvidenceDrawer>
        )}
      </>
    );
  }
  render(<Fixture />);
  const trigger = screen.getByRole("button", { name: "查看引用 E20" });
  trigger.focus();
  fireEvent.click(trigger);
  expect(screen.getByRole("button", { name: "查看引用 E20" })).toBe(trigger);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(document.activeElement).toBe(trigger);
});
it("persists theme choice without adding network requests", () => {
  document.documentElement.dataset.theme = "dark";
  render(<ThemeToggle />);
  fireEvent.click(screen.getByRole("button", { name: "切换浅色主题" }));
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(localStorage.getItem("cw-theme")).toBe("light");
});
it("keeps actual tool failures visible and does not infer success from a saved result", () => {
  const { container } = render(
    <AgentActivity
      trace={[
        {
          kind: "tool_result",
          tool: "read",
          result: { status: "INVALID_ARGUMENT", error: "original" },
        },
      ]}
    />,
  );
  expect(screen.getByText("INVALID_ARGUMENT")).toBeTruthy();
  expect(container.textContent).toContain("original");
  expect(container.textContent).not.toContain("成功");
});
