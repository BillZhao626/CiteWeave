"""Physical citation completion has no authority to certify a technical claim."""

import json
import re
from types import SimpleNamespace
from uuid import uuid4

import pytest

from citeweave import conversation_runtime as runtime
from citeweave.answer_candidates import NativeCandidatePayload, _representation
from citeweave.citation_normalization import normalize_observed_citations
from citeweave.conversation_contract import CoreConflict
from citeweave.evidence import Block, Scope, bind_span
from citeweave.generation_context import observe_context_budget
from citeweave.schemas import Citation
from citeweave.settings import settings


def paragraphs(texts, *, scope=None, start=1, part="word/document.xml", parent="/document/body", split=None):
    scope = scope or Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4())
    citations = []
    for ordinal, text in enumerate(texts, start):
        block = Block(
            scope=scope,
            source_sha256="a" * 64,
            block_id=f"{part}:{parent}/p[{ordinal}]",
            text=text,
            normalizer_revision="native-ooxml-source-locators-v2",
        )
        positions = [0, *(split or []), len(text)]
        for a, b in zip(positions, positions[1:], strict=False):
            span = bind_span(block, a, b, text[a:b])
            citations.append(
                Citation(
                    label=f"E{len(citations) + 1}",
                    evidence_id=span.id,
                    document_version_id=scope.revision_id,
                    filename="authored.docx",
                    span=span,
                    content_url="/original",
                )
            )
    return citations


def normalize(raw, citations):
    return normalize_observed_citations(raw, citations, ranges=True, expressions=True, native_passages=True)


def facts(text):
    return re.sub(r"\[E[1-9][0-9]*\]", "", text)


def test_complete_native_paragraph_and_visible_adjacent_context_are_exact_and_idempotent():
    cs = paragraphs(["Authored subject.", "Authored condition."], split=[8])
    raw = "A claim [E2]. A wrong claim remains wrong [E3]."
    rendered, audit = normalize(raw, iter(cs))
    assert rendered == "A claim [E2][E1][E3][E4]. A wrong claim remains wrong [E3][E1][E2][E4]."
    assert facts(rendered) == facts(raw)
    assert normalize(rendered, cs) == (rendered, [])
    assert all(x["semantic_support"] == "NOT_ASSESSED" for x in audit)
    assert all(x["authority"] == "CANONICAL_CONTIGUOUS_NATIVE_CONTEXT_ONLY" for x in audit)
    assert [v["evidence_id"] for v in audit[0]["added_identities"]] == [
        str(cs[i].evidence_id) for i in [0, 2, 3]
    ]


def test_missing_tail_gap_and_different_identity_cannot_be_filled():
    cs = paragraphs(["Complete authored paragraph."], split=[8, 16])
    for partial in [cs[:2], cs[1:], [cs[0], cs[2]]]:
        raw = f"A claim [{partial[0].label}]"
        assert normalize(raw, partial) == (raw, [])
    original = paragraphs(["A subject."])
    for foreign in [
        paragraphs(["A predicate."], start=2),
        paragraphs(["A predicate."], scope=original[0].span.scope, start=2, part="word/header.xml"),
        paragraphs(["A predicate."], scope=original[0].span.scope, start=2, parent="/document/body/tc[1]"),
    ]:
        renamed = [c.model_copy(update={"label": f"E{i + 2}"}) for i, c in enumerate(foreign)]
        assert normalize("Claim [E1]", original + renamed) == ("Claim [E1]", [])


@pytest.mark.parametrize("kind", ["large_paragraph", "too_many_fragments", "answer_limit"])
def test_expansion_is_optional_and_bounded(kind):
    if kind == "large_paragraph":
        cs = paragraphs(["x" * 4097], split=[2000])
        raw = "Claim [E1]"
    elif kind == "too_many_fragments":
        cs = paragraphs(["x" * 26], split=list(range(1, 26)))
        raw = "Claim [E1]"
    else:
        cs = paragraphs(["A subject.", "A condition."], scope=None)
        raw = "x" * 8188 + "[E1]"
    assert normalize(raw, cs) == (raw, [])


def test_uncited_answer_is_not_resurrected_and_unknown_label_is_not_invented():
    cs = paragraphs(["A complete subject.", "A condition."])
    assert normalize("No references here.", cs) == ("No references here.", [])
    with pytest.raises(ValueError, match="CITATION_ID_INVALID"):
        normalize("Wrong [E99]", cs)
    with pytest.raises(ValueError, match="CITATION_CONTEXT_CAPACITY"):
        normalize("Claim [E1]", cs * 65)


def test_non_native_and_legacy_output_and_audits_are_unchanged():
    cs = paragraphs(["A subject.", "A condition."])
    old = normalize_observed_citations("A claim（E1、E2）", cs, ranges=True, expressions=True)
    assert old[0] == "A claim[E1][E2]"
    pdf = [
        c.model_copy(
            update={"span": c.span.model_copy(update={"normalizer_revision": "literal-codepoints-v1"})}
        )
        for c in cs
    ]
    assert normalize("A claim（E1、E2）", pdf) == normalize_observed_citations(
        "A claim（E1、E2）", pdf, ranges=True, expressions=True
    )


def test_policy_is_declared_before_provider_and_rendering_reconstructs_from_unchanged_payload(monkeypatch):
    cs = paragraphs(["A subject.", "A condition."])
    monkeypatch.setattr(settings(), "conversation_citation_presentation", "observed-native-passages-v4")
    monkeypatch.setattr(runtime, "generation_messages", lambda *args, source_identity=False: [])
    observations = []

    def call(*args):
        assert observations[-1]["stage"] == "answer_representation_policy"
        assert observations[-1]["declared_before_provider"] is True
        return "A claim [E1]", SimpleNamespace(usage=None)

    context = SimpleNamespace(run_id=uuid4(), evidence=SimpleNamespace(citations=cs))
    with observe_context_budget(observations):
        answer = runtime.ProductionGenerator(SimpleNamespace(call=call)).generate(context)
    assert answer.text == "A claim [E1][E2]" and answer.citations == cs
    assert json.loads(observations[-1]["transformations_json"])[0]["semantic_support"] == "NOT_ASSESSED"
    _representation(None, "conversation", "A claim [E1]", answer.text, cs, "observed-native-passages-v4")
    with pytest.raises(CoreConflict, match="representation_unbound"):
        _representation(
            None, "conversation", "A claim [E1]", "Changed fact [E1][E2]", cs, "observed-native-passages-v4"
        )
    assert set(NativeCandidatePayload.model_fields) == {
        "revision",
        "original_question",
        "scope",
        "visible_citations",
        "request_sha256",
        "raw_output_sha256",
        "candidate_sha256",
        "representation",
        "citation_presentation",
    }
