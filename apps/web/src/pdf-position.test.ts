import { describe, it, expect } from "vitest";
import { reviewPosition } from "./pdf-position";

function target(
  height: number,
  width = 60,
  x = 120,
  y = 490,
  kind?: "selection" | "line",
) {
  const rect = (left: number, top: number, w: number, h: number) => () => ({
    left,
    top,
    width: w,
    height: h,
  });
  const pane = {
    getBoundingClientRect: rect(100, 200, 302, 482),
    clientTop: 1,
    clientLeft: 1,
    scrollLeft: 40,
    scrollTop: 720,
    clientWidth: 300,
    clientHeight: 480,
  };
  const mark = { getBoundingClientRect: rect(x, y, width, height) };
  return reviewPosition(
    pane as unknown as HTMLElement,
    mark as unknown as HTMLElement,
    kind,
  );
}

describe("research scroll pane", () => {
  it("centers a search line without displacing a manual selection", () => {
    expect(target(19, 270, 116, 490, "line")).toEqual({ top: 778.5, left: 40 });
    expect(target(19, 270, 116, 490, "selection")).toEqual(
      target(19, 270, 116),
    );
    expect(target(19, 270, 116, -390, "line").top).toBe(0);
    expect(target(520, 180, 116, 490, "line").top).toBe(1009);
  });
  it("keeps enough space for the last line when a mark uses most of the viewport", () => {
    const { top, left } = target(410);
    expect(top).toBe(974);
    expect(left).toBe(40);
    expect(720 + 490 - 201 - top + 410).toBeLessThanOrEqual(480);
  });
  it("retains context around a short selection and never goes negative", () => {
    expect(target(35).top).toBe(849);
    expect(target(35, 120, -150, -500)).toEqual({ left: 0, top: 0 });
  });
  it("shows the start of oversized marks and centers off-screen narrow marks", () => {
    expect(target(610, 440, 192)).toEqual({ left: 131, top: 1009 });
    expect(target(480, 80, 422)).toEqual({ left: 251, top: 1009 });
  });
});
