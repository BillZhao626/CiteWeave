import json
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import Fixture

from citeweave.conversation_contract import Scope
from citeweave.evaluation.foundation.source_use_observation import (
    bind_source_requirements,
    bind_source_use_observations,
    project_source_requirements,
)

QUESTION = "Given the declared state, describe the required removal."
DRAFT = "The sender removes the packets from the tracked count."


@pytest.fixture
def sample():
    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    citation = fixture.material().citations[0]
    data = dict(
        requirements=[
            dict(
                question_excerpt="declared state",
                requirement="Report which state is discarded.",
                evidence=[dict(label=citation.label, quote=citation.span.quote)],
            ),
            dict(
                question_excerpt="required removal",
                requirement="Explain which count is reduced.",
                evidence=[dict(label=citation.label, quote=citation.span.quote)],
            ),
        ]
    )
    return citation, data


def test_requirements_rebind_exact_original_span_under_a_new_label(sample):
    citation, data = sample
    plan = bind_source_requirements(json.dumps(data), QUESTION, [citation])
    relabeled = citation.model_copy(update={"label": "E31"})
    result = project_source_requirements(plan, [citation], [relabeled])
    assert all(item.evidence[0].label == "E31" for item in result.requirements)
    assert result.requirements[0].evidence[0].quote == citation.span.quote


@pytest.mark.parametrize("update", ["version", "identity", "clip"])
def test_rebinding_fails_for_different_source_or_excerpt(sample, update):
    citation, data = sample
    plan = bind_source_requirements(json.dumps(data), QUESTION, [citation])
    mismatched = {
        "version": {"document_version_id": uuid4()},
        "identity": {"evidence_id": uuid4()},
        "clip": {"span": citation.span.model_copy(update={"end_offset": 1})},
    }[update]
    with pytest.raises(ValueError, match="source_use_original_span_unavailable"):
        project_source_requirements(plan, [citation], [citation.model_copy(update=mismatched)])


def test_exact_question_and_quote_required_and_duplicate_fields_fail(sample):
    citation, data = sample
    with pytest.raises(ValueError, match="source_use_duplicate_field"):
        bind_source_requirements('{"requirements": [], "requirements": []}', QUESTION, [citation])
    with pytest.raises(ValueError, match="source_use_question_unbound"):
        bind_source_requirements(json.dumps(data), "An unrelated question.", [citation])
    data["requirements"][0]["evidence"][0]["quote"] = "Unseen source content"
    with pytest.raises(ValueError, match="source_use_evidence_unbound"):
        bind_source_requirements(json.dumps(data), QUESTION, [citation])


@pytest.mark.parametrize(
    ("index", "verdict", "excerpt", "error"),
    [
        (1, "MISSING", None, "source_use_coverage_of_plan"),
        (2, "COMPLETE", None, "source_use_draft_status_conflict"),
        (2, "MISSING", "tracked count", "source_use_draft_status_conflict"),
        (2, "CONTRADICTED", "untracked count", "source_use_draft_unbound"),
        (2, "MISSING", None, None),
    ],
)
def test_observations_require_all_indexes_and_literal_draft_excerpts(sample, index, verdict, excerpt, error):
    citation, data = sample
    plan = bind_source_requirements(json.dumps(data), QUESTION, [citation])
    observation = dict(requirement_index=1, verdict="COMPLETE", draft_excerpt=DRAFT, reason="Seen.")
    other = dict(requirement_index=index, verdict=verdict, draft_excerpt=excerpt, reason="Compared.")
    raw = json.dumps(dict(observations=[observation, other]))
    if error:
        with pytest.raises(ValueError, match=error):
            bind_source_use_observations(raw, plan, DRAFT)
    else:
        result = bind_source_use_observations(raw, plan, DRAFT)
        assert result.observations[1].verdict == "MISSING"
