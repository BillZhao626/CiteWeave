"""Opt-in, one-hop reads of literal references in authorized published clauses.

This is source acquisition, not a rule planner or a semantic-support judge.
The original ranked Pack is immutable. Complete referenced sections append only
inside a separate, explicit dependency-read envelope; no ranking pool grows.
"""

import json
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import load_only

from citeweave.context_tokens import ContextTokenizer
from citeweave.domain import RetrievalChildRow, StructureNodeRow
from citeweave.evaluation.foundation.contracts import digest
from citeweave.evidence import digest as text_digest
from citeweave.evidence_selection import union_chars
from citeweave.query_evidence import PackSpan, SourceCoverage
from citeweave.source_metadata import prompt_source
from citeweave.source_parts import PART_IDENTITY_REVISION, prompt_source_parts
from citeweave.structural_repository import ATOM_READ_LIMIT
from citeweave.tokenization import GatewayTokenizer

REVISION = "published-source-dependencies-v1"
OMISSION_REVISION = "published-source-dependencies-not-admitted-v1"
SERIES_PROFILE = "published-source-dependencies-series-v2"
LINKED_RULE_PROFILE = "published-linked-rule-dependencies-v1"
COORDINATED_REFERENCE_PROFILE = "published-coordinated-reference-v1"
REFERENCE = re.compile(r"\bSection\s+(\d+(?:\.\d+)*)(?:\s+of\s+\[([A-Za-z0-9-]+)\])?")
ENTRY = re.compile(r"^\s*\[([A-Za-z0-9-]+)\](.*)", re.S)
RFC_ENTRY = re.compile(r'"([^"\n]+)"\s*,\s*RFC\s+(\d+)\b', re.S)
RFC_SERIES_ENTRY = re.compile(r'"([^"\n]+)"\s*,\s*(?:(?:STD|BCP|FYI)\s+[0-9]+\s*,\s*)?RFC\s+(\d+)\b')


def has_external_section_references(text):
    matches = list(REFERENCE.finditer(text))
    return bool(matches) and all(match[2] for match in matches)


class DependencyBudgetRejected(ValueError):
    """A complete optional read does not fit; never an identity/scope failure."""

    def __init__(self, code, observed, limit, *, context=None):
        super().__init__(code)
        if type(observed) is not int or type(limit) is not int or not 0 <= limit < observed:
            raise ValueError("dependency_budget_rejection_invalid")
        self.code, self.observed, self.limit = code, observed, limit
        self.context = context or {}

    def receipt(self):
        return dict(code=self.code, observed=self.observed, limit=self.limit, context=self.context)


def dependency_envelope():
    return dict(
        profile=REVISION,
        maximum_hops=1,
        resolved_reference_limit=3,
        added_atom_limit=80,
        added_quote_character_limit=6500,
        combined_atom_limit=128,
        serialized_character_limit=16000,
        final_token_proxy_limit=6144,
        aggregate_atom_read_limit=ATOM_READ_LIMIT,
        query_anchor_pool_and_ranking="UNCHANGED_BASE_PLUS_SEPARATE_PUBLISHED_REFERENCE_READS",
    )


def _envelope(series):
    limits = dependency_envelope()
    return dict(limits, profile=SERIES_PROFILE) if series else limits


def _receipt_profile(receipt):
    envelope = receipt.get("envelope")
    for profile in (REVISION, SERIES_PROFILE, LINKED_RULE_PROFILE, COORDINATED_REFERENCE_PROFILE):
        if envelope == dict(dependency_envelope(), profile=profile):
            return profile
    raise ValueError("dependency_envelope_receipt")


def uses_bibliography_series(pack):
    return any(
        _receipt_profile(decision) != REVISION
        for decision in pack.decisions
        if decision.get("reason") in {REVISION, OMISSION_REVISION}
    )


def uses_linked_rule(pack):
    return any(
        decision.get("reason") == REVISION and _receipt_profile(decision) == LINKED_RULE_PROFILE
        for decision in pack.decisions
    )


def uses_coordinated_reference(pack):
    return any(
        d.get("reason") == REVISION and _receipt_profile(d) == COORDINATED_REFERENCE_PROFILE
        for d in pack.decisions
    )


def _normal(text):
    return " ".join(text.split())


