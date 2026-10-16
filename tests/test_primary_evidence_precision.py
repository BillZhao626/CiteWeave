"""Synthetic contracts and supplied-label checks; no model-quality certification."""

import copy
import hashlib
import sys
from pathlib import Path

import pytest
from test_dataset_preparation import prepared as prepared
from test_evaluation_e1a_evidence import material
from test_evaluation_foundation_reporting import experiment, receipt, scores

from citeweave.evaluation.foundation.contracts import Experiment, digest
from citeweave.evaluation.foundation.corpus_alignment import ScopeManifest, scoped_reports
from citeweave.evaluation.foundation.dataset_preparation import Preparation, TextBlock, planned_inputs
from citeweave.evaluation.foundation.dataset_review import export_review
from citeweave.evaluation.foundation.evidence_precision import locate_clause, validate_precision
from citeweave.evaluation.foundation.precision_mapping import project_clause
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver
from citeweave.evaluation.support import covered_groups

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from primary_domain_seed import CANDIDATES  # noqa: E402
from primary_evidence_precision_seed import CHANGES, CLAUSES, LINKS, OPTIONAL  # noqa: E402


def revision(prepared):
    old = prepared.cases[0]
    child = locate_clause(prepared.materials[0], 1, "stopped flow", "zero pressure")
    raw = prepared.model_dump(mode="json")
    case = raw["cases"][0]
    case.update(version="2", previous_case=dict(id=old.task.id, version=old.version, sha256=digest(old)))
    case["groups"][0]["alternatives"] = [[child.model_dump(mode="json")]]
    case["gold"].update(version="2", evidence_refs=[digest(g) for g in case["groups"]])
    data = Preparation.model_validate(raw)
    row = dict(
        case_id=old.task.id,
        old_case_sha256=digest(old),
        new_case_sha256=digest(data.cases[0]),
        optional_ranges=[],
        aspect_groups={a.aspect_id: a.required_groups for a in old.aspects},
        legacy_occurrences=[
            dict(
                original_range=old.groups[0].alternatives[0][0].model_dump(mode="json"),
                children=[dict(kind="NECESSARY", span_sha256=digest(child))],
            )
        ],
    )
    return data, dict(baseline_sha256=digest(prepared), dataset_sha256=digest(data), cases=[row])


def test_exact_child_preserves_full_page_ancestry_and_input_whitelist(prepared):
    data, proof = revision(prepared)
    assert validate_precision(prepared, data, proof)["legacy_occurrences"] == 1
    original = planned_inputs(prepared)[0]["model_input"]
    actual = planned_inputs(data)[0]["model_input"]
    assert actual == original
    assert set(actual) == {"question", "history", "scope_source_ids"}


@pytest.mark.parametrize(
    "mutation",
    [
        "original_offset",
        "child_hash",
        "aspect",
        "empty_children",
        "new_identity",
        "ancestry",
        "optional_version",
    ],
)
def test_precision_proof_cannot_drift_or_invent_offsets(prepared, mutation):
    data, proof = revision(prepared)
    row = proof["cases"][0]
    if mutation == "original_offset":
        row["legacy_occurrences"][0]["original_range"]["start_offset"] = 1
    elif mutation == "child_hash":
        row["legacy_occurrences"][0]["children"][0]["span_sha256"] = "f" * 64
    elif mutation == "aspect":
        row["aspect_groups"]["flow"] = ["wrong"]
    elif mutation == "empty_children":
        row["legacy_occurrences"][0]["children"] = []
    elif mutation == "new_identity":
        row["new_case_sha256"] = "0" * 64
    elif mutation == "optional_version":
        span = data.cases[0].groups[0].alternatives[0][0].model_dump(mode="json")
        span["source_version"] = "wrong"
        row["optional_ranges"] = [span]
    else:
        data = data.model_copy(update={"cases": (data.cases[0].model_copy(update={"previous_case": None}),)})
        row["new_case_sha256"] = digest(data.cases[0])
        proof["dataset_sha256"] = digest(data)
    with pytest.raises(ValueError):
        validate_precision(prepared, data, proof)


