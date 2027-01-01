// @vitest-environment jsdom
import { webcrypto } from "node:crypto";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import ReadingMath from "./reading-math";
import { runRecord } from "./run-note";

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
function supply(side: string, data: string) {
  fireEvent.click(button("选择 " + side + " 表"));
  const file = {
    name: "private.csv",
    size: data.length,
    arrayBuffer: async () => new TextEncoder().encode(data).buffer,
  };
  fireEvent.change(screen.getByLabelText("本机记录文件"), {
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
const other = "key,val,room\nxy-two,2,low\nxy-three,10,low\nxy-one,7,high\n";
async function open() {
  fireEvent.click(button("核对两份表"));
  await screen.findByText("先看列名和原值");
  supply("A", original);
  await screen.findByLabelText("A 表原始列预览");
  supply("B", other);
  await screen.findByLabelText("B 表原始列预览");
}
const pick = (name: string, col: number) =>
  fireEvent.change(screen.getByLabelText(name), {
    target: { value: String(col) },
  });
function measurements() {
  pick("A 表读数", 4);
  pick("B 表读数", 2);
}
it("temporarily retains results, never claims a link for independent tables, and removes old results on edit", async () => {
  const v = enter("个人记录", true);
  await open();
  measurements();
  fireEvent.click(button("计算两份统计"));
  await screen.findByText("两份记录分别统计");
  fireEvent.click(button("B 表中间原行"));
  expect(screen.getByLabelText("B 表原行").textContent).toContain("xy-one");
  expect(screen.queryByText("相同")).toBeNull();
  fireEvent.click(button("暂存并再核一项"));
  expect(screen.queryByText("两份记录分别统计")).toBeNull();
  expect(button("选择 A 表").disabled).toBe(true);
  expect(v.update).not.toHaveBeenCalled();
  measurements();
  fireEvent.click(button("按样本核对"));
  pick("A 表编号", 2);
  pick("B 表编号", 1);
  fireEvent.click(button("核对全部编号"));
  await screen.findByText("2 对计入比较");
  fireEvent.click(screen.getByRole("button", { name: /仅 B 表/ }));
  expect(screen.getByLabelText("B 表原行").textContent).toContain("xy-three");
  expect(screen.queryByLabelText("A 表原行")).toBeNull();
  fireEvent.click(button("预览两表记录"));
  expect(v.update).not.toHaveBeenCalled();
  fireEvent.click(button("放入判断草稿"));
  const result = v.update.mock.calls[0][0] as string;
  const [raw, first, second] = result.split("\n");
  expect(raw).toBe("个人记录");
  expect(runRecord(first)?.spec.paired).toBe(false);
  expect(runRecord(second)?.spec.paired).toBe(true);
  expect(result).not.toMatch(/private\.csv|xy-one|secret-zone|local-id/);
  v.unmount();
  const y = enter(raw + "\n" + second, true);
  fireEvent.click(button("选两表复算"));
  await screen.findByText("保存时的记录 · 待复算");
  supply("B", other);
  await screen.findByText("private.csv");
  expect(screen.queryByText(/重算与记录一致/)).toBeNull();
  supply("A", original + " ");
  await screen.findByText(/文件内容与保存时不同/);
  expect(screen.queryByText(/重算与记录一致/)).toBeNull();
  supply("A", original);
  await screen.findByText("两表重算与记录一致");
  supply("B", original);
  await screen.findByText(/文件内容与保存时不同/);
  expect(screen.queryByText(/重算与记录一致/)).toBeNull();
  expect(y.update).not.toHaveBeenCalled();
});
it("declines identical input under any title and clears a previous draft", async () => {
  const v = enter("个人判断", false);
  await open();
  measurements();
  fireEvent.click(button("计算两份统计"));
  await screen.findByText("两份记录分别统计");
  fireEvent.click(button("预览两表记录"));
  supply("B", original);
  await screen.findByText(/两份文件内容相同/);
  expect(screen.queryByText("放入判断草稿")).toBeNull();
  expect(screen.queryByText("两份记录分别统计")).toBeNull();
  expect(v.update).not.toHaveBeenCalled();
});
it("rejects edited summaries even when the two source fingerprints are right", async () => {
  const v = enter("", false);
  await open();
  measurements();
  fireEvent.click(button("计算两份统计"));
  await screen.findByText("两份记录分别统计");
  fireEvent.click(button("预览两表记录"));
  fireEvent.click(button("放入判断草稿"));
  const edited = (v.update.mock.calls[0][0] as string).replace(
    "A 2 行",
    "A 4 行",
  );
  v.unmount();
  const y = enter(edited, true);
  fireEvent.click(button("选两表复算"));
  await screen.findByText("保存时的记录 · 待复算");
  supply("A", original);
  await screen.findByText("private.csv");
  supply("B", other);
  await screen.findByText(/重算与记录不符/);
  expect(screen.queryByText(/重算与记录一致/)).toBeNull();
  expect(y.update).not.toHaveBeenCalled();
});

it("makes scale and unused tail visible and clears the interpretation after a selection changes", async () => {
  const v = enter("这次本机数据", true);
  fireEvent.click(button("核对两份表"));
  await screen.findByText("先看列名和原值");
  supply("A", "signal,id\n1k,A\n.52M,B\n");
  await screen.findByLabelText("A 表原始列预览");
  supply("B", "level,id\n1.5k,X\n\n");
  await screen.findByText(/表尾 1 行全空/);
  pick("A 表读数", 1);
  pick("B 表读数", 1);
  fireEvent.click(button("计算两份统计"));
  await screen.findByRole("alert");
  const si = screen.getByLabelText<HTMLInputElement>("按十进制 SI 词头换算");
  expect(si.checked).toBe(false);
  fireEvent.click(si);
  fireEvent.click(button("计算两份统计"));
  await screen.findByText("260500");
  expect(screen.getByLabelText("A 表原行").textContent).toContain("1k");
  expect(screen.getByLabelText("A 表中间2原行").textContent).toContain(".52M");
  pick("B 表读数", 2);
  expect(si.checked).toBe(false);
  expect(screen.queryByText("260500")).toBeNull();
  expect(v.update).not.toHaveBeenCalled();
});
