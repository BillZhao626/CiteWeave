"""Authored reference/authority fixtures; no Provider or semantic-quality claims."""

from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace as NS
from uuid import UUID, uuid4

import pytest
from conversation_evidence_fixtures import FakeModel, Fixture

import citeweave.navigation_crossrefs as crossrefs
from citeweave.conversation_contract import CoreConflict, Scope
from citeweave.conversation_evidence import CurrentEvidence, validate_evidence
from citeweave.evaluation.foundation.contracts import digest
from citeweave.evidence import Block, Box, EvidenceSpan, bind_span
from citeweave.evidence import Scope as SpanScope
from citeweave.evidence_selection import select_evidence
from citeweave.navigation_contract import (
    NavigationCatalogue,
    NavigationNode,
    NavigationRoute,
    NavigationSelection,
)
from citeweave.navigation_units import bind_unit_pack
from citeweave.schemas import Citation
from citeweave.settings import settings
from citeweave.structural_contract import QUERY_CONTRACT
from citeweave.tokenization import CONTRACT, TOKENIZERS


@pytest.fixture
def example(monkeypatch):
    workspace, kb, va, vb = uuid4(), uuid4(), uuid4(), uuid4()
    scope = Scope(kb_id=kb, version_ids=(va, vb))
    fa = Fixture(workspace, Scope(kb_id=kb, version_ids=(va,)))
    fb = Fixture(workspace, Scope(kb_id=kb, version_ids=(vb,)), source_sha256="a" * 64)
    snapshot = fa.snapshot.model_copy(update=dict(bindings=[fa.binding, fb.binding]))
    atoms, nodes, children = {}, {str(va): [], str(vb): []}, {}

    def atom(text, version=va, *, top=0.1, bottom=0.2):
        binding = fa.binding if version == va else fb.binding
        block = Block(
            scope=SpanScope(workspace_id=workspace, kb_id=kb, revision_id=version),
            source_sha256=binding.source_sha256,
            block_id=str(uuid4()),
            text=text,
            locator_kind="pdf_bbox",
            boxes=(Box(page_index=0, left=0.1, top=top, right=0.9, bottom=bottom),),
        )
        span = bind_span(block, 0, len(text), text)
        row = NS(
            id=span.id,
            version_id=version,
            text=text,
            block=block.model_dump(mode="json"),
            evidence=span.model_dump(mode="json"),
        )
        atoms[str(row.id)] = row
        return str(row.id)

    def node(number, title, ids, version=va, parent=None, kind="clause"):
        binding = fa.binding if version == va else fb.binding
        n = NS(
            id=uuid4(),
            artifact_id=UUID(binding.artifact_id),
            parent_node_id=parent.id if parent else None,
            number=number,
            title=title,
            content_ids=ids,
            heading_ids=[],
            kind=kind,
            confidence="VERIFIED_RULE",
            reading_order=len(nodes[str(version)]),
            page_start=0,
        )
        nodes[str(version)].append(n)
        if ids:
            cid = str(uuid4())
            children[str(n.id)] = (
                cid,
                dict(
                    parent=n,
                    binding=binding,
                    span_ids=ids[:1],
                    row=NS(id=UUID(cid), version_id=version, artifact_id=n.artifact_id, parent_node_id=n.id),
                ),
            )
        return n

    root_a = node(None, "", [], kind="document")
    root_b = node(None, "", [], vb, kind="document")
    node(None, "", [atom("RFC: 7878"), atom("Original Recovery Rules")], parent=root_a, kind="page")
    node(None, "", [atom("RFC: 4343", vb), atom("Published Security Rules", vb)], vb, root_b, "page")
    protected = atom("The sender MUST preserve its original protected formula.")
    origin = atom("When keys expire (Section 2 of [SECURITY]), reset state (see Section 3).")
    selected = node("1", "Selected recovery clause", [protected], parent=root_a)
    descendant = node("1.1", "Lifecycle continuation", [origin], parent=selected)
    node(
        "9.1",
        "Normative References",
        [
            atom('[SECURITY] Author, "Published Security Rules", RFC 4343, DOI'),
            atom("10.17487/RFC4343, May 2030."),
        ],
        parent=root_a,
    )
    target = node("2", "Unused key lifecycle", [atom("2. Key lifecycle", vb)], vb, root_b)
    target_child = node(
        "2.1", "Confirmed keys", [atom("An endpoint MUST discard confirmed handshake keys.", vb)], vb, target
    )
    recovery = node(
        "3",
        "Discarded state",
        [atom("A sender MUST discard recovery state for discarded keys.")],
        parent=root_a,
    )
    selection = NavigationSelection(
        catalogue=NavigationCatalogue(
            workspace_id=workspace,
            scope=scope,
            bindings=tuple(snapshot.bindings),
            omitted={},
            nodes=(
                NavigationNode(
                    alias="N1",
                    source_index=0,
                    node_id=selected.id,
                    kind="clause",
                    number=selected.number,
                    title=selected.title,
                    path=("1 Selected recovery clause",),
                    content_ids_sha256=digest(selected.content_ids),
                ),
            ),
        ),
        routes=(NavigationRoute(alias="N1", query="recovery rules"),),
    )
    repository = NS(snapshot=snapshot, reads=[])

    def read(ids):
        repository.reads.append(set(ids))
        return {i: atoms[i] for i in ids}

    repository.atoms = read
    monkeypatch.setattr(crossrefs, "_nodes", lambda repo: nodes)
    monkeypatch.setattr(
        crossrefs, "_section_children", lambda repo, ns, version: {str(n.id): children[str(n.id)] for n in ns}
    )
    unit = dict(
        parent_id=str(descendant.id),
        evidence_ids=[origin],
        text=atoms[origin].text,
        unit_id="unit-" + digest(dict(parent=str(descendant.id), evidence=[origin])),
    )
    return NS(
        workspace=workspace,
        scope=scope,
        snapshot=snapshot,
        nodes=nodes,
        atoms=atoms,
        selected=selected,
        origin=origin,
        protected=protected,
        target=target,
        target_child=target_child,
        recovery=recovery,
        selection=selection,
        repo=repository,
        units=[unit],
        children=children,
        atom=atom,
        node=node,
        va=va,
        vb=vb,
    )


