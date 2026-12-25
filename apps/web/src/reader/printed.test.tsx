// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { expect, it } from "vitest";
import { Printed } from "./printed";

it("uses source codepoints for qualified clauses instead of all nearby numbers", () => {
  const text = "🌘。免收场地费，餐费 18 元。";
  const { container, rerender } = render(
    <Printed
      target="money"
      text={text}
      marks={[{ label: "E9", start: 2, end: 7 }]}
    />,
  );
  expect(container.querySelector("mark")?.textContent).toBe("免收场地费");
  expect(container.textContent).toBe(text);
  rerender(
    <Printed
      target="money"
      text={text}
      marks={[{ label: "E9", start: 2, end: 157 }]}
    />,
  );
  expect(container.querySelector("mark")).toBeNull();
  expect(container.textContent).toBe(text);
});
