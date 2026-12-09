"""Original local fixtures for bounded observed citation-expression recovery."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from citeweave import citation_normalization as candidate
from citeweave import conversation_runtime as runtime
from citeweave.answering import validate_citations
from citeweave.citation_normalization import normalize_observed_citations as legacy_normalize
from citeweave.conversation_contract import CoreConflict
from citeweave.evidence import Block, Box, bind_span
from citeweave.evidence import Scope as EvidenceScope
from citeweave.generation_context import observe_context_budget
from citeweave.schemas import Citation
from citeweave.settings import settings


def citation(*, label="E1"):
    block = Block(
        scope=EvidenceScope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()),
        source_sha256="a" * 64,
        block_id="original-local-fixture",
        text="An original complete sentence.",
        boxes=(Box(page_index=1, left=0, top=0, right=1, bottom=1),),
    )
    span = bind_span(block, 0, len(block.text), block.text)
    return Citation(
        label=label,
        evidence_id=span.id,
        document_version_id=span.scope.revision_id,
        filename="original-fixture.pdf",
        span=span,
        content_url="/original",
    )


def invoke(monkeypatch, raw, citations, *, profile="observed-expressions-v3", audit=True):
    import citeweave.citation_normalization as normalizer

    monkeypatch.setattr(normalizer, "normalize_observed_citations", candidate.normalize_observed_citations)
    monkeypatch.setattr(settings(), "conversation_citation_presentation", profile)
    monkeypatch.setattr(runtime, "generation_messages", lambda *args, source_identity=False: [])
    calls = SimpleNamespace(count=0)

    def call(*args):
        calls.count += 1
        return raw, SimpleNamespace(usage=None)

    calls.call = call
    context = SimpleNamespace(run_id=uuid4(), evidence=SimpleNamespace(citations=citations))
    if not audit:
        with pytest.raises(CoreConflict, match="normalization_audit_required"):
            runtime.ProductionGenerator(calls).generate(context)
        assert calls.count == 0
        return
    observations = []
    with observe_context_budget(observations):
        answer = runtime.ProductionGenerator(calls).generate(context)
    return answer, observations


@pytest.mark.parametrize(
    "reference",
    ["（E1–E3）", "(E1-E3)", "（ E1 — E3 、E5–E6）", "(E1-E3,E5,E6)", "（E1–E3，E5–E6）"],
)
def test_parenthetical_expression_binds_exact_real_identity_and_keeps_raw(monkeypatch, reference):
    cs = tuple(citation(label="E" + str(i)) for i in range(1, 7))
    raw = "An original condition " + reference
    answer, audit = invoke(monkeypatch, raw, cs)
    expected = cs[:3] if "E5" not in reference else (*cs[:3], *cs[4:6])
    assert answer.citations == list(expected)
    assert audit[0]["raw_answer"] == raw
    assert audit[0]["revision"] == "observed-citation-presentation-v3"
    changes = json.loads(audit[0]["transformations_json"])
    assert changes[0]["original"] == reference
    assert [i["evidence_id"] for i in changes[0]["identities"]] == [str(c.evidence_id) for c in expected]
    assert [i["version"] for i in changes[0]["identities"]] == [str(c.document_version_id) for c in expected]
    assert validate_citations(answer.text, cs) == list(expected)


@pytest.mark.parametrize(
    "raw",
    [
        "Unknown（E99）",
        "Missing endpoint（E1–E99）",
        "Reverse（E3–E1）",
        "Unbounded（E1–E999999999999999999999999999999999999999999999）",
        "Leading zero（E01）",
        "Zero（E0）",
        "Leading-zero range（E1–E03）",
        "Mismatched (E1–E3）",
        "Missing end prefix（E1–3）",
        "Mixed ordinary text（E1–E3 example）",
        "Empty ()",
        "Bare E1–E3",
        "Negative（E-1–E3）",
        "Missing end（E1–）",
    ],
)
def test_14_unsupported_or_invalid_forms_never_produce_a_linked_final(monkeypatch, raw):
    cs = tuple(citation(label="E" + str(i)) for i in range(1, 4))
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        invoke(monkeypatch, raw, cs)


def test_missing_intermediate_identity_cannot_be_filled_from_range(monkeypatch):
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        invoke(monkeypatch, "Condition（E1–E3）", (citation(), citation(label="E3")))


def test_conflicting_version_for_same_label_is_not_normalized(monkeypatch):
    with pytest.raises(CoreConflict, match="generation_citation_invalid"):
        invoke(monkeypatch, "Condition（E1–E2）", (citation(), citation(), citation(label="E2")))


def test_expression_overlap_keeps_one_observed_identity_in_first_use_order(monkeypatch):
    cs = tuple(citation(label="E" + str(i)) for i in range(1, 5))
    answer, audit = invoke(monkeypatch, "Condition（E1–E3、E2–E4）", cs)
    assert answer.text == "Condition[E1][E2][E3][E4]"
    assert answer.citations == list(cs)
    proof = json.loads(audit[0]["transformations_json"])
    assert len(proof[0]["identities"]) == 4


def test_mixed_legacy_and_expression_proofs_keep_actual_offsets(monkeypatch):
    cs = tuple(citation(label="E" + str(i)) for i in range(1, 5))
    raw = "First [E1,E2], second（E3–E4）."
    answer, audit = invoke(monkeypatch, raw, cs)
    assert answer.text == "First [E1][E2], second[E3][E4]."
    changes = json.loads(audit[0]["transformations_json"])
    assert all(raw[c["start"] : c["end"]] == c["original"] for c in changes)
    assert changes[0] == legacy_normalize("[E1,E2]", cs, ranges=True)[1][0] | {
        "start": raw.index("[E1,E2]"),
        "end": raw.index("[E1,E2]") + len("[E1,E2]"),
    }


@pytest.mark.parametrize("ranges", [False, True])
@pytest.mark.parametrize(
    "raw", ["Observed (E1,E2)", "Observed [E1-E3]", "Observed [E1]-[E3]", "Observed（E1–E3）"]
)
def test_legacy_profiles_have_exact_same_text_and_receipt(ranges, raw):
    cs = tuple(citation(label="E" + str(i)) for i in range(1, 4))
    normalized, changes = candidate.normalize_observed_citations(raw, cs, ranges=ranges)
    expected = {
        "Observed (E1,E2)": "Observed [E1][E2]",
        "Observed [E1-E3]": "Observed [E1][E2][E3]" if ranges else "Observed [E1-E3]",
        "Observed [E1]-[E3]": "Observed [E1][E2][E3]" if ranges else "Observed [E1]-[E3]",
        "Observed（E1–E3）": "Observed（E1–E3）",
    }
    assert normalized == expected[raw]
    if normalized == raw:
        assert changes == []
    else:
        assert all(raw[c["start"] : c["end"]] == c["original"] for c in changes)
        assert changes[0]["identities"][0]["evidence_id"] == str(cs[0].evidence_id)


def test_v3_does_not_rewrite_global_bare_references_or_ordinary_parentheses(monkeypatch):
    cs = tuple(citation(label="E" + str(i)) for i in range(1, 5))
    raw = "Linked（E1–E2）. Bare E3–E4 stays unlinked (E is an ordinary variable)."
    answer, _ = invoke(monkeypatch, raw, cs)
    assert answer.text == "Linked[E1][E2]. Bare E3–E4 stays unlinked (E is an ordinary variable)."
    assert answer.citations == list(cs[:2])


def test_v3_audit_required_before_dispatch_and_strict_profile_stays_strict(monkeypatch):
    cs = (citation(), citation(label="E2"))
    invoke(monkeypatch, "Condition（E1–E2）", cs, audit=False)
    for profile in ("strict-inline-v1", "observed-groups-v1", "observed-groups-and-ranges-v2"):
        with pytest.raises(CoreConflict, match="generation_citation_invalid"):
            invoke(monkeypatch, "Condition（E1–E2）", cs, profile=profile)
