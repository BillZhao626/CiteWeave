"""Bounded appendix for one scoped, closed list with literal external references."""

import math
from types import SimpleNamespace

from citeweave.model_client import GatewayError
from citeweave.navigation_crossrefs import (
    LINKED_RULE_PROFILE,
    OMISSION_REVISION,
    DependencyBudgetRejected,
    _install_dependency_pack,
    _read,
    acquire_dependencies,
    dependency_envelope,
    has_external_section_references,
)
from citeweave.navigation_units import (
    CLOSED_GOVERNED_LIST_REVISION,
    COORDINATED_PAGE_BREAK_REVISION,
    EXTERNAL_LIST_REVISION,
    route_units,
)
from citeweave.reliability import error_category


def focused_linked_rule(model, observation, eligible, counts):
    """Use the offered locator query only as a signal for the optional appendix."""
    allowed = set(observation["allowed_ids"])
    origins = {
        u["unit_id"]: u
        for u in eligible
        if u.get("boundary_validation") == CLOSED_GOVERNED_LIST_REVISION
        and u["anchor_child_id"] in allowed
        and has_external_section_references(u["text"])
    }
    if not origins:
        return []
    query = observation["query"]
    try:
        tokens = model.query_tokens(query)
        response = model.structural_rerank(query, [u["text"] for u in eligible])
    except (GatewayError, TimeoutError) as exc:
        if isinstance(exc, GatewayError) and error_category(exc.code) != "retryable":
            raise
        observation["linked_rule_focus"] = dict(status="UNAVAILABLE", code=getattr(exc, "code", "deadline"))
        return []
    scores = response["scores"]
    if (
        len(scores) != len(eligible)
        or response["body_tokens"] != counts
        or response["bge_query"] != tokens["bge_query"]
        or response["e5_input"] != tokens["e5_input"]
        or any(not math.isfinite(score) for score in scores)
    ):
        raise ValueError("navigation_linked_rule_reranker_accounting")
    values = dict(zip((u["unit_id"] for u in eligible), scores, strict=True))
    ranked = sorted(values, key=lambda uid: (-values[uid], uid))
    selected = [origins[uid] for uid in ranked[:3] if uid in origins]
    observation["linked_rule_focus"] = dict(
        status="SCORED", order=ranked, scores=scores, selected=[u["unit_id"] for u in selected]
    )
    return selected


def _complete_external_read(refs, audit):
    return (
        bool(refs)
        and not audit["unresolved"]
        and all(ref["tag"] and ref["target_version_id"] != ref["source_version_id"] for ref in refs)
    )


def append_linked_rule(retriever, base, chunks, children, atoms, unit):
    """Try the narrower complete rule only after broad reference-count refusal."""
    prior = retriever.pack.decisions[-1]
    if (
        prior.get("reason") != OMISSION_REVISION
        or prior["rejection"]["code"] != "dependency_resolved_reference_limit"
    ):
        return chunks
    repo = retriever.repository
    try:
        refs, rows, audit = acquire_dependencies(repo, retriever.selection, [unit], atoms, series=True)
        if not _complete_external_read(refs, audit):
            retriever.source_dependency_acquisition["linked_rule"] = dict(
                status="UNRESOLVED", unresolved=audit["unresolved"]
            )
            return chunks
        anchor = unit["anchor_child_id"]
        child = children[anchor]
        ids = unit["evidence_ids"]
        rows.update({eid: atoms[eid] for eid in ids})
        limits = dependency_envelope()
        if len(rows) > limits["added_atom_limit"]:
            raise DependencyBudgetRejected("dependency_atom_limit", len(rows), limits["added_atom_limit"])
        quote_chars = sum(len(row.text) for row in rows.values())
        if quote_chars > limits["added_quote_character_limit"]:
            raise DependencyBudgetRejected(
                "dependency_quote_character_limit", quote_chars, limits["added_quote_character_limit"]
            )
        audit["linked_origin"] = {
            k: unit[k] for k in ("unit_id", "parent_id", "evidence_ids", "anchor_child_id")
        }
        audit["dependency_child_ids"] = list(dict.fromkeys([*audit["dependency_child_ids"], anchor]))
        trial = SimpleNamespace(pack=base, repository=repo, model=retriever.model)
        result = _install_dependency_pack(
            trial,
            chunks,
            refs,
            rows,
            audit,
            dict(limits, profile=LINKED_RULE_PROFILE),
            extra_groups=(
                (unit["parent_id"], anchor, child, ids, {eid: atoms[eid] for eid in child["span_ids"]}),
            ),
        )
    except DependencyBudgetRejected as exc:
        retriever.source_dependency_acquisition["linked_rule"] = dict(
            status="NOT_ADMITTED", rejection=exc.receipt()
        )
        return chunks
    if trial.pack is base:
        return chunks
    retriever.pack = trial.pack
    retriever.source_dependency_acquisition = trial.source_dependency_acquisition
    retriever.source_dependency_acquisition["original_rejection"] = prior["rejection"]
    return result


def verify_linked_origin(repository, pack, atoms, units, expected, actual):
    """Re-derive the original physical list from the published anchor and source."""
    origin = expected["linked_origin"]
    if (
        set(origin) != {"unit_id", "parent_id", "evidence_ids", "anchor_child_id"}
        or len(units) != 1
        or not _complete_external_read(actual["references"], actual)
    ):
        raise ValueError("dependency_linked_origin_invalid")
    uid, anchor = origin["unit_id"], origin["anchor_child_id"]
    unit = units.get(uid)
    if unit is None or any(unit[key] != origin[key] for key in ("parent_id", "evidence_ids")):
        raise ValueError("dependency_linked_origin_reference_conflict")
    children = repository.children([anchor])
    parent = children[anchor]["parent"]
    if str(parent.id) != origin["parent_id"]:
        raise ValueError("dependency_linked_origin_anchor_conflict")
    _read(repository, parent.content_ids, atoms)
    offered, _ = route_units(
        [anchor],
        children,
        atoms,
        conjunct_lists=True,
        source_expressions=True,
        closed_governed_lists=True,
        coordinated_page_breaks=any(d["reason"] == COORDINATED_PAGE_BREAK_REVISION for d in pack.decisions),
        external_lists_only=any(d.get("reason") == EXTERNAL_LIST_REVISION for d in pack.decisions),
    )
    if not any(
        candidate["unit_id"] == uid and candidate.get("boundary_validation") == CLOSED_GOVERNED_LIST_REVISION
        for candidate in offered
    ):
        raise ValueError("dependency_linked_origin_geometry_conflict")
    origin_ids = set(origin["evidence_ids"])
    base_count = pack.decisions[-1]["base"]["span_count"]
    if any(s.evidence_id in origin_ids and s.seed_child_id != anchor for s in pack.spans[base_count:]):
        raise ValueError("dependency_linked_origin_span_conflict")
    return anchor
