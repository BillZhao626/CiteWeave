"""Independent theory checks and readable originals for a fixed public simulation."""

from io import BytesIO
from math import pi, sin, sqrt
from statistics import NormalDist
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

import pytest
from pypdf import PdfReader

from scripts import link_experiment as link
from scripts import reader_walkthrough as walk


@pytest.fixture(scope="module")
def samples():
    return link.trials()


def test_link_confidence_and_theory(samples):
    assert [x.db for x in samples] == list(range(0, 13, 2))
    assert link._BITS == 100_000 and link._SEED == 7123
    assert (1 - link._upper()) ** link._BITS == pytest.approx(0.05, abs=1e-12)
    for row in samples:
        snr = 10 ** (row.db / 10)
        # Independent calculation: integrate the conditional Gaussian tail
        # over exponential channel power, using the angular representation.
        parts = 128
        powers = [sin((i + 0.5) * pi / (2 * parts)) ** 2 for i in range(parts)]
        p = sum(s / (s + snr) for s in powers) / (2 * parts)
        assert row.theory == pytest.approx((NormalDist().cdf(-sqrt(2 * snr)), p), abs=1e-14)
        n = link._BITS
        for count, prob in zip((row.awgn, row.fading), row.theory, strict=True):
            assert abs(count - prob * n) <= max(5 * sqrt(n * prob * (1 - prob)), 3)
    # No observed errors does not imply zero probability.
    assert any(x.awgn == 0 and x.theory[0] > 0 for x in samples)


def test_link_documents_are_bound_to_the_same_trials(samples, tmp_path):
    expected = {"BPSK-link.pdf": link._report(samples), "BPSK-误码记录.docx": link._record(samples)}
    out = tmp_path / "experiment"
    walk.write(out, link=True)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == expected
    with pytest.raises(ValueError, match="single"):
        walk.write(tmp_path / "unused", link=True, study=True)
    pdf = PdfReader(BytesIO(expected["BPSK-link.pdf"]))
    first, second = (p.extract_text() for p in pdf.pages)
    assert "Zero observations are omitted" in first
    assert "one-sided 95%" in second
    assert not pdf.is_encrypted and "/OpenAction" not in pdf.trailer["/Root"]
    with ZipFile(BytesIO(expected["BPSK-误码记录.docx"])) as archive:
        body = fromstring(archive.read("word/document.xml")).find("{*}body")
    text = "".join(body.itertext())
    assert "本机仿真" in text and "95%" in text and "不能据此保证" in text
    tables = [
        [["".join(cell.itertext()) for cell in row.findall("{*}tc")] for row in t.findall("{*}tr")]
        for t in body.findall("{*}tbl")
    ]
    rates, counts = tables
    for table in tables:
        assert table[0] == ["Eb/N0 (dB)", "AWGN", "Rayleigh"]
    for obs, rate, raw in zip(samples, rates[1:], counts[1:], strict=True):
        assert raw == [str(obs.db), str(obs.awgn), str(obs.fading)]
        assert rate[0] == raw[0]
        for measured, count in zip(rate[1:], raw[1:], strict=True):
            assert float(measured) == int(count) / link._BITS
            assert measured in second
            if obs.db == 6:
                assert measured in first and measured in text
