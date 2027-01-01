import { describe, expect, it } from "vitest";
import { amounts, checkArithmetic as check } from "./reading-arithmetic";

describe("checking personal readings without a script evaluator", () => {
  it("distinguishes times, cycles, bits and totals", () => {
    expect(check("32 mW ÷ 160 MHz = 2.1 nJ/周期")).toMatchObject({
      kind: "different",
      value: "0.2 nJ/周期",
    });
    expect(check("32 mW ÷ 160 MHz")).toMatchObject({
      kind: "value",
      value: "200 pJ/周期",
    });
    expect(check("560 μW ÷ 280 kb/s = 2 nJ/bit")).toMatchObject({
      kind: "same",
      value: "2 nJ/bit",
    });
    expect(check("560 µW ÷ 280 kbps × 216 bit = 0.43 µJ")).toMatchObject({
      kind: "round",
      value: "0.432 µJ",
    });
    expect(check("560 uW / 280 kbit/s = 2 nJ/拍").details.join()).toContain(
      "单位口径不同",
    );
    expect(
      check("200 bit × 8 MHz / 100 kb/s - (200 × 10 × 8 + 4) × 1 拍").value,
    ).toBe("−4 拍");
    expect(
      check("200 bit × 8 MHz / 100 kb/s - (200 × 10 × 7 + 4 + 199 × 10) × 1 拍")
        .value,
    ).toBe("6 拍");
    expect(check("20MHz * 2us").value).toBe("40 拍");
    expect(check("1/20MHz = 50 ns/周期").kind).toBe("same");
    expect(check("36 Mbps / 12 MHz").value).toBe("3 bit/周期");
    expect(check("32 mW × 1.5 ms").value).toBe("48 µJ");
  });
  it("separates percentages, reference direction and logarithmic differences", () => {
    const v = check("30% → 5％");
    expect(v.value).toBe("差值 −25 个百分点");
    expect(v.details).toContain("相对变化 ≈ −83.333333333%");
    const raw = check("0.3 -> 0.05");
    expect(raw.details).toContain("若两者都是占比，差 −25 个百分点");
    expect(raw.details).toContain("相对变化 ≈ −83.333333333%");
    expect(check("5% × 2 = 10%").kind).toBe("same");
    expect(check("3% → 0%").details).toContain("相对变化 −100%");
    expect(check("0% → 7%").details.join()).not.toContain("相对变化");
    expect(check("0.50 → 25%").kind).toBe("invalid");
    expect(check("2 dB − 4 dB").value).toBe("−2 dB");
    expect(check("-2 dB → 3 dB")).toMatchObject({
      value: "差值 5 dB",
      details: ["从 −2 dB 到 3 dB"],
    });
    expect(check("0.001 / 1.2 × 10⁻⁵ = 83")).toMatchObject({
      kind: "round",
      value: "≈ 83.333333333",
    });
  });
  it("compares exact decimal quantities before formatting, rounds ties away from zero only at right precision", () => {
    expect(check("0.1+0.2=0.3").kind).toBe("same");
    expect(check("1/3=0.333").kind).toBe("round");
    expect(check("1/3=0.3330").kind).toBe("different");
    expect(check("-0.15=-.2").kind).toBe("round");
    expect(check("1.25=1.2").kind).toBe("different");
    expect(check("1e-20 + 1 = 1.00000000000000000000").kind).toBe("different");
    expect(check("1e-20 + 1 = 1.00000000000000000001").kind).toBe("same");
    expect(check("4e-22 / 2e-7").value).toBe("2e-15");
    expect(check("1 W − 500 mW = 500 mW").kind).toBe("same");
  });
  it("rejects ambiguous, unsupported, excessive and active input", () => {
    for (const s of [
      "",
      "10/0",
      "10 kHz + 5 s",
      "1 bit + 1 拍",
      "3 dB + 1 dB",
      "100 / 10 dB",
      "5 dBm",
      "2**3",
      "√4",
      "log(2)",
      "(2+3",
      "9e50",
      "1e-25",
      "1 mW·h",
      "1 MB / 1 s",
      "1.25 GiB",
      "1 MBps",
      "150 + 160 MHz",
      "20 W × 4 W",
      "1.23.45",
      "3 * 4 = 3 * 4",
      "1 = 2 → 3",
      "1e9999",
      "new Date()",
      "9".repeat(27),
      "(".repeat(9) + "1" + ")".repeat(9),
      "1+".repeat(100) + "2",
    ]) {
      expect(check(s).kind, s).toBe("invalid");
    }
  });
  it("only offers verbatim tokens from the user's own note, not pairs or bare caption integers", () => {
    const t =
      "表 3 给出 20 MHz、560 µW，速率 280 kb/s。\n0.3、0.05，20 MHz。1.24 × 10⁻⁵\n试算〔A〕 80% → 70%";
    expect(amounts(t).map((x) => x.token)).toEqual([
      "20 MHz",
      "560 µW",
      "280 kb/s",
      "0.3",
      "0.05",
      "1.24 × 10⁻⁵",
    ]);
    expect(
      amounts(
        "52.3–60.4 MHz, 第2.1节，3 dBm，1.37 mW/mm，0.1.5，3.4±0.2 mW，2.1 mW·h，1,999.99MHz",
      ),
    ).toEqual([]);
    expect(
      amounts(Array.from({ length: 100 }, (_, i) => i + " Hz").join("，")),
    ).toHaveLength(24);
  });
});
