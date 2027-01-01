"""A worked, paired audit of a receiver decision. Input features precede the decision."""

from io import BytesIO

import numpy as np
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

if __package__:
    from . import ofdm_experiment as lab
else:
    import ofdm_experiment as lab

_UPPER = (0.25, 0.5, 1.0, 2.0)
_NAMES = ("[0, 0.25]", "(0.25, 0.5]", "(0.5, 1]", "(1, 2]", "over 2")
_REPEATS = 20_000


def group_index(residual: np.ndarray) -> np.ndarray:
    return np.searchsorted(_UPPER, abs(residual) * 100, side="left")


def cutoff(calibration: np.ndarray) -> float:
    values = calibration[:, 4]
    if not np.isfinite(values).all() or len(values) < 10:
        raise ValueError("invalid calibration measurements")
    return float(np.sort(values)[round(len(values) / 10) - 1])


def _random(delta: np.ndarray, k: int, actual: int, seed: int) -> dict:
    """Uniform subsets from this finite set of paired packets, not fresh receivers."""
    rng = np.random.default_rng(seed)
    draws = np.fromiter(
        (delta[rng.choice(len(delta), k, replace=False)].sum() for _ in range(_REPEATS)), dtype=np.int64
    )
    lo, hi = np.quantile(draws, [0.025, 0.975])
    at_least = int((draws >= actual).sum())
    return dict(
        random_seed=seed,
        draws=len(draws),
        expected=k / len(delta) * int(delta.sum()),
        lower=float(lo),
        upper=float(hi),
        at_least=at_least,
        tail=(at_least + 1) / (len(draws) + 1),
    )


def audit(seed, sweep, observed, limit, random_seed):
    a, b = [sweep[lab.Setting("sync", 18, 15, key)] for key in ("coarse", "fine")]
    if a.shape != b.shape or observed.shape != (len(a), 5) or not np.array_equal(a[:, 2], b[:, 2]):
        raise ValueError("unpaired records")
    # Use correlation alone for selection. Ground truth is only for retrospective bins.
    selected = observed[:, 4] <= limit
    k = int(selected.sum())
    delta = (a[:, 0] - b[:, 0]).astype(int)
    by_error = group_index(a[:, 3])
    rows = []
    for i, label in enumerate(_NAMES):
        include = by_error == i
        change = delta[include]
        rows.append(
            dict(
                seed=seed,
                band_percent=label,
                packets=len(change),
                coarse=int(a[include, 0].sum()),
                fine=int(b[include, 0].sum()),
                better=int((change > 0).sum()),
                same=int((change == 0).sum()),
                worse=int((change < 0).sum()),
                net=int(change.sum()),
            )
        )
    benefit = int(delta[selected].sum())
    off = int(a[:, 0].sum())
    summary = dict(
        seed=seed,
        cutoff=limit,
        packets=len(a),
        selected=k,
        off=off,
        gated=off - benefit,
        on=int(b[:, 0].sum()),
        net=benefit,
        **_random(delta, k, benefit, random_seed),
    )
    pairs = [
        dict(
            seed=seed,
            packet=i + 1,
            bits=lab.BITS,
            coarse_bit_errors=int(a[i, 0]),
            fine_bit_errors=int(b[i, 0]),
            coarse_residual=a[i, 3],
            fine_residual=b[i, 3],
            R_real=o[0],
            R_imag=o[1],
            E1=o[2],
            E2=o[3],
            correlation=o[4],
            selected=int(selected[i]),
        )
        for i, o in enumerate(observed)
    ]
    return rows, summary, pairs


