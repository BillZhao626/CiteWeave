"""Location hints do not manufacture continuity. Conditions use verified source rows."""

import json
from hashlib import sha256
from types import SimpleNamespace as Box
from typing import NamedTuple
from uuid import UUID, uuid4

import pytest

from citeweave.passage_interior import interiors
from citeweave.physical_context import excerpt_text, line_links


def evidence(order=(2, 7, 3)):
    version = uuid4()
    rows = []
    citations = []
    spans = []
    for n, line in enumerate(order, 1):
        i = uuid4()
        label = f"E{n}"
        text = "After a failure," if line == 2 else "wait." if line == 3 else "skip the result."
        rows.append(dict(label=label, text=text, source="S1"))
        digest = sha256(text.encode()).hexdigest()
        proof = Box(
            id=i,
            scope=Scope(version),
            quote=text,
            quote_sha256=digest,
            canonical_text_sha256=digest,
            block_id=f"page-4-line-{line}-part-0",
            boxes=[Box(page_index=4, top=2 * line, bottom=2 * line + 1)],
            source_sha256="a" * 64,
            start_offset=0,
            end_offset=len(text),
            locator_kind="pdf_bbox",
            normalizer_revision="pdfplumber-structural-glyph-v2",
        )
        citations.append(Box(evidence_id=i, document_version_id=version, label=label, span=proof))
        spans.append(Box(label=label, evidence_id=str(i), version_id=str(version)))
    return Box(pack=Box(spans=spans, prompt_json=json.dumps(dict(evidence=rows))), citations=citations[::-1])


def entry(order=(*range(6, 16), *range(4), 5)):
    x = evidence(order)
    x.pack.prompt_json = json.dumps(
        dict(
            **json.loads(x.pack.prompt_json),
            sources=[dict(source="S1", version=str(x.citations[0].document_version_id))],
            source_gaps=[],
        ),
        separators=(",", ":"),
    )
    return x


def test_pdf_excerpt_groups_are_lossless_even_when_rank_order_is_inverted():
    x = entry()
    original = x.pack.prompt_json
    projected = excerpt_text(x)
    assert x.pack.prompt_json == original and len(projected.encode()) < len(original.encode())
    groups = json.loads(projected)["evidence"]
    assert [(g["page"], g["from_line"], len(g["lines"])) for g in groups] == [(5, 1, 4), (5, 6, 11)]
    assert groups[1]["lines"][0][0] == "E15"
    assert {k: s for g in groups for k, s in g["lines"]} == {
        r["label"]: r["text"] for r in json.loads(original)["evidence"]
    }
    assert sum(len(g["lines"]) for g in groups) == len(x.citations)


@pytest.mark.parametrize(
    "change", ["overlap", "different_source", "partial", "duplicate", "unverified", "tiny", "whole"]
)
def test_pdf_excerpt_no_guesses(change):
    x = entry()
    s = x.citations[0].span
    if change == "overlap":
        s.boxes[0].bottom = 15
    if change == "different_source":
        s.source_sha256 = "1" * 64
    if change == "partial":
        s.start_offset = 1
    if change == "duplicate":
        x = entry((0, 0, *range(2, 16)))
    if change == "unverified":
        s.canonical_text_sha256 = "0" * 64
    if change == "tiny":
        x = entry((1, 5))
    if change == "whole":
        x = entry(range(16))
    assert excerpt_text(x) == x.pack.prompt_json


def test_pdf_excerpt_rejects_displaced_labels():
    x = entry()
    x.pack.spans[3].label = "E8"
    with pytest.raises(ValueError):
        excerpt_text(x)


def test_link_records_only_within_one_physical_run():
    from citeweave.physical_context import example_starts

    lines = [["E8", "Program: sum"], ["E12", "input: [1]"], ["E3", "output: 1"]]
    assert list(example_starts(lines)) == [["E8", "E12", "E3"]]
    assert not list(example_starts(lines[1:]))
    assert not list(example_starts([lines[0], lines[2], lines[1]]))
    assert not list(example_starts([lines[0], ["E9", "input:"], lines[2]]))
    x = entry()
    assert excerpt_text(x, examples=True) == x.pack.prompt_json


class Scope(NamedTuple):
    revision_id: UUID


