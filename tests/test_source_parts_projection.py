"""Physical source roles must survive compression without granting claim support."""

import json
from copy import deepcopy
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture
from test_evidence_selection import Counter, fixture
from test_office_evidence_selection import native_fixture

from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_evidence import validate_evidence
from citeweave.evidence_selection import select_evidence
from citeweave.office_parsing import REVISION
from citeweave.source_parts import PART_IDENTITY_RECEIPT, prompt_source_parts


def test_body_header_and_interleaved_sources_have_exact_inclusive_label_ranges():
    rows = [
        ("E1", "S1", "word/document.xml:/document/body/p[1]", REVISION),
        ("E2", "S1", "word/document.xml:/document/body/p[2]", REVISION),
        ("E3", "S1", "word/header7.xml:/hdr/p[1]", REVISION),
        ("E4", "S2", "word/document.xml:/document/body/p[1]", REVISION),
        ("E5", "S1", "word/document.xml:/document/body/p[3]", REVISION),
    ]
    assert prompt_source_parts(rows) == {
        "source_parts": [
            dict(source="S1", part="word/document.xml", role="BODY", labels=[["E1", "E2"], ["E5", "E5"]]),
            dict(source="S1", part="word/header7.xml", role="HEADER", labels=[["E3", "E3"]]),
            dict(source="S2", part="word/document.xml", role="BODY", labels=[["E4", "E4"]]),
        ]
    }


@pytest.mark.parametrize(
    "locator,label",
    [
        ("missing_part_separator", "E1"),
        ("word/document.xml:relative", "E1"),
        ("word/document.xml:/document/body/p[1]", "E01"),
    ],
)
def test_native_identity_cannot_silently_guess_malformed_locations(locator, label):
    with pytest.raises(ValueError, match="native_prompt_part_identity_invalid"):
        prompt_source_parts([(label, "S1", locator, REVISION)])


def test_pdf_prompt_bytes_and_legacy_native_projection_are_preserved():
    ordered, candidates, children, repo, _ = fixture(sources=1)
    _, old = select_evidence(ordered, deepcopy(candidates), children, repo, Counter())
    _, new = select_evidence(ordered, candidates, children, repo, Counter(), native_source_identity=True)
    assert old.model_dump() == new.model_dump()
    assert prompt_source_parts([("E1", "S1", "pdf:block", "literal-codepoints-v1")]) == {}
    ordered, candidates, children, repo, _ = native_fixture()
    _, old = select_evidence(ordered, candidates, children, repo, Counter())
    assert "source_parts" not in json.loads(old.prompt_json)


def test_native_selector_counts_parts_inside_existing_budget_and_keeps_exact_text():
    ordered, candidates, children, repo, atoms = native_fixture()
    _, pack = select_evidence(ordered, candidates, children, repo, Counter(), native_source_identity=True)
    payload = json.loads(pack.prompt_json)
    assert payload["source_parts"][0]["role"] == "BODY"
    assert PART_IDENTITY_RECEIPT in pack.decisions
    assert pack.serialized_tokens == Counter().count([pack.prompt_json])[0]["bge"] <= 2048
    assert pack.serialized_chars == len(pack.prompt_json) <= 6400
    assert [r["text"] for r in payload["evidence"]] == [atoms[s.evidence_id].text for s in pack.spans]


@pytest.mark.parametrize("fault", ["part", "role", "range", "missing", "receipt", "extra_receipt"])
def test_documentary_validator_rederives_parts_from_current_citations(monkeypatch, fault):
    from citeweave.settings import settings

    monkeypatch.setattr(settings(), "structural_native_source_identity", True)
    workspace = uuid4()
    scope = Scope(kb_id=uuid4(), version_ids=(uuid4(),))
    f = Fixture(workspace, scope)
    # Authored locator control, deliberately distinct from a real model result.
    material = f.material()
    material.citations[0].span = material.citations[0].span.model_copy(
        update=dict(normalizer_revision=REVISION, block_id="word/header7.xml:/hdr/p[1]", boxes=())
    )
    payload = json.loads(material.pack.prompt_json)
    payload.update(prompt_source_parts([("E1", "S1", material.citations[0].span.block_id, REVISION)]))
    material.pack.decisions.append(dict(PART_IDENTITY_RECEIPT))

    def encode():
        material.pack.prompt_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        material.pack.serialized_chars = len(material.pack.prompt_json)

    encode()
    validate_evidence(workspace, scope, material)
    if fault in {"part", "role"}:
        payload["source_parts"][0][fault] = "word/document.xml" if fault == "part" else "BODY"
    elif fault == "range":
        payload["source_parts"][0]["labels"] = [["E1", "E2"]]
    elif fault == "missing":
        payload.pop("source_parts")
    elif fault == "receipt":
        material.pack.decisions[-1]["authority"] = "TECHNICAL_ADOPTION"
    else:
        material.pack.decisions.append(dict(PART_IDENTITY_RECEIPT))
    encode()
    with pytest.raises(CoreConflict, match="documentary_(pack_content_conflict|part_identity_receipt)"):
        validate_evidence(workspace, scope, material)
