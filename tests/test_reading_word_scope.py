"""Original controlled Word fixtures for paragraph style, authority and title boundaries."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest
from test_office_parsing import archive, docx_parts, relationship
from test_reading_submissions import ask, paper

from citeweave.blobs import LocalBlobStore
from citeweave.briefing import word_scope
from citeweave.briefing.contract import ProposalHeading, ReadPoint
from citeweave.briefing.submissions import build_submissions
from citeweave.office_parsing import W

HEADING = '<w:style w:type="paragraph" w:styleId="47"><w:name w:val="Local custom"/><w:pPr><w:outlineLvl w:val="2"/></w:pPr></w:style>'
INHERITED = '<w:style w:type="paragraph" w:styleId="child"><w:basedOn w:val="47"/></w:style>'
STYLE = '<w:pStyle w:val="47"/>'
DIRECT = '<w:outlineLvl w:val="1"/>'
LEAD = "Proposal: Keep the sample shaded during transport."


def styled_docx(rows, styles=HEADING + INHERITED):
    body = "".join(f"<w:p><w:pPr>{p}</w:pPr><w:r><w:t>{s}</w:t></w:r></w:p>" for s, p in rows)
    parts = docx_parts(body)
    parts["word/_rels/document.xml.rels"] = relationship("styles.xml", "styles")
    parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
        "</Types>",
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>',
    )
    parts["word/styles.xml"] = f'<w:styles xmlns:w="{W}">{styles}</w:styles>'
    return archive(parts)


def controlled(
    monkeypatch,
    tmp_path,
    *,
    props=STYLE,
    styles=HEADING + INHERITED,
    middle=(),
    tail=(),
    title="How to handle GX7",
):
    rows = [("Source: Arbor", ""), ("Title: Soil trials", ""), (title, props), *middle, (LEAD, ""), *tail]
    raw = styled_docx(rows, styles)
    stub = paper(*(t for t, _ in rows[2:]), author="Arbor")
    blob = LocalBlobStore(tmp_path)
    key = sha256(raw).hexdigest()
    p = blob.path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    monkeypatch.setattr(word_scope, "settings", lambda: SimpleNamespace(blob_root=tmp_path))
    return replace(
        stub,
        source=stub.source.model_copy(update={"source_sha256": key, "format": "DOCX"}),
        units=tuple(
            replace(u, block_id=f"word/document.xml:/document/body/p[{u.pos + 1}]") for u in stub.units
        ),
    )


def compare(first, question="各方对 GX7 分别有什么建议？"):
    second = paper("Proposal: Evaluate GX7 at a fixed temperature.", author="Local Society")
    docs = first, second
    baseline = ask(docs, question)
    assert baseline and not baseline.plan.documents[0].points
    new = build_submissions(docs, baseline.focus, headings=True)
    assert new and new.documents[1] == baseline.plan.documents[1]
    assert all(new.wanted[key] == v for key, v in baseline.plan.wanted.items())
    return new.documents[0]


@pytest.mark.parametrize(
    ("props", "level"), [(STYLE, 3), ('<w:pStyle w:val="child"/>', 3), (STYLE + DIRECT, 2), (DIRECT, 2)]
)
def test_structural_scope_holds_without_moving_existing_labels(monkeypatch, tmp_path, props, level):
    a = controlled(
        monkeypatch, tmp_path, props=props, middle=[("Observation: Different transport times.", "")]
    )
    side = compare(a)
    (point,) = side.points
    assert side.source.matched == 0 and point.category == "proposal"
    assert point.quotation == point.labels[1:] and point.proposal_heading.label == point.labels[0]
    assert point.proposal_heading.level == level


@pytest.mark.parametrize(
    "delta",
    [
        {"styles": ""},
        {"styles": HEADING + HEADING},
        {"styles": HEADING.replace('type="paragraph"', 'type="table"')},
        {"styles": INHERITED.replace("child", "47")},
        {"props": STYLE + '<w:outlineLvl w:val="9"/>'},
        {"props": STYLE + "<w:pPrChange/>"},
        {"props": STYLE + STYLE},
        {"props": DIRECT + DIRECT},
        {"title": "How to handle GX70"},
        {"middle": [("Other samples", STYLE)]},
        {"middle": [("Other samples", DIRECT)]},
        {"middle": [("", '<w:pStyle w:val="unknown"/>')]},
        {"middle": [("", STYLE)]},
        {"middle": [("Other samples", "<w:sectPr/>")]},
        {"tail": [("Proposal: Reduce time in transit.", "")]},
        {"tail": [(LEAD, "")]},
    ],
)
def test_no_guessing_from_ids_old_headings_or_multiple_recommendations(monkeypatch, tmp_path, delta):
    assert not compare(controlled(monkeypatch, tmp_path, **delta)).points


def test_no_section_fill_for_separate_conditions_or_unavailable_source(monkeypatch, tmp_path):
    first = controlled(monkeypatch, tmp_path, title="GX7 evaluation")
    assert not compare(first, "各方对 GX7 评估分别有什么建议？").points
    hidden = replace(
        first,
        units=tuple(replace(x, eligible=False, boundary=True) if x.pos == 2 else x for x in first.units),
    )
    assert not compare(hidden).points
    wrong = replace(
        first,
        units=tuple(
            replace(x, block_id="word/footer.xml:/document/body/p[3]") if x.pos == 2 else x
            for x in first.units
        ),
    )
    assert not compare(wrong).points
    LocalBlobStore(tmp_path).path(first.source.source_sha256).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="blob_integrity_mismatch"):
        compare(first)


def test_cannot_substitute_an_issuer_or_body_for_the_heading():
    h = ProposalHeading(level=2, label="E1", styles_sha256="b" * 64)
    with pytest.raises(ValueError, match="reading_proposal_heading"):
        ReadPoint(category="proposal", labels=("E2", "E1"), summary="Test", proposal_heading=h)
    point = ReadPoint(category="proposal", labels=("E2",), summary="Test")
    assert "proposal_heading" not in point.model_dump(mode="json")


def outlined(doc, tmp_path):
    from citeweave.briefing.numbering import word_body
    from citeweave.office_parsing import OfficeLimits, Package

    data = LocalBlobStore(tmp_path).get(doc.source.source_sha256)
    pkg = Package(data, OfficeLimits())
    try:
        hashes = dict(pkg.part_hashes)
    finally:
        pkg.archive.close()
    views = []
    word_body(data, hashes, outlines=views)
    assert len(views) == 1
    return replace(doc, word_outline=views[0])


def test_bound_levels_never_replace_blob_or_unit_checks(monkeypatch, tmp_path):
    original = controlled(monkeypatch, tmp_path)
    before = compare(original)
    doc = outlined(original, tmp_path)
    assert doc.word_outline.levels == "0030"

    def repeated(*_):
        raise AssertionError("package opened twice")

    monkeypatch.setattr(word_scope, "Package", repeated)
    assert compare(doc) == before
    hidden = replace(doc, units=tuple(replace(u, eligible=False) if u.pos == 2 else u for u in doc.units))
    assert not compare(hidden).points
    swapped = doc.word_outline.model_copy(update={"source_sha256": "f" * 64})
    with pytest.raises(ValueError, match="reading_outline_changed"):
        compare(replace(doc, word_outline=swapped))
    LocalBlobStore(tmp_path).path(doc.source.source_sha256).write_bytes(b"corrupt original")
    with pytest.raises(ValueError, match="blob_integrity_mismatch"):
        compare(doc)


@pytest.mark.parametrize("event", ["|", "?", "2", "0"])
def test_recorded_levels_distinguish_barriers_and_count_actual_paragraphs(monkeypatch, tmp_path, event):
    raw = controlled(
        monkeypatch, tmp_path, middle=[] if event == "|" else [("Observation: Sample dries.", "")]
    )
    doc = outlined(raw, tmp_path)
    levels = doc.word_outline.model_copy(update={"levels": "003" + event + "0"})
    assert bool(compare(replace(doc, word_outline=levels)).points) == (event == "0")


def test_inherited_outline_uses_the_same_typed_xml_on_both_paths(monkeypatch, tmp_path):
    first = controlled(monkeypatch, tmp_path, props='<w:pStyle w:val="child"/>')
    second = controlled(monkeypatch, tmp_path, middle=[("Other samples", STYLE)])
    for doc in (first, second):
        assert compare(outlined(doc, tmp_path)) == compare(doc)
