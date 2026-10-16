import json

import pytest
from test_a12_research import citation

from citeweave.agent_closure import validate_closure
from citeweave.agent_json_syntax import recover_string_whitespace


@pytest.mark.parametrize("text", ["材料\n断裂\t[E1]", "HTTP\r\nstream [E1]"])
def test_representation_recovery_preserves_decoded_text_and_audit(text):
    raw = json.dumps({"answer": text}, ensure_ascii=False)
    for escaped, literal in [("\\n", "\n"), ("\\r", "\r"), ("\\t", "\t")]:
        raw = raw.replace(escaped, literal)
    represented, audit = recover_string_whitespace(raw)
    assert json.loads(represented)["answer"] == text
    assert audit["decoded_identity_verified"] and audit["transformations"]
    with pytest.raises(ValueError, match="FORMAT_INVALID"):
        validate_closure(raw, (citation(),))
    answer, proof = validate_closure(raw, (citation(),), syntax_recovery=True)
    assert answer == text and proof["syntax_recovery"] == audit


@pytest.mark.parametrize(
    "raw",
    [
        '{"answer":"x [E1]",}',
        '{"answer":"x [E1]"',
        '{"answer":"x [E1]","answer":"y [E1]"}',
        '{"answer":"x\x00 [E1]"}',
        '{"answer":"x\x0b [E1]"}',
        '{"answer":"x\\\n [E1]"}',
        '{"answer":NaN}',
        '```json\n{"answer":"x [E1]"}\n```',
    ],
)
def test_representation_recovery_never_guesses_structure_or_values(raw):
    with pytest.raises(ValueError):
        recover_string_whitespace(raw)


@pytest.mark.parametrize(
    "value,code",
    [
        ({"answer": "材料\n[E99]"}, "CITATION_ID_INVALID"),
        ({"answer": "材料\n[E1]", "citations": ["E1", "E2"]}, "CITATION_ID_INVALID"),
        ({"answer": "材料\n[E1]", "unrecognized": 1}, "FORMAT_INVALID"),
        (
            {
                "answer": "材料\n[E1]",
                "quotes": [
                    {
                        "labels": ["E1"],
                        "text": "unseen",
                        "complete_sentence": False,
                        "page_kind": "physical_pdf",
                        "pages": [1],
                    }
                ],
            },
            "VERBATIM_QUOTE_INVALID",
        ),
    ],
)
def test_recovered_json_keeps_citation_schema_and_quote_guards(value, code):
    raw = json.dumps(value, ensure_ascii=False).replace("\\n", "\n")
    with pytest.raises(ValueError, match=code):
        validate_closure(raw, (citation(),), syntax_recovery=True)


def test_escaped_quotes_backslashes_and_outer_whitespace_unchanged():
    text = 'a "quote" and \\path [E1]'
    raw = "\n\t" + json.dumps({"answer": text}) + "\r\n"
    represented, audit = recover_string_whitespace(raw)
    assert represented == raw and audit["transformations"] == []
    assert json.loads(represented)["answer"] == text
