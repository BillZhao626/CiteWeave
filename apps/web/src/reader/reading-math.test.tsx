// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import ReadingMath, { trials, type Review } from "./reading-math";

function renderNotes(text: string, basis?: string[], changed = false) {
  const props = {
    review: {
      marks: [
        {
          badge: "A",
          source: { filename: "study.pdf", sequence: 2 },
          area: { page: 3 },
          entries: [{ id: "one" }, { id: "two" }],
        },
        {
          badge: "B",
          source: { filename: "study.pdf", sequence: 1 },
          area: { page: 15 },
          entries: [{ id: "three" }],
        },
      ] as unknown as Review["marks"],
      open: vi.fn(),
    },
    update: vi.fn(),
    text,
    changed,
    basis,
    disabled: false,
    saved: false,
  };
  const view = render(<ReadingMath {...props} />);
  return {
    ...props,
    set: (patch: Partial<typeof props>) =>
      view.rerender(<ReadingMath {...props} {...patch} />),
  };
}
it("leaves prose before, between and after checks, including unsupported input", () => {
  const v = renderNotes(
    "假设一\n试算〔A〕 4 W / 2 Hz\n假设二\n试算〔B〕 bork\n注释\n试算〔A A〕 4",
  );
  v.set({ saved: true });
  const box = screen.getByRole("group", { name: "个人试算" });
  expect(box.textContent).toMatch(
    /假设一.*2 J\/周期.*假设二.*未能复算.*bork.*注释\n试算〔A A〕 4/s,
  );
  expect(screen.getAllByText("4 W / 2 Hz")).toHaveLength(1);
  expect(v.update).not.toHaveBeenCalled();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const find = (name: string) =>
  screen.getByRole<HTMLButtonElement>("button", { name });
function type(name: string, value: string) {
  fireEvent.change(screen.getByLabelText(name), { target: { value } });
}
it("leaves unmarked text alone, including equalities", () => {
  const v = renderNotes(
    "5 W / 2 Hz = 5 J/周期\n代码试算〔A〕 1+2 = 5\n试算〔A A〕 2=3",
  );
  expect(screen.queryByText(/左减右/)).toBeNull();
  expect(v.update).not.toHaveBeenCalled();
  expect(trials("试算〔A〕 1+2 ｜ 不含空闲\n试算〔C〕 1/0")).toMatchObject([
    { formula: "1+2", condition: "不含空闲" },
    { formula: "1/0" },
  ]);
});
it("updates only a draft on explicit action and requires a selected position", () => {
  const note = "一处 32 mW，另一处 160 MHz。";
  const v = renderNotes(note);
  fireEvent.click(find("试算数值与单位"));
  fireEvent.click(find("32 mW"));
  fireEvent.click(find("÷"));
  fireEvent.click(find("160 MHz"));
  expect(screen.getByText("200 pJ/周期")).toBeTruthy();
  type("试算式", "32 mW ÷ 160 MHz = 2.1 nJ/周期");
  expect(screen.getByText("0.2 nJ/周期")).toBeTruthy();
  expect(find("放入判断草稿").disabled).toBe(true);
  fireEvent.click(find("A · 第 3 页 · v2"));
  fireEvent.click(find("B · 第 15 页 · v1"));
  type("试算假设", "假设相同工作点");
  expect(v.update).not.toHaveBeenCalled();
  fireEvent.click(find("放入判断草稿"));
  expect(v.update).toHaveBeenCalledWith(
    note + "\n试算〔A B〕 32 mW ÷ 160 MHz = 2.1 nJ/周期 ｜ 假设相同工作点",
  );
});
it("opens only a pin in the basis and never substitutes another position", () => {
  const v = renderNotes("试算〔A B C〕 1/0", ["two"], true);
  expect(screen.getByText(/除数不能为零/)).toBeTruthy();
  expect(screen.getByText(/请复核原先/)).toBeTruthy();
  fireEvent.click(find("A · 第 3 页 · v2"));
  expect(v.review.open).toHaveBeenCalledWith("two");
  expect(screen.getByText("B 不在原依据中")).toBeTruthy();
  expect(screen.getByText("C 当前没有此选区")).toBeTruthy();
  fireEvent.click(find("改算"));
  type("试算式", "1/2");
  expect(screen.queryByText("替换原式")).toBeNull();
  expect(screen.getByText(/保留原式并追加/)).toBeTruthy();
  expect(find("另加一式").disabled).toBe(true);
  expect(find("B · 第 15 页 · v1").getAttribute("aria-pressed")).toBe("false");
  expect(v.update).not.toHaveBeenCalled();
});
it("offers only append after an intervening edit, and never truncates a long note", () => {
  const note = "试算〔A〕 0.3 → 0.6";
  const v = renderNotes(note);
  fireEvent.click(find("改算"));
  type("试算式", "0.3 → 0.9");
  expect(find("替换原式").disabled).toBe(false);
  v.set({ text: "先保留草稿。" });
  expect(screen.queryByText("替换原式")).toBeNull();
  v.set({ text: "X".repeat(1799) });
  expect(find("另加一式").disabled).toBe(true);
  expect(v.update).not.toHaveBeenCalled();
});
it("can retain an earlier hypothesis or replace only the one explicitly selected", () => {
  const note = "相同输入\n试算〔A〕 3% → 4% ｜ 核对\n原话";
  const v = renderNotes(note);
  fireEvent.click(find("改算"));
  type("试算式", "3% → 6%");
  fireEvent.click(find("替换原式"));
  expect(v.update).toHaveBeenCalledWith(note.replace("4%", "6%"));
  v.set({ disabled: true });
  expect(find("改算").disabled).toBe(true);
});