def _under(node, root_id, nodes):
    seen = set()
    for _ in range(24):
        identity = str(node.id)
        if identity in seen:
            raise ValueError("dependency_outline_cycle")
        seen.add(identity)
        if identity == root_id:
            return True
        parent = nodes.get(str(node.parent_node_id)) if node.parent_node_id else None
        if parent is None:
            if node.parent_node_id:
                raise ValueError("dependency_outline_parent_missing")
            return False
        if parent.artifact_id != node.artifact_id:
            raise ValueError("dependency_outline_artifact")
        node = parent
    raise ValueError("dependency_outline_depth")


def _nodes(repository):
    result = {}
    with repository._read() as db:
        for binding in repository.snapshot.bindings:
            rows = list(
                db.scalars(
                    select(StructureNodeRow)
                    .options(
                        load_only(
                            StructureNodeRow.id,
                            StructureNodeRow.artifact_id,
                            StructureNodeRow.parent_node_id,
                            StructureNodeRow.kind,
                            StructureNodeRow.number,
                            StructureNodeRow.title,
                            StructureNodeRow.content_ids,
                            StructureNodeRow.confidence,
                            StructureNodeRow.reading_order,
                            StructureNodeRow.page_start,
                        )
                    )
                    .where(StructureNodeRow.artifact_id == UUID(binding.artifact_id))
                    .order_by(StructureNodeRow.reading_order, StructureNodeRow.id)
                    .limit(4097)
                )
            )
            if len(rows) > 4096:
                raise DependencyBudgetRejected("dependency_outline_limit", len(rows), 4096)
            result[binding.version_id] = rows
    return result


def _read(repository, identities, atoms):
    missing = set(identities) - atoms.keys()
    if len(atoms.keys() | missing) > ATOM_READ_LIMIT:
        raise DependencyBudgetRejected(
            "dependency_aggregate_atom_read_limit", len(atoms.keys() | missing), ATOM_READ_LIMIT
        )
    if missing:
        atoms.update(repository.atoms(missing))


def _bibliography(nodes, atoms, *, series=False):
    records = []
    for node in nodes:
        if node.confidence != "VERIFIED_RULE" or "references" not in node.title.casefold():
            continue
        current: list[str] = []
        for eid in node.content_ids:
            if ENTRY.match(atoms[eid].text):
                if current:
                    records.append(current)
                current = [eid]
            elif current:
                current.append(eid)
        if current:
            records.append(current)
    result: dict[str, list[dict]] = {}
    for ids in records:
        # Never infer a target from an incomplete entry or an arbitrary long tail.
        if len(ids) > 6:
            continue
        text = "\n".join(atoms[e].text for e in ids)
        tag = ENTRY.match(text)
        match = (RFC_SERIES_ENTRY if series else RFC_ENTRY).search(_normal(text))
        doi_numbers = set(re.findall(r"10\.17487/RFC(\d+)\b", text, re.I))
        if tag and match and (not doi_numbers or doi_numbers == {match[2]}):
            result.setdefault(tag[1], []).append(
                dict(
                    title=_normal(match[1]),
                    rfc=match[2],
                    evidence_ids=ids,
                )
            )
    return result


def _identity(nodes, atoms):
    first = [n for n in nodes if n.kind == "page" and n.page_start == 0]
    ids = list(dict.fromkeys(e for n in first for e in n.content_ids))
    numbers = {m[1] for e in ids if (m := re.fullmatch(r"\s*RFC\s*:?\s*(\d+)\s*", atoms[e].text))}
    return (next(iter(numbers)), ids) if len(numbers) == 1 else (None, ids)


def _section_children(repository, nodes, version_id):
    ids = {n.id for n in nodes}
    with repository._read() as db:
        child_ids = list(
            db.scalars(
                select(RetrievalChildRow.id)
                .where(
                    RetrievalChildRow.version_id == UUID(version_id),
                    RetrievalChildRow.parent_node_id.in_(ids),
                )
                .order_by(RetrievalChildRow.parent_node_id, RetrievalChildRow.ordinal)
                .limit(257)
            )
        )
    if len(child_ids) > 256:
        raise DependencyBudgetRejected("dependency_child_read_limit", len(child_ids), 256)
    children = repository.children([str(i) for i in child_ids])
    anchors: dict[str, tuple[str, dict]] = {}
    # children() validates a set, not SQL result order. Reapply the explicit
    # parent/ordinal query order before choosing a stable physical read anchor.
    for identity in map(str, child_ids):
        child = children[identity]
        anchors.setdefault(str(child["parent"].id), (identity, child))
    if set(anchors) != {str(i) for i in ids}:
        raise ValueError("dependency_section_not_indexed")
    return anchors


