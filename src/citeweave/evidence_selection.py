"""Whole-atom seed selection and bounded, confidence-aware Parent projection."""

import json
from copy import copy
from fractions import Fraction
from hashlib import sha256

from citeweave.query_evidence import EvidencePack, PackSpan, SourceCoverage
from citeweave.source_metadata import prompt_source
from citeweave.source_parts import PART_IDENTITY_RECEIPT, prompt_source_parts
from citeweave.trace import network_timeout


def whole_rules_capacity_decision():
    """Explicit selector bounds; this receipt never grants runtime permission."""
    return dict(
        reason="navigation_pack_capacity_v1",
        profile="whole-rules-v1",
        parent_expansion=False,
        anchor_limit=8,
        derived_unit_limit=12,
        seed_atom_limit=64,
        seed_character_limit=3750,
        seed_token_proxy_limit=1024,
        final_atom_limit=96,
        serialized_character_limit=6400,
        final_token_proxy_limit=2304,
    )


def rule_extension_capacity_decision():
    """One opt-in capacity envelope; ranking and source authority stay unchanged."""
    return dict(
        reason="navigation_pack_capacity_v1",
        profile="rule-extension-v1",
        parent_expansion=False,
        anchor_limit=12,
        derived_unit_limit=14,
        seed_atom_limit=80,
        seed_character_limit=4800,
        seed_token_proxy_limit=1536,
        final_atom_limit=96,
        serialized_character_limit=9000,
        final_token_proxy_limit=3072,
    )


def page(atom):
    if not atom.evidence["boxes"] and str(atom.evidence.get("normalizer_revision", "")).startswith(
        "native-ooxml-source-locators-"
    ):
        return None
    return atom.evidence["boxes"][0]["page_index"]


def native_part(atom):
    if page(atom) is not None:
        return None
    part, separator, _ = atom.evidence["block_id"].partition(":")
    if not part or not separator:
        raise ValueError("native_evidence_locator_invalid")
    return str(atom.version_id), part


def interval(atom):
    e = atom.evidence
    return (str(atom.version_id), e["block_id"]), e["start_offset"], e["end_offset"]


def union_chars(atoms):
    groups: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for atom in atoms:
        key, start, end = interval(atom)
        groups.setdefault(key, []).append((start, end))
    total = 0
    for ranges in groups.values():
        last = -1
        for start, end in sorted(ranges):
            total += max(0, end - max(start, last))
            last = max(last, end)
    return total


def merge_atoms(current, incoming, atoms):
    """Keep existing identities; contained ranges use the complete original larger span.

    Partial overlaps cannot be displayed without clipping an atom, so fail closed on
    that proposal. Accepted Batch-2 children have zero overlap.
    """
    chosen, lineage = list(current), []
    for eid in incoming:
        if eid in chosen:
            lineage.append({"evidence_id": eid, "covered_by": eid})
            continue
        key, start, end = interval(atoms[eid])
        remove, covered = [], False
        for other in chosen:
            k, a, b = interval(atoms[other])
            if k != key or end <= a or b <= start:
                continue
            if a <= start and end <= b:
                lineage.append({"evidence_id": eid, "covered_by": other})
                covered = True
                break
            if start <= a and b <= end:
                remove.append(other)
                lineage.append({"evidence_id": other, "covered_by": eid})
            else:
                raise ValueError("partial_overlap_requires_unclipped_atom")
        if not covered:
            chosen = [i for i in chosen if i not in remove] + [eid]
    return chosen, lineage


def seed_order(ordered, candidates, snapshot):
    if snapshot.evidence_mode == "single":
        return [(i, "rank_order") for i in ordered]
    top = ordered[:12]
    sources = snapshot.requested_documents or list(dict.fromkeys(candidates[i].document_id for i in top))
    quota = []
    for source in sources:
        found = next((i for i in top if candidates[i].document_id == source), None)
        if found and found not in quota:
            quota.append(found)
        if len(quota) == 2:
            break
    return [(i, "source_quota_top12") for i in quota] + [(i, "rank_order") for i in ordered if i not in quota]