def test_locator_refuses_missing_ambiguous_or_whole_page(prepared):
    mat = prepared.materials[0]
    for start, end in (
        ("no such text", "pressure"),
        ("e", "pressure"),
        (mat.blocks[0].text, mat.blocks[0].text),
    ):
        with pytest.raises(ValueError):
            locate_clause(mat, 1, start, end)


@pytest.mark.parametrize("name", ["../escape.json", "C:escape.json", "dataset.json"])
def test_portable_snapshot_attachment_cannot_escape_or_replace_receipt(prepared, tmp_path, name):
    with pytest.raises(ValueError, match="review_attachment"):
        export_review(prepared, tmp_path / "review", attachments={name: b"{}"})


def projection_fixture():
    binding, original = material(text="A MUST NOT\nclose unless X.")
    source_block = TextBlock(id="source-page-1", page=1, text="A MUST NOT close unless X.")
    original = original.model_copy(
        update={
            "block_id": source_block.id,
            "end_offset": len(source_block.text),
            "quote_sha256": hashlib.sha256(source_block.text.encode()).hexdigest(),
            "parser_revision": "old-page-parser",
        }
    )
    return binding, original, source_block


def test_explicit_native_projection_resolves_only_exact_immutable_version():
    binding, original, block = projection_fixture()
    projected = project_clause(
        original,
        block,
        binding.blocks,
        source=binding.source,
        parser_revision=binding.parser_revision,
        canonical_sha256=binding.canonical_sha256,
    )
    resolver = EvidenceResolver(
        (binding,), workspace_id=binding.workspace_id, kb_id=binding.kb_id, require_ready=False
    )
    assert resolver.resolve(projected[0]).witnesses
    with pytest.raises(ValueError, match="durable_ready"):
        EvidenceResolver((binding,), workspace_id=binding.workspace_id, kb_id=binding.kb_id).resolve(
            projected[0]
        )
    with pytest.raises(ValueError, match="version_mismatch"):
        resolver.resolve(original)


