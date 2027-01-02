// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Topic } from "./research-data";
import type { MarkedPage } from "./pdf-strips";
import { StudyNote, studyNote } from "./study-note";

const { showModal, close } = HTMLDialogElement.prototype;
afterEach(() => {
  cleanup();
  Object.assign(HTMLDialogElement.prototype, { showModal, close });
});
const noteText =
  "个人估算，条件尚未核实。\n试算〔A B〕 7 × 3 = 21 ｜ 假设无损耗";
function entry(id: string, updates: unknown[] = []) {
  return { id, updates } as unknown as Topic["entries"][number];
}
function mark(badge: string, id: string, top = 225, seq = 1): MarkedPage {
  const fields = {
    version_id: "version-" + seq,
    source_sha256: String(seq).repeat(64),
  };
  return {
    badge,
    source: {
      ...fields,
      filename: "report.pdf",
      sequence: seq,
    } as MarkedPage["source"],
    area: { ...fields, page: 4, top, left: 0, right: 9988, bottom: 10000 },
    entries: [entry(id)],
  };
}
const a = mark("A", "saved-a");
const b = mark("B", "saved-b", 5020);
function snapshot(
  basis = ["saved-a", "saved-b"],
  text = noteText,
  checked = false,
) {
  return {
    title: "Compare results",
    note: { text, checked, basis },
    changed: false,
    entries: [...a.entries, ...b.entries],
    page_navigation: {},
    pdf_areas: true,
    updated: "2026-03-02T00:00:00Z",
  } as unknown as Topic;
}

it("retains exact input and distinct rectangles on a single physical page", () => {
  const r = studyNote(snapshot(), [a, b])!;
  expect(r.files).toBe(1);
  expect(r.marks).toBe(2);
  expect(r.text).toContain("原记录 · 待核对");
  expect(r.text).toContain("A · 第 4 页    0%  2.25%  99.88%  100%");
  expect(r.text).toContain("B · 第 4 页    0%  50.2%  99.88%  100%");
  expect(r.text).toContain("2026-03-02T00:00:00Z");
  expect(r.text.endsWith(noteText)).toBe(true);
  expect(r.text).not.toMatch(/saved-a|version-1/);
  const moved = studyNote(snapshot(), [
    mark("A", "saved-a", 5020),
    mark("B", "saved-b"),
  ])!;
  expect(moved.text).not.toEqual(r.text);
});

it("combines repeated saved questions at one location only once", () => {
  const r = studyNote(snapshot(), [
    { ...a, entries: [...a.entries, ...b.entries] },
  ])!;
  expect(r.marks).toBe(1);
  expect(r.text.match(/第 4 页/g)).toHaveLength(1);
  // Even if the user mentioned B, there is no second mark here.
  expect(r.text).not.toContain("B · 第");
});

it("does not backdate a new reference, even when the original note is marked checked", () => {
  const t = snapshot(["saved-a"], noteText, true);
  t.changed = true;
  const r = studyNote(t, [a, mark("B", "later", 500, 2)])!;
  expect(r.text).toContain("原判断待复核");
  expect(r.text).not.toMatch(/已核对所选原文|B · 第|v2/);
});

it("rejects a re-selection at the original coordinates after removal", () => {
  const t = snapshot();
  t.changed = true;
  expect(studyNote(t, [a, mark("C", "new", 5020)])).toBeUndefined();
  expect(studyNote(t, [a, mark("B", "new", 5020)])).toBeUndefined();
});

it("retains two versions with the same filename and indicates the scope of review", () => {
  const t = snapshot(undefined, noteText, true);
  const change = { version_id: "version-1", sequence: 1, latest_sequence: 2 };
  t.entries = [entry("saved-a", [change])];
  const old = studyNote(t, [a, b])!;
  expect(old.text).toContain("仅核过原有选区");
  expect(old.text).toContain("尚未收录新版 v2");
  expect(old.text).not.toContain("report.pdf · v2");
  t.entries = [
    entry("saved-a", [{ ...change, selected_version_id: "version-2" }]),
    entry("saved-b"),
  ];
  const pair = studyNote(t, [a, mark("B", "saved-b", 5020, 2)])!;
  expect(pair.files).toBe(2);
  for (const n of ["1", "2"]) {
    expect(pair.text).toContain("report.pdf · v" + n);
    expect(pair.text).toContain(n.repeat(64));
  }
  expect(pair.text).toContain("已核对所选原文 · v1、v2");
});

it("offers no incomplete preview when the note, labels or version mapping are unavailable", () => {
  const t = snapshot();
  expect(studyNote({ ...t, note: null }, [a, b])).toBeUndefined();
  expect(studyNote({ ...t, page_navigation: null }, [a, b])).toBeUndefined();
  expect(studyNote({ ...t, pdf_areas: false }, [a, b])).toBeUndefined();
  expect(studyNote(snapshot([]), [a, b])).toBeUndefined();
  expect(studyNote(snapshot(["saved-a", "saved-a"]), [a, b])).toBeUndefined();
  expect(studyNote(t, [a])).toBeUndefined();
  expect(studyNote(t, [a, { ...b, badge: "A" }])).toBeUndefined();
  expect(
    studyNote(t, [a, { ...b, source: { ...a.source, filename: "other.pdf" } }]),
  ).toBeUndefined();
  expect(
    studyNote(t, [a, { ...b, entries: [...a.entries, ...b.entries] }]),
  ).toBeUndefined();
});

it("selects only plain text on request, keeps URLs inert and hides withdrawn notes", () => {
  const src = "https://example.org/entry\n<img src=x>\n试算〔Z〕 2 × 4 = 7";
  const t = snapshot(undefined, src, true);
  const show = vi.fn(function (this: HTMLDialogElement) {
    this.open = true;
  });
  HTMLDialogElement.prototype.showModal = show;
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  const view = render(<StudyNote topic={t} marks={[a, b]} />);
  expect(screen.queryByRole("dialog")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "抄录判断与原页位置" }));
  expect(show).toHaveBeenCalled();
  expect(screen.getByRole("article").textContent).toContain(src);
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.queryByRole("img")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "全选文字" }));
  const field = screen.getByRole("textbox") as HTMLTextAreaElement;
  expect(field.readOnly).toBe(true);
  expect(field.value.endsWith(src)).toBe(true);
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.queryByRole("img")).toBeNull();
  expect(field.value).not.toContain("Z · 第");
  expect(field.value.slice(field.selectionStart, field.selectionEnd)).toBe(
    field.value,
  );
  fireEvent.click(screen.getByRole("button", { name: "返回预览" }));
  expect(screen.getByRole("article").textContent).toContain(src);
  fireEvent.click(screen.getByRole("button", { name: "关闭笔记预览" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  view.rerender(<StudyNote topic={{ ...t, note: null }} marks={[a, b]} />);
  expect(screen.queryByRole("button")).toBeNull();
});
