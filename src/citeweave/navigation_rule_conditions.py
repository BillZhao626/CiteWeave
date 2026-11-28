"""Complete a selected permission with its adjacent published condition."""

import json
import re
import time
import unicodedata

from citeweave.context_tokens import ContextTokenizer
from citeweave.evaluation.foundation.contracts import digest as pack_digest
from citeweave.evidence import digest as text_digest
from citeweave.evidence_selection import union_chars, whole_rules_capacity_decision
from citeweave.model_client import GatewayError
from citeweave.navigation_units import (
    CLOSED_GOVERNED_LIST_REVISION,
    COORDINATED_PAGE_BREAK_REVISION,
    EXTERNAL_LIST_REVISION,
    route_units,
)
from citeweave.query_evidence import PackSpan
from citeweave.reliability import error_category
from citeweave.trace import bounded_stage, stage

REVISION = "navigation-adjacent-rule-condition-v1"
COMPANION_REVISION = "navigation-adjacent-rule-companion-v1"
_PERMISSION = re.compile(r"\b(?:can|may|optional)\b", re.IGNORECASE)
_CONDITION = re.compile(r"^(?:If|When|Unless)\b.*\b(?:MUST|SHALL)\b")
_COMPANION_NOTE = re.compile(r"^(?:Note:|Because\b|The same\b)")
_EXPLICIT_NORM = re.compile(r"\b(?:MUST|SHALL|SHOULD|RECOMMENDED)\b")
_CONJUNCTIVE_CONDITIONS = re.compile(r"\bconditions:\s*[-•◦▪].*\band\b\s*[-•◦▪]", re.IGNORECASE)
_CONNECTORS = frozenset(
    "a an and as at be by can for from in is it may must of on or shall that the to with".split()
)
_SOURCE_ONLY_REJECTIONS = {
    "dependency_resolved_reference_limit",
    "dependency_atom_limit",
    "dependency_quote_character_limit",
}


def _normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _shared_terms(left, right):
    def phrases(text):
        words = re.findall(r"[a-z][a-z-]+", text.casefold())
        return {(a, b) for a, b in zip(words, words[1:]) if a not in _CONNECTORS and b not in _CONNECTORS}

    return bool(phrases(left) & phrases(right))


def _matches(origin, condition, parent, *, companion=False):
    before, after = origin["evidence_ids"], condition["evidence_ids"]
    if (
        parent.confidence != "VERIFIED_RULE"
        or origin["parent_id"] != str(parent.id)
        or condition["parent_id"] != origin["parent_id"]
        or (not companion and condition["anchor_child_id"] != origin["anchor_child_id"])
        or not before
        or not 1 <= len(after) <= 8
        or len(condition["text"]) > 600
    ):
        return False
    members = parent.content_ids

    def adjacent(left, right):
        if left[0] not in members:
            return False
        start = members.index(left[0])
        return list(members[start : start + len(left) + len(right)]) == left + right

    follows = adjacent(before, after)
    if not follows and (not companion or not adjacent(after, before)):
        return False
    pages = {
        p
        for unit in (origin, condition)
        for eid in unit["evidence_ids"]
        for p in unit["physical_pages_by_evidence"][eid]
    }
    a, b = _normalized(origin["text"]), _normalized(condition["text"])
    physical = bool(
        len(pages) == 1
        and all(
            unit["physical_pages_by_evidence"][eid]
            for unit in (origin, condition)
            for eid in unit["evidence_ids"]
        )
        and a.endswith(".")
        and b.endswith(".")
        and _shared_terms(a, b)
    )
    if not physical:
        return False
    if companion:
        if follows:
            return bool(_COMPANION_NOTE.match(b))
        return bool(_CONJUNCTIVE_CONDITIONS.search(b) and _EXPLICIT_NORM.search(a))
    return bool(_PERMISSION.search(a) and _CONDITION.match(b))


def _selected_units(pack):
    selected = next(d for d in pack.decisions if "selected_unit_ids" in d and "units" in d)
    return selected["units"]


def condition_offers(pack, units, children, *, companion=False):
    """Return compatible original groups from the existing scored unit pool."""
    covered = {s.evidence_id for s in pack.spans}
    by_anchor = {}
    for unit in units:
        by_anchor.setdefault(unit["parent_id" if companion else "anchor_child_id"], []).append(unit)
    result = []
    for origin in _selected_units(pack):
        anchor = origin["anchor_child_id"]
        if not set(origin["evidence_ids"]) <= covered:
            continue
        for condition in by_anchor.get(origin["parent_id"] if companion else anchor, ()):
            if not set(condition["evidence_ids"]) <= covered and _matches(
                origin, condition, children[anchor]["parent"], companion=companion
            ):
                result.append((origin, condition))
    return result