def test_only_declared_typographic_ligatures_can_expand():
    from citeweave.evaluation.foundation.precision_mapping import expanded

    assert expanded("ﬁ ﬂ ﬃ") == "fi fl ffi"
    assert expanded("ＮＯＴ ① Ⅳ") == "ＮＯＴ ① Ⅳ"
    binding, original = material(text="Defined ﬁeld MUST NOT change.")
    text = "Defined field MUST NOT change."
    block = TextBlock(id="original-page", page=1, text=text)
    original = original.model_copy(
        update={
            "block_id": block.id,
            "end_offset": len(text),
            "quote_sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
    )
    result = project_clause(
        original,
        block,
        binding.blocks,
        source=binding.source,
        parser_revision=binding.parser_revision,
        canonical_sha256=binding.canonical_sha256,
    )
    assert len(result) == 1
    assert result[0].end_offset == len(binding.blocks[0].text)


@pytest.mark.parametrize(
    "mutation", ["wrong_version", "wrong_page", "one_character", "duplicate", "wrong_raw_hash"]
)
def test_same_page_or_similar_text_is_not_a_gold_hit(mutation):
    binding, original, block = projection_fixture()
    blocks = binding.blocks
    source = binding.source
    if mutation == "wrong_version":
        source = source.model_copy(update={"version": "other"})
    elif mutation == "wrong_page":
        original = original.model_copy(update={"page_number": 2})
    elif mutation == "wrong_raw_hash":
        source = source.model_copy(update={"sha256": "f" * 64})
    elif mutation == "duplicate":
        blocks = (*blocks, blocks[0].model_copy(update={"block_id": "same-words-elsewhere"}))
    else:
        blocks = (blocks[0].model_copy(update={"text": blocks[0].text.replace("NOT", "not")}),)
    with pytest.raises(ValueError):
        project_clause(
            original,
            block,
            blocks,
            source=source,
            parser_revision=binding.parser_revision,
            canonical_sha256=binding.canonical_sha256,
        )


def test_partial_and_or_clause_sets_never_count_as_full_support():
    binding, original = material(text="MUST NOT act unless X. Exception Y.")
    first = original.model_copy(update={"end_offset": 21})
    second = original.model_copy(update={"start_offset": 22})
    groups = [
        dict(
            group_id="condition-and-exception",
            alternatives=[[first.model_dump(), second.model_dump()], [original.model_dump()]],
        )
    ]
    assert covered_groups([first.model_dump()], groups) == set()
    assert covered_groups([first.model_dump(), second.model_dump()], groups) == {"condition-and-exception"}
    assert covered_groups([original.model_dump()], groups) == {"condition-and-exception"}


def test_all_33_aspect_maps_cover_74_old_pages_without_forcing_optional_facts():
    assert len(LINKS) == len(CANDIDATES) == 33
    assert sum(len(c["evidence"]) for c in CANDIDATES) == 74
    for case in CANDIDATES:
        topic = case["topic"]
        required = {a[0] for a in case["aspects"]}
        changes = CHANGES.get(topic, {})
        required |= {key for key, value in changes.items() if value is not None}
        required -= {key for key, value in changes.items() if value is None}
        assert set(LINKS[topic]) == required
        keys = {k for values in LINKS[topic].values() for k in values} | set(OPTIONAL.get(topic, []))
        assert set(case["evidence"]) <= {(CLAUSES[k][0], CLAUSES[k][1]) for k in keys}
    assert "backoff" not in LINKS["quic-pto-calculation"]
    assert "live-spaces" in LINKS["quic-pto-calculation"]
    assert "privacy" not in LINKS["cache-must-understand"]
    assert len(LINKS["quic-pto-calculation"]["live-spaces"]) == 3


def test_governance_cannot_enter_main_quality_mean_or_denominator(prepared):
    raw = prepared.model_dump(mode="json")
    second = copy.deepcopy(raw["cases"][0])
    second["task"].update(
        id="governance", family_id="governance", question="Which fixed source version is being compared?"
    )
    second["gold"]["task_id"] = "governance"
    raw["cases"].append(second)
    data = Preparation.model_validate(raw)
    manifest = ScopeManifest(
        revision="evaluation-scope-manifest-v2",
        dataset_sha256=digest(data),
        bindings=tuple(
            dict(
                case=dict(id=c.task.id, version=c.version, sha256=digest(c)),
                scope=role,
                reason="Supplied-label synthetic slice test",
                provenance="OFFICIAL_TECHNICAL_DOCUMENT",
            )
            for c, role in zip(
                data.cases, ("PRIMARY_DOMAIN_QUALITY", "SOURCE_VERSION_GOVERNANCE"), strict=True
            )
        ),
    )
    exp_raw = experiment().model_dump(mode="json")
    exp_raw["dataset"]["sha256"] = digest(data)
    for row in exp_raw["planned"]:
        c = data.cases[int(row["task_id"][-1]) - 1]
        row.update(task_id=c.task.id, family_id=c.task.family_id)
    exp = Experiment.model_validate(exp_raw)
    receipts = (receipt(exp, 0), receipt(exp, 1))
    labels = (scores(exp, receipts[0], 0), scores(exp, receipts[1], 1))
    result = scoped_reports(data, manifest, exp, receipts, labels)
    main = result["scopes"]["PRIMARY_DOMAIN_QUALITY"]["report"]["arms"]["control"]
    governance = result["scopes"]["SOURCE_VERSION_GOVERNANCE"]["report"]["arms"]["control"]
    assert main["planned"] == governance["planned"] == 1
    assert main["metrics"]["necessary_evidence_recall@1"]["observed_micro_value"] == 0
    assert governance["metrics"]["necessary_evidence_recall@1"]["observed_micro_value"] == 1
    assert result["overall_accuracy"] is None
    with pytest.raises(ValueError, match="governance_requires"):
        scoped_reports(
            data,
            manifest.model_copy(update={"revision": "evaluation-scope-manifest-v1"}),
            exp,
            receipts,
            labels,
        )
