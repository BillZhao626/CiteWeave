"""PDF layout occurrence only; never declares semantic support or changes offsets."""

import io
import runpy
from pathlib import Path

import pdfplumber
import pytest
from reportlab.pdfgen.canvas import Canvas

check = runpy.run_path(str(Path(__file__).parents[1] / "scripts/evaluation_dataset_verify.py"))[
    "isolated_superscript_match"
]


@pytest.mark.parametrize(
    ("superscript", "marker", "quote", "accepted"),
    [
        (True, "2", "cloud infrastructure. The applications", True),
        (False, "2", "cloud infrastructure. The applications", False),
        (True, "", "cloud infrastructure. The applications", False),
        (True, "3", "cloud infrastructure. The applications", False),
        (True, "2", "cloud infrastructure. Different claim", False),
    ],
)
def test_only_registered_isolated_superscript_can_match(superscript, marker, quote, accepted):
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    text = canvas.beginText(72, 700)
    text.setFont("Helvetica", 12)
    text.textOut("cloud infrastructure")
    if superscript:
        text.setFont("Helvetica", 7)
        text.setRise(6)
    text.textOut("2")
    text.setFont("Helvetica", 12)
    text.setRise(0)
    text.textOut(". The applications")
    canvas.drawText(text)
    canvas.save()
    with pdfplumber.open(buffer) as pdf:
        result = check(pdf.pages[0], quote, marker)
        assert (result is not None) is accepted
        # The original extracted text still contains the digit after verification.
        assert any(c["text"] == "2" for c in pdf.pages[0].chars)