def acquire(e, *, series=False):
    return crossrefs.acquire_dependencies(
        e.repo,
        e.selection,
        e.units,
        {i: e.atoms[i] for u in e.units for i in u["evidence_ids"]},
        series=series,
    )


def series_bibliography(e, series, *, doi_number=4343):
    node = next(n for n in e.nodes[str(e.va)] if n.title == "Normative References")
    node.content_ids = [
        e.atom(f'[SECURITY] Author, "Published Security Rules", {series}'),
        e.atom(f"12, RFC 4343, DOI 10.17487/RFC{doi_number}, May 2030."),
    ]
    return node


@pytest.mark.parametrize("series", ["STD", "BCP", "FYI"])
def test_series_alias_requires_opt_in_and_original_number_and_title(example, series):
    node = series_bibliography(example, series)
    old, _, _ = acquire(example)
    new, _, audit = acquire(example, series=True)
    assert [r["section"] for r in old] == ["3"]
    assert [r["section"] for r in new] == ["2", "3"]
    assert new[0]["target_version_id"] == str(example.vb)
    assert new[0]["bibliography_evidence_ids"] == node.content_ids
    assert not audit["unresolved"]


@pytest.mark.parametrize("fault", ["unsupported_alias", "wrong_doi", "duplicate", "wrong_title"])
def test_bibliography_series_preserves_ambiguity_and_identity_checks(example, fault):
    node = series_bibliography(
        example,
        "VOL" if fault == "unsupported_alias" else "STD",
        doi_number=4344 if fault == "wrong_doi" else 4343,
    )
    if fault == "duplicate":
        node.content_ids.append(example.atom('[SECURITY] Author, "Published Security Rules", RFC 4343.'))
    elif fault == "wrong_title":
        page = next(n for n in example.nodes[str(example.vb)] if n.kind == "page")
        page.content_ids[1] = example.atom("Another Published Title", example.vb)
    actual, _, audit = acquire(example, series=True)
    assert [r["section"] for r in actual] == ["3"]
    assert audit["unresolved"][0]["reason"] == "NO_UNIQUE_AUTHORIZED_LITERAL_SOURCE_IDENTITY"


