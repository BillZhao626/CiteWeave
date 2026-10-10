"""E4-A material leakage, missing outputs and conservative independence controls."""

import importlib.util
from pathlib import Path

from test_evaluation_core_v1 import human, review_plan
from test_evaluation_e1a_evidence import material, resolver
from test_evaluation_e1a_gold import packet

from citeweave.evaluation.foundation.contracts import Dataset, Source, digest
from citeweave.evaluation.foundation.hybrid import import_human, semantic_vector

spec = importlib.util.spec_from_file_location(
    "evaluation_e4a", Path(__file__).resolve().parents[1] / "scripts/evaluation_e4a.py"
)
e4a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e4a)


def test_new_candidate_range_uses_literal_quote_hash_and_resolves():
    binding, original = material(text="Original source line with a complete fact.")
    generated = e4a.source_range(binding, binding.blocks[0])
    assert generated.quote_sha256 == original.quote_sha256
    assert resolver(binding).resolve(generated).original == generated


def test_gold_blind_does_not_reveal_proposed_locations_or_ai_findings():
    p = packet().model_copy(
        update={
            "instructions": "LEAK_AI_EXPECTED_LABEL",
            "scope_limitations": "LEAK_AI_REFUSAL_BOUNDARY",
        }
    )
    html = e4a.blind_html(p)
    assert digest(p) in html and p.task.question in html
    assert "LEAK_AI" not in html and "Proposed answer" not in html
    assert "Necessary condition" not in html and "核验范围" not in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_answer_blind_hint_removal_changes_plan_identity_without_material_drift():
    original = review_plan().model_copy(
        update={
            "judge_input": review_plan().judge_input.model_copy(
                update={"answerability_proposal": "SECRET_AI_ANSWERABILITY"}
            )
        }
    )
    new = e4a.blind_plan(original)
    assert digest(new) != digest(original) and new.version == "2"
    assert "SECRET_AI_ANSWERABILITY" not in new.model_dump_json()
    for name in ("output", "evidence", "segmentation", "rubric", "gold"):
        assert getattr(new.judge_input, name) == getattr(original.judge_input, name)
    assert new.units == original.units


def test_unknown_and_gold_only_never_create_answer_scores_from_filled_labels():
    for origin, status in (("REAL_E2", "UNKNOWN"), ("GOLD_ONLY", "NOT_RUN")):
        p = review_plan().model_copy(update={"origin": origin, "execution_status": status})
        r = human(p)
        scores = semantic_vector(p, import_human(p, r), human_import=r)
        assert all(s.status == "MISSING" and s.value is None for s in scores)


def test_cross_document_bridge_merges_publisher_components_transitively():
    base = packet().task
    sources = tuple(
        Source(
            id=i,
            family=i,
            version="1",
            sha256=digest(i),
            license="MIT",
            domain="test",
            structure="text",
            provenance="original",
        )
        for i in ("a", "b", "c")
    )
    tasks = tuple(
        base.model_copy(
            update={
                "id": str(n),
                "family_id": str(n),
                "source_ids": ids,
                "source_groups": publishers,
                "correlation_keys": (),
            }
        )
        for n, (ids, publishers) in enumerate(
            ((("a",), ("IETF",)), (("b",), ("NIST",)), (("a", "b"), ("IETF", "NIST")), (("c",), ("USGS",)))
        )
    )
    dataset = Dataset(
        id="original-test",
        version="1",
        exposure="PUBLIC",
        license="MIT",
        provenance="original",
        sources=sources,
        tasks=tasks,
    )
    components = e4a.components(dataset)
    assert len(components) == 2
    assert {frozenset(c["sources"]) for c in components} == {frozenset(("a", "b")), frozenset(("c",))}
