"""Rendering validates actual identities, never declares semantic correctness."""

import json

import pytest
from test_a12_research import citation

from citeweave.agent_claim_blocks import claim_output_schema, render_claim_input
from citeweave.agent_closure import validate_closure


def raw(text="Original supported condition.", labels=None, gaps=None):
    return json.dumps(dict(claims=[dict(text=text, labels=labels or ["E1"])], gaps=gaps or []))


def test_render_preserves_text_and_model_labels_and_is_not_support_certification():
    encoded, proof = render_claim_input(raw(), {"E1"})
    parsed = json.loads(encoded)
    assert parsed["answer"] == "Original supported condition. [E1]"
    assert proof["claim_bindings"][0]["text"] == "Original supported condition."
    assert proof["semantic_support"] == "SEMANTIC_SUPPORT_UNVERIFIED"
    assert validate_closure(encoded, (citation(),))[0] == parsed["answer"]
    # Identity-valid source labels alone cannot certify a false rule.
    _, wrong = render_claim_input(raw("An unsupported extra condition."), {"E1"})
    assert wrong["semantic_support"] == "SEMANTIC_SUPPORT_UNVERIFIED"


@pytest.mark.parametrize("labels", [["E2"], ["E1", "E1"]])
def test_unknown_or_duplicated_claim_binding_is_rejected(labels):
    with pytest.raises(ValueError, match="CITATION_ID_INVALID"):
        render_claim_input(raw(labels=labels), {"E1"})


def test_existing_consistent_inline_labels_are_preserved_and_conflicts_are_rejected():
    encoded, _ = render_claim_input(raw("Supported. [E1]"), {"E1"})
    assert json.loads(encoded)["answer"] == "Supported. [E1]"
    with pytest.raises(ValueError, match="CITATION_ID_INVALID"):
        render_claim_input(raw("Conflicting. [E2]"), {"E1", "E2"})


def test_no_evidence_cannot_generate_claims_and_refusal_remains_legal_for_quotes():
    schema = claim_output_schema([], True)
    assert schema["properties"]["claims"]["maxItems"] == 0
    assert "quotes" not in schema["properties"]
    encoded, _ = render_claim_input('{"claims":[],"gaps":["No applicable rule was obtained."]}', set())
    assert validate_closure(encoded, (), exact_required=True)[0] == "证据不足，无法回答。"
    quoted = claim_output_schema(["E1"], True)
    assert all(b["additionalProperties"] is False for b in quoted["anyOf"])
    assert quoted["anyOf"][0]["properties"]["claims"]["maxItems"] == 0
    assert quoted["anyOf"][1]["properties"]["quotes"]["minItems"] == 1


def test_duplicate_keys_and_malformed_json_are_not_repaired():
    for value in ['{"claims":[],"claims":[],"gaps":[]}', '{"claims":[']:
        with pytest.raises(ValueError, match="FORMAT_INVALID"):
            render_claim_input(value, {"E1"})