def test_exact_bibliography_source_identity_and_same_document_reference_acquire_complete_subtrees(example):
    refs, rows, receipt = acquire(example)
    assert [r["section"] for r in refs] == ["2", "3"]
    assert refs[0]["target_version_id"] == str(example.vb)
    assert refs[0]["node_ids"] == [str(example.target.id), str(example.target_child.id)]
    assert refs[1]["target_version_id"] == str(example.va)
    assert set(rows) == set(
        example.target.content_ids + example.target_child.content_ids + example.recovery.content_ids
    )
    assert len(refs[0]["bibliography_evidence_ids"]) == 2 and refs[0]["identity_evidence_ids"]
    assert not receipt["unresolved"]
    assert receipt["aggregate_read_atom_count"] == len(set().union(*example.repo.reads, {example.origin}))


@pytest.mark.parametrize("fault", ["number", "title", "ambiguous_entry", "missing_scope"])
def test_missing_or_ambiguous_actual_identity_never_uses_filename_or_fuzzy_title(example, fault):
    if fault in {"number", "title"}:
        page = next(n for n in example.nodes[str(example.vb)] if n.kind == "page")
        eid = page.content_ids[0 if fault == "number" else 1]
        example.atoms[eid].text = "RFC: 4344" if fault == "number" else "Almost Published Security Rules"
    elif fault == "ambiguous_entry":
        node = next(n for n in example.nodes[str(example.va)] if n.title == "Normative References")
        node.content_ids.append(example.atom('[SECURITY] Other, "Another Rules", RFC 9898.'))
    else:
        example.snapshot.bindings = example.snapshot.bindings[:1]
        example.nodes.pop(str(example.vb))
        example.selection = example.selection.model_copy(
            update=dict(
                catalogue=example.selection.catalogue.model_copy(
                    update=dict(bindings=tuple(example.snapshot.bindings))
                )
            )
        )
    refs, rows, receipt = acquire(example)
    assert [r["section"] for r in refs] == ["3"]
    assert all(str(r.version_id) == str(example.va) for r in rows.values())
    assert receipt["unresolved"][0]["reason"] == "NO_UNIQUE_AUTHORIZED_LITERAL_SOURCE_IDENTITY"


def test_version_blend_background_does_not_become_a_task_dependency(example):
    extra = example.node("8", "Unselected background", [example.origin])
    example.units[0]["parent_id"] = str(extra.id)
    example.units[0]["unit_id"] = "unit-" + digest(dict(parent=str(extra.id), evidence=[example.origin]))
    refs, rows, audit = acquire(example)
    assert refs == [] and rows == {} and audit["read_atom_count"] == 0
    assert not example.repo.reads


def test_dependency_reads_are_one_hop_not_recursive(example):
    eid = example.target_child.content_ids[0]
    example.atoms[eid].text = "Discard keys. See Section 50 of [UNAUTHORIZED]."
    refs, rows, audit = acquire(example)
    assert len(refs) == 2 and eid in rows
    assert not audit["unresolved"]  # The target's reference was never followed.


@pytest.mark.parametrize(
    "tail",
    [
        "of [OUTSIDE_SCOPE/REF]",
        "of [OUTSIDE.SCOPE]",
        "of [UNCLOSED",
        "of RFC 9999",
        "OF [OUTSIDE_SCOPE/REF]",
        "of another source",
    ],
)
def test_explicit_unsupported_external_reference_never_downgrades_to_a_local_section(example, tail):
    example.atoms[example.origin].text = f"The sender follows Section 3 {tail}."
    example.units[0]["text"] = example.atoms[example.origin].text
    refs, rows, receipt = acquire(example)
    assert refs == [] and rows == {}
    assert len(receipt["unresolved"]) == 1
    assert receipt["unresolved"][0]["reason"] == "UNSUPPORTED_EXPLICIT_EXTERNAL_REFERENCE"
    assert receipt["unresolved"][0]["source_version_id"] == str(example.va)


def test_local_reference_remains_valid_beside_an_unsupported_external_reference_of_same_number(example):
    example.atoms[example.origin].text = "Follow Section 3 of RFC 9999. Separately see Section 3."
    example.units[0]["text"] = example.atoms[example.origin].text
    refs, rows, receipt = acquire(example)
    assert len(refs) == 1 and refs[0]["target_version_id"] == str(example.va)
    assert set(rows) == set(example.recovery.content_ids)
    assert len(receipt["unresolved"]) == 1


