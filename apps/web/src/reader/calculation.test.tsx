// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CalculationView } from "./calculation";
import type { Brief } from "./service";

afterEach(cleanup);
const timing: NonNullable<Brief["calculation"]> = {
  kind: "schedule",
  revision: "reading-arithmetic-1",
  result: "相差 30 分钟",
  detail: "开始时间相同，结束晚 30 分钟。",
  measures: [
    { label: "E4", value: 30, start_minute: 0, end_minute: 30 },
    { label: "E7", value: 60, start_minute: 0, end_minute: 60 },
  ],
};

it("keeps midnight and aligns the range bars to a shared clock", () => {
  const open = vi.fn();
  const { container } = render(<CalculationView calc={timing} show={open} />);
  const rows = screen.getAllByRole("button");
  expect(rows[0].textContent).toContain("00:00 – 00:30");
  expect(rows[1].textContent).toContain("1 小时");
  expect(
    [...container.querySelectorAll<HTMLElement>(".rd-measure-track i")].map(
      (v) => v.style.width,
    ),
  ).toEqual(["50%", "100%"]);
  fireEvent.click(rows[1]);
  expect(open).toHaveBeenCalledWith({ label: "E7", group: ["E4", "E7"] });
});
it("separates party size from the cited source limit", () => {
  const open = vi.fn();
  render(
    <CalculationView
      calc={{
        ...timing,
        kind: "party",
        result: "共 3 人",
        detail: "只核对人数",
        measures: [{ label: "E9", value: 2 }],
      }}
      show={open}
    />,
  );
  expect(screen.getByRole("heading").textContent).toBe("共 3 人");
  const link = screen.getByRole("button");
  expect(link.textContent).toContain("2 人");
  fireEvent.click(link);
  expect(open).toHaveBeenCalledWith({ label: "E9", group: ["E9"] });
});
