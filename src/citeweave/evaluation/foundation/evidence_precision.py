"""Exact child clauses with immutable full-page ancestry; no semantic auto-approval."""

import hashlib

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.telecom_dataset import SourceRange


def locate_clause(material, page, start, end):
    block = next(b for b in material.blocks if b.page == page)
    if block.text.count(start) != 1:
        raise ValueError("precision_start_anchor_not_unique")
    first = block.text.index(start)
    last = block.text.find(end, first)
    if last < 0:
        raise ValueError("precision_end_anchor_missing")
    last += len(end)
    quote = block.text[first:last]
    if first == 0 and last == len(block.text):
        raise ValueError("precision_cannot_be_whole_page")
    return SourceRange(
        source_id=material.source.id,
        source_version=material.source.version,
        source_sha256=material.source.sha256,
        parser_revision=material.parser_revision,
        canonical_sha256=material.canonical_sha256,
        block_id=block.id,
        page_number=page,
        start_offset=first,
        end_offset=last,
        quote_sha256=hashlib.sha256(quote.encode("utf8")).hexdigest(),
    )


def validate_precision(original, revised, receipt):
    """Validate all lineage, optional/necessary separation and literal source identities.

    This proves physical binding and preservation, not minimality or semantic support.
    Those remain explicit AI proposals awaiting the Human source-first decision.
    """
    from citeweave.evaluation.foundation.dataset_preparation import validate_preparation

    original, _ = validate_preparation(original)
    revised, _ = validate_preparation(revised)
    if receipt["baseline_sha256"] != digest(original) or receipt["dataset_sha256"] != digest(revised):
        raise ValueError("precision_dataset_binding_mismatch")
    before = {c.task.id: c for c in original.cases}
    after = {c.task.id: c for c in revised.cases}
    if before.keys() != after.keys() or [digest(m) for m in original.materials] != [
        digest(m) for m in revised.materials
    ]:
        raise ValueError("precision_cannot_change_corpus_or_membership")
    rows = receipt["cases"]
    ids = [r["case_id"] for r in rows]
    if len(ids) != len(set(ids)) or not set(ids) <= before.keys():
        raise ValueError("precision_case_membership")
    for identity in before.keys() - set(ids):
        if digest(before[identity]) != digest(after[identity]):
            raise ValueError("precision_unscoped_case_changed")
    materials = {m.source.id: m for m in revised.materials}
    for row in rows:
        old, new = before[row["case_id"]], after[row["case_id"]]
        if row["old_case_sha256"] != digest(old) or row["new_case_sha256"] != digest(new):
            raise ValueError("precision_case_binding_mismatch")
        if (
            new.previous_case is None
            or new.previous_case.sha256 != digest(old)
            or new.previous_case.id != old.task.id
            or new.previous_case.version != old.version
            or new.version == old.version
            or new.gold.version == old.gold.version
        ):
            raise ValueError("precision_revision_ancestry_mismatch")
        if (old.task.question, old.history, old.split, old.task.family_id) != (
            new.task.question,
            new.history,
            new.split,
            new.task.family_id,
        ):
            raise ValueError("precision_input_identity_changed")
        legacy = [r.model_dump(mode="json") for g in old.groups for a in g.alternatives for r in a]
        if [r["original_range"] for r in row["legacy_occurrences"]] != legacy:
            raise ValueError("precision_legacy_offsets_changed")
        necessary = {digest(r): r for g in new.groups for a in g.alternatives for r in a}
        optional = {
            digest(SourceRange.model_validate(r)): SourceRange.model_validate(r)
            for r in row["optional_ranges"]
        }
        required_bindings = {a.aspect_id: a.required_groups for a in new.aspects}
        if row["aspect_groups"] != required_bindings:
            raise ValueError("precision_aspect_binding_mismatch")
        for span in [*necessary.values(), *optional.values()]:
            material = materials[span.source_id]
            block = next(b for b in material.blocks if b.id == span.block_id)
            quote = block.text[span.start_offset : span.end_offset]
            if (
                span.source_version != material.source.version
                or span.source_sha256 != material.source.sha256
                or span.parser_revision != material.parser_revision
                or span.canonical_sha256 != material.canonical_sha256
                or span.page_number != block.page
                or not quote
                or hashlib.sha256(quote.encode("utf8")).hexdigest() != span.quote_sha256
                or span.end_offset > len(block.text)
                or (span.start_offset == 0 and span.end_offset == len(block.text))
            ):
                raise ValueError("precision_literal_clause_mismatch")
        for entry in row["legacy_occurrences"]:
            parent = SourceRange.model_validate(entry["original_range"])
            matched = []
            for kind, spans in (("NECESSARY", necessary), ("OPTIONAL", optional)):
                for key, child in spans.items():
                    if (
                        child.source_id == parent.source_id
                        and child.block_id == parent.block_id
                        and child.parser_revision == parent.parser_revision
                        and child.canonical_sha256 == parent.canonical_sha256
                        and parent.start_offset <= child.start_offset < child.end_offset <= parent.end_offset
                    ):
                        matched.append(dict(kind=kind, span_sha256=key))
            if not matched or sorted(entry["children"], key=str) != sorted(matched, key=str):
                raise ValueError("precision_parent_coverage_mismatch")
        if new.review_status != "HUMAN_REVIEW_PENDING" or new.gold.status != "PROVISIONAL":
            raise ValueError("precision_cannot_approve_gold")
    return dict(
        cases=len(rows),
        legacy_occurrences=sum(len(r["legacy_occurrences"]) for r in rows),
        status="PHYSICAL_BINDINGS_VERIFIED_SEMANTIC_HUMAN_PENDING",
    )
