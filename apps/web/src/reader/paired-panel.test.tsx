// @vitest-environment jsdom
import { webcrypto } from "node:crypto";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import ReadingMath from "./reading-math";
import { recordLine } from "./paired-note";

const show = HTMLDialogElement.prototype.showModal;
const hide = HTMLDialogElement.prototype.close;
beforeEach(() => {
  vi.stubGlobal("crypto", webcrypto);
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});
afterEach(() => {
  cleanup();
  HTMLDialogElement.prototype.showModal = show;
  HTMLDialogElement.prototype.close = hide;
  vi.unstubAllGlobals();
});
const original =
  "set,local-id,ref,candidate,condition\nsecret-zone,xy-one,1,7,0.1\nsecret-zone,xy-two,7,5,0.2\n";
function supply(data: string) {
  const file = {
    name: "private.csv",
    size: data.length,
    arrayBuffer: async () => new TextEncoder().encode(data).buffer,
  };
  fireEvent.change(screen.getByLabelText("本机 CSV 文件"), {
    target: { files: [file] },
  });
}
const button = (name: string) =>
  screen.getByRole<HTMLButtonElement>("button", { name });
function enter(text: string, saved: boolean) {
  const update = vi.fn();
  const view = render(
    <ReadingMath
      text={text}
      disabled={false}
      changed={false}
      saved={saved}
      update={update}
      review={{ marks: [], open: vi.fn() }}
    />,
  );
  return { update, ...view };
}
async function form() {
  fireEvent.click(button("核对逐行数据"));
  await screen.findByText("选择本机 CSV");
  supply(original);
  await screen.findByText("先看原表");
  for (const [name, value] of [
    ["样本编号", "2"],
    ["A 列", "3"],
    ["B 列", "4"],
    ["按哪列分组", "1"],
    ["按数值分档", "5"],
  ]) {
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  }
  fireEvent.change(screen.getByLabelText(/分界值/), {
    target: { value: "0.1" },
  });
  fireEvent.click(button("核对全部记录"));
  await screen.findByRole("table", { name: "逐行比较汇总" });
}
it("requires intent to write and demands the original sheet before replay", async () => {
  const x = enter("另有一个条件", true);
  await form();
  fireEvent.click(button("≤ 0.1"));
  fireEvent.click(button("第 2 行"));
  expect(
    screen.getByRole("region", { name: "原行全部字段" }).textContent,
  ).toContain("xy-one");
  fireEvent.click(button("预览核算记录"));
  expect(x.update).not.toHaveBeenCalled();
  fireEvent.click(await screen.findByRole("button", { name: "放入判断草稿" }));
  const value = x.update.mock.calls[0][0] as string;
  expect(recordLine(value.split("\n")[1])?.position).toEqual({
    group: 1,
    band: 1,
  });
  expect(value.split("\n")[0]).toEqual("另有一个条件");
  expect(recordLine(value.split("\n")[1])?.spec.by).toEqual(5);
  expect(value).not.toMatch(
    /private.csv|local-id|candidate|xy-one|secret-zone/,
  );
  expect(screen.queryByRole("dialog")).toBeNull();
  x.unmount();
  const y = enter(value, true);
  expect(screen.queryByText(/本次重算与记录一致/)).toBeNull();
  fireEvent.click(button("选原表复算"));
  await screen.findByText("选择本机 CSV");
  supply(original + " ");
  await screen.findByText(/文件内容与保存时不同/);
  expect(screen.queryByRole("table")).toBeNull();
  supply(original);
  await screen.findByText(/本次重算与记录一致/);
  expect(screen.getByRole("table", { name: "原始样本" }).textContent).toContain(
    "xy-one",
  );
  expect(
    screen.getByRole("table", { name: "原始样本" }).textContent,
  ).not.toContain("xy-two");
  fireEvent.click(button("分组表"));
  expect(screen.queryByText("本次重算与记录一致")).toBeNull();
  fireEvent.click(button("> 0.1"));
  fireEvent.click(button("第 3 行"));
  expect(
    screen.getByRole("region", { name: "原行全部字段" }).textContent,
  ).toContain("xy-two");
  expect(screen.queryByText("本次重算与记录一致")).toBeNull();
  fireEvent.click(button("回到记录范围"));
  expect(screen.getByRole("table", { name: "原始样本" }).textContent).toContain(
    "xy-one",
  );
  expect(screen.queryByRole("region", { name: "原行全部字段" })).toBeNull();
  expect(screen.getByText("本次重算与记录一致")).toBeTruthy();
  fireEvent.click(button("用这张表另算"));
  expect(screen.queryByRole("table", { name: "逐行比较汇总" })).toBeNull();
  fireEvent.click(button("关闭逐行核对"));
  expect(y.update).not.toHaveBeenCalled();
});
it("clears stale results on changes and does not truncate or replace a long note", async () => {
  const x = enter("旧".repeat(1780), false);
  await form();
  expect(button("预览核算记录").disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/分界值/), {
    target: { value: "1,1" },
  });
  expect(screen.queryByRole("table", { name: "逐行比较汇总" })).toBeNull();
  fireEvent.click(button("核对全部记录"));
  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toContain("依次增大"),
  );
  expect(x.update).not.toHaveBeenCalled();
});

it("cancels an interval preview when the reader returns to all rows", async () => {
  const x = enter("", false);
  await form();
  fireEvent.click(button("≤ 0.1"));
  fireEvent.click(button("预览核算记录"));
  await screen.findByRole("button", { name: "放入判断草稿" });
  fireEvent.click(button("分组表"));
  expect(screen.queryByText("放入判断草稿")).toBeNull();
  fireEvent.click(button("预览核算记录"));
  fireEvent.click(button("放入判断草稿"));
  const line = x.update.mock.calls[0][0] as string;
  expect(line.startsWith("逐行核对〔1〕 2 对")).toBe(true);
  expect(recordLine(line)?.position).toBeUndefined();
});
it("never displays a different group as a successful replay", async () => {
  const x = enter("", false);
  await form();
  fireEvent.click(button("≤ 0.1"));
  fireEvent.click(button("预览核算记录"));
  fireEvent.click(await screen.findByRole("button", { name: "放入判断草稿" }));
  const line = x.update.mock.calls[0][0] as string;
  x.unmount();
  enter(line.replace("档序1", "档序2"), true);
  fireEvent.click(button("选原表复算"));
  await screen.findByText("选择当时用的 CSV");
  supply(original);
  await screen.findByText(/重算与记录不符/);
  expect(screen.queryByText("本次重算与记录一致")).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
});
