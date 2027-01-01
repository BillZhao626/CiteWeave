"""Printable receiver log. Every numeric entry comes from the same packet arrays."""

import csv
from io import BytesIO, StringIO

import numpy as np
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

if __package__:
    from . import ofdm_experiment as lab
    from . import ofdm_selection as selection
else:
    import ofdm_experiment as lab
    import ofdm_selection as selection


def render(records: dict[int, dict[lab.Setting, np.ndarray]]) -> bytes:
    if tuple(records) != lab.SEEDS:
        raise ValueError("expected both runs in acquisition order")
    sizes = {a.shape for sweep in records.values() for a in sweep.values()}
    if len(sizes) != 1:
        raise ValueError("incompatible packet records")
    ((packets, columns),) = sizes
    if packets < 1 or columns != 4:
        raise ValueError("invalid packet table")
    buf = BytesIO()
    c = Canvas(buf, pagesize=(612, 792), invariant=1, pageCompression=1)
    c.setTitle("OFDM receiver notebook")
    c.setAuthor("CiteWeave / simulated baseband")
    ink, steel, teal, rust, line, tint = [
        HexColor("#" + s) for s in ("122B3B", "445E70", "006958", "99421D", "C4D2D9", "ECF5F2")
    ]
    bold, plain, mono = "Helvetica-Bold", "Helvetica", "Courier"

    def text(x, y, s, size=10, color=ink, face=plain, right=False):
        c.setFillColor(color)
        c.setFont(face, size)
        wide = c.stringWidth(s, face, size)
        if (right and x - wide < 32) or (not right and x + wide > 580):
            raise ValueError("line outside print margin")
        (c.drawRightString if right else c.drawString)(x, y, s)

    def rule(y, a=40, b=572):
        c.setStrokeColor(line)
        c.setLineWidth(0.6)
        c.line(a, y, b, y)

    def top(page, topic, description):
        text(40, 751, "CITEWEAVE     /     RECEIVER LAB", 10, teal, bold)
        text(572, 751, "SIMULATED SIGNALS     /     16-QAM", 9, steel, bold, True)
        rule(738)
        text(40, 701, topic, 25, ink, "Times-Bold")
        text(40, 678, description, 10.5, steel)
        rule(54)
        text(
            40, 34, "OFDM     /     Uncoded data     /     Per-tone SNR     /     Synthetic channel", 9, steel
        )
        text(572, 34, f"{page:02d}   /   05", 10, ink, bold, True)

    def section(y, k, head, rows):
        text(40, y, k, 11, teal, bold)
        text(76, y, head, 13, ink, bold)
        for j, s in enumerate(rows):
            text(76, y - 20 - j * 15, s, 10.3)
        rule(y - 20 - 15 * len(rows))

    def stripe(y):
        c.setFillColor(tint)
        c.rect(40, y - 9, 532, 25, stroke=0, fill=1)

    def cellrow(y, xs, cells, color=ink, face=mono, size=10):
        for x, s in zip(xs, cells, strict=True):
            text(x, y, s, size, color, face, True)

    top(
        1,
        "OFDM receiver notebook",
        "Two random seeds, two experiments per seed. Timing is given. No hardware measurements.",
    )
    section(
        628,
        "01",
        "Common setup",
        [
            "Sampling at 20 MHz. A 64-point unitary FFT gives 312.5 kHz spacing. Each symbol has a 16-sample CP.",
            "One transmit and one receive path. Flat unit gain. Additive complex white Gaussian noise. No coding,",
            "IQ imbalance, phase noise, multipath or sampling drift. SNR = 1 / complex noise variance per FFT bin.",
            "Tones -26 to +26 except DC. Unit BPSK pilots on -21, -7, +7, +21 with relative signs + + + -.",
            "A shared polarity sequence starts anew for each packet. 48 Gray 16-QAM data tones, mean energy 1.",
            f"{packets:,} packets x {lab.SYMBOLS} symbols x 48 data tones x 4 bits = {packets * lab.BITS:,} bits per row and arm.",
        ],
    )
    section(
        480,
        "02",
        "Fixed residual offset    /    pages 2 and 3",
        [
            "Known flat channel. Apply a continuous carrier offset to the data including the cyclic prefixes.",
            "The percentage is the residual offset divided by the tone spacing. Noise is added after rotation.",
            "Known angle uses one rotation at the midpoint of each useful FFT window, after the FFT.",
            "Pilot uses the four known tones to estimate one rotation per symbol. Both see identical samples.",
            "The same transmitted data and base noise are reused across levels within this experiment and seed.",
        ],
    )
    section(
        345,
        "03",
        "Preamble acquisition    /    pages 4 and 5",
        [
            "Start at +15% of the tone spacing. Synthetic training sequences, independent data from pages 2 and 3.",
            "Short field: 10 repeats of 16 samples. Coarse frequency from 64 overlapping pairs at lag 16.",
            "Long field: 32-sample prefix, then two identical 64-sample blocks with known BPSK on 52 tones.",
            "Fine uses their lag-64 correlation after coarse correction. Both arms use the same noisy packet.",
            "Each arm corrects the long field and data sample by sample with its own estimate. Both then use",
            "the mean of their two training FFTs for channel estimation and four pilots for each data symbol.",
        ],
    )
    section(
        188,
        "04",
        "Recorded quantities",
        [
            "Errors count incorrect hard-decision bits. BER = errors / data bits. No packet is discarded.",
            "EVM (%) = 100 x sqrt(sum squared symbol error / sum transmitted symbol energy) on data tones.",
            "One is the expected energy of a data tone. Measured energy in each run is used for EVM.",
            "Zero recorded errors only describes that run. The two seeds use the same settings and new draws.",
        ],
    )
    c.showPage()
    for page, (seed, rows) in enumerate(records.items(), 2):
        top(
            page,
            f"Fixed residual offset    /    seed {seed}",
            "Per-symbol rotation with a known angle or four pilots. The receiver knows the channel.",
        )
        text(
            40,
            631,
            f"TABLE {page - 1}     /     {packets * lab.BITS:,} DATA BITS PER ARM AT EACH SETTING",
            10,
            steel,
            bold,
        )
        xs = (84, 146, 218, 319, 377, 441, 512, 567)
        text(176, 598, "KNOWN ANGLE", 10, teal, bold)
        text(402, 598, "PILOT", 10, rust, bold)
        rule(587)
        cellrow(
            569,
            xs,
            ("SNR dB", "Offset %", "Errors", "BER", "EVM %", "Errors", "BER", "EVM %"),
            steel,
            bold,
            9,
        )
        rule(558)
        for i, db in enumerate(lab.SNR):
            for j, pct in enumerate(lab.OFFSETS):
                y = 535 - i * 135 - j * 29
                if j % 2 == 0:
                    stripe(y)
                cells = [str(db), str(pct)]
                for mode in ("known", "pilot"):
                    s = lab.summary(rows[lab.Setting("fixed", db, pct, mode)])
                    cells += [f"{s['errors']:,}", f"{s['ber']:.3g}", f"{s['evm_percent']:.3f}"]
                cellrow(y, xs, cells, size=9.7)
            rule(y - 13)
        text(40, 130, "Units and denominators", 12, ink, bold)
        text(
            40,
            106,
            "Offsets are percentages of 312.5 kHz. The angle is applied to the entire symbol after the FFT.",
        )
        text(
            40,
            89,
            "Error counts are exact. BER and EVM are rounded. Acquisition measurements are on pages 4 and 5.",
        )
        c.showPage()
    top(
        4,
        "Preamble acquisition",
        "Same input at +15% initial carrier offset. Both arms estimate the channel and use four pilots.",
    )
    xs = (85, 142, 216, 305, 367, 441, 513, 569)
    for i, (seed, rows) in enumerate(records.items()):
        y = 630 - 205 * i
        text(
            40,
            y,
            f"TABLE {3 + i}     /     SEED {seed}     /     {packets * lab.BITS:,} DATA BITS PER ARM",
            10,
            steel,
            bold,
        )
        text(182, y - 33, "COARSE ONLY", 10, teal, bold)
        text(405, y - 33, "COARSE + FINE", 10, rust, bold)
        rule(y - 44)
        cellrow(
            y - 62,
            xs,
            ("SNR dB", "Start %", "Errors", "BER", "EVM %", "Errors", "BER", "EVM %"),
            steel,
            bold,
            9,
        )
        rule(y - 73)
        for j, db in enumerate(lab.SNR):
            h = y - 96 - 29 * j
            if j % 2 == 0:
                stripe(h)
            cells = [str(db), "15"]
            for mode in ("coarse", "fine"):
                s = lab.summary(rows[lab.Setting("sync", db, 15, mode)])
                cells += [f"{s['errors']:,}", f"{s['ber']:.3g}", f"{s['evm_percent']:.3f}"]
            cellrow(h, xs, cells, size=9.7)
        rule(h - 13)
    text(40, 202, "Receiver processing", 13, ink, bold)
    text(40, 176, "Coarse only uses the short-field estimate. Coarse + fine adds the long-field estimate.")
    text(
        40,
        157,
        "Each frequency estimate drives time-domain correction before channel estimation and data processing.",
    )
    text(40, 138, "The short-field and long-field correlations use the phase of the sum of lagged products.")
    text(40, 119, "The four pilots are processed after the FFT. Pilot tones are excluded from BER and EVM.")
    text(40, 89, "The achieved offset varies by packet. The next page records its magnitude.", 10, steel)
    c.showPage()
    top(
        5,
        "Residuals after acquisition",
        "Magnitudes as a percentage of the tone spacing, before data-symbol phase tracking.",
    )
    xs = (92, 143, 259, 324, 396, 486, 560)
    text(
        40,
        630,
        f"TABLE 5     /     {packets:,} PACKETS PER ROW     /     PERCENTILES AND COUNTS",
        10,
        steel,
        bold,
    )
    rule(611)
    cellrow(
        593,
        xs,
        ("Seed", "SNR dB", "Frequency estimate", "P50 %", "P95 %", "> 1% (pkts)", "> 5% (pkts)"),
        steel,
        bold,
        9,
    )
    rule(581)
    n = 0
    for seed, rows in records.items():
        for db in lab.SNR:
            for mode in ("coarse", "fine"):
                v = lab.residuals(rows[lab.Setting("sync", db, 15, mode)])
                y = 557 - 30 * n - 18 * (n // 6)
                if n % 2 == 0:
                    stripe(y)
                label = "coarse" if mode == "coarse" else "coarse + fine"
                cellrow(
                    y,
                    xs,
                    (
                        str(seed),
                        str(db),
                        label,
                        f"{v['p50_percent']:.4f}",
                        f"{v['p95_percent']:.4f}",
                        str(v["above_one_percent"]),
                        str(v["above_five_percent"]),
                    ),
                    size=10,
                )
                n += 1
                if n % 6 == 0:
                    rule(y - 13)
    text(40, 156, "Counting packets", 12, ink, bold)
    text(40, 132, "P50 and P95 are the 50th and 95th percentiles of the absolute residual carrier offset.")
    text(
        40,
        113,
        "Each packet contributes once per arm. The last two columns use strict greater-than thresholds.",
    )
    text(
        40,
        94,
        "Offset = input frequency minus the corresponding estimate. The initial frequency is fixed across packets.",
    )
    c.showPage()
    c.save()
    return buf.getvalue()


def _table(rows: list[dict]) -> bytes:
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n", restval="")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def export(records: dict[int, dict[lab.Setting, np.ndarray]]) -> dict[str, bytes]:
    """Write matching page and audit data. Differences are always left minus right."""
    out = {"OFDM-receiver-notebook.pdf": render(records)}
    points = []
    contrasts = []
    for seed, sweep in records.items():
        raw = {}
        for setting, rows in sweep.items():
            stem = f"{setting.experiment}_{setting.db}_{setting.percent}_{setting.receiver}"
            raw[stem] = rows
            point = {
                "seed": seed,
                "setting": stem,
                "experiment": setting.experiment,
                "snr_db": setting.db,
                "input_offset_percent": setting.percent,
                "receiver": setting.receiver,
                "packets": len(rows),
                **lab.summary(rows),
            }
            points.append(point)
        packet_file = BytesIO()
        np.savez_compressed(packet_file, **raw)
        out[f"OFDM-packets-{seed}.npz"] = packet_file.getvalue()

        def compare(left: str, right: str) -> None:
            a, b = raw[left], raw[right]
            contrasts.append(
                {
                    "seed": seed,
                    "left": left,
                    "right": right,
                    "evm_delta_pp": lab.summary(a)["evm_percent"] - lab.summary(b)["evm_percent"],
                    **lab.paired(a, b),
                }
            )

        for db in lab.SNR:
            compare(f"sync_{db}_15_coarse", f"sync_{db}_15_fine")
            for pct in lab.OFFSETS:
                compare(f"fixed_{db}_{pct}_pilot", f"fixed_{db}_{pct}_known")
                if pct:
                    compare(f"fixed_{db}_{pct}_known", f"fixed_{db}_0_known")
    out["OFDM-measurements.csv"] = _table(points)
    out["OFDM-contrasts.csv"] = _table(contrasts)
    out["OFDM-residuals.csv"] = _table(
        [
            {"seed": seed, "snr_db": k.db, "receiver": k.receiver, **lab.residuals(rows)}
            for seed, sweep in records.items()
            for k, rows in sweep.items()
            if k.experiment == "sync"
        ]
    )
    return out


def documents() -> dict[str, bytes]:
    records = {}
    bands = []
    scores = []
    pairs = []
    limit = None
    for seed, draws in zip(lab.SEEDS, (67831, 94441), strict=True):
        features = []
        records[seed] = lab.simulate(seed, observed=features)
        observed = np.concatenate(features)
        if limit is None:
            limit = selection.cutoff(observed)
        rows, summary, packets = selection.audit(seed, records[seed], observed, limit, draws)
        bands.extend(rows)
        scores.append(summary)
        pairs.extend(packets)
    return {
        **export(records),
        "OFDM-paired-audit.pdf": selection.report(bands, scores),
        "OFDM-bands.csv": _table(bands),
        "OFDM-selection.csv": _table(scores),
        "OFDM-paired.csv": _table(pairs),
    }
