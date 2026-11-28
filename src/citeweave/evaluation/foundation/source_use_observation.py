"""Bind a two-stage evidence-use observation without changing answer authority."""

import json
from collections.abc import Sequence
from typing import Literal, TypeVar

from pydantic import Field

from citeweave.conversation_contract import DurableDTO
from citeweave.grounded_answer_review import EvidenceQuote
from citeweave.schemas import Citation

REVISION = "source-use-observation-v1"


class SourceRequirement(DurableDTO):
    question_excerpt: str = Field(min_length=2, max_length=500)
    requirement: str = Field(min_length=2, max_length=600)
    evidence: tuple[EvidenceQuote, ...] = Field(min_length=1, max_length=8)


class SourceRequirementPlan(DurableDTO):
    requirements: tuple[SourceRequirement, ...] = Field(min_length=1, max_length=8)


class RequirementObservation(DurableDTO):
    requirement_index: int = Field(ge=1, le=8, strict=True)
    verdict: Literal["COMPLETE", "PARTIAL", "MISSING", "CONTRADICTED", "UNCERTAIN"]
    draft_excerpt: str | None = Field(default=None, min_length=2, max_length=4000)
    reason: str = Field(min_length=2, max_length=480)


class SourceUseObservations(DurableDTO):
    observations: tuple[RequirementObservation, ...] = Field(min_length=1, max_length=8)


_BoundResponse = TypeVar("_BoundResponse", SourceRequirementPlan, SourceUseObservations)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("source_use_duplicate_field")
        result[key] = value
    return result


def _parse_response(raw: str, model: type[_BoundResponse]) -> _BoundResponse:
    if len(raw.encode("utf-8")) > 65_536:
        raise ValueError("source_use_response_limit")
    return model.model_validate(json.loads(raw, object_pairs_hook=_unique_pairs))


def bind_source_requirements(raw: str, question: str, citations: Sequence[Citation]) -> SourceRequirementPlan:
    """Check that every proposed requirement refers to the literal input and seen source."""
    plan = _parse_response(raw, SourceRequirementPlan)
    by_label = {c.label: c for c in citations}
    if len(by_label) != len(citations):
        raise ValueError("source_use_duplicate_citation_label")
    seen = set()
    for requirement in plan.requirements:
        if requirement.question_excerpt not in question:
            raise ValueError("source_use_question_unbound")
        if requirement.requirement in seen:
            raise ValueError("source_use_duplicate_requirement")
        seen.add(requirement.requirement)
        edges = {(e.label, e.quote) for e in requirement.evidence}
        if len(edges) != len(requirement.evidence) or any(
            label not in by_label or quote not in by_label[label].span.quote for label, quote in edges
        ):
            raise ValueError("source_use_evidence_unbound")
    return plan


def project_source_requirements(
    plan: SourceRequirementPlan, from_citations: Sequence[Citation], to_citations: Sequence[Citation]
) -> SourceRequirementPlan:
    """Rebind labels only when the exact version, source, and span remain visible."""
    old = {c.label: c for c in from_citations}
    current = {c.evidence_id: c for c in to_citations}
    if (
        len(old) != len(from_citations)
        or len(current) != len(to_citations)
        or len({c.label for c in to_citations}) != len(to_citations)
    ):
        raise ValueError("source_use_ambiguous_citations")
    rebound = []
    for item in plan.requirements:
        evidence = []
        for support in item.evidence:
            prior = old.get(support.label)
            if prior is None or support.quote not in prior.span.quote:
                raise ValueError("source_use_evidence_unbound")
            next_citation = current.get(prior.evidence_id)
            if (
                next_citation is None
                or prior.document_version_id != next_citation.document_version_id
                or prior.span != next_citation.span
            ):
                raise ValueError("source_use_original_span_unavailable")
            evidence.append(EvidenceQuote(label=next_citation.label, quote=support.quote))
        rebound.append(item.model_copy(update={"evidence": tuple(evidence)}))
    return SourceRequirementPlan(requirements=tuple(rebound))


def bind_source_use_observations(raw: str, plan: SourceRequirementPlan, draft: str) -> SourceUseObservations:
    """Bind the model's judgements to each planned requirement and an original excerpt.

    This proves physical identity only. Neither stage certifies semantic support
    or gives the observing model authority to edit, publish, or veto the answer.
    """
    result = _parse_response(raw, SourceUseObservations)
    planned = list(range(1, len(plan.requirements) + 1))
    if sorted(o.requirement_index for o in result.observations) != planned:
        raise ValueError("source_use_coverage_of_plan")
    for observation in result.observations:
        text = observation.draft_excerpt
        if text is not None and text not in draft:
            raise ValueError("source_use_draft_unbound")
        if (text is None and observation.verdict in {"COMPLETE", "PARTIAL", "CONTRADICTED"}) or (
            text is not None and observation.verdict == "MISSING"
        ):
            raise ValueError("source_use_draft_status_conflict")
    return result
