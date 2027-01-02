// @vitest-environment jsdom
import { it, expect, vi, afterEach } from "vitest";
import { lastSpot, storeSpot, visibleSpot } from "./reading-spot";

const scope = [
  "route",
  crypto.randomUUID(),
  crypto.randomUUID(),
  crypto.randomUUID(),
].join("/");
afterEach(() => {
  vi.restoreAllMocks();
  sessionStorage.clear();
});
it("never crosses a different visit, library, question or version, nor a reduced page count", () => {
  const p = { page: 2, y: 6102 };
  storeSpot(scope, p);
  expect(lastSpot(scope, 4)).toEqual({ ...p, scope });
  expect(lastSpot(scope, 1)).toBeUndefined();
  for (let i = 0; i < 4; i++) {
    const parts = scope.split("/");
    parts[i] = crypto.randomUUID();
    expect(lastSpot(parts.join("/"), 4)).toBeUndefined();
  }
  storeSpot(scope, { page: 1, y: 0 });
  expect(lastSpot(scope, 4)).toBeUndefined();
});
it("stores only coordinates and opaque ids, bounded even across many readings", () => {
  for (let i = 0; i < 16; i++)
    storeSpot(scope.replace("route", "entry" + i), { page: 1, y: 1234 });
  storeSpot(scope, { page: 5, y: 6809 });
  const raw = sessionStorage.getItem("cw-spot:v1")!;
  const values = JSON.parse(raw);
  expect(values).toHaveLength(12);
  expect(values[0]).toEqual({ scope, page: 5, y: 6809 });
  expect(lastSpot(scope.replace("route", "entry0"), 10)).toBeUndefined();
  expect(localStorage.length).toBe(0);
});
it("unavailable storage, corrupt or impossible states fall back to the document", () => {
  for (const value of [
    "[[",
    "1",
    "[]",
    "z".repeat(10000),
    ...[
      { y: -1 },
      { page: 0 },
      { page: 1.5 },
      { y: 10001 },
      { y: "0" },
      { page: null },
      { page: 999 },
    ].map((v) => JSON.stringify([{ scope, page: 2, y: 1100, ...v }])),
  ]) {
    sessionStorage.setItem("cw-spot:v1", value);
    expect(lastSpot(scope, 8)).toBeUndefined();
  }
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new DOMException("private");
  });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new DOMException("quota");
  });
  expect(lastSpot(scope, 3)).toBeUndefined();
  expect(() => storeSpot(scope, { page: 1, y: 6400 })).not.toThrow();
});
function node(tag: string, top: number, height: number) {
  const el = document.createElement(tag);
  el.getBoundingClientRect = () => new DOMRect(0, top, 500, height);
  Object.defineProperty(el, "clientHeight", { value: height });
  return el;
}
it("ignores virtual sheets and hidden canvases while measuring an interrupted continuous read", () => {
  const view = node("div", 100, 500);
  function frame(n: number, y: number, hide = false) {
    const item = node("article", y, 1000);
    item.dataset.resultPage = String(n);
    const canvas = node("canvas", y, 1000);
    canvas.hidden = hide;
    item.append(canvas);
    view.append(item);
  }
  frame(2, -830);
  frame(13, 200);
  frame(14, 90, true);
  frame(15, 650);
  expect(visibleSpot(view)).toEqual({ page: 13, y: 2000 });
});
it("records physical page one and the vertical centre, without following a mark", () => {
  const view = node("div", 40, 400);
  const leaf = node("div", -360, 1000);
  leaf.dataset.pageIndex = "0";
  view.append(leaf);
  const canvas = node("canvas", -360, 1000);
  leaf.append(canvas);
  view.scrollTop = 400;
  expect(visibleSpot(view)).toEqual({ page: 1, y: 6000 });
  canvas.hidden = true;
  expect(visibleSpot(view)).toBeUndefined();
});

it("clips to the second scrollport when a phone has scrolled beyond the question", () => {
  const outer = node("section", 50, 400);
  outer.className = "pv-reading";
  const view = node("div", -250, 1000);
  const leaf = node("div", -250, 1000);
  leaf.dataset.pageIndex = "2";
  leaf.append(node("canvas", -250, 1000));
  view.append(leaf);
  outer.append(view);
  outer.scrollTop = 300;
  expect(visibleSpot(view)).toEqual({ page: 3, y: 5000 });
  outer.getBoundingClientRect = () => new DOMRect(0, 760, 500, 200);
  expect(visibleSpot(view)).toBeUndefined();
});