def select_evidence(
    ordered,
    candidates,
    children,
    repository,
    tokenizer,
    degraded=None,
    reason=None,
    seed_atoms=None,
    *,
    parent_expansion=True,
    fallback_line_continuation=False,
    fallback_paragraph_completion=False,
    paragraph_budget_order=False,
    fallback_open_boundary_completion=False,
    fallback_labelled_branch_completion=False,
    native_parent_completion=False,
    native_source_identity=False,
    seed_limit=None,
    seed_anchor_limit=None,
    capacity_profile="legacy-v1",
    ordinary_final_proxy=2048,
):
    boundary_mode = False
    # The explicit ordinary candidate allocates one more already-ranked seed
    # before Parent expansion. Reuse the original selector and every original
    # character/atom/token bound; navigation and explicit seed profiles retain
    # their own contracts. No query keywords or source-specific rule is used.
    if seed_limit is None and parent_expansion and capacity_profile == "legacy-v1":
        from citeweave.settings import settings

        if (
            settings().structural_source_corridor_sentence_completion
            and not settings().structural_source_corridor_completion
        ):
            raise ValueError("source_corridor_sentence_requires_corridor")
        if (
            settings().structural_scoped_clause_completion
            and settings().structural_source_corridor_completion
        ):
            raise ValueError("source_corridor_requires_original_seed_order")
        if settings().structural_scoped_clause_completion and repository.snapshot.evidence_mode == "single":
            if settings().structural_ordinary_seed_profile == "ranked-five-v1":
                seed_limit = 5
            else:
                boundary_mode = True
    if type(native_parent_completion) is not bool:
        raise ValueError("explicit_native_parent_completion_profile")
    if type(fallback_open_boundary_completion) is not bool or (
        fallback_open_boundary_completion and not (fallback_paragraph_completion and paragraph_budget_order)
    ):
        raise ValueError("open_boundary_completion_requires_paragraph_budget_order")
    if type(fallback_labelled_branch_completion) is not bool or (
        fallback_labelled_branch_completion and not (fallback_paragraph_completion and parent_expansion)
    ):
        raise ValueError("labelled_branch_completion_requires_physical_expansion")
    if type(native_source_identity) is not bool or native_source_identity and capacity_profile != "legacy-v1":
        raise ValueError("explicit_native_source_identity_profile")
    if capacity_profile not in ("legacy-v1", "whole-rules-v1", "rule-extension-v1"):
        raise ValueError("navigation_capacity_profile_invalid")
    if capacity_profile == "whole-rules-v1" and (
        parent_expansion is not False or seed_limit != 12 or seed_anchor_limit != 8
    ):
        raise ValueError("navigation_capacity_requires_derived_eight_anchor_selection")
    if capacity_profile == "rule-extension-v1" and (
        parent_expansion is not False or seed_limit != 14 or seed_anchor_limit != 12
    ):
        raise ValueError("navigation_capacity_requires_derived_twelve_anchor_selection")
    declaration = (
        rule_extension_capacity_decision()
        if capacity_profile == "rule-extension-v1"
        else whole_rules_capacity_decision()
        if capacity_profile == "whole-rules-v1"
        else None
    )
    seed_character_limit = declaration["seed_character_limit"] if declaration else 3200
    if ordinary_final_proxy not in (2048, 4096) or (
        ordinary_final_proxy != 2048
        and (
            declaration
            or not parent_expansion
            or len(repository.snapshot.bindings) != 1
            or degraded
            or seed_limit is not None
        )
    ):
        raise ValueError("ordinary_final_proxy_profile")
    final_token_limit = declaration["final_token_proxy_limit"] if declaration else ordinary_final_proxy
    seed_token_limit = declaration["seed_token_proxy_limit"] if declaration else 1024
    seed_atom_limit = declaration["seed_atom_limit"] if declaration else 64
    serialized_limit = declaration["serialized_character_limit"] if declaration else 6400
    snapshot = repository.snapshot
    # Reuse this run's already verified seed atoms. Read expansion atoms only
    # after selection, for the at-most-three Parents actually admitted.
    all_children = dict(children)
    atom_ids = {i for c in children.values() for i in c["span_ids"]}
    atoms = dict(seed_atoms) if seed_atoms is not None else repository.atoms(atom_ids)
    if set(atoms) != atom_ids:
        raise ValueError("seed_atom_membership_mismatch")
    selected, seeds, origins, decisions, seed_tokens = [], [], {}, [], 0
    physical_anchors: list[str] = []
    if declaration:
        decisions.append(declaration)
    base = None
    if capacity_profile == "rule-extension-v1":
        base_candidates = {key: copy(value) for key, value in candidates.items()}
        _, base = select_evidence(
            ordered,
            base_candidates,
            children,
            repository,
            tokenizer,
            degraded=degraded,
            reason=reason,
            seed_atoms=atoms,
            parent_expansion=False,
            seed_limit=12,
            seed_anchor_limit=8,
            capacity_profile="whole-rules-v1",
        )
        selected = [span.evidence_id for span in base.spans]
        seeds = list(base.seed_child_ids)
        seed_tokens = base.seed_tokens
        for span in base.spans:
            origins[span.evidence_id] = {
                key: getattr(span, key)
                for key in (
                    "seed_child_id",
                    "parent_id",
                    "origin",
                    "cross_page",
                    "budget_before",
                    "budget_after",
                )
            }
        decisions.extend(copy(d) for d in base.decisions if "evidence_id" in d and "covered_by" in d)
        for identity in seeds:
            candidates[identity].seed_rank = base_candidates[identity].seed_rank
            candidates[identity].selection_reason = base_candidates[identity].selection_reason
        decisions.append(
            dict(
                reason="navigation_rule_extension_base_v1",
                authority="application_selector_receipt_not_source_authority",
                base_profile="whole-rules-v1",
                base_prompt_sha256=sha256(base.prompt_json.encode("utf8")).hexdigest(),
                base_evidence_ids=selected[:],
                base_unit_ids=seeds[:],
                base_anchor_ids=list(dict.fromkeys(children[i]["selection_anchor_id"] for i in seeds)),
            )
        )
    source_lookup = {b.version_id: b for b in snapshot.bindings}
    eligible = list(dict.fromkeys(candidates[i].document_id for i in ordered[:12]))
    requested = snapshot.requested_documents or (eligible if snapshot.evidence_mode == "compare" else [])
    parent_priority: dict[str, int] = {}
    if base:
        for span in base.spans:
            parent_priority.setdefault(span.parent_id, len(parent_priority))

    def ordered_ids(ids, provenance):
        def key(eid):
            origin = provenance[eid]
            parent = all_children[origin["seed_child_id"]]["parent"]
            return (
                parent_priority.get(str(parent.id), 99),
                str(atoms[eid].version_id),
                parent.content_ids.index(eid) if eid in parent.content_ids else -1,
                eid,
            )

        return sorted(ids, key=key)

    def serialize(ids, provenance):
        ids = ordered_ids(ids, provenance)
        versions = list(dict.fromkeys(str(atoms[i].version_id) for i in ids))
        labels = {v: "S" + str(n) for n, v in enumerate(versions, 1)}
        selected_docs = {source_lookup[v].document_id for v in versions}
        missing = [d for d in requested if d not in selected_docs]
        value = dict(
            sources=[prompt_source(source_lookup[v], labels[v]) for v in versions],
            source_gaps=missing,
            evidence=[
                {"label": "E" + str(n), "source": labels[str(atoms[i].version_id)], "text": atoms[i].text}
                for n, i in enumerate(ids, 1)
            ],
        )
        if native_source_identity:
            value.update(
                prompt_source_parts(
                    (
                        f"E{n}",
                        labels[str(atoms[i].version_id)],
                        atoms[i].evidence["block_id"],
                        atoms[i].evidence.get("normalizer_revision", ""),
                    )
                    for n, i in enumerate(ids, 1)
                )
            )
        return ids, json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def fits(ids, provenance, seed=False):
        network_timeout(2)
        sorted_ids, encoded = serialize(ids, provenance)
        chars = union_chars(atoms[i] for i in ids)
        if (
            len(ids) > (seed_atom_limit if seed else 96)
            or len(encoded) > serialized_limit
            or (seed and chars > seed_character_limit)
        ):
            return False, 0, 0
        texts = [encoded]
        if seed:
            texts.append("\n".join(atoms[i].text for i in sorted_ids))
        counts = tokenizer.count(texts)
        return (
            counts[0]["bge"] <= (2048 if seed and not declaration else final_token_limit)
            and (not seed or counts[1]["bge"] <= seed_token_limit),
            counts[0]["bge"],
            counts[1]["bge"] if seed else 0,
        )

    selected_anchors = {children[i]["selection_anchor_id"] for i in seeds} if base else set()
    if seed_anchor_limit is not None:
        if (
            type(seed_anchor_limit) is not int
            or seed_anchor_limit
            not in ({12} if capacity_profile == "rule-extension-v1" else {1, 2, 3, 4, 5, 6, 8})
            or parent_expansion
            or seed_limit is None
        ):
            raise ValueError("explicit_derived_unit_anchor_profile")
        for child in children.values():
            anchor = child.get("selection_anchor_id")
            if not isinstance(anchor, str) or not anchor or anchor != str(child["row"].id):
                raise ValueError("derived_unit_actual_row_anchor_identity")
        decisions.append(
            dict(
                reason="explicit_unique_anchor_limit_v1",
                anchor_limit=seed_anchor_limit,
                derived_unit_limit=seed_limit,
                seed_atom_limit=seed_atom_limit,
                seed_character_limit=seed_character_limit,
                seed_token_proxy_limit=seed_token_limit,
                final_atom_limit=96,
                serialized_character_limit=serialized_limit,
                final_token_proxy_limit=final_token_limit,
            )
        )
    max_seeds = 6 if snapshot.evidence_mode == "compare" else 4
    if seed_limit is not None:
        max_explicit = 14 if capacity_profile == "rule-extension-v1" else 12
        if type(seed_limit) is not int or not 1 <= seed_limit <= (
            max_explicit if seed_anchor_limit is not None else 6
        ):
            raise ValueError("explicit_seed_limit")
        max_seeds = seed_limit
        decisions.append(dict(reason="explicit_seed_limit_v1", limit=max_seeds))
    seed_entries = seed_order(ordered, candidates, snapshot)
    boundary = None
    if boundary_mode and degraded is None:
        from citeweave.ranked_boundary import priority

        boundary = priority(ordered, children, atoms)
        if boundary:
            following = boundary["successor_child_id"]
            seed_entries = [
                seed_entries[0],
                (following, "open_boundary_successor"),
                *(entry for entry in seed_entries[1:] if entry[0] != following),
            ]
    for identity, why in seed_entries:
        candidate, child = candidates[identity], children[identity]
        if identity in seeds:
            continue
        if len(seeds) == max_seeds:
            candidate.selection_reason = "seed_count_limit"
            continue
        anchor = child["selection_anchor_id"] if seed_anchor_limit is not None else identity
        if (
            seed_anchor_limit is not None
            and anchor not in selected_anchors
            and len(selected_anchors) == seed_anchor_limit
        ):
            candidate.selection_reason = "unique_anchor_count_limit"
            continue
        try:
            proposal, lineage = merge_atoms(selected, child["span_ids"], atoms)
        except ValueError:
            candidate.selection_reason = "partial_overlap"
            continue
        if base and not set(selected) <= set(proposal):
            candidate.selection_reason = "monotonic_evidence_identity_replacement_rejected"
            continue
        if proposal == selected:
            candidate.selection_reason = "duplicate_coverage"
            decisions.extend(lineage)
            continue
        parent_id = str(child["parent"].id)
        parent_priority.setdefault(parent_id, len(parent_priority))
        before = union_chars(atoms[i] for i in selected)
        proposed_origins = dict(origins)
        for eid in proposal:
            proposed_origins.setdefault(
                eid,
                dict(
                    seed_child_id=identity,
                    parent_id=parent_id,
                    origin="seed",
                    cross_page=False,
                    budget_before=before,
                    budget_after=union_chars(atoms[i] for i in proposal),
                ),
            )
        accepted, _, tokens = fits(proposal, proposed_origins, seed=True)
        if not accepted:
            candidate.selection_reason = "evidence_budget"
            continue
        selected, origins, seed_tokens = proposal, proposed_origins, tokens
        seeds.append(identity)
        selected_anchors.add(anchor)
        candidate.seed_rank = len(seeds)
        candidate.selection_reason = why
        decisions.extend(lineage)
    if boundary and seeds[:2] == [boundary["leader_child_id"], boundary["successor_child_id"]]:
        decisions.append(boundary)
    seed_chars, seed_spans = union_chars(atoms[i] for i in selected), len(selected)
    seed_ids = list(selected)
    # One anchor per Parent; round-robin headings, previous, next, at most three Parents.
    anchors: list[str] = []
    seen = set()
    for identity in seeds:
        parent = children[identity]["parent"]
        if str(parent.id) not in seen and len(anchors) < 3:
            seen.add(str(parent.id))
            anchors.append(identity)
    if not degraded and parent_expansion:
        if native_parent_completion and seeds:
            # Complete the primary published node BEFORE optional neighbor
            # prefixes spend the same old budget. Never clip its if/else body.
            from citeweave.conversation_contract import CoreConflict
            from citeweave.source_windows import first_closed_control_prefix, node_owned_members

            primary = seeds[0]
            parent = children[primary]["parent"]
            if getattr(parent, "kind", "").startswith("native_"):
                audit = dict(
                    reason="bounded_native_primary_parent_v1",
                    seed_child_id=primary,
                    parent_id=str(parent.id),
                    physical_membership="OWN_NODE_EXCLUDES_DESCENDANTS",
                    semantic_completeness="NOT_ASSESSED",
                    retained=False,
                )
                try:
                    incoming = node_owned_members(parent)
                except CoreConflict as exc:
                    audit["unavailable"] = str(exc)
                else:
                    if missing_atoms := set(incoming) - atoms.keys():
                        atoms.update(repository.atoms(missing_atoms))
                    original_parts = {native_part(atoms[i]) for i in children[primary]["span_ids"]}
                    if {native_part(atoms[i]) for i in incoming} != original_parts:
                        raise ValueError("native_parent_source_part_conflict")
                    before = union_chars(atoms[i] for i in selected)

                    def native_proposal(members):
                        proposal, lineage = merge_atoms(selected, members, atoms)
                        after = union_chars(atoms[i] for i in proposal)
                        proposed_origins = dict(origins)
                        for eid in proposal:
                            proposed_origins.setdefault(
                                eid,
                                dict(
                                    seed_child_id=primary,
                                    parent_id=str(parent.id),
                                    origin="sibling",
                                    cross_page=False,
                                    budget_before=before,
                                    budget_after=after,
                                ),
                            )
                        admitted = (
                            set(selected) <= set(proposal)
                            and sum(len(atoms[i].text.encode("utf8")) for i in members) <= 6000
                            and after - seed_chars <= min(seed_chars, 3200)
                            and fits(proposal, proposed_origins)[0]
                        )
                        return proposal, lineage, proposed_origins, admitted

                    proposal, lineage, proposed_origins, admitted = native_proposal(incoming)
                    if not admitted:
                        unit = first_closed_control_prefix(incoming, atoms)
                        if unit and len(unit) < len(incoming):
                            proposal, lineage, proposed_origins, admitted = native_proposal(unit)
                            if admitted:
                                incoming = unit
                                audit["physical_membership"] = "FIRST_CLOSED_CONTROL_UNIT_WITH_SOURCE_INTRO"
                    if admitted:
                        selected, origins = proposal, proposed_origins
                        decisions.extend(lineage)
                    audit.update(retained=admitted, original_member_ids=incoming, cap_increased=False)
                decisions.append(audit)
        if native_source_identity and any(
            getattr(children[i]["parent"], "kind", "").startswith("native_") for i in seeds
        ):
            from citeweave.source_windows import first_source_units

            for anchor, child in repository.frontmatter_children().items():
                if len(set(seeds + physical_anchors + [anchor])) > 6:
                    break
                parent = child["parent"]
                members = list(dict.fromkeys(parent.content_ids))
                scan = members[:16]
                if missing_atoms := set(scan) - atoms.keys():
                    atoms.update(repository.atoms(missing_atoms))
                incoming = first_source_units(members, atoms)
                if not incoming:
                    continue
                parts = {native_part(atoms[i]) for i in incoming}
                if None in parts or len(parts) != 1:
                    raise ValueError("native_frontmatter_source_part_conflict")
                all_children[anchor] = child
                previous_priority = parent_priority.get(str(parent.id))
                parent_priority[str(parent.id)] = -1
                before = union_chars(atoms[i] for i in selected)
                proposal, lineage = merge_atoms(selected, incoming, atoms)
                after = union_chars(atoms[i] for i in proposal)
                proposed_origins = dict(origins)
                for eid in proposal:
                    proposed_origins.setdefault(
                        eid,
                        dict(
                            seed_child_id=anchor,
                            parent_id=str(parent.id),
                            origin="sibling",
                            cross_page=False,
                            budget_before=before,
                            budget_after=after,
                        ),
                    )
                if not (
                    set(selected) <= set(proposal)
                    and after - seed_chars <= min(seed_chars, 3200)
                    and fits(proposal, proposed_origins)[0]
                ):
                    decisions.append(
                        dict(reason="native_frontmatter_not_admitted_v1", anchor_child_id=anchor)
                    )
                    if previous_priority is None:
                        parent_priority.pop(str(parent.id))
                    else:
                        parent_priority[str(parent.id)] = previous_priority
                    continue
                selected, origins = proposal, proposed_origins
                decisions.extend(lineage)
                if anchor not in seeds:
                    physical_anchors.append(anchor)
                decisions.append(
                    dict(
                        reason="native_frontmatter_read_v1",
                        anchor_child_id=anchor,
                        parent_id=str(parent.id),
                        original_member_ids=incoming,
                        role="PHYSICAL_OPENING_SOURCE_UNITS_NOT_RANKED_OR_SEMANTIC_PROOF",
                        cap_increased=False,
                    )
                )
        neighbor_seeds = list(anchors)
        if fallback_line_continuation or fallback_paragraph_completion:
            neighbor_seeds.extend(i for i in seeds if i not in neighbor_seeds)
        neighbors = (
            repository.neighbors([children[i] for i in neighbor_seeds], radius=8)
            if fallback_paragraph_completion
            else repository.neighbors([children[i] for i in neighbor_seeds])
        )
        all_children.update(neighbors)
        added_ids = {i for c in neighbors.values() for i in c["span_ids"]}
        added_ids.update(i for anchor in anchors for i in children[anchor]["parent"].heading_ids)
        if missing_atoms := added_ids - set(atoms):
            atoms.update(repository.atoms(missing_atoms))
        for round_number in range(3):
            for identity in anchors:
                child = children[identity]
                parent, row = child["parent"], child["row"]
                if parent.confidence == "FALLBACK_PAGE":
                    decisions.append(dict(seed_child_id=identity, reason="fallback_page_seed_only"))
                    continue
                if round_number == 0:
                    incoming, origin = parent.heading_ids, "heading"
                else:
                    neighbor = next(
                        (
                            c
                            for c in neighbors.values()
                            if c["row"].parent_node_id == row.parent_node_id
                            and c["row"].ordinal == row.ordinal + (-1 if round_number == 1 else 1)
                        ),
                        None,
                    )
                    incoming, origin = (neighbor["span_ids"] if neighbor else []), "sibling"
                seed_pages = {page(atoms[i]) for i in child["span_ids"]}
                native = seed_pages == {None}
                if None in seed_pages and not native:
                    raise ValueError("mixed_physical_and_native_child")
                native_parts = {native_part(atoms[i]) for i in child["span_ids"]} if native else set()
                allowed = [
                    i
                    for i in incoming
                    if (
                        native_part(atoms[i]) in native_parts and i in parent.content_ids
                        if native
                        else page(atoms[i]) is not None
                        and (
                            page(atoms[i]) in seed_pages
                            or parent.confidence == "VERIFIED_RULE"
                            and min(abs(page(atoms[i]) - p) for p in seed_pages) <= 1
                        )
                    )
                ]
                if native:
                    decisions.append(
                        dict(
                            seed_child_id=identity,
                            reason="native_logical_parent_expansion",
                            physical_pages="NOT_APPLICABLE",
                            source_parts=sorted(native_parts),
                        )
                    )
                # Keep canonical atom order in diagnostic decisions too. A set
                # difference made otherwise identical restored Packs' audit
                # arrays depend on the process hash seed.
                for i in incoming:
                    if i in allowed:
                        continue
                    decisions.append(
                        dict(
                            evidence_id=i,
                            seed_child_id=identity,
                            reason="native_parent_membership_limit" if native else "confidence_page_limit",
                        )
                    )
                # Context may add a prefix of complete atoms, never a clipped quote.
                # At most six tokenizer probes for a 24-atom Child.
                prefix_sizes = []
                size = len(allowed)
                while size:
                    prefix_sizes.append(size)
                    size //= 2
                proposals = []
                for count in prefix_sizes:
                    proposal, lineage = merge_atoms(selected, allowed[:count], atoms)
                    if proposal == selected:
                        break
                    before, after = (
                        union_chars(atoms[i] for i in selected),
                        union_chars(atoms[i] for i in proposal),
                    )
                    if after - seed_chars > min(seed_chars, 3200) or len(proposal) > 96:
                        continue
                    proposed_origins = dict(origins)
                    for eid in proposal:
                        proposed_origins.setdefault(
                            eid,
                            dict(
                                seed_child_id=identity,
                                parent_id=str(parent.id),
                                origin=origin,
                                cross_page=False if native else page(atoms[eid]) not in seed_pages,
                                budget_before=before,
                                budget_after=after,
                            ),
                        )
                    _, encoded = serialize(proposal, proposed_origins)
                    if len(encoded) <= 6400:
                        proposals.append((proposal, proposed_origins, lineage, encoded))
                measured = tokenizer.count([p[3] for p in proposals]) if proposals else []
                for (proposal, proposed_origins, lineage, _), counts in zip(proposals, measured, strict=True):
                    if counts["bge"] <= final_token_limit:
                        selected, origins = proposal, proposed_origins
                        decisions.extend(lineage)
                        break
                else:
                    if allowed:
                        decisions.append(
                            dict(seed_child_id=identity, origin=origin, reason="expansion_budget")
                        )
        if fallback_line_continuation or fallback_paragraph_completion:
            from citeweave.fallback_continuation import fallback_continuation
            from citeweave.fallback_paragraph import (
                FRAGMENT_REVISION,
                open_boundary_completion,
                paragraph_completion,
            )

            completion_seeds = [
                i for i in seeds if all(page(atoms[eid]) is not None for eid in children[i]["span_ids"])
            ]
            for identity in seeds:
                if identity not in completion_seeds:
                    decisions.append(
                        dict(seed_child_id=identity, reason="native_physical_fallback_not_applicable")
                    )
            closures: dict[str, list[str]] = {}
            priority = None
            if paragraph_budget_order and fallback_paragraph_completion:
                # Prefer completing groups already most represented by ranked
                # seeds, then incremental cost and seed rank. No query/Gold.
                groups = {i: paragraph_completion(children[i], neighbors, atoms) for i in completion_seeds}
                group_chars = {i: union_chars(atoms[e] for e in groups[i]) for i in completion_seeds}
                costs = {
                    i: union_chars(atoms[e] for e in merge_atoms(seed_ids, groups[i], atoms)[0]) - seed_chars
                    for i in completion_seeds
                }
                represented = {i: group_chars[i] - costs[i] for i in completion_seeds}
                completion_seeds.sort(
                    key=lambda i: (
                        -Fraction(represented[i], group_chars[i] or 1),
                        costs[i],
                        seeds.index(i),
                    )
                )
                if fallback_open_boundary_completion:
                    first = next(iter(seeds), None)
                    interrupted_first = bool(
                        first in completion_seeds
                        and len(first_ids := children[first]["span_ids"]) == 1
                        and atoms[first_ids[0]].text.lstrip()[:1].islower()
                    )
                    closures = {
                        identity: ids
                        for identity in seeds
                        if identity in completion_seeds
                        and (not groups[identity] or (identity == first and interrupted_first))
                        and (ids := open_boundary_completion(children[identity], neighbors, atoms))
                        and not set(ids) <= set(seed_ids)
                    }
                    if interrupted_first and first in closures:
                        priority = first

            def expand_physical_groups(order, closures):
                nonlocal selected, origins
                if paragraph_budget_order and fallback_paragraph_completion:
                    decisions.append(
                        dict(
                            reason="whole_group_seed_density_order",
                            seed_order=order,
                            groups=[
                                dict(
                                    seed_child_id=i,
                                    group_chars=group_chars[i],
                                    seed_covered_chars=represented[i],
                                    incremental_chars=costs[i],
                                )
                                for i in order
                            ],
                        )
                    )
                for identity in order:
                    child = children[identity]
                    neighbor = next(
                        (
                            c
                            for c in neighbors.values()
                            if c["row"].parent_node_id == child["row"].parent_node_id
                            and c["row"].ordinal == child["row"].ordinal + 1
                        ),
                        None,
                    )
                    incoming = closures.get(identity) or (
                        paragraph_completion(child, neighbors, atoms)
                        if fallback_paragraph_completion
                        else fallback_continuation(child, neighbor, atoms)
                    )
                    if not incoming:
                        continue
                    proposal, lineage = merge_atoms(selected, incoming, atoms)
                    if proposal == selected:
                        continue
                    before, after = (
                        union_chars(atoms[i] for i in selected),
                        union_chars(atoms[i] for i in proposal),
                    )
                    if after - seed_chars > min(seed_chars, 3200):
                        decisions.append(dict(seed_child_id=identity, reason="continuation_addition_budget"))
                        continue
                    proposed_origins = dict(origins)
                    for eid in proposal:
                        proposed_origins.setdefault(
                            eid,
                            dict(
                                seed_child_id=identity,
                                parent_id=str(child["parent"].id),
                                origin="sibling",
                                cross_page=False,
                                budget_before=before,
                                budget_after=after,
                            ),
                        )
                    accepted, _, _ = fits(proposal, proposed_origins)
                    if not accepted:
                        decisions.append(dict(seed_child_id=identity, reason="continuation_pack_budget"))
                        continue
                    selected, origins = proposal, proposed_origins
                    decisions.extend(lineage)
                    decisions.append(
                        dict(
                            seed_child_id=identity,
                            reason=FRAGMENT_REVISION
                            if identity in closures
                            else "bounded_physical_paragraph_completion"
                            if fallback_paragraph_completion
                            else "bounded_fallback_line_continuation",
                            evidence_ids=incoming,
                        )
                    )

            if priority is not None and groups[priority]:
                # A short priority closure can replace an already admitted full paragraph.
                # Verify admission using the original density order and actual Pack limits.
                before_expansion = selected, origins, len(decisions)
                expand_physical_groups(completion_seeds, {})
                retained_paragraph = set(groups[priority]) <= set(selected)
                if not retained_paragraph:
                    selected, origins, boundary = before_expansion
                    del decisions[boundary:]
                    priority_order = [priority, *(i for i in completion_seeds if i != priority)]
                    expand_physical_groups(priority_order, closures)
            else:
                if priority is not None:
                    completion_seeds = [priority, *(i for i in completion_seeds if i != priority)]
                expand_physical_groups(completion_seeds, closures)
    from citeweave.settings import settings

    if (
        settings().structural_source_corridor_completion
        and parent_expansion
        and capacity_profile == "legacy-v1"
        and seed_limit is None
        and (
            snapshot.evidence_mode == "single"
            or (
                settings().structural_source_corridor_sentence_completion == "seed-sentences"
                and len(snapshot.bindings) == 1
                and not settings().structural_ranked_paragraph_completion
            )
        )
        and not degraded
    ):
        if boundary_mode:
            raise ValueError("source_corridor_requires_original_seed_order")
        from citeweave.source_corridors import EXTRA_CHARACTERS, offers, physical

        # A single authorized version may contain two conditions to compare.
        # Preserve compare quotas and source coverage. No new ranked intervals.
        intervals = (
            offers(ordered, children, seeds, atoms, base_ids=list(selected), seed_ids=seed_ids)
            if snapshot.evidence_mode == "single"
            else ()
        )
        for offer in intervals:
            identity = offer["anchor_child_id"]
            child = children[identity]
            incoming = offer["original_member_ids"]
            if missing := set(incoming) - atoms.keys():
                atoms.update(repository.atoms(missing))
            if not physical(incoming, atoms, child["row"].version_id):
                continue
            proposal, lineage = merge_atoms(selected, incoming, atoms)
            before, after = union_chars(atoms[e] for e in selected), union_chars(atoms[e] for e in proposal)
            if (
                proposal == selected
                or not set(selected) <= set(proposal)
                or after - seed_chars > EXTRA_CHARACTERS
            ):
                continue
            proposed_origins = dict(origins)
            for eid in proposal:
                proposed_origins.setdefault(
                    eid,
                    dict(
                        seed_child_id=identity,
                        parent_id=str(child["parent"].id),
                        origin="sibling",
                        cross_page=False,
                        budget_before=before,
                        budget_after=after,
                    ),
                )
            if fits(proposal, proposed_origins)[0]:
                offer["added_evidence_ids"] = [e for e in incoming if e not in selected]
                selected, origins = proposal, proposed_origins
                decisions.extend(lineage)
                decisions.append(offer)
        if settings().structural_source_corridor_sentence_completion:
            from citeweave.source_corridor_sentence import (
                SEED_REVISION,
                failed_seeds,
                retains_order,
                seed_offer,
            )
            from citeweave.source_corridor_sentence import offer as sentence_offer
            from citeweave.source_corridors import REVISION as CORRIDOR_REVISION

            # Complete all original corridors first. A sentence tail must not
            # consume capacity that the retained profile used for another parent.
            corridors = [d for d in decisions if d.get("reason") == CORRIDOR_REVISION]
            mode = settings().structural_source_corridor_sentence_completion
            single = mode in ("single-passage", "seed-sentences")

            def completions():
                for corridor in corridors:
                    if single and (
                        len(corridors) != 1
                        or any(origins[k]["parent_id"] != corridor["parent_id"] for k in selected)
                    ):
                        continue
                    display = ordered_ids(selected, origins) if single else list(selected)
                    yield sentence_offer(repository, corridor, display, single_passage=single)
                # A selected page can have no ranked corridor. After all normal
                # groups have had a turn, try just the interrupted sentence.
                if (
                    mode == "seed-sentences"
                    and len(snapshot.bindings) == 1
                    and not corridors
                    and fallback_paragraph_completion
                    and not settings().structural_ranked_paragraph_completion
                    and not settings().structural_fallback_markdown_page_opening
                    and not fallback_labelled_branch_completion
                ):
                    rejected = failed_seeds(decisions)
                    for key in seeds:
                        if key in rejected:
                            yield seed_offer(
                                key, children[key], neighbors, atoms, ordered_ids(selected, origins)
                            )

            for completion in completions():
                if completion is None:
                    continue
                incoming = completion["original_member_ids"]
                if missing := set(incoming) - atoms.keys():
                    atoms.update(repository.atoms(missing))
                proposal, lineage = merge_atoms(selected, incoming, atoms)
                before = union_chars(atoms[e] for e in selected)
                after = union_chars(atoms[e] for e in proposal)
                if (
                    proposal == selected
                    or not set(selected) <= set(proposal)
                    or after - seed_chars > EXTRA_CHARACTERS
                ):
                    continue
                proposed_origins = dict(origins)
                for eid in completion["added_evidence_ids"]:
                    proposed_origins[eid] = dict(
                        seed_child_id=completion["anchor_child_id"],
                        parent_id=completion["parent_id"],
                        origin="sibling",
                        cross_page=False,
                        budget_before=before,
                        budget_after=after,
                    )
                if single:
                    shown = ordered_ids(proposal, proposed_origins)
                    if completion["reason"] == SEED_REVISION:
                        if not retains_order(shown, completion):
                            continue
                    elif shown != completion["base_evidence_ids"] + completion["added_evidence_ids"]:
                        continue
                if fits(proposal, proposed_origins)[0]:
                    selected, origins = proposal, proposed_origins
                    decisions.extend(lineage)
                    decisions.append(completion)
        if settings().structural_ranked_paragraph_completion:
            from citeweave.ranked_paragraph_context import offers as paragraph_offers

            admitted = 0
            for offer in paragraph_offers(repository, ordered, children, list(selected), seeds):
                identity = offer["anchor_child_id"]
                incoming = offer["original_member_ids"]
                atoms.update(repository.atoms(set(incoming) - atoms.keys()))
                proposal, lineage = merge_atoms(selected, incoming, atoms)
                before, after = (
                    union_chars(atoms[e] for e in selected),
                    union_chars(atoms[e] for e in proposal),
                )
                if (
                    proposal == selected
                    or not set(selected) <= set(proposal)
                    or after - seed_chars > EXTRA_CHARACTERS
                ):
                    continue
                proposed_origins = dict(origins)
                for eid in proposal:
                    proposed_origins.setdefault(
                        eid,
                        dict(
                            seed_child_id=identity,
                            parent_id=offer["parent_id"],
                            origin="sibling",
                            cross_page=False,
                            budget_before=before,
                            budget_after=after,
                        ),
                    )
                if fits(proposal, proposed_origins)[0]:
                    offer["base_evidence_ids"] = list(selected)
                    offer["added_evidence_ids"] = [eid for eid in incoming if eid not in selected]
                    selected, origins = proposal, proposed_origins
                    if identity not in seeds and identity not in physical_anchors:
                        physical_anchors.append(identity)
                    decisions.extend(lineage)
                    decisions.append(offer)
                    admitted += 1
                    if admitted == settings().structural_ranked_paragraph_admissions:
                        break
    selected, encoded = serialize(selected, origins)
    if "source_parts" in json.loads(encoded):
        decisions.append(dict(PART_IDENTITY_RECEIPT))
    total_tokens = tokenizer.count([encoded])[0]["bge"]
    if len(encoded) > serialized_limit or total_tokens > final_token_limit or len(selected) > 96:
        raise ValueError("evidence_pack_budget")
    # Every accepted seed interval must still be covered by an original displayed span.
    for eid in seed_ids:
        _, coverage = merge_atoms(selected, [eid], atoms)
        if not coverage:
            raise ValueError("seed_coverage_lost")
    selected_docs = list(dict.fromkeys(source_lookup[str(atoms[i].version_id)].document_id for i in selected))
    missing = [d for d in requested if d not in selected_docs]
    spans = [
        PackSpan(
            label="E" + str(n),
            evidence_id=eid,
            document_id=source_lookup[str(atoms[eid].version_id)].document_id,
            version_id=str(atoms[eid].version_id),
            **origins[eid],
            covered_by=[
                d["evidence_id"] for d in decisions if d.get("covered_by") == eid and d["evidence_id"] != eid
            ],
        )
        for n, eid in enumerate(selected, 1)
    ]
    pack = EvidencePack(
        evidence_mode=snapshot.evidence_mode,
        spans=spans,
        seed_child_ids=seeds + physical_anchors,
        source_coverage=SourceCoverage(
            requested=requested,
            eligible=eligible,
            selected=selected_docs,
            missing=missing,
            coverage_unmet=bool(missing) or snapshot.evidence_mode == "compare" and len(selected_docs) < 2,
        ),
        degraded=degraded,
        fallback_reason=reason,
        seed_chars=seed_chars,
        seed_spans=seed_spans,
        seed_tokens=seed_tokens,
        added_chars=union_chars(atoms[i] for i in selected) - seed_chars,
        serialized_chars=len(encoded),
        serialized_tokens=total_tokens,
        prompt_json=encoded,
        decisions=decisions,
    )
    if (
        fallback_labelled_branch_completion
        and not degraded
        and all(page(atoms[i]) is not None for i in selected)
    ):
        from citeweave.fallback_paragraph import BRANCH_REVISION, labelled_branch_completion

        displayed = set(selected)
        offers = [
            (identity, eid)
            for identity in seeds
            if (eid := labelled_branch_completion(children[identity], neighbors, atoms, displayed))
        ]
        if len(offers) == 1 and len(selected) < 96:
            anchor, eid = offers[0]
            extra = atoms[eid]
            extent = union_chars(atoms[i] for i in (*selected, eid))
            growth = extent - union_chars(atoms[i] for i in selected)
            if growth == len(extra.text) and extent - seed_chars <= min(seed_chars, 3200):
                value = json.loads(encoded)
                source = next(s["source"] for s in value["sources"] if s["version"] == str(extra.version_id))
                label = f"E{len(spans) + 1}"
                value["evidence"].append(dict(label=label, source=source, text=extra.text))
                proposed = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                if len(proposed) <= serialized_limit:
                    tokens = tokenizer.count([proposed])[0]["bge"]
                    if tokens <= final_token_limit:
                        binding = source_lookup[str(extra.version_id)]
                        span = PackSpan(
                            label=label,
                            evidence_id=eid,
                            document_id=binding.document_id,
                            version_id=binding.version_id,
                            seed_child_id=anchor,
                            parent_id=str(children[anchor]["parent"].id),
                            origin="sibling",
                            cross_page=False,
                            budget_before=extent - growth,
                            budget_after=extent,
                        )
                        pack = pack.model_copy(
                            update=dict(
                                spans=[*spans, span],
                                added_chars=extent - seed_chars,
                                serialized_chars=len(proposed),
                                serialized_tokens=tokens,
                                prompt_json=proposed,
                                decisions=[
                                    *decisions,
                                    dict(reason=BRANCH_REVISION, seed_child_id=anchor, evidence_id=eid),
                                ],
                            )
                        )
                        selected.append(eid)
    return [atoms[i] for i in selected], pack
