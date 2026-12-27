"""A section opener is a navigation aid, not an inferred topical claim."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest
from test_reading_submissions import ask, paper
from test_reading_word_scope import LEAD, STYLE, controlled

from citeweave.blobs import LocalBlobStore
from citeweave.briefing import word_scope
from citeweave.briefing.submissions import build_submissions, opening_proposal, proposal_claims

EXTRA = "Proposal: Record the colour of the containers."
DIRECT = "Proposal: Use GX7 only in a closed compartment."


def scoped(first, question="各方对 GX7 分别有什么建议？"):
    other = paper("Proposal: Evaluate GX7 at room temperature.", author="Sea Group")
    docs = first, other
    before = ask(docs, question)
    assert before
    old = build_submissions(docs, before.focus, headings=True)
    after = build_submissions(docs, before.focus, headings=True, openings=True)
    assert after.documents[1] == old.documents[1]
    assert all(after.wanted[key] == v for key, v in old.wanted.items())
    return before.focus, old, after


def test_exact_opener_is_optional_and_keeps_direct_proof(monkeypatch, tmp_path):
    a = controlled(monkeypatch, tmp_path, title="GX7", tail=[(DIRECT, "")])
    focus, old, new = scoped(a)
    left, right = old.documents[0], new.documents[0]
    assert right.source == left.source and left.source.matched == 1
    assert left.points == right.points[:1]
    direct, opener = right.points
    assert not direct.proposal_heading
    assert opener.proposal_heading.is_opening and opener.quotation == (opener.labels[-1],)
    labels = {label: a.units[k].text for (v, k), label in new.wanted.items() if v == a.source.version_id}
    assert labels[opener.labels[0]] == "GX7" and labels[opener.quotation[0]] == LEAD
    assert labels[direct.quotation[0]] == DIRECT
    claims = proposal_claims(
        SimpleNamespace(documents=new.documents, focus=focus, revision="document-brief-1")
    )
    assert [c.quotes for c in claims[:2]] == [direct.quotation, opener.quotation]
    assert "首条原文" in claims[1].text and "上下文" in new.guidance


def test_second_statement_is_not_promoted_from_proximity(monkeypatch, tmp_path):
    a = controlled(monkeypatch, tmp_path, title="GX7", tail=[(EXTRA, "")])
    _, old, new = scoped(a)
    assert not old.documents[0].points
    assert len(new.documents[0].points) == 1
    assert new.documents[0].source.matched == 0
    assert new.documents[0].points[0].proposal_heading.is_opening
    assert (a.source.version_id, 4) not in new.wanted


def test_keep_unique_legacy_heading_and_never_widen_multiple_facets(monkeypatch, tmp_path):
    a = controlled(monkeypatch, tmp_path, title="GX7")
    _, old, new = scoped(a)
    assert old == new and not old.documents[0].points[0].proposal_heading.is_opening
    b = controlled(monkeypatch, tmp_path, title="GX7", tail=[(EXTRA, "")])
    other = paper("Proposal: Evaluate GX7 at room temperature.", author="Sea Group")
    result = ask((b, other), "各方对 GX7 评估分别有什么建议？")
    assert result and len(result.focus.facets) == 2
    plan = build_submissions((b, other), result.focus, headings=True, openings=True)
    assert not plan.documents[0].points


@pytest.mark.parametrize(
    "opts",
    [
        {"middle": [("Observation: More details later.", "")]},
        {"middle": [("Other topic", STYLE)]},
        {"tail": [("GX7", STYLE)]},
        {"tail": [(LEAD, "")]},
        {"props": ""},
        {"title": "GX70"},
        {"title": "How to handle GX7"},
    ],
)
def test_no_unverified_openers(monkeypatch, tmp_path, opts):
    d = controlled(monkeypatch, tmp_path, **{"title": "GX7", **opts})
    assert opening_proposal(d, "GX7") is None


def test_never_jump_over_unrepresented_table_or_unknown_child(monkeypatch, tmp_path):
    import io
    import zipfile

    from test_office_parsing import archive
    from test_reading_word_scope import styled_docx

    a = controlled(monkeypatch, tmp_path, title="GX7", tail=[(EXTRA, "")])
    plain = styled_docx([(u.text, STYLE if u.pos == 2 else "") for u in a.units])
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        parts = {k: z.read(k).decode() for k in z.namelist()}
    doc = parts["word/document.xml"]
    i = doc.rindex("<w:p>", 0, doc.index(LEAD))
    for separator in ("<w:tbl/>", "<w:altChunk/>", "<w:p/>", "<w:p><w:r><w:t>Unrelated</w:t></w:r></w:p>"):
        raw = archive({**parts, "word/document.xml": doc[:i] + separator + doc[i:]})
        digest = sha256(raw).hexdigest()
        path = LocalBlobStore(tmp_path).path(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        changed = replace(a, source=a.source.model_copy(update={"source_sha256": digest}))
        assert opening_proposal(changed, "GX7") is None


def test_cached_level_mismatch_cannot_add_a_claim(monkeypatch, tmp_path):
    a = controlled(monkeypatch, tmp_path, title="GX7", tail=[(EXTRA, "")])
    fake = word_scope.WordOutline(
        source_sha256=a.source.source_sha256,
        styles_sha256="a" * 64,
        main_part="word/document.xml",
        levels="00300",
    )
    with pytest.raises(ValueError, match="reading_outline_changed"):
        opening_proposal(replace(a, word_outline=fake), "GX7")
