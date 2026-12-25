import { describe, it, expect } from "vitest";
import { containsDetail } from "./pdf-ink";

const region = { left: 0.25, top: 0.5, right: 0.75, bottom: 1 };
const white = [255, 255, 255, 255];
const dark = [9, 10, 11, 255];

describe("original PDF before overlay", () => {
  it("checks the cited box rather than page margins or the DOM highlight", () => {
    expect(
      containsDetail(400, 200, [region], (x, y, w, h) => {
        expect([x, y, w, h]).toEqual([100, 100, 200, 100]);
        return [...white, ...white];
      }),
    ).toBe(false);
    expect(containsDetail(400, 200, [region], () => [...white, ...dark])).toBe(
      true,
    );
  });
  it("rejects empty and transparent regions but allows paging to a noncited page", () => {
    expect(
      containsDetail(1, 1, [region], () => [...white, 72, 80, 95, 0]),
    ).toBe(false);
    expect(containsDetail(0, 0, [region], () => white)).toBe(false);
    expect(
      containsDetail(200, 500, [], () => {
        throw Error();
      }),
    ).toBe(true);
  });
  it("clips to the page, limits read size and checks subsequent rows", () => {
    let calls = 0;
    expect(
      containsDetail(
        1500,
        1100,
        [{ ...region, left: -0.1, right: 1.1 }],
        (x, y, w, h) => {
          expect(w * h).toBeLessThanOrEqual(65536);
          expect(x + w).toBeLessThanOrEqual(1500);
          expect(y + h).toBeLessThanOrEqual(1100);
          calls++;
          return y >= 678 ? dark : white;
        },
      ),
    ).toBe(true);
    expect(calls).toBe(4);
  });
  it("does not infer detail from differently colored but uniform regions", () => {
    expect(
      containsDetail(100, 100, [{ ...region, left: 0 }, region], (x) =>
        x ? dark : white,
      ),
    ).toBe(false);
  });
});
