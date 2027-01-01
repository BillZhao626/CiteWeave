"""Physical and accounting checks for the synthetic OFDM reading example."""

import csv
from io import BytesIO, StringIO
from math import sin, sqrt
from statistics import NormalDist

import numpy as np
import pytest
from pypdf import PdfReader

from scripts import ofdm_experiment as radio
from scripts import ofdm_notebook as book
from scripts import ofdm_selection as select
from scripts import reader_walkthrough as walk


def test_carriers_and_polarity_are_known_without_payload():
    assert set(radio.DATA) | set(radio.PILOTS) == set(range(-26, 27)) - {0}
    assert len(radio.DATA) == 48
    p = radio.reference_pilots(254)
    assert p[:8, 0].tolist() == [1, 1, 1, 1, -1, -1, -1, 1]
    assert (p[:, :3] == -p[:, 3:]).all()
    assert np.array_equal(p[:127], p[127:])
    assert len(set(tuple(p[i : i + 7, 0]) for i in range(127))) == 127
    assert radio.BITS == 16 * 48 * 4


def test_sign_amplitude_and_phase_for_nontrivial_channel():
    rng = np.random.default_rng(11)
    ref, packet = radio._payload(rng, 2)
    bins = radio._fft(packet)
    assert bins[..., radio.PILOTS] == pytest.approx(np.broadcast_to(radio.reference_pilots(16), (2, 16, 4)))
    phase = np.exp(1j * rng.uniform(-np.pi, np.pi, (2, 16, 1)))
    channel = 2 + 0.4j + radio._noise(rng, (2, 64))
    rx = bins * phase * channel[:, None, :]
    assert radio.pilot_correct(rx, channel) == pytest.approx(ref, abs=1e-12)
    assert not radio._measure(ref, ref, 0)[:, 0].any()
    assert (radio._measure(-ref, ref, 0)[:, 0] == radio.BITS // 2).all()


def test_single_tone_midpoint_removes_rotation_but_leaves_leakage():
    n = np.arange(16 * 80) - 16
    # Restart the tone at each useful window. The oscillator itself never restarts.
    x = np.exp(2j * np.pi * 3 * (n % 80) / 64) / 8
    f = 0.01
    bins = radio._fft(radio.rotate(x[None, :], f))
    rotation = bins[0, 1, 3] / bins[0, 0, 3]
    assert np.angle(rotation, deg=True) == pytest.approx(4.5)
    expected = sin(np.pi * f) / (64 * sin(np.pi * f / 64))
    corrected = radio.common_reference(bins, f)
    assert corrected[0, :, radio.DATA == 3] == pytest.approx(expected, abs=1e-12)
    adjacent = abs(bins[0, 0, [2, 4]]) ** 2
    assert adjacent.sum() / expected**2 == pytest.approx(0.0002002207095, rel=1e-7)


@pytest.mark.parametrize("offset", [-0.15, 0.0, 0.15])
def test_known_timing_both_receivers_recover_noiseless_stream(offset):
    rng = np.random.default_rng(351)
    ref, packet = radio._payload(rng, 1)
    short, long, known = radio._training()
    y = radio.rotate(np.r_[short, long, packet[0]][None, :], offset)
    assert len(short) == 160
    assert len(long) == 160
    assert (abs(short) ** 2).mean() == pytest.approx(52 / 64)
    assert (abs(long[32:]) ** 2).mean() == pytest.approx(52 / 64)
    arms = list(radio._acquire(y[:, :160], y[:, 160:], known))
    assert [a[0] for a in arms] == ["coarse", "fine"]
    for _, estimate, result in arms:
        assert estimate[0] == pytest.approx(offset, abs=1e-12)
        assert result == pytest.approx(ref, abs=1e-12)
    # Hold a deliberately imperfect short-field estimate, no payload information.
    bad = radio.rotate(y[:, :160], 0.05)
    rough, fine = radio._acquire(bad, y[:, 160:], known)
    assert rough[1][0] == pytest.approx(offset + 0.05)
    assert fine[1][0] == pytest.approx(offset)
    assert fine[2] == pytest.approx(ref, abs=1e-12)
    assert np.linalg.norm(rough[2] - ref) > 1


def test_counts_and_paired_unit():
    a = np.array([[2, 4, 5, -0.2], [7, 1, 15, 0.0]])
    b = np.array([[3, 4, 5, -0.1], [5, 1, 15, 0.5]])
    s = radio.summary(a)
    assert s["bits"] == 6144 and s["errors"] == 9
    assert s["ber"] == pytest.approx(9 / 6144)
    assert s["evm_percent"] == 50.0
    assert radio.residuals(a)["above_one_percent"] == 1
    assert radio.residuals(a)["p50_percent"] == 10
    assert radio.paired(a, b)["lower"] is None
    x = radio.paired(np.tile(a, (30, 1)), np.tile(b, (30, 1)))
    assert x["more"] == x["fewer"] == 30
    assert x["difference"] == pytest.approx(1 / 6144)
    assert x["upper"] - x["difference"] == pytest.approx(1.96 * 1.5 / (sqrt(59) * 3072))
    with pytest.raises(ValueError, match="unaligned"):
        radio.paired(a, b[::-1])


def test_ideal_awgn_matches_independent_gray_decision_intervals():
    # Enumerate all 4-PAM decision intervals on one real quadrature.
    db = 12
    sd = sqrt(5 / 10 ** (db / 10))
    expected = 0.0
    for source, bits in zip([-3, -1, 1, 3], (0, 1, 3, 2), strict=True):
        cdf = NormalDist(source, sd).cdf
        last = 0.0
        for edge, label in zip([-2, 0, 2, float("inf")], (0, 1, 3, 2), strict=True):
            prob = cdf(edge)
            expected += (prob - last) * (bits ^ label).bit_count() / 8
            last = prob
    rows = radio.simulate(314, 64)
    assert len(rows) == 30
    assert all(a.shape == (64, 4) for a in rows.values())
    s = radio.summary(rows[radio.Setting("fixed", db, 0, "known")])
    assert abs(s["ber"] - expected) < 6 * sqrt(expected * (1 - expected) / s["bits"])
    assert s["evm_percent"] == pytest.approx(100 * 10 ** (-db / 20), rel=0.025)
    assert np.array_equal(
        rows[radio.Setting("sync", db, 15, "coarse")][:, 2],
        rows[radio.Setting("sync", db, 15, "fine")][:, 2],
    )


def test_same_run_can_be_read_on_paper_and_recalculated(tmp_path, monkeypatch):
    r = {s: radio.simulate(s, 2) for s in radio.SEEDS}
    out = book.export(r)
    pdf = PdfReader(BytesIO(out["OFDM-receiver-notebook.pdf"]))
    pages = [p.extract_text() for p in pdf.pages]
    assert len(pages) == 5 and all(str(s) in pages[3] for s in r)
    assert not pdf.is_encrypted and "/OpenAction" not in pdf.trailer["/Root"]

    def table(name):
        return list(csv.DictReader(StringIO(out["OFDM-" + name + ".csv"].decode())))

    data = table("measurements")
    assert len(data) == 60 and len(table("contrasts")) == 48 and len(table("residuals")) == 12
    for seed in r:
        with np.load(BytesIO(out[f"OFDM-packets-{seed}.npz"]), allow_pickle=False) as raw:
            for item in (i for i in data if i["seed"] == str(seed)):
                vec = raw[item["setting"]]
                assert int(item["bits"]) == radio.BITS * 2
                assert int(item["errors"]) == int(vec[:, 0].sum())
                page = 3 if item["experiment"] == "sync" else radio.SEEDS.index(seed) + 1
                assert f"{int(item['errors']):,}" in pages[page]
                assert f"{float(item['evm_percent']):.3f}" in pages[page]
    monkeypatch.setattr(book, "documents", lambda: out)
    folder = tmp_path / "log"
    walk.write(folder, ofdm=True)
    assert {f.name: f.read_bytes() for f in folder.iterdir()} == out
    with pytest.raises(FileExistsError):
        walk.write(folder, ofdm=True)
    with pytest.raises(ValueError, match="single"):
        walk.write(tmp_path / "unused", link=True, ofdm=True)
    with pytest.raises(ValueError, match="both runs"):
        book.render({radio.SEEDS[0]: r[radio.SEEDS[0]]})


def test_score_is_invariant_to_constant_frequency_but_true_residual_is_not_a_gate():
    short = np.random.default_rng(8).normal(size=(32, 160)).astype(complex)
    a = radio.training_statistics(short)
    b = radio.training_statistics(radio.rotate(short, 0.15))
    assert b[:, 4] == pytest.approx(a[:, 4], abs=1e-12)
    assert np.any(abs(b[:, 1] - a[:, 1]) > 0.01)
    with pytest.raises(ValueError, match="energy"):
        radio.training_statistics(np.zeros_like(short))
    assert select.group_index(np.array([0, -0.0025, 0.005, -0.01, 0.02, 0.0201])).tolist() == [
        0,
        0,
        1,
        2,
        3,
        4,
    ]


def test_packet_audit_retains_originals_and_freezes_the_first_run_cutoff(monkeypatch):
    monkeypatch.setattr(select, "_REPEATS", 100)
    tiny = radio.simulate
    seen = []

    def small(seed, *, observed):
        raw = tiny(seed, 32, observed=observed)
        seen.append(np.concatenate(observed))
        return raw

    monkeypatch.setattr(radio, "simulate", small)
    output = book.documents()

    def parse(name):
        return list(csv.DictReader(StringIO(output[f"OFDM-{name}.csv"].decode())))

    scores, pairs, groups = parse("selection"), parse("paired"), parse("bands")
    assert len(pairs) == 64 and len(scores) == 2 and len(groups) == 10
    threshold = sorted(seen[0][:, 4])[2]
    pages = PdfReader(BytesIO(output["OFDM-paired-audit.pdf"])).pages
    assert len(pages) == 2 and f"{threshold:.16f}" in pages[1].extract_text()
    for j, s in enumerate(scores):
        source = [v for v in pairs if v["seed"] == s["seed"]]
        assert float(s["cutoff"]) == threshold
        assert int(s["selected"]) == sum(seen[j][:, 4] <= threshold)
        assert [(float(x["correlation"]) <= threshold) for x in source] == [
            bool(int(x["selected"])) for x in source
        ]
        assert sum(
            int(x["fine_bit_errors" if int(x["selected"]) else "coarse_bit_errors"]) for x in source
        ) == int(s["gated"])
        assert sum(int(g["net"]) for g in groups if g["seed"] == s["seed"]) == int(s["off"]) - int(s["on"])
        assert sum(int(g["packets"]) for g in groups if g["seed"] == s["seed"]) == 32
        assert float(s["expected"]) == pytest.approx(int(s["selected"]) * (int(s["off"]) - int(s["on"])) / 32)
        for label in ("coarse", "fine"):
            with np.load(BytesIO(output[f"OFDM-packets-{s['seed']}.npz"]), allow_pickle=False) as data:
                assert (
                    data[f"sync_18_15_{label}"].tolist()
                    == tiny(int(s["seed"]), 32)[radio.Setting("sync", 18, 15, label)].tolist()
                )