def test_read_anchor_choice_obeys_published_child_ordinal_instead_of_sql_materialization_order(
    example, monkeypatch
):
    target = example.target
    first, second = uuid4(), uuid4()
    one = dict(parent=target, span_ids=target.content_ids)
    two = dict(parent=target, span_ids=target.content_ids)
    repository = NS(
        _read=lambda: nullcontext(NS(scalars=lambda statement: [first, second])),
        children=lambda ids: {str(second): two, str(first): one},
    )
    # Use the real helper despite the fixture's intentional database isolation.
    monkeypatch.undo()
    anchors = crossrefs._section_children(repository, [target], str(example.vb))
    assert anchors[str(target.id)] == (str(first), one)


@pytest.mark.parametrize("fault", ["fabricated_quote", "member", "cycle", "atom_budget", "quote_budget"])
def test_contract_and_aggregate_read_bounds_fail_closed(example, fault):
    if fault == "fabricated_quote":
        example.units[0]["text"] += " added invented rule"
    elif fault == "member":
        example.units[0]["evidence_ids"].append(example.protected)
    elif fault == "cycle":
        example.selected.parent_node_id = example.target.id
        example.target.parent_node_id = example.selected.id
    elif fault == "quote_budget":
        example.atoms[example.target_child.content_ids[0]].text = "x" * 6501
    else:
        extra = {str(uuid4()): NS() for _ in range(2000)}
        with pytest.raises(ValueError, match="aggregate_atom_read_limit"):
            crossrefs.acquire_dependencies(
                example.repo,
                example.selection,
                example.units,
                extra | {example.origin: example.atoms[example.origin]},
            )
        return
    with pytest.raises(ValueError):
        acquire(example)


def append(e, *, series=False, original_atoms=None):
    anchor, child = e.children[str(e.selected.id)]
    identity = "unit-" + digest(dict(parent=str(e.selected.id), evidence=[e.protected]))
    derived = {identity: dict(child, span_ids=[e.protected], selection_anchor_id=anchor)}
    candidates = {
        identity: NS(document_id=child["binding"].document_id, selection_reason="pending", seed_rank=None)
    }
    _, pack = select_evidence(
        [identity],
        candidates,
        derived,
        e.repo,
        FakeModel(),
        seed_atoms={e.protected: e.atoms[e.protected]},
        parent_expansion=False,
        seed_limit=12,
        seed_anchor_limit=8,
        capacity_profile="whole-rules-v1",
    )
    bind_unit_pack(
        pack,
        [
            dict(
                unit_id=identity,
                anchor_child_id=anchor,
                parent_id=str(e.selected.id),
                evidence_ids=[e.protected],
                physical_pages_by_evidence={e.protected: [0]},
                anchor_pages=[0],
            )
        ],
        {anchor: child},
    )
    pack.decisions.extend(
        [
            dict(
                reason="navigation_unique_anchor_selection_v1",
                actual_anchor_limit=8,
                derived_unit_limit=12,
                actual_anchor_ids=list(pack.seed_child_ids),
            ),
            dict(reason="published_node_queries_v1", selection=e.selection.model_dump(mode="json")),
        ]
    )
    ret = NS(
        pack=pack,
        repository=e.repo,
        capacity_profile="whole-rules-v1",
        bibliography_series=series,
        selection=e.selection,
        model=FakeModel(),
    )
    original = deepcopy(pack)
    rows = crossrefs.append_source_dependencies(
        ret,
        [e.atoms[e.protected]],
        e.units,
        original_atoms if original_atoms is not None else {i: e.atoms[i] for i in (e.origin, e.protected)},
    )
    citations = tuple(
        Citation(
            label=s.label,
            evidence_id=UUID(s.evidence_id),
            document_version_id=UUID(s.version_id),
            filename=next(b.filename for b in e.snapshot.bindings if b.version_id == s.version_id),
            span=EvidenceSpan.model_validate(row.evidence),
            content_url=f"/v1/document-versions/{s.version_id}/content",
        )
        for s, row in zip(ret.pack.spans, rows, strict=True)
    )
    material = CurrentEvidence(snapshot=e.snapshot, pack=ret.pack, citations=citations)
    return original, ret, material


