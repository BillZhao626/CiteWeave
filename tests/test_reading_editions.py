"""Synthetic edition labels, exact scopes, corrections and count controls."""

from uuid import uuid4

import pytest
from test_reading_desk import doc, reading_plan

from citeweave.briefing.contract import ReadRequest
from citeweave.briefing.focus import pattern, refinements, route


@pytest.mark.parametrize("kind", ["VENDOR_CONTRIBUTION", "UNCLASSIFIED"])
def test_numbered_name_selects_only_the_requested_version(kind):
    source = doc(
        [
            "Source: Acorn",
            "Title: Pitch",
            "Proposal 1: Atlas 1.7.1 requires a plug.",
            "Proposal 2: Atlas 1.7 will work with existing equipment.",
            "Proposal 3: Atlas 12 expects a plug.",
            "Proposal 4: Atlas 2 should use a different case.",
            "Proposal 5: Atlas 1.7 needs a spare part.",
        ],
        kind,
        "Acorn" if kind != "UNCLASSIFIED" else None,
    )
    prior, plan = reading_plan("Atlas 1.7 有什么建议？", (source,))
    assert [i for _, i in plan.wanted] == [3, 6]
    for name, index in (("Atlas 1.7.1", 2), ("Atlas 2", 5), ("Atlas 12", 4), ("Atlas 1.8", None)):
        h, p = reading_plan("那 " + name + " 呢？", (source,), prior)
        assert h.focus.topic == name and h.focus.origin == "explicit"
        assert [i for _, i in p.wanted] == ([] if index is None else [index])


@pytest.mark.parametrize(
    "name", ["Zig-X 7", "Paper v1.7", "Atlas 1.2.3", "ACME 14", "I2C-D 3", "ZX91", "v3.4"]
)
def test_edition_boundary_does_not_match_a_longer_version(name):
    request = ReadRequest(question=f"查看 {name} 的建议", version_ids=(uuid4(),))
    f, issue = route(request, uuid4(), None)
    assert not issue and f.terms == (name,)
    rx = pattern(f.terms)
    assert rx.search(name + ".") and rx.search(name + "。")
    assert not rx.search(name + ".1") and not rx.search(name + "2")
    assert not rx.search("F" + name) and not rx.search(name + "-rc2")


@pytest.mark.parametrize(
    "q,expected",
    [
        ("ABCD 20 MHz", ("ABCD", "20MHz")),
        ("ABCD 5 个工作日", ("ABCD", "5个工作日")),
        ("ABCD 12 次", ("ABCD",)),
        ("ABCD 12 家", ("ABCD",)),
        ("ABCD 5 x 8", ("ABCD",)),
        ("ABCD 12.7 ms", ("ABCD", "12.7ms")),
        ("ABCD 10.2 与 ABCD 10.5", ("ABCD 10.2", "ABCD 10.5")),
    ],
)
def test_quantities_and_multiple_editions_are_not_silently_folded_together(q, expected):
    assert refinements(q) == expected