def report(groups: list[dict], summary: list[dict]) -> bytes:
    buf = BytesIO()
    c = Canvas(buf, pagesize=(612, 792), invariant=1, pageCompression=1)
    c.setTitle("OFDM paired packet audit")
    c.setAuthor("CiteWeave / simulated baseband")
    ink, slate, teal, rust, gray, pale = [
        HexColor("#" + v) for v in ("122B3B", "445E70", "006958", "99421D", "C4D2D9", "ECF5F2")
    ]
    bold, mono, plain = "Helvetica-Bold", "Courier", "Helvetica"

    def label(x, y, t, size=10, color=ink, font=plain, right=False):
        c.setFont(font, size)
        c.setFillColor(color)
        if c.stringWidth(t, font, size) > (x - 32 if right else 580 - x):
            raise ValueError("line outside print margin")
        (c.drawRightString if right else c.drawString)(x, y, t)

    def rule(y):
        c.setLineWidth(0.6)
        c.setStrokeColor(gray)
        c.line(40, y, 572, y)

    def line(y, xs, values, header=False):
        for x, v in zip(xs, values, strict=True):
            label(x, y, str(v), 9 if header else 10, slate if header else ink, bold if header else mono, True)

    def title(page, heading, sub):
        label(40, 751, "CITEWEAVE     /     RECEIVER LAB", 10, teal, bold)
        label(572, 751, "PACKET AUDIT     /     18 dB", 9, slate, bold, True)
        rule(738)
        label(40, 701, heading, 25, ink, "Times-Bold")
        label(40, 678, sub, 10.5, slate)
        rule(54)
        label(
            40,
            34,
            "OFDM     /     Same simulated packets as the acquisition tables in the receiver notebook",
            9,
            slate,
        )
        label(572, 34, f"0{page}   /   02", 10, ink, bold, True)

    title(
        1,
        "Residual offset and bit errors",
        "Group packets by the magnitude of the residual after coarse correction, as a percentage of tone spacing.",
    )
    xs = (136, 196, 257, 320, 380, 440, 499, 565)
    for i, s in enumerate(summary):
        start = 630 - 236 * i
        label(
            40,
            start,
            f"SEED {s['seed']}     /     {s['packets']:,} PACKETS     /     {lab.BITS:,} BITS PER PACKET",
            10,
            teal,
            bold,
        )
        rule(start - 12)
        line(
            start - 31,
            xs,
            ("Residual %", "Packets", "Coarse", "Fine", "Better", "Same", "Worse", "Net"),
            True,
        )
        rule(start - 42)
        for j, r in enumerate(row for row in groups if row["seed"] == s["seed"]):
            y = start - 65 - j * 28
            if j % 2 == 0:
                c.setFillColor(pale)
                c.rect(40, y - 9, 532, 25, stroke=0, fill=1)
            line(
                y,
                xs,
                [
                    r[k]
                    for k in ("band_percent", "packets", "coarse", "fine", "better", "same", "worse", "net")
                ],
            )
        rule(y - 13)
    label(40, 164, "Reading the columns", 13, ink, bold)
    label(
        40,
        140,
        "Coarse and Fine count bit errors on paired packets with fine correction disabled or enabled.",
    )
    label(
        40,
        122,
        "Better, Same and Worse count packets by the change in bit errors. Net = Coarse minus Fine in bits.",
    )
    label(
        40,
        104,
        "Each upper endpoint is included. These bins use the true injected frequency, available in simulation.",
    )
    label(40, 86, "Both receivers estimate the channel from the long field and track phase with four pilots.")
    c.showPage()
    title(
        2,
        "A decision before decoding",
        "Measure correlation on the short field. Compare against selecting the same number of packets at random.",
    )
    label(40, 634, "01     /     SELECTION", 10, teal, bold)
    label(
        40,
        609,
        "Take 64 overlapping pairs of received samples 16 positions apart. R is their summed conjugate product.",
    )
    label(
        40,
        591,
        "E1 and E2 are the energies of the two windows. The score is the squared magnitude of R divided by E1 x E2.",
    )
    label(
        40,
        573,
        f"Use the lowest tenth in seed {summary[0]['seed']} to set a cutoff. Enable fine correction at or below it in both runs.",
    )
    label(40, 548, f"Cutoff   {summary[0]['cutoff']:.16f}", 11, ink, mono)
    label(
        40,
        502,
        "02     /     BIT ERRORS     /     EACH RUN USES THE SAME INPUT ACROSS METHODS",
        10,
        teal,
        bold,
    )
    cols = (93, 190, 281, 369, 472, 565)
    rule(490)
    line(472, cols, ("Seed", "Selected", "All off", "Selected on", "All on", "Net vs off"), True)
    rule(461)
    for i, r in enumerate(summary):
        line(
            437 - 28 * i,
            cols,
            (r["seed"], f"{r['selected']} / {r['packets']}", r["off"], r["gated"], r["on"], r["net"]),
        )
    rule(396)
    label(40, 355, "03     /     RANDOM SELECTION     /     NET BITS SAVED VS ALL OFF", 10, teal, bold)
    rule(343)
    line(325, cols, ("Seed", "Expected", "2.5%", "97.5%", "At least net", "Draws"), True)
    rule(314)
    for i, r in enumerate(summary):
        line(
            290 - 28 * i,
            cols,
            (
                r["seed"],
                f"{r['expected']:.3f}",
                f"{r['lower']:.2f}",
                f"{r['upper']:.2f}",
                r["at_least"],
                r["draws"],
            ),
        )
    rule(249)
    label(40, 209, "Scope of this comparison", 13, rust, bold)
    label(
        40,
        185,
        "In each draw, select as many packets as the score selects, uniformly without replacement within the run.",
    )
    label(
        40,
        167,
        "At least net counts draws saving at least as many bits as the score. The interval describes random subsets.",
    )
    label(
        40, 149, "It does not measure uncertainty across channels, hardware or independent implementations."
    )
    label(
        40,
        131,
        "Selected counts show how often an operation runs. Time and power consumption are not measured.",
    )
    label(
        40,
        94,
        "Same 16-QAM signal, synthetic preamble, flat unit gain and +15% initial offset in both runs.",
        10,
        slate,
    )
    c.showPage()
    c.save()
    return buf.getvalue()