def acquire_dependencies(repository, selection, units, original_atoms, *, series=False, visible_locator=None):
    """Resolve literal selected-locator references; no model/Gold/network inputs.

    Only original eligible units underneath an explicitly selected published
    locator trigger reads. Same-version broad-recall background is not a new
    task requirement. Referenced descendants are read in full, never title-filtered.
    """
    if (
        selection.catalogue.bindings != tuple(repository.snapshot.bindings)
        or str(selection.catalogue.workspace_id) != repository.snapshot.workspace_id
        or str(selection.catalogue.scope.kb_id) != repository.snapshot.kb_id
    ):
        raise ValueError("dependency_snapshot_conflict")
    nodes_by_version = _nodes(repository)
    by_id = {str(n.id): n for ns in nodes_by_version.values() for n in ns}
    offered = {n.alias: n for n in selection.catalogue.nodes}
    selected = [offered[r.alias] for r in selection.routes]
    if visible_locator is not None:
        # The coordinated-reference caller supplies a complete unit already in
        # the base Pack. Reuse the offered immutable locator to resolve its edge.
        selected = [n for n in offered.values() if str(n.node_id) == visible_locator]
        if len(selected) != 1 or len(units) != 1 or units[0]["parent_id"] != visible_locator:
            raise ValueError("dependency_visible_locator_identity")
    for locator in selected:
        actual = by_id.get(str(locator.node_id))
        if (
            actual is None
            or str(actual.artifact_id) != repository.snapshot.bindings[locator.source_index].artifact_id
            or actual.kind != locator.kind
            or actual.number != locator.number
            or actual.title != locator.title
            or actual.confidence != "VERIFIED_RULE"
            or digest(actual.content_ids) != locator.content_ids_sha256
        ):
            raise ValueError("dependency_selected_locator_identity")
    atoms = dict(original_atoms)
    references: dict[tuple[str, str, str | None, bool], dict] = {}
    for unit in units:
        parent = by_id.get(unit["parent_id"])
        if not parent or not any(
            _under(parent, str(n.node_id), by_id)
            for n in selected
            if str(parent.artifact_id) == repository.snapshot.bindings[n.source_index].artifact_id
        ):
            continue
        ids = unit["evidence_ids"]
        if not ids or len(ids) > 24 or not set(ids) <= set(parent.content_ids):
            raise ValueError("dependency_origin_membership")
        text = "\n".join(atoms[e].text for e in ids)
        if unit["text"] != text or unit["unit_id"] != "unit-" + digest(
            dict(parent=str(parent.id), evidence=ids)
        ):
            raise ValueError("dependency_origin_identity")
        versions = {str(atoms[e].version_id) for e in ids}
        if len(versions) != 1:
            raise ValueError("dependency_origin_version")
        version = next(iter(versions))
        for match in REFERENCE.finditer(text):
            # The optional external grammar must never silently downgrade an
            # explicit but unsupported external target to a local section.
            unsupported_external = not match[2] and bool(re.match(r"\s+of\b", text[match.end() :], re.I))
            key = (version, match[1], match[2], unsupported_external)
            references.setdefault(
                key,
                dict(
                    origin_unit_id=unit["unit_id"],
                    origin_parent_id=str(parent.id),
                    origin_evidence_ids=ids,
                    source_version_id=version,
                    section=match[1],
                    tag=match[2],
                    **({"unsupported_external": True} if unsupported_external else {}),
                ),
            )
    if len(references) > 16:
        raise DependencyBudgetRejected("dependency_reference_discovery_limit", len(references), 16)
    if not references:
        return [], {}, dict(references=[], unresolved=[], read_atom_count=0)
    metadata_ids = set()
    for ns in nodes_by_version.values():
        for node in ns:
            if (node.kind == "page" and node.page_start == 0) or (
                node.confidence == "VERIFIED_RULE" and "references" in node.title.casefold()
            ):
                metadata_ids.update(node.content_ids)
    if len(metadata_ids) > 512:
        raise DependencyBudgetRejected("dependency_identity_read_limit", len(metadata_ids), 512)
    _read(repository, metadata_ids, atoms)
    bibliography = {v: _bibliography(ns, atoms, series=series) for v, ns in nodes_by_version.items()}
    identities = {v: _identity(ns, atoms) for v, ns in nodes_by_version.items()}
    resolved, unresolved = [], []
    for ref in references.values():
        if ref.get("unsupported_external"):
            unresolved.append(dict(ref, reason="UNSUPPORTED_EXPLICIT_EXTERNAL_REFERENCE"))
            continue
        target = ref["source_version_id"]
        mapping = []
        identity_ids = []
        if ref["tag"]:
            entries = bibliography[target].get(ref["tag"], [])
            matches = []
            if len(entries) == 1:
                entry = entries[0]
                matches = [
                    v
                    for v, (number, ids) in identities.items()
                    if number == entry["rfc"] and any(_normal(atoms[e].text) == entry["title"] for e in ids)
                ]
            if len(matches) != 1:
                unresolved.append(dict(ref, reason="NO_UNIQUE_AUTHORIZED_LITERAL_SOURCE_IDENTITY"))
                continue
            target = matches[0]
            mapping = entries[0]["evidence_ids"]
            identity_ids = identities[target][1]
        ns = nodes_by_version[target]
        roots = [
            n
            for n in ns
            if n.number == ref["section"]
            and n.confidence == "VERIFIED_RULE"
            and n.kind in {"section", "clause", "annex"}
        ]
        if len(roots) != 1:
            unresolved.append(dict(ref, reason="NO_UNIQUE_PUBLISHED_SECTION"))
            continue
        subtree = [n for n in ns if _under(n, str(roots[0].id), by_id) and n.content_ids]
        if any(n.confidence != "VERIFIED_RULE" for n in subtree):
            raise ValueError("dependency_subtree_bound_or_confidence")
        if len(subtree) > 16:
            raise DependencyBudgetRejected("dependency_subtree_node_limit", len(subtree), 16)
        ids = list(dict.fromkeys(e for n in subtree for e in n.content_ids))
        resolved.append(
            dict(
                ref,
                target_version_id=target,
                bibliography_evidence_ids=mapping,
                identity_evidence_ids=identity_ids,
                node_ids=[str(n.id) for n in subtree],
                evidence_ids=ids,
            )
        )
    if len(resolved) > dependency_envelope()["resolved_reference_limit"]:
        raise DependencyBudgetRejected(
            "dependency_resolved_reference_limit",
            len(resolved),
            dependency_envelope()["resolved_reference_limit"],
        )
    dependency_ids = list(dict.fromkeys(e for r in resolved for e in r["evidence_ids"]))
    if len(dependency_ids) > dependency_envelope()["added_atom_limit"]:
        raise DependencyBudgetRejected(
            "dependency_atom_limit", len(dependency_ids), dependency_envelope()["added_atom_limit"]
        )
    _read(repository, dependency_ids, atoms)
    quote_chars = sum(len(atoms[e].text) for e in dependency_ids)
    if quote_chars > dependency_envelope()["added_quote_character_limit"]:
        raise DependencyBudgetRejected(
            "dependency_quote_character_limit",
            quote_chars,
            dependency_envelope()["added_quote_character_limit"],
        )
    anchors = {}
    for ref in resolved:
        anchors.update(
            _section_children(repository, [by_id[i] for i in ref["node_ids"]], ref["target_version_id"])
        )
    return (
        resolved,
        {e: atoms[e] for e in dependency_ids},
        dict(
            references=resolved,
            unresolved=unresolved,
            dependency_child_ids=list(dict.fromkeys(a[0] for a in anchors.values())),
            read_atom_count=len(atoms.keys() - original_atoms.keys()),
            aggregate_read_atom_count=len(atoms),
            anchors=anchors,
        ),
    )