def test_successful_series_receipt_uses_its_profile_during_durable_validation(example, monkeypatch):
    series_bibliography(example, "STD")
    old, _, legacy = append(example)
    _, _, candidate = append(example, series=True)
    monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", True)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    for material in (legacy, candidate):
        assert crossrefs.dependency_base(material).pack == old
        crossrefs.verify_dependencies(
            example.repo,
            material.pack,
            {str(c.evidence_id): example.atoms[str(c.evidence_id)] for c in material.citations},
        )
    assert len(legacy.pack.spans) == 2
    assert len(candidate.pack.spans) == 4
    with pytest.raises(CoreConflict, match="documentary_bibliography_series_not_enabled"):
        validate_evidence(example.workspace, example.scope, candidate)
    monkeypatch.setattr(settings(), "structural_navigation_bibliography_series", True)
    validate_evidence(example.workspace, example.scope, candidate)
    candidate.pack.decisions[-1]["envelope"] = legacy.pack.decisions[-1]["envelope"]
    with pytest.raises(ValueError, match="dependency_published_proof_conflict"):
        crossrefs.verify_dependencies(
            example.repo, candidate.pack, {example.protected: example.atoms[example.protected]}
        )


def test_append_preserves_exact_base_labels_quotes_and_distinguishes_dependency_anchors(example, monkeypatch):
    old, ret, material = append(example)
    base = crossrefs.dependency_base(material)
    assert base.pack == old
    assert ret.pack.spans[: len(old.spans)] == old.spans
    assert len(ret.pack.spans) == 4 and [s.label for s in ret.pack.spans] == ["E1", "E2", "E3", "E4"]
    monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", True, raising=False)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    validate_evidence(example.workspace, example.scope, material)
    crossrefs.verify_dependencies(
        example.repo,
        ret.pack,
        {str(c.evidence_id): example.atoms[str(c.evidence_id)] for c in material.citations},
    )
    assert ret.pack.decisions[-1]["base"]["seed_child_ids"] == old.seed_child_ids
    assert len(ret.pack.seed_child_ids) > len(old.seed_child_ids)


@pytest.mark.parametrize(
    "fault", ["partial_section", "old_quote", "envelope", "extra_atom", "disabled", "reference_quote"]
)
def test_append_cannot_omit_dependency_rules_rewrite_base_or_bypass_authority(example, monkeypatch, fault):
    _, _, material = append(example)
    monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", True, raising=False)
    monkeypatch.setattr(settings(), "structural_navigation_capacity", "whole-rules-v1")
    if fault == "partial_section":
        material.pack.spans.pop()
        material = material.model_copy(update=dict(citations=material.citations[:-1]))
    elif fault == "old_quote":
        material.citations[0].span = material.citations[0].span.model_copy(
            update=dict(quote="invented old formula")
        )
    elif fault == "envelope":
        material.pack.decisions[-1]["envelope"]["combined_atom_limit"] = 999
    elif fault == "extra_atom":
        material.pack.decisions[-1]["acquisition"]["references"].pop()
    elif fault == "disabled":
        monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", False)
    else:
        example.atoms[example.origin].text = "An unrelated paragraph with no reference."
        with pytest.raises(ValueError, match="origin_identity|proof_conflict"):
            crossrefs.verify_dependencies(
                example.repo, material.pack, {example.protected: example.atoms[example.protected]}
            )
        return
    with pytest.raises(CoreConflict):
        validate_evidence(example.workspace, example.scope, material)