def append_condition(pack, chunks, units, children, atoms, model, *, companion=False):
    options = condition_offers(pack, units, children, companion=companion)
    if len(options) != 1:
        return pack, chunks
    origin, condition = options[0]
    covered = {s.evidence_id for s in pack.spans}
    incoming = [e for e in condition["evidence_ids"] if e not in covered]
    proposal = [*chunks, *(atoms[e] for e in incoming)]
    limits = whole_rules_capacity_decision()
    chars = union_chars(proposal)
    if len(proposal) > limits["seed_atom_limit"] or chars > limits["seed_character_limit"]:
        return pack, chunks
    base = json.loads(pack.prompt_json)
    anchor = origin["anchor_child_id"]
    membership = set(children[anchor]["span_ids"])
    anchor_pages = origin["anchor_pages"]
    existing = next(s for s in pack.spans if s.evidence_id == origin["evidence_ids"][-1])
    source = base["evidence"][int(existing.label[1:]) - 1]["source"]
    spans = list(pack.spans)
    for eid in incoming:
        label = f"E{len(spans) + 1}"
        base["evidence"].append(dict(label=label, source=source, text=atoms[eid].text))
        spans.append(
            PackSpan(
                label=label,
                evidence_id=eid,
                document_id=existing.document_id,
                version_id=existing.version_id,
                parent_id=condition["parent_id"],
                seed_child_id=anchor,
                origin="seed" if eid in membership else "sibling",
                cross_page=not set(condition["physical_pages_by_evidence"][eid]) <= set(anchor_pages),
                budget_before=pack.seed_chars,
                budget_after=chars,
            )
        )
    encoded = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > limits["serialized_character_limit"]:
        return pack, chunks
    counts = ContextTokenizer(model).count([encoded, "\n".join(atom.text for atom in proposal)])
    if (
        counts[0]["bge"] > limits["final_token_proxy_limit"]
        or counts[1]["bge"] > limits["seed_token_proxy_limit"]
    ):
        return pack, chunks
    receipt = dict(
        reason=COMPANION_REVISION if companion else REVISION,
        anchor_child_id=anchor,
        origin_unit_id=origin["unit_id"],
        condition_unit_id=condition["unit_id"],
        evidence_ids=condition["evidence_ids"],
        base_span_count=len(pack.spans),
        base_prompt_sha256=text_digest(pack.prompt_json),
    )
    if companion:
        receipt["companion_anchor_child_id"] = condition["anchor_child_id"]
    return pack.model_copy(
        update=dict(
            spans=spans,
            seed_spans=len(spans),
            seed_chars=chars,
            seed_tokens=counts[1]["bge"],
            serialized_chars=len(encoded),
            serialized_tokens=counts[0]["bge"],
            prompt_json=encoded,
            decisions=[*pack.decisions, receipt],
        )
    ), proposal


def condition_receipt(pack):
    receipts = [d for d in pack.decisions if d.get("reason") in {REVISION, COMPANION_REVISION}]
    if not receipts:
        return None
    if len(receipts) != 1:
        raise ValueError("navigation_condition_receipt_ambiguous")
    return receipts[0]


def complete_rule_condition(retriever, chunks, units, children, atoms, deadline):
    """Keep accepted cross-reference reads and replay only source-bound omissions."""
    from citeweave.navigation_crossrefs import (
        OMISSION_REVISION,
        _omission_base,
    )
    from citeweave.navigation_crossrefs import (
        REVISION as DEPENDENCY_REVISION,
    )

    pack = retriever.pack
    if any(d.get("reason") == DEPENDENCY_REVISION for d in pack.decisions):
        return chunks
    omission = pack.decisions[-1] if pack.decisions[-1].get("reason") == OMISSION_REVISION else None
    if omission and omission["rejection"]["code"] not in _SOURCE_ONLY_REJECTIONS:
        return chunks
    base = _omission_base(pack) if omission else pack
    try:
        with bounded_stage(deadline - time.monotonic()):
            candidate, result = base, chunks
            if retriever.adjacent_condition:
                candidate, result = append_condition(base, chunks, units, children, atoms, retriever.model)
            if candidate is base and getattr(retriever, "adjacent_companion", False):
                candidate, result = append_condition(
                    base, chunks, units, children, atoms, retriever.model, companion=True
                )
    except (GatewayError, TimeoutError) as exc:
        if isinstance(exc, GatewayError) and error_category(exc.code) != "retryable":
            raise
        with stage("navigation_adjacent_condition_unavailable", code=getattr(exc, "code", "deadline")):
            return chunks
    if candidate is base:
        return chunks
    if omission:
        candidate.decisions.append({**omission, "base_pack_sha256": pack_digest(candidate)})
    retriever.pack = candidate
    return result