def _encoded(snapshot, spans, quotes, missing, parts=None):
    bindings = {b.version_id: b for b in snapshot.bindings}
    versions = list(dict.fromkeys(s.version_id for s in spans))
    labels = {v: f"S{i}" for i, v in enumerate(versions, 1)}
    return json.dumps(
        dict(
            sources=[prompt_source(bindings[v], labels[v]) for v in versions],
            source_gaps=missing,
            evidence=[
                dict(label=s.label, source=labels[s.version_id], text=quotes[s.evidence_id]) for s in spans
            ],
            **(parts or {}),
        ),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def dependency_token_counts(model, texts):
    """Count each complete string with the same pinned, non-truncating BGE.

    The existing context endpoint accepts 12,000 characters; the existing
    offset-validating tokenizer endpoint accepts 16,384. Neither endpoint nor
    model limits change. A long string is never split or estimated from parts.
    """
    if any(not isinstance(t, str) or not 0 < len(t) <= 16384 for t in texts):
        raise ValueError("dependency_tokenization_text_limit")
    result: list[dict | None] = [None] * len(texts)
    for long_text, tokenizer in ((False, ContextTokenizer(model)), (True, GatewayTokenizer(model))):
        batch = [(i, t) for i, t in enumerate(texts) if (len(t) > 12000) == long_text]
        if batch:
            counts = tokenizer.count([t for _, t in batch])
            for (i, _), value in zip(batch, counts, strict=True):
                result[i] = {"bge": value["bge"]}
    return result


def _append_source_dependencies(retriever, chunks, units, atoms, *, counter=None):
    repository = retriever.repository
    if retriever.capacity_profile != "whole-rules-v1":
        raise ValueError("source_dependencies_require_whole_rules_base")
    series = getattr(retriever, "bibliography_series", False)
    references, additional, acquisition = acquire_dependencies(
        repository, retriever.selection, units, atoms, series=series
    )
    return _install_dependency_pack(
        retriever, chunks, references, additional, acquisition, _envelope(series), counter=counter
    )


def _install_dependency_pack(
    retriever, chunks, references, additional, acquisition, envelope, *, counter=None, extra_groups=()
):
    base, repository = retriever.pack, retriever.repository
    if not references:
        retriever.source_dependency_acquisition = {k: v for k, v in acquisition.items() if k != "anchors"}
        return chunks
    material = {str(c.id): c for c in chunks} | additional
    old_ids = {s.evidence_id for s in base.spans}
    new_ids = [i for i in additional if i not in old_ids]
    if not new_ids:
        retriever.source_dependency_acquisition = {k: v for k, v in acquisition.items() if k != "anchors"}
        return chunks
    if len(base.spans) + len(new_ids) > envelope["combined_atom_limit"]:
        raise DependencyBudgetRejected(
            "dependency_combined_atom_limit", len(base.spans) + len(new_ids), envelope["combined_atom_limit"]
        )
    anchors = acquisition.pop("anchors")
    groups = [
        (node_id, *anchors[node_id], anchors[node_id][1]["parent"].content_ids)
        for ref in references
        for node_id in ref["node_ids"]
    ]
    for node_id, anchor, child, evidence_ids, origin_atoms in extra_groups:
        material.update(origin_atoms)
        groups.append((node_id, anchor, child, evidence_ids))
    lookup = {b.version_id: b for b in repository.snapshot.bindings}
    spans = list(base.spans)
    for node_id, anchor, child, evidence_ids in groups:
        pages = {b["page_index"] for e in child["span_ids"] for b in material[e].evidence["boxes"]}
        for eid in evidence_ids:
            if eid in old_ids:
                continue
            old_ids.add(eid)
            row = additional[eid]
            spans.append(
                PackSpan(
                    label=f"E{len(spans) + 1}",
                    evidence_id=eid,
                    document_id=lookup[str(row.version_id)].document_id,
                    version_id=str(row.version_id),
                    parent_id=node_id,
                    seed_child_id=anchor,
                    origin="seed" if eid in child["span_ids"] else "sibling",
                    cross_page=not {b["page_index"] for b in row.evidence["boxes"]} <= pages,
                    budget_before=base.seed_chars,
                    budget_after=union_chars(material[i] for i in old_ids),
                )
            )
    selected_docs = list(dict.fromkeys(s.document_id for s in spans))
    missing = [d for d in base.source_coverage.requested if d not in selected_docs]
    parts = None
    if any(d.get("reason") == PART_IDENTITY_REVISION for d in base.decisions):
        versions = list(dict.fromkeys(s.version_id for s in spans))
        labels = {v: f"S{i}" for i, v in enumerate(versions, 1)}
        parts = prompt_source_parts(
            (
                s.label,
                labels[s.version_id],
                material[s.evidence_id].evidence["block_id"],
                material[s.evidence_id].evidence.get("normalizer_revision", ""),
            )
            for s in spans
        )
    encoded = _encoded(repository.snapshot, spans, {e: r.text for e, r in material.items()}, missing, parts)
    if len(encoded) > envelope["serialized_character_limit"]:
        raise DependencyBudgetRejected(
            "dependency_serialized_character_limit", len(encoded), envelope["serialized_character_limit"]
        )
    quote_text = "\n".join(material[s.evidence_id].text for s in spans)
    counts = (counter or dependency_token_counts)(retriever.model, [encoded, quote_text])
    if counts[0]["bge"] > envelope["final_token_proxy_limit"]:
        raise DependencyBudgetRejected(
            "dependency_final_token_proxy_limit",
            counts[0]["bge"],
            envelope["final_token_proxy_limit"],
            context=dict(
                encoded_sha256=text_digest(encoded),
                quote_text_sha256=text_digest(quote_text),
                recorded_token_counts=counts,
            ),
        )
    receipt = dict(
        reason=REVISION,
        envelope=envelope,
        acquisition=acquisition,
        base=dict(
            span_count=len(base.spans),
            seed_child_ids=list(base.seed_child_ids),
            source_coverage=base.source_coverage.model_dump(),
            metrics={
                k: getattr(base, k)
                for k in (
                    "seed_chars",
                    "seed_spans",
                    "seed_tokens",
                    "added_chars",
                    "serialized_chars",
                    "serialized_tokens",
                )
            },
            prompt_sha256=text_digest(base.prompt_json),
            decision_count=len(base.decisions),
        ),
    )
    retriever.pack = base.model_copy(
        update=dict(
            spans=spans,
            seed_child_ids=list(dict.fromkeys(base.seed_child_ids + acquisition["dependency_child_ids"])),
            source_coverage=SourceCoverage(
                requested=base.source_coverage.requested,
                eligible=list(dict.fromkeys(base.source_coverage.eligible + selected_docs)),
                selected=selected_docs,
                missing=missing,
                coverage_unmet=bool(missing) or base.evidence_mode == "compare" and len(selected_docs) < 2,
            ),
            seed_chars=union_chars(material[s.evidence_id] for s in spans),
            seed_spans=len(spans),
            seed_tokens=counts[1]["bge"],
            added_chars=0,
            serialized_chars=len(encoded),
            serialized_tokens=counts[0]["bge"],
            prompt_json=encoded,
            decisions=[*base.decisions, receipt],
        )
    )
    retriever.source_dependency_acquisition = acquisition
    return [material[s.evidence_id] for s in spans]


def append_source_dependencies(retriever, chunks, units, atoms):
    """Decline the entire optional expansion on a typed budget refusal only.

    No referenced section is truncated or selected by a task-specific fallback.
    The already validated ranked base and every original bound remain intact.
    """
    base = retriever.pack
    before = digest(base)
    try:
        return _append_source_dependencies(retriever, chunks, units, atoms)
    except DependencyBudgetRejected as exc:
        if digest(retriever.pack) != before:
            raise ValueError("dependency_base_mutated_during_rejection") from None
        receipt = dict(
            reason=OMISSION_REVISION,
            status="NOT_ADMITTED",
            envelope=_envelope(getattr(retriever, "bibliography_series", False)),
            rejection=exc.receipt(),
            base_pack_sha256=before,
            origin_units=[
                {key: unit[key] for key in ("unit_id", "parent_id", "evidence_ids")} for unit in units
            ],
            original_atom_ids=sorted(atoms),
        )
        retriever.pack = base.model_copy(update=dict(decisions=[*base.decisions, receipt]))
        retriever.source_dependency_acquisition = dict(
            references=[],
            unresolved=[
                dict(
                    reason=exc.code,
                    observed=exc.observed,
                    limit=exc.limit,
                    scope="ALL_OPTIONAL_COMPLETE_REFERENCE_READS_NOT_ADMITTED",
                )
            ],
            status="NOT_ADMITTED",
            rejection=exc.receipt(),
            boundary="Entire optional complete-reference expansion declined; original base unchanged; no semantic completeness assertion",
        )
        return chunks


def _omission_base(pack):
    receipts = [d for d in pack.decisions if d.get("reason") == OMISSION_REVISION]
    if not receipts:
        return None
    receipt = receipts[0]
    if (
        len(receipts) != 1
        or pack.decisions[-1] != receipt
        or any(d.get("reason") == REVISION for d in pack.decisions)
        or set(receipt)
        != {
            "reason",
            "status",
            "envelope",
            "rejection",
            "base_pack_sha256",
            "origin_units",
            "original_atom_ids",
        }
        or receipt["status"] != "NOT_ADMITTED"
    ):
        raise ValueError("dependency_omission_receipt_invalid")
    if _receipt_profile(receipt) in {LINKED_RULE_PROFILE, COORDINATED_REFERENCE_PROFILE}:
        raise ValueError("dependency_omission_receipt_invalid")
    base = pack.model_copy(update=dict(decisions=pack.decisions[:-1]))
    if digest(base) != receipt["base_pack_sha256"]:
        raise ValueError("dependency_omission_base_changed")
    return base


def dependency_base(material):
    """Reconstruct and independently validate the unchanged base, never rescore it."""
    if _omission_base(material.pack) is not None:
        return None  # The normal base capacity/identity validators still apply.
    receipts = [d for d in material.pack.decisions if d.get("reason") == REVISION]
    if not receipts:
        return None
    if len(receipts) != 1:
        raise ValueError("dependency_envelope_receipt")
    receipt = receipts[0]
    profile = _receipt_profile(receipt)
    base, pack = receipt["base"], material.pack
    n = base["span_count"]
    if type(n) is not int or not 0 < n <= 64 or n >= len(pack.spans):
        raise ValueError("dependency_base_span_count")
    ids = [s.evidence_id for s in pack.spans[n:]]
    proof = receipt["acquisition"]
    proof_ids = [e for ref in proof["references"] for e in ref["evidence_ids"]]
    if profile == LINKED_RULE_PROFILE:
        proof_ids.extend(proof["linked_origin"]["evidence_ids"])
    elif "linked_origin" in proof:
        raise ValueError("dependency_linked_origin_profile")
    if profile == COORDINATED_REFERENCE_PROFILE:
        members = proof["coordinated"]["sections"]
        if not isinstance(members, list) or len(members) != 2:
            raise ValueError("dependency_coordinated_membership")
        proof_ids.extend(e for group in members for e in group["evidence_ids"])
    elif "coordinated" in proof:
        raise ValueError("dependency_coordinated_profile")
    proof_ids = list(dict.fromkeys(proof_ids))
    expected_added = [e for e in proof_ids if e not in {s.evidence_id for s in pack.spans[:n]}]
    if (
        ids != expected_added
        or len(ids) > dependency_envelope()["added_atom_limit"]
        or len(receipt["acquisition"]["references"]) > dependency_envelope()["resolved_reference_limit"]
        or pack.seed_child_ids
        != list(dict.fromkeys(base["seed_child_ids"] + receipt["acquisition"]["dependency_child_ids"]))
        or len(pack.decisions) != base["decision_count"] + 1
        or pack.decisions[-1] != receipt
    ):
        raise ValueError("dependency_membership_receipt")
    quotes = {str(c.evidence_id): c.span.quote for c in material.citations}
    if sum(len(quotes[e]) for e in ids) > dependency_envelope()["added_quote_character_limit"]:
        raise ValueError("dependency_added_quote_limit")
    coverage = SourceCoverage.model_validate(base["source_coverage"])
    parts = None
    if any(d.get("reason") == PART_IDENTITY_REVISION for d in pack.decisions[: base["decision_count"]]):
        versions = list(dict.fromkeys(s.version_id for s in pack.spans[:n]))
        labels = {v: f"S{i}" for i, v in enumerate(versions, 1)}
        parts = prompt_source_parts(
            (c.label, labels[str(c.document_version_id)], c.span.block_id, c.span.normalizer_revision)
            for c in material.citations[:n]
        )
    encoded = _encoded(material.snapshot, pack.spans[:n], quotes, coverage.missing, parts)
    if text_digest(encoded) != base["prompt_sha256"] or len(encoded) != base["metrics"]["serialized_chars"]:
        raise ValueError("dependency_base_content_changed")
    return material.model_copy(
        update=dict(
            pack=pack.model_copy(
                update=dict(
                    spans=pack.spans[:n],
                    seed_child_ids=base["seed_child_ids"],
                    source_coverage=coverage,
                    prompt_json=encoded,
                    decisions=pack.decisions[: base["decision_count"]],
                    **base["metrics"],
                )
            ),
            citations=material.citations[:n],
        )
    )


def verify_dependencies(repository, pack, atoms):
    """Durable acceptance re-resolves the literal source and full subtree proof."""
    if (base := _omission_base(pack)) is not None:
        _verify_omission(repository, pack.decisions[-1], base, atoms)
        return
    receipts = [d for d in pack.decisions if d.get("reason") == REVISION]
    if not receipts:
        return
    from citeweave.navigation_contract import NavigationSelection

    plans = [d for d in pack.decisions if d.get("reason") == "published_node_queries_v1"]
    if len(plans) != 1:
        raise ValueError("dependency_original_selection_missing")
    selection = NavigationSelection.model_validate(plans[0]["selection"])
    expected = receipts[0]["acquisition"]
    profile = _receipt_profile(receipts[0])
    if profile == COORDINATED_REFERENCE_PROFILE:
        from citeweave.navigation_coordinated_references import verify_coordinated_reference

        verify_coordinated_reference(repository, selection, pack, atoms, receipts[0])
        return
    units = {}
    proof_ids = {e for r in expected["references"] for e in r["origin_evidence_ids"]}
    _read(repository, proof_ids, atoms)
    for ref in expected["references"]:
        units[ref["origin_unit_id"]] = dict(
            unit_id=ref["origin_unit_id"],
            parent_id=ref["origin_parent_id"],
            evidence_ids=ref["origin_evidence_ids"],
            text="\n".join(atoms[e].text for e in ref["origin_evidence_ids"]),
        )
    actual, _, audit = acquire_dependencies(
        repository, selection, list(units.values()), atoms, series=profile != REVISION
    )
    if actual != expected["references"]:
        raise ValueError("dependency_published_proof_conflict")
    expected_anchors = audit["dependency_child_ids"]
    if profile == LINKED_RULE_PROFILE:
        from citeweave.navigation_linked_rule import verify_linked_origin

        anchor = verify_linked_origin(repository, pack, atoms, units, expected, audit)
        expected_anchors = list(dict.fromkeys([*expected_anchors, anchor]))
    if expected_anchors != expected["dependency_child_ids"]:
        raise ValueError("dependency_published_proof_conflict")


def _verify_omission(repository, receipt, base, atoms):
    """Reproduce the resource refusal from immutable inputs, without a model call."""
    from types import SimpleNamespace

    from citeweave.navigation_contract import NavigationSelection

    plans = [d for d in base.decisions if d.get("reason") == "published_node_queries_v1"]
    if len(plans) != 1:
        raise ValueError("dependency_original_selection_missing")
    selection = NavigationSelection.model_validate(plans[0]["selection"])
    ids = receipt["original_atom_ids"]
    if (
        not isinstance(ids, list)
        or not ids
        or len(ids) > ATOM_READ_LIMIT
        or any(not isinstance(e, str) for e in ids)
        or sorted(set(ids)) != ids
        or not {s.evidence_id for s in base.spans} <= set(ids)
    ):
        raise ValueError("dependency_omission_atoms_invalid")
    _read(repository, ids, atoms)
    original = {eid: atoms[eid] for eid in ids}
    offered = receipt["origin_units"]
    if not isinstance(offered, list) or not 0 < len(offered) <= 60:
        raise ValueError("dependency_omission_units_invalid")
    units = []
    for unit in offered:
        if (
            not isinstance(unit, dict)
            or set(unit) != {"unit_id", "parent_id", "evidence_ids"}
            or not isinstance(unit["evidence_ids"], list)
            or not 0 < len(unit["evidence_ids"]) <= 24
            or not set(unit["evidence_ids"]) <= original.keys()
        ):
            raise ValueError("dependency_omission_units_invalid")
        units.append(dict(unit, text="\n".join(original[e].text for e in unit["evidence_ids"])))

    def recorded_counter(model, texts):
        context = receipt["rejection"]["context"]
        if set(context) != {"encoded_sha256", "quote_text_sha256", "recorded_token_counts"} or [
            text_digest(t) for t in texts
        ] != [context["encoded_sha256"], context["quote_text_sha256"]]:
            raise ValueError("dependency_omission_token_input_conflict")
        counts = context["recorded_token_counts"]
        if (
            not isinstance(counts, list)
            or len(counts) != 2
            or any(
                not isinstance(c, dict) or set(c) != {"bge"} or type(c["bge"]) is not int or c["bge"] < 0
                for c in counts
            )
        ):
            raise ValueError("dependency_omission_token_counts_invalid")
        # As for existing accepted Pack metrics, this is recorded tokenizer telemetry,
        # bound to the exact immutable strings; it is not a second model execution.
        return counts

    retriever = SimpleNamespace(
        pack=base,
        repository=repository,
        selection=selection,
        capacity_profile="whole-rules-v1",
        model=None,
        bibliography_series=_receipt_profile(receipt) == SERIES_PROFILE,
    )
    chunks = [original[s.evidence_id] for s in base.spans]
    try:
        _append_source_dependencies(retriever, chunks, units, original, counter=recorded_counter)
    except DependencyBudgetRejected as exc:
        if exc.receipt() != receipt["rejection"]:
            raise ValueError("dependency_omission_rejection_conflict") from None
        return
    raise ValueError("dependency_omission_not_reproduced")