def test_present_displaced_continuation_is_located_without_reordering():
    x = evidence()
    old = x.pack.prompt_json
    assert line_links(x)["physical_next_line"] == [["E1", "E3"]]
    assert x.pack.prompt_json == old
    assert line_links(evidence((3, 7, 2)))["physical_next_line"] == [["E3", "E1"]]


@pytest.mark.parametrize("order", [(2, 3, 4), (2, 7), (0, 1, 3), (2, 3, 3), (2, 4, 7), ()])
def test_no_join_by_label(order):
    assert line_links(evidence(order)) is None


@pytest.mark.parametrize(
    "field", ["label", "id", "scope", "content", "quote", "version", "span", "duplicate", "count"]
)
def test_identity_mismatch(field):
    x = evidence()
    c = x.citations[0]
    if field == "label":
        c.label = "E1"
    if field == "id":
        c.evidence_id = uuid4()
    if field == "scope":
        c.span.scope = Scope(uuid4())
    if field == "content":
        c.span.quote = "do something else"
    if field == "quote":
        c.span.quote_sha256 = "0" * 64
    if field == "version":
        x.pack.spans[-1].version_id = str(uuid4())
    if field == "span":
        x.pack.spans[-1].evidence_id = str(uuid4())
    if field == "duplicate":
        x.citations[1] = x.citations[0]
    if field == "count":
        x.pack.spans.pop()
    with pytest.raises(ValueError):
        line_links(x)


@pytest.mark.parametrize(
    "change", ["page", "source", "part", "offset", "unknown", "other", "empty", "overlap", "digest"]
)
def test_unsafe_location(change):
    x = evidence()
    p = x.citations[0].span
    if change == "page":
        p.boxes[0].page_index = 6
    if change == "source":
        p.source_sha256 = "b" * 64
    if change == "part":
        p.block_id = "page-4-line-3-part-1"
    if change == "offset":
        p.start_offset = 1
    if change == "unknown":
        p.normalizer_revision = "plain"
    if change == "other":
        p.locator_kind = "html"
    if change == "empty":
        p.boxes = []
    if change == "overlap":
        p.boxes[0].top = 4.9
    if change == "digest":
        p.canonical_text_sha256 = "0" * 64
    assert line_links(x) is None


@pytest.mark.parametrize(
    "change",
    [
        "ok",
        "split",
        "other",
        "boundary",
        "code",
        "covered",
        "two",
        "irrelevant",
        "gap",
        "rank",
        "partial",
        "heading",
        "not_exception",
        "tail",
    ],
)
def test_ranked_interior(change):
    ids = ["a", "b", "c", "d"]
    rows = [
        "When the backup process stops",
        "with a failure other than a timeout,",
        "record the cause.",
        "No additional jobs can then be added.",
    ]
    atoms = {
        k: Box(
            text=t,
            version_id=1,
            evidence=dict(
                block_id=f"page-1-line-{i}-part-0", boxes=[dict(top=i * 2, bottom=2 * i + 1, page_index=1)]
            ),
        )
        for i, (k, t) in enumerate(zip(ids, rows, strict=True))
    }
    query = "Does the failure handling rule exclude a timeout and can jobs be added?"
    region = dict(ids=ids, owner="anchor", rank={"b": 1}, selected=set(ids))
    regions = {"page": region}
    prior = {"b"}
    if change == "split":
        atoms["b"].evidence["block_id"] = "page-1-line-1-part-1"
    if change == "other":
        atoms["a"].version_id = 2
    if change == "boundary":
        atoms["c"].evidence["boxes"][0]["page_index"] = 3
    if change == "code":
        region["code_only"] = True
    if change == "covered":
        prior.add("c")
    if change == "two":
        regions["second"] = region.copy()
    if change == "irrelevant":
        query = "When is the next timeout?"
    if change == "gap":
        region["selected"].remove("a")
    if change == "rank":
        region["rank"].clear()
    if change == "partial":
        atoms["c"].text = "record the"
    if change == "heading":
        atoms["a"].text = "Failure reporting"
    if change == "not_exception":
        atoms["b"].text = "after a failure involving a timeout,"
    if change == "tail":
        atoms["d"].text = "Some other rule about jobs then applies."
    parts = [p["ids"] for p in interiors(regions, atoms, prior, query)]
    assert parts == ([ids] if change == "ok" else [ids[:3]] if change == "tail" else [])