def validate_condition_shape(pack, receipt):
    """Validate the unchanged prompt prefix and exact optional suffix."""
    from citeweave.navigation_crossrefs import OMISSION_REVISION
    from citeweave.navigation_crossrefs import REVISION as DEPENDENCY_REVISION

    n = receipt["base_span_count"]
    if type(n) is not int or not 0 < n < len(pack.spans):
        raise ValueError("navigation_condition_base_count")
    anchor = receipt["anchor_child_id"]
    origin = next(u for u in _selected_units(pack) if u["unit_id"] == receipt["origin_unit_id"])
    companion = receipt["reason"] == COMPANION_REVISION
    prefix = {s.evidence_id for s in pack.spans[:n]}
    ids = receipt["evidence_ids"]
    if (
        set(receipt)
        != (
            {
                "reason",
                "anchor_child_id",
                "origin_unit_id",
                "condition_unit_id",
                "evidence_ids",
                "base_span_count",
                "base_prompt_sha256",
            }
            | ({"companion_anchor_child_id"} if companion else set())
        )
        or (companion and not isinstance(receipt["companion_anchor_child_id"], str))
        or anchor != origin["anchor_child_id"]
        or anchor not in pack.seed_child_ids
        or not set(origin["evidence_ids"]) <= prefix
        or not isinstance(ids, list)
        or not 1 <= len(ids) <= 8
        or len(ids) != len(set(ids))
        or [s.evidence_id for s in pack.spans[n:]] != [e for e in ids if e not in prefix]
        or any(s.seed_child_id != anchor or s.parent_id != origin["parent_id"] for s in pack.spans[n:])
        or any(d.get("reason") == DEPENDENCY_REVISION for d in pack.decisions)
    ):
        raise ValueError("navigation_condition_appendix_identity")
    tail = pack.decisions[-1]
    if tail.get("reason") == OMISSION_REVISION:
        if tail["rejection"]["code"] not in _SOURCE_ONLY_REJECTIONS or pack.decisions[-2] != receipt:
            raise ValueError("navigation_condition_omission_identity")
    elif tail != receipt:
        raise ValueError("navigation_condition_decision_order")
    value = json.loads(pack.prompt_json)
    value["evidence"] = value["evidence"][:n]
    prefix_json = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if text_digest(prefix_json) != receipt["base_prompt_sha256"]:
        raise ValueError("navigation_condition_base_prompt_identity")
    return origin


def verify_condition(repository, pack, receipt):
    """Re-derive both ordered groups from the durable authorized parent."""
    origin = validate_condition_shape(pack, receipt)
    anchor = receipt["anchor_child_id"]
    companion = receipt["reason"] == COMPANION_REVISION
    target = receipt["companion_anchor_child_id"] if companion else anchor
    anchors = list(dict.fromkeys([anchor, target]))
    children = repository.children(anchors)
    parent = children[anchor]["parent"]
    if children[target]["parent"].id != parent.id:
        raise ValueError("navigation_condition_source_parent_conflict")
    atoms = repository.atoms(set(parent.content_ids))
    offered, _ = route_units(
        anchors,
        children,
        atoms,
        conjunct_lists=True,
        source_expressions=True,
        coordinated_page_breaks=any(
            d.get("reason") == COORDINATED_PAGE_BREAK_REVISION for d in pack.decisions
        ),
        closed_governed_lists=any(d.get("reason") == CLOSED_GOVERNED_LIST_REVISION for d in pack.decisions),
        external_lists_only=any(d.get("reason") == EXTERNAL_LIST_REVISION for d in pack.decisions),
    )
    units = {u["unit_id"]: u for u in offered}
    before, after = units[origin["unit_id"]], units[receipt["condition_unit_id"]]
    if (
        before["evidence_ids"] != origin["evidence_ids"]
        or after["evidence_ids"] != receipt["evidence_ids"]
        or not set(children[target]["span_ids"]) & set(after["evidence_ids"])
        or not _matches(before, after, parent, companion=companion)
    ):
        raise ValueError("navigation_condition_source_proof_conflict")
    text = {eid: atoms[eid] for eid in after["evidence_ids"]}
    child_ids = set(children[anchor]["span_ids"])
    for span in pack.spans[receipt["base_span_count"] :]:
        eid = span.evidence_id
        if (
            span.version_id != str(text[eid].version_id)
            or span.origin != ("seed" if eid in child_ids else "sibling")
            or span.cross_page
            != (not set(after["physical_pages_by_evidence"][eid]) <= set(before["anchor_pages"]))
        ):
            raise ValueError("navigation_condition_source_span_conflict")
