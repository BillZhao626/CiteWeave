"""Reproducible, finite-length communication link example for the local reader.

One simulation feeds both documents. No measurement, user file or model output.
Run with scripts/reader_walkthrough.py --link, using the project's dev dependencies.
"""

from dataclasses import dataclass
from io import BytesIO
from math import erfc, expm1, log, log1p, log10, sqrt
from random import Random

from citeweave.briefing.examples import Table, _doc

_BITS = 100_000
_SEED = 7123
_LEVELS = range(0, 13, 2)


@dataclass(frozen=True)
class Trial:
    db: int
    awgn: int
    fading: int

    @property
    def rates(self) -> tuple[float, float]:
        return self.awgn / _BITS, self.fading / _BITS

    @property
    def theory(self) -> tuple[float, float]:
        gamma = 10 ** (self.db / 10)
        return 0.5 * erfc(sqrt(gamma)), 0.5 * (1 - sqrt(gamma / (1 + gamma)))


def trials() -> tuple[Trial, ...]:
    rng = Random(_SEED)

    def errors(db: int, *, fading: bool) -> int:
        # Eb = 1. After ideal phase compensation the in-phase noise has
        # variance N0/2. The instantaneous power is exponential with mean one
        # under independent Rayleigh fading. No coding, diversity or retries.
        sigma = sqrt(0.5 / 10 ** (db / 10))
        count = 0
        for _ in range(_BITS):
            symbol = 1 if rng.getrandbits(1) else -1
            amplitude = sqrt(-log1p(-rng.random())) if fading else 1
            measured = amplitude * symbol + sigma * rng.gauss(0, 1)
            count += (measured >= 0) != (symbol == 1)
        return count

    return tuple(Trial(db, errors(db, fading=False), errors(db, fading=True)) for db in _LEVELS)


def _upper() -> float:
    # One-sided 95% exact upper bound for independent Bernoulli trials
    # with zero observed errors. Solve (1 - p)**N = 0.05.
    return -expm1(log(0.05) / _BITS)


def _rate(value: float) -> str:
    return f"{value:.5f}"


def _record(data: tuple[Trial, ...]) -> bytes:
    rates = Table(
        (
            ("Eb/N0 (dB)", "AWGN", "Rayleigh"),
            *((str(x.db), _rate(x.rates[0]), _rate(x.rates[1])) for x in data),
        )
    )
    counts = Table(
        (
            ("Eb/N0 (dB)", "AWGN", "Rayleigh"),
            *((str(x.db), str(x.awgn), str(x.fading)) for x in data),
        )
    )
    mid = next(x for x in data if x.db == 6)
    return _doc(
        "BPSK 在两种信道下的误码表现",
        (
            "本实验比较相干 BPSK 在加性白高斯噪声信道（AWGN）和单分支平坦瑞利衰落信道（Rayleigh）中的误码率（BER）。",
            f"每个信道的每个测试点独立发送 {_BITS:,} 比特，使用相同的平均 Eb/N0。"
            "接收机理想同步并补偿相位，按符号正负判决。未用信道编码、分集或重传。",
        ),
        [
            (
                "误码率随 Eb/N0 变化",
                (
                    f"从表 1 可以看到，在 6 dB 时，AWGN 的误码率为 {_rate(mid.rates[0])}，"
                    f"Rayleigh 的误码率为 {_rate(mid.rates[1])}。衰落会使部分比特的瞬时接收功率很低。",
                    "表 1  两种信道的误码率（错误比特数除以发送比特数）",
                    rates,
                    "零值只说明本次有限样本没有观测到误码，不能据此保证链路永远不会出错。",
                ),
            ),
            (
                "原始计数与适用范围",
                (
                    "可用表 2 的错误比特数和每个测试点的发送比特数复算误码率。"
                    "瑞利衰落下逐比特独立抽取功率增益，均值为 1。",
                    "表 2  各测试点的错误比特数（个）",
                    counts,
                    f"若 {_BITS:,} 次独立判决均未出错，单个测试点误码率的单侧 95% 置信上限约为 {_upper():.3g}。"
                    "若出现相关衰落或编码，这个独立判决假设需要重新检验。",
                    f"固定随机种子 {_SEED}，按 0 至 12 dB 的顺序，每隔 2 dB 先模拟 AWGN 再模拟 Rayleigh。"
                    "所有结果来自理想信道下的计算机仿真，不能直接推断真实设备的覆盖或可靠性。",
                ),
            ),
        ],
        note="CiteWeave 原创示例。表中数据由本机仿真产生，未经外场测量。",
    )


