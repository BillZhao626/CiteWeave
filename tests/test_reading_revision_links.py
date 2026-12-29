"""Synthetic, version-scoped registers. No inferred ordering, title matching or external AI."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from test_reading_tables import source

from citeweave.briefing import revisions
from citeweave.briefing.contract import Reading, ReadRequest, Reference, RevisionColumns
from citeweave.briefing.grids import check_grid

HEAD = ["Number", "Replaces", "Replaced by", "Stage", "Title"]
MAP = RevisionColumns(frame="b" * 64, kind="replacement", previous=2, following=3, status=4)
ROWS = [
    ["Z-20", "X-4", None, "published", "New heading"],
    ["U-3", None, None, "pending", "Same heading"],
    ["X-4", "U-9", "Z-20", "archived", "Unrelated title"],
    ["U-9", None, "X-4", "archived", "Same heading"],
]


def document(rows=None):
    return source([HEAD, *(ROWS if rows is None else rows)])


def read(doc, q="之前是哪份取代了 U-9？", columns=MAP):
    tid = uuid4()
    req = ReadRequest(version_ids=(doc.source.version_id,), question=q, revision_columns=columns)
    focus, plan, proof = revisions.trace(doc, req, tid)
    refs = tuple(
        Reference(
            label=label,
            version_id=vid,
            ordinal=pos,
            block_id=doc.units[pos].block_id,
            section="",
            location=doc.units[pos].location,
            evidence_ids=(uuid4(),),
            text_sha256=sha256(doc.units[pos].text.encode()).hexdigest(),
            cell=doc.units[pos].cell,
        )
        for (vid, pos), label in plan.wanted.items()
    )
    r = Reading(
        id=tid,
        thread_id=tid,
        kb_id=uuid4(),
        created_at=datetime.now(UTC),
        request=req,
        focus=focus,
        title=plan.title,
        guidance=plan.guidance,
        claims=(),
        documents=plan.documents,
        references=refs,
        suggestions=plan.suggestions,
        revision_proof=proof,
    )
    check_grid(doc, plan.documents[0].grid, refs)
    revisions.verify(r, doc)
    return r


def test_identity_is_literal_and_links_override_titles_and_physical_sort():
    d = document()
    fields = revisions.available(d)
    assert fields[0].frame == MAP.frame and [f.name for f in fields[0].fields] == HEAD
    r = read(d)
    assert "U-9 → X-4 → Z-20" in r.guidance
    assert "published" in r.guidance and "正文" in r.guidance
    order = {v.label: v.location.split()[-1] for v in r.references}
    proof = r.revision_proof
    assert order[proof.selected] == "A5"
    assert [(order[x.earlier], order[x.later], order[x.forward], order[x.backward]) for x in proof.steps] == [
        ("A5", "A4", "C5", "B4"),
        ("A4", "A2", "C4", "B2"),
    ]
    assert not any(k.endswith("3") for k in order.values())
    assert Reading.model_validate_json(r.model_dump_json()) == r
    blank = read(d, "U-3 后来如何？")
    assert not blank.revision_proof.steps and "未查到" in blank.guidance and "pending" in blank.guidance
    assert "published" not in blank.guidance and "U-9" not in blank.guidance


def test_merge_and_branch_return_only_explicit_edges_and_keep_verbatim_status():
    d = document(
        [
            ["R5", "R1, R2", "R8; R9", "0"],
            ["R2", None, "R5"],
            ["R1", None, "R5"],
            ["R8", "R5", None, "approved"],
            ["R9", "R5", None, "not yet approved"],
            ["R10", None, "missing"],
        ]
    )
    r = read(d, "R1 后面呢")
    assert "分支" in r.guidance and "approved" not in r.guidance
    txt = {v.label: d.units[v.ordinal].text for v in r.references}
    assert "0" in txt.values() and "not yet approved" in txt.values()
    assert {(txt[s.earlier], txt[s.later]) for s in r.revision_proof.steps} == {
        ("R1", "R5"),
        ("R2", "R5"),
        ("R5", "R8"),
        ("R5", "R9"),
    }


@pytest.mark.parametrize(
    "question", ["XXU-9", "U-90", "U-9A", "U-9/01", "u-9", "U-9 或 U-3", "U-9 换成 U-100", "这份"]
)
def test_no_substring_or_unclear_key(question):
    with pytest.raises(HTTPException, match="reading_revision_one_key"):
        read(document(), question)


@pytest.mark.parametrize(
    ("rows", "why"),
    [
        ([["U-9", None, "X!"]], "incomplete"),
        ([["U-9", "X", None], ["X"]], "incomplete"),
        ([["U-9"], ["X", "U-9"]], "incomplete"),
        ([["U-9"], ["U-9"]], "frame"),
        ([["U-9", "U-9", "U-9"]], "cycle"),
        ([["U-9", "X", "X"], ["X", "U-9", "U-9"]], "cycle"),
        ([["U-9", None, "X"], ["X", "U-9", None], ["Y", None, "U-9"]], "incomplete"),
    ],
)
def test_missing_or_contradictory_relation_fails_closed(rows, why):
    with pytest.raises(HTTPException, match="reading_revision_" + why):
        read(document(rows))


def test_unmatched_ids_are_visible_leads_never_authoritative_links_or_bridges():
    d = document([["U-9", None, "X"], ["U-8", None, "X"]])
    r = read(d)
    assert not r.revision_proof.steps and "作为线索" in r.guidance and "U-8" not in r.guidance
    (missing,) = r.revision_proof.unverified
    assert next(v for v in r.references if v.label == missing).location.endswith("C2")
    branched = read(document([["U-9", "M0", "N1"], ["N1", "U-9", "N2"]]))
    assert len(branched.revision_proof.steps) == 1 and len(branched.revision_proof.unverified) == 2
    assert "M0" in branched.guidance and "N2" in branched.guidance


def test_no_legacy_fingerprint_drift_no_implied_merge_or_key_role():
    d = document()
    req = ReadRequest(version_ids=(d.source.version_id,), question="U-9")
    assert "revision_columns" not in req.model_dump(mode="json")
    for extra in (
        {"version_ids": (d.source.version_id, uuid4())},
        {"passage_mode": "related"},
        {"thread_id": uuid4(), "expected_head": uuid4(), "reply_to": uuid4()},
    ):
        with pytest.raises(ValidationError):
            ReadRequest.model_validate({**req.model_dump(), **extra, "revision_columns": MAP})
    for col in (True, 3, 4, 0, 16385, 2.5):
        with pytest.raises(ValidationError):
            RevisionColumns.model_validate({**MAP.model_dump(), "previous": col})
    with pytest.raises(HTTPException, match="revision_columns"):
        read(d, columns=MAP.model_copy(update={"previous": 1}))
    with pytest.raises(HTTPException, match="revision_frame"):
        read(d, columns=MAP.model_copy(update={"frame": "a" * 64}))
    with pytest.raises(HTTPException, match="revision_scope"):
        revisions.trace(document(), req.model_copy(update={"revision_columns": MAP}), uuid4())


def test_no_silent_truncation_and_preserve_pointer_columns():
    def make(n):
        return source(
            [["Number", *[f"text{i}" for i in range(12)], "Before", "After"]]
            + [
                [f"P{i}", *[None] * 12, f"P{i - 1}" if i else None, f"P{i + 1}" if i + 1 < n else None]
                for i in range(n)
            ]
        )

    cols = RevisionColumns(frame="b" * 64, kind="revision", previous=14, following=15)
    r = read(make(20), "P0", cols)
    assert len(r.revision_proof.steps) == 19 and len(r.documents[0].grid.headers) == 10
    with pytest.raises(HTTPException, match="revision_capacity"):
        read(make(21), "P0", cols)


def test_reopen_recomputes_links_and_status_even_with_physically_correct_refs():
    d = document()
    r = read(d)
    proof = r.revision_proof
    for changed in (
        {"guidance": "adopted"},
        {"revision_proof": proof.model_copy(update={"steps": proof.steps[:1]})},
        {"title": "adopted"},
        {"revision_proof": proof.model_copy(update={"selected": proof.steps[0].later})},
    ):
        with pytest.raises(HTTPException, match="revision_changed"):
            revisions.verify(r.model_copy(update=changed), d)
    with pytest.raises(ValidationError, match="revision_missing"):
        Reading.model_validate({**r.model_dump(), "revision_proof": None})
