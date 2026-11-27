"""Test published lineage, complete list membership and bounded optional reads."""

from copy import deepcopy
from types import SimpleNamespace
from uuid import UUID

import pytest
from test_navigation_crossrefs import append, series_bibliography
from test_navigation_crossrefs import example as example

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evidence import EvidenceSpan
from citeweave.model_client import GatewayError
from citeweave.navigation_crossrefs import (
    LINKED_RULE_PROFILE,
    OMISSION_REVISION,
    dependency_base,
    verify_dependencies,
)
from citeweave.navigation_linked_rule import append_linked_rule, focused_linked_rule
from citeweave.navigation_units import CLOSED_GOVERNED_LIST_REVISION, route_units
from citeweave.schemas import Citation


@pytest.fixture
def linked(example):
    series_bibliography(example, "STD")
    origin = [
        example.atom(line, top=top, bottom=top + 0.012)
        for line, top in [
            ("The operator checks these conditions:", 0.4),
            ("• see Section 2 of [SECURITY]", 0.44),
            ("• verify the declared input", 0.46),
            ("The operator may then start.", 0.5),
        ]
    ]
    parent = example.node("1.2", "A scoped rule", origin, parent=example.selected)
    anchor, child = example.children[str(parent.id)]
    children = {anchor: child}
    offered, _ = route_units(
        [anchor],
        children,
        example.atoms,
        conjunct_lists=True,
        source_expressions=True,
        closed_governed_lists=True,
    )
    [unit] = offered
    assert unit["boundary_validation"] == CLOSED_GOVERNED_LIST_REVISION
    for section in ("4", "5"):
        example.node(section, "Local section", [example.atom("An original local rule.")])
    breadth = example.atom("See Section 3, Section 4 and Section 5.")
    extra = example.node("1.3", "Broad recall", [breadth], parent=example.selected)
    extra_id = "unit-" + digest(dict(parent=str(extra.id), evidence=[breadth]))
    example.units = [
        unit,
        dict(
            unit_id=extra_id,
            evidence_ids=[breadth],
            parent_id=str(extra.id),
            text=example.atoms[breadth].text,
        ),
    ]
    example.origin = breadth
    example.repo.children = lambda ids: {i: children[i] for i in ids}
    # Give the original test builder exactly the material it normally receives.
    return example, unit, children


def original_base(linked):
    e, _, _ = linked
    base, ret, material = append(e, series=True, original_atoms=e.atoms)
    assert ret.pack.decisions[-1]["reason"] == OMISSION_REVISION
    assert ret.pack.decisions[-1]["rejection"]["code"] == "dependency_resolved_reference_limit"
    return base, ret, material


def test_append_preserves_prefix_and_replays_complete_origin_and_target(linked):
    base, ret, material = original_base(linked)
    e, unit, children = linked
    chunks = [e.atoms[s.evidence_id] for s in base.spans]
    result = append_linked_rule(ret, base, chunks, children, e.atoms, unit)
    assert ret.pack.decisions[-1]["envelope"]["profile"] == LINKED_RULE_PROFILE
    assert ret.pack.spans[: len(base.spans)] == base.spans
    assert ret.pack.prompt_json != base.prompt_json
    assert [s.evidence_id for s in ret.pack.spans] == [
        e.protected,
        *e.target.content_ids,
        *e.target_child.content_ids,
        *unit["evidence_ids"],
    ]
    cites = tuple(
        Citation(
            label=span.label,
            evidence_id=row.id,
            document_version_id=row.version_id,
            filename=next(b.filename for b in e.snapshot.bindings if b.version_id == str(row.version_id)),
            span=EvidenceSpan.model_validate(row.evidence),
            content_url=f"/v1/document-versions/{row.version_id}/content",
        )
        for span, row in zip(ret.pack.spans, result, strict=True)
    )
    current = material.model_copy(update=dict(pack=ret.pack, citations=cites))
    assert dependency_base(current).pack == base
    verify_dependencies(e.repo, ret.pack, {str(row.id): row for row in result})
    tampered = deepcopy(ret.pack)
    tampered.decisions[-1]["acquisition"]["linked_origin"]["anchor_child_id"] = str(UUID(int=1))
    with pytest.raises((KeyError, ValueError)):
        verify_dependencies(e.repo, tampered, {str(row.id): row for row in result})


def test_unresolved_optional_edge_keeps_exact_prior_refusal(linked):
    base, ret, _ = original_base(linked)
    e, unit, children = linked
    before = ret.pack
    chunks = [e.atoms[s.evidence_id] for s in base.spans]
    page = next(n for n in e.nodes[str(e.vb)] if n.kind == "page")
    page.content_ids[1] = e.atom("A mismatched target title", e.vb)
    assert append_linked_rule(ret, base, chunks, children, e.atoms, unit) is chunks
    assert ret.pack is before
    assert ret.source_dependency_acquisition["linked_rule"]["status"] == "UNRESOLVED"


def test_focused_ranking_only_interprets_admitted_locator_candidates(linked):
    _, unit, _ = linked
    query = "focus"
    other = dict(unit, unit_id="unrelated", boundary_validation=None, text="Another paragraph.")
    seen = []

    def rerank(q, texts):
        seen.append((q, texts))
        return dict(scores=[0.1, 0.2], body_tokens=[2, 2], bge_query=1, e5_input=3)

    model = SimpleNamespace(query_tokens=lambda q: dict(bge_query=1, e5_input=3), structural_rerank=rerank)
    assert focused_linked_rule(model, dict(allowed_ids=[], query=query), [unit, other], [2, 2]) == []
    assert seen == []
    observation = dict(allowed_ids=[unit["anchor_child_id"]], query=query)
    assert focused_linked_rule(model, observation, [unit, other], [2, 2]) == [unit]
    assert observation["linked_rule_focus"]["order"][-1] == unit["unit_id"]


def test_optional_rerank_unavailability_preserves_explicit_cancellation(linked):
    _, unit, _ = linked

    def unavailable(query):
        raise GatewayError(error)

    model = SimpleNamespace(query_tokens=unavailable)
    observation = dict(allowed_ids=[unit["anchor_child_id"]], query="focus")
    error = "model_connection_failed"
    assert focused_linked_rule(model, observation, [unit], [2]) == []
    assert observation["linked_rule_focus"] == dict(status="UNAVAILABLE", code=error)
    error = "client_cancelled"
    with pytest.raises(GatewayError, match=error):
        focused_linked_rule(model, observation, [unit], [2])