def _report(data: tuple[Trial, ...]) -> bytes:
    from reportlab.pdfgen.canvas import Canvas

    ink, muted, rule = "#132C42", "#486276", "#CDDADD"
    sea, rust, mist = "#006A69", "#B84B21", "#E7F4F0"
    output = BytesIO()
    c = Canvas(output, pagesize=(600, 800), invariant=1, pageCompression=1)
    c.setAuthor("CiteWeave")
    c.setTitle("BPSK | Error rates under two channel models")
    c.setSubject("Reproducible simulation. No field data.")

    def line(x, y, right, top, color=rule, width=0.75):
        c.setStrokeColor(color)
        c.setLineWidth(width)
        c.line(x, y, right, top)

    def label(x, y, message, size=11, color=ink, font="Helvetica", *, end=False):
        c.setFillColor(color)
        c.setFont(font, size)
        draw = c.drawRightString if end else c.drawString
        draw(x, y, message)

    def header(page, title, subtitle):
        label(44, 756, "CITEWEAVE    /    RADIO EXPERIMENTS", 9, sea, "Helvetica-Bold")
        label(556, 756, f"SIMULATION     /     0{page}  OF  02", 9, muted, end=True)
        line(44, 741, 556, 741, ink)
        label(44, 693, title, 29, ink, "Times-Bold")
        label(44, 666, subtitle, 12, muted)
        line(44, 63, 556, 63)
        label(44, 42, "BPSK   /   Uncoded, coherent detection   /   Ideal phase recovery", 9, muted)
        label(556, 42, f"Seed  {_SEED}", 9, muted, end=True)

    header(
        1, "One signal, two channels", f"Bit error rate for BPSK   /   {_BITS:,} independent bits per point"
    )
    label(44, 619, "FIGURE 1     /     OBSERVED BER", 10, ink, "Helvetica-Bold")
    label(556, 619, "Vertical axis uses a log scale", 10, muted, end=True)

    left, bottom = 107, 377
    high, right = 587, 534
    low = int(-min(log10(p) for x in data for p in x.rates if p > 0)) + 1

    def along(db):
        return left + (right - left) * db / data[-1].db

    def above(p):
        return high + (high - bottom) * log10(p) / low

    for i in range(low + 1):
        y = above(10**-i)
        line(left, y, right, y)
        label(left - 12, y - 3, f"{10**-i:.{i}f}", 9, muted, end=True)
    for x in data:
        px = along(x.db)
        if x.db == 6:
            c.setDash(2, 3)
            line(px, bottom, px, high, muted)
            c.setDash()
        label(px + 3, bottom - 17, str(x.db), 10, ink, end=True)
    label(269, bottom - 37, "Average Eb/N0 (dB)", 10, muted)

    def mark(x, y, j, color):
        c.setFillColor(color)
        if j:
            c.rect(x - 3.4, y - 3.4, 6.8, 6.8, fill=1, stroke=0)
        else:
            c.circle(x, y, 3.6, fill=1, stroke=0)

    for j, (name, color) in enumerate((("AWGN", sea), ("Rayleigh", rust))):
        prev = None
        for x in data:
            rate = x.rates[j]
            if rate == 0:
                prev = None
                continue
            px, py = along(x.db), above(rate)
            if prev:
                line(*prev, px, py, color, 1.65)
            mark(px, py, j, color)
            prev = px, py
        mark(52 + j * 94, 316, j, color)
        label(63 + j * 94, 312, name, 10, color, "Helvetica-Bold")
    label(556, 312, "Zero observations are omitted on the log axis.", 10, muted, end=True)
    line(44, 294, 556, 294)

    mid = next(t for t in data if t.db == 6)
    label(44, 266, "A closer look at 6 dB", 17, ink, "Times-Bold")
    for j, (name, count, color) in enumerate((("AWGN", mid.awgn, sea), ("Rayleigh", mid.fading, rust))):
        offset = 44 + j * 267
        label(offset, 239, name, 10, color, "Helvetica-Bold")
        label(offset, 208, _rate(mid.rates[j]), 24, color, "Helvetica-Bold")
        label(offset + 100, 211, f"{count:,} errors", 11, muted)
    c.setFillColor(mist)
    c.rect(44, 91, 512, 88, fill=1, stroke=0)
    label(59, 155, "What changed?", 12, sea, "Helvetica-Bold")
    label(59, 134, "Both links have the same average bit energy. In the Rayleigh model, deep fades")
    label(59, 117, "can leave individual bits with very little power. See page 2 for counts and limits.")
    c.showPage()

    header(
        2,
        "What a zero can tell us",
        "Compare the observed fraction with the model probability at each setting.",
    )
    label(44, 624, f"TABLE 1    /    ERRORS PER {_BITS:,} BITS AND BER", 10, ink, "Helvetica-Bold")
    line(44, 611, 556, 611)
    for dx, name, color in [(0, "AWGN", sea), (229, "Rayleigh", rust)]:
        label(120 + dx, 586, name, 12, color, "Helvetica-Bold")
        for n, txt in enumerate(("Errors", "Observed", "Theory")):
            label(164 + n * 80 + dx, 561, txt, 10, muted, end=True)
    label(50, 586, "Eb/N0", 10, muted)
    label(50, 561, "dB", 10, muted)
    line(44, 549, 556, 549)
    for i, x in enumerate(data):
        y = 526 - 28 * i
        if x.db == 6:
            c.setFillColor(mist)
            c.rect(44, y - 9, 512, 27, fill=1, stroke=0)
        label(50, y, str(x.db), 11, ink, "Helvetica-Bold")
        for j, count in enumerate((x.awgn, x.fading)):
            for n, value in enumerate((str(count), _rate(x.rates[j]), f"{x.theory[j]:.3g}")):
                label(164 + n * 80 + j * 229, y, value, 10, ink, "Courier", end=True)
        line(44, y - 10, 556, y - 10)

    label(44, 306, "Finite samples", 17, ink, "Times-Bold")
    label(
        44,
        283,
        "A zero count means no observed error in this run. The true probability can still be positive.",
    )
    label(
        44, 265, f"With {_BITS:,} independent bits and zero errors, the one-sided 95% upper confidence bound"
    )
    label(44, 247, f"for a single point is 1 - 0.05^(1/{_BITS}), about {_upper():.3g}.")
    label(44, 205, "Conditions for comparison", 17, ink, "Times-Bold")
    label(44, 182, "AWGN has unit amplitude. Flat Rayleigh fading uses one branch with independent,")
    label(44, 164, "unit-mean exponential power per bit. The in-phase noise has variance N0/2 with Eb = 1.")
    label(44, 146, "Both models use sign decisions. There is no coding, diversity or retransmission.")
    label(44, 108, "These simulated links cannot establish hardware performance or field coverage.", 11, sea)
    c.showPage()
    c.save()
    return output.getvalue()


def documents() -> dict[str, bytes]:
    data = trials()
    return {"BPSK-link.pdf": _report(data), "BPSK-误码记录.docx": _record(data)}
