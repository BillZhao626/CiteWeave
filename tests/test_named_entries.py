"""Synthetic boundaries. No manual content or case-specific selection rules."""

from types import SimpleNamespace as NS

import pytest

from citeweave.named_entries import entries


def fixture(lines, groups, ranks):
    ids = [str(i) for i in range(len(lines))]
    atoms = {
        i: NS(
            text=t,
            version_id="v",
            evidence=dict(
                locator_kind="pdf_bbox",
                block_id=f"page-0-line-{i}-part-0",
                start_offset=0,
                canonical_text_sha256="a",
                quote_sha256="a",
                boxes=[dict(page_index=0, top=int(i) * 2, bottom=int(i) * 2 + 1)],
            ),
        )
        for i, t in zip(ids, lines, strict=True)
    }
    nodes = [
        NS(
            id=f"parent{n}",
            confidence="FALLBACK_PAGE",
            content_ids=[str(i) for i in group],
            kind="page" if len(groups) == 1 else "partition",
        )
        for n, group in enumerate(groups)
    ]
    children = {
        str(i): dict(
            parent=next(n for n in nodes if str(i) in n.content_ids),
            span_ids=[str(i)],
            physical_edges=(ids[0], ids[-1]),
        )
        for i in ranks
    }

    def offers(q):
        return entries(
            NS(atoms=lambda ids: {i: atoms[i] for i in ids}), children, list(children), [], set(), q, "v", {}
        )[1]

    return offers, atoms


def test_name_requires_form_or_ranked_use_in_context():
    find, _ = fixture(["`fold(x)`", "Sorted records.", "Use fold(x) once."], [range(3)], [0])
    assert not find("Will this fold over?")
    assert not find("What is unfold(x)?")
    assert find("Use fold(x) here?")
    find, _ = fixture(["`fold(x)`", "Sorted records.", "Use fold(x) once."], [range(3)], [0, 2])
    assert find("What does fold return?")[0]["ids"] == ["0", "1", "2"]


def test_entry_requires_marker_even_when_metadata_matches():
    find, atoms = fixture(["Name: fold", "unrelated", "body"], [range(3)], [0])
    assert not find("Use --fold?")
    atoms["1"].text = "# `--fold`"
    assert find("Use --fold?")[0]["ids"] == ["1", "2"]
    assert not find("Use --fold-more?")


@pytest.mark.parametrize(
    "damage",
    ["none", "wrong_document", "duplicate", "gap", "overlap", "partial", "other_header", "no_second_rank"],
)
def test_partition_is_not_a_semantic_boundary(damage):
    query = "What does `fold` return?"
    find, atoms = fixture(
        ["`fold(x)`", "First line.", "Second line.", "End."],
        [[0, 1], [2, 3]],
        [1] if damage == "no_second_rank" else [1, 3],
    )
    if damage == "none":
        entry = find(query)[0]
        assert entry["ids"] == list("0123") and entry["continuation"]["ids"] == list("23")
        assert entry["anchor"] == "1" and entry["continuation"]["anchor"] == "3"
        return
    if damage == "wrong_document":
        atoms["2"].version_id = "v2"
    if damage == "duplicate":
        atoms["2"].evidence["block_id"] = "page-0-line-1-part-0"
    if damage == "gap":
        atoms["2"].evidence["block_id"] = "page-0-line-6-part-0"
    if damage == "overlap":
        atoms["2"].evidence["boxes"][0]["top"] = 2
    if damage == "partial":
        atoms["2"].evidence["start_offset"] = 1
    if damage == "other_header":
        atoms["2"].text = "`unfold(x)`"
    assert not find(query)


def test_expand_only_proved_code_names_when_prose_has_a_ranked_homonym():
    left = NS(id="p", confidence="FALLBACK_PAGE", kind="page", content_ids=["0", "1"])
    right = NS(id="q", confidence="FALLBACK_PAGE", kind="page", content_ids=["2", "3"])
    _, atoms = fixture(
        ["`fold(x)`", "Use fold(x) once.", "`last(x)`", "Use last(x) once."], [range(4)], range(4)
    )
    children = {key: dict(parent=left if key in left.content_ids else right, span_ids=[key]) for key in atoms}

    def run(question):
        _, offers = entries(
            NS(atoms=lambda ids: {i: atoms[i] for i in ids}),
            children,
            list(children),
            [],
            set(),
            question,
            "v",
            {},
        )
        return {p["symbols"][0]: p["outcome"] for p in offers}

    assert run("Does fold(x) skip the last item?") == dict(fold="pending", last="implicit_name_only")
    assert run("Use fold(x) or last(x)?") == dict(fold="pending", last="pending")
    assert run("Does last drop unknown(x)?") == dict(last="pending")


def test_missing_page_endpoint_requires_same_evidence_end_and_ancestor():
    from citeweave.named_entries import with_tails

    head = NS(kind="partition", confidence="FALLBACK_PAGE", content_ids=["a", "b"], parent_node_id="page")
    tail = NS(kind="partition", confidence="FALLBACK_PAGE", content_ids=["c", "d"], parent_node_id="page")
    kids = {"first": dict(parent=head, physical_edges=("a", "d"))}
    extra = dict(parent=tail, physical_edges=("a", "d"), span_ids=["d"])
    db = NS(page_ends=lambda ids: {"last": extra} if ids == {"d"} else {})

    def run():
        return with_tails(db, kids, ["first"], ["first"])[1]

    assert run() == ["first", "last"]
    tail.parent_node_id = "other"
    assert run() == ["first"]
    tail.parent_node_id = "page"
    extra["span_ids"] = ["c"]
    assert run() == ["first"]
    assert list(kids) == ["first"]


def test_additional_anchor_requires_the_complete_selected_receipt():
    from citeweave.named_entries import RANKED, admits_seventh
    from citeweave.retained_passages import REVISION

    ids = list("abcdefg")
    cfg = NS(structural_passage_selection=RANKED)
    offer = dict(unit="named_entry", outcome="selected", anchor="g")
    rec = dict(reason=REVISION, profile=RANKED, original_seeds=ids[:6], selected=[offer])
    pack = NS(seed_child_ids=ids, decisions=[rec], spans=[NS(seed_child_id="g")])
    assert admits_seventh(pack, cfg)
    assert not admits_seventh(pack, NS(structural_passage_selection="off"))
    for bad in [
        dict(anchor="f"),
        dict(outcome="anchor_limit"),
        dict(unit="clocked_records"),
        dict(continuation=None),
    ]:
        rec["selected"] = [dict(offer, **bad)]
        assert not admits_seventh(pack, cfg)
    rec["selected"] = [offer]
    pack.spans = []
    assert not admits_seventh(pack, cfg)