class CountGateway:
    def __init__(self, fault=None):
        self.calls, self.fault = [], fault

    def call(self, path, body):
        from citeweave.evidence import digest as text_digest

        self.calls.append((path, deepcopy(body)))
        texts = body["texts"]
        if path == "/context-tokenize":
            assert body["contract"] == QUERY_CONTRACT
            assert all(len(t) <= 12000 for t in texts)
            return dict(
                contract=QUERY_CONTRACT,
                tokenizers=TOKENIZERS,
                hashes=[text_digest(t) for t in texts],
                counts=[len(t) // 4 + 1 for t in texts],
            )
        assert path == "/tokenize" and body["contract"] == CONTRACT
        assert all(12000 < len(t) <= 16384 for t in texts)
        rows = []
        for text in texts:
            offsets = [[i, i + 1] for i in range(0, len(text), 4)]
            rows.append(
                dict(
                    e5=len(offsets),
                    bge=len(offsets),
                    e5_offsets=offsets,
                    bge_offsets=offsets,
                    e5_input=len(offsets) + 2,
                    bge_pair_special=4,
                )
            )
        response = dict(contract=CONTRACT, tokenizers=deepcopy(TOKENIZERS), rows=rows)
        if self.fault == "identity":
            response["tokenizers"]["bge"]["revision"] = "untrusted-other-tokenizer"
        elif self.fault == "count":
            response["rows"][0]["bge"] += 1
        elif self.fault == "offset":
            response["rows"][0]["bge_offsets"][0] = [len(texts[0]), len(texts[0]) + 1]
        return response


@pytest.mark.parametrize(
    "length,path",
    [(11999, "/context-tokenize"), (12000, "/context-tokenize"), (12001, "/tokenize"), (16384, "/tokenize")],
)
def test_dependency_token_counter_preserves_whole_text_at_existing_endpoint_boundaries(length, path):
    gateway = CountGateway()
    text = "汉" * length
    rows = crossrefs.dependency_token_counts(gateway, [text])
    expected = length // 4 + 1 if path == "/context-tokenize" else (length + 3) // 4
    assert rows == [{"bge": expected}]
    assert len(gateway.calls) == 1 and gateway.calls[0][0] == path
    assert gateway.calls[0][1]["texts"] == [text]  # No splitting, clipping or summed approximation.


def test_dependency_token_counter_keeps_mixed_input_order_without_rejected_probe_call():
    gateway = CountGateway()
    rows = crossrefs.dependency_token_counts(gateway, ["x" * 12001, "y" * 12000, "z" * 12002])
    assert rows == [{"bge": 3001}, {"bge": 3001}, {"bge": 3001}]
    assert [p for p, _ in gateway.calls] == ["/context-tokenize", "/tokenize"]
    assert [len(t) for t in gateway.calls[1][1]["texts"]] == [12001, 12002]


@pytest.mark.parametrize("fault", ["identity", "count", "offset"])
def test_long_text_endpoint_retains_existing_tokenizer_identity_and_offset_validation(fault):
    with pytest.raises(ValueError, match="tokenizer_"):
        crossrefs.dependency_token_counts(CountGateway(fault), ["a" * 12001])


def test_dependency_token_counter_rejects_over_contract_before_any_call():
    gateway = CountGateway()
    with pytest.raises(ValueError, match="dependency_tokenization_text_limit"):
        crossrefs.dependency_token_counts(gateway, ["valid earlier text", "a" * 16385])
    assert gateway.calls == []


def test_reference_read_reuses_base_selection_deadline_instead_of_starting_another_allowance(monkeypatch):
    import time

    from test_navigation_version_blend import fixture_retriever

    import citeweave.navigation_unit_retrieval as unit_retrieval
    from citeweave.trace import stage_deadline

    fixture, _, retriever, _, _, _ = fixture_retriever(monkeypatch)
    retriever.capacity_profile = "whole-rules-v1"
    retriever.anchor_limit = 8
    retriever.source_dependencies = True
    captured = {}
    selector = unit_retrieval.select_evidence

    def slow_selection(*args, **kwargs):
        captured["original_deadline"] = stage_deadline.get()
        time.sleep(0.02)
        return selector(*args, **kwargs)

    def append_without_source_io(ret, chunks, units, atoms):
        captured["dependency_deadline"] = stage_deadline.get()
        ret.source_dependency_acquisition = {}
        return chunks

    monkeypatch.setattr(unit_retrieval, "select_evidence", slow_selection)
    monkeypatch.setattr(crossrefs, "append_source_dependencies", append_without_source_io)
    retriever.retrieve("receiver message conditions", [str(fixture.version)])
    # A fresh allowance would be over20ms later; the same absolute budget is
    # retained within scheduler overhead from the existing relative context API.
    assert captured["dependency_deadline"] <= captured["original_deadline"] + 0.001
    assert retriever.source_dependency_acquisition["timing"]["binding_remaining_at_entry_ms"] < 1999
