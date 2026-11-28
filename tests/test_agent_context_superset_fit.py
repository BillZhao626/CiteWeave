"""Context eviction, exact quote identity and unchanged full-wire budget risks."""

import json
from copy import deepcopy

import pytest
from test_a12_research import citation

from citeweave.agent_closure import (
    MARKER,
    GuidedBoundedClosureTools,
    SupersetBoundedClosureTools,
    compact_working_set,
    expand_working_set,
)
from citeweave.agent_tools import excerpt
from citeweave.provider_accounting import serialize_request


def context_fixture():
    scope = citation().span.scope
    search = [
        excerpt(
            citation(
                "Observed condition " + str(i) + ": " + "original fixture clause " * 8,
                label="E" + str(i),
                scope=scope,
                block="fixture-" + str(i),
            )
        )
        for i in range(1, 41)
    ]
    read = [
        excerpt(citation("PTO continuation " + str(i) + ".", label="E" + str(i), scope=scope))
        for i in range(41, 44)
    ]
    obj = object.__new__(SupersetBoundedClosureTools)
    obj.goal = "Observed condition"
    obj.receipts = [
        dict(
            proposal={},
            result=dict(call_id=name, tool=tool, status="OK", data=dict(evidence=rows)),
        )
        for name, tool, rows in [
            ("search", "search_evidence", search),
            ("read", "read_evidence_span", read),
        ]
    ]
    baseline = obj.working_set(
        obj.goal, 19000, prefer_spans=True, preserve_metadata=True, read_groups_only=True
    )
    body = dict(
        model="fixture",
        messages=[dict(role="user", content="original envelope " * 180) for _ in range(4)]
        + [
            dict(
                role="user",
                content=MARKER
                + json.dumps(compact_working_set(baseline, recovery=True), separators=(",", ":")),
            )
        ],
    )
    return obj, body, baseline, search, read


def test_full_wire_fit_keeps_all_original_evidence_and_only_adds_observed_rows():
    obj, body, baseline, search, read = context_fixture()
    before = deepcopy(body)
    proposed, projection, audit = obj.fit_observed_superset(body, baseline, 32000)
    assert body == before
    assert len(serialize_request(proposed)) + 2048 <= 32000 - 4096
    assert {r["label"] for r in read} < {r["label"] for r in projection["evidence"]}
    assert all(row in projection["evidence"] for row in baseline["evidence"])
    assert all(row in search + read for row in projection["evidence"])
    assert audit["added_labels"]
    encoded = json.loads(proposed["messages"][-1]["content"][len(MARKER) :])
    assert expand_working_set(encoded, projection) == projection


def test_read_only_fallback_accounts_for_every_observed_row_without_selecting_or_editing_it():
    obj, _, projection, search, read = context_fixture()
    selected = {row["label"] for row in projection["evidence"]}
    omitted = {row["label"] for row in projection["omitted_evidence"]}
    assert selected == {row["label"] for row in read}
    assert omitted == {row["label"] for row in search}
    assert not selected & omitted
    assert selected | omitted == {row["label"] for row in search + read}
    assert all(row["reason"] == "whole_read_only_fallback" for row in projection["omitted_evidence"])
    assert all(row["raw_call_ids"] == ["search"] for row in projection["omitted_evidence"])
    assert projection["evidence"] == read
    wire = compact_working_set(projection, recovery=True)
    assert wire["omitted_evidence"]["label_ranges"] == [[1, 40]]
    assert wire["omitted_evidence"]["count"] == len(omitted)
    assert wire["omitted_evidence"]["reason"].startswith("whole_read_only_fallback;")
    assert expand_working_set(wire, projection) == projection


def test_repeated_observed_rows_are_either_selected_once_or_omitted_once_with_all_actual_calls():
    obj, _, _, search, read = context_fixture()
    obj.receipts.append(
        dict(
            proposal={},
            result=dict(
                call_id="second-search", tool="search_evidence", status="OK", data=dict(evidence=search)
            ),
        )
    )
    projection = obj.working_set(
        obj.goal, 19000, prefer_spans=True, preserve_metadata=True, read_groups_only=True
    )
    assert projection["evidence"] == read
    assert len(projection["omitted_evidence"]) == len(search)
    assert all(row["raw_call_ids"] == ["search", "second-search"] for row in projection["omitted_evidence"])


@pytest.mark.parametrize("fault", ["count", "boolean_count", "range", "boolean_range", "missing", "revision"])
def test_compact_omission_identity_is_verified_without_expanding_untrusted_ranges(fault):
    _, _, projection, _, _ = context_fixture()
    wire = compact_working_set(projection, recovery=True)
    omitted = wire["omitted_evidence"]
    if fault == "count":
        omitted["count"] += 1
    elif fault == "boolean_count":
        omitted["count"] = True
    elif fault == "range":
        omitted["label_ranges"] = [[1, 10**30]]
    elif fault == "boolean_range":
        omitted["label_ranges"][0][0] = True
    elif fault == "missing":
        omitted.pop("label_ranges")
    else:
        omitted["revision"] = "unrecognized"
    with pytest.raises(ValueError, match="closure_omission_identity"):
        expand_working_set(wire, projection)


def test_cannot_trade_away_or_rewrite_a_baseline_clause(monkeypatch):
    obj, body, baseline, _, _ = context_fixture()
    replacement = deepcopy(baseline)
    replacement.pop("selection_fallback")
    replacement["evidence"][0]["quote"] = "A different condition is not the observed baseline."
    replacement["evidence"].append(dict(replacement["evidence"][-1], label="E99"))
    monkeypatch.setattr(obj, "working_set", lambda *a, **kw: replacement)
    proposed, projection, audit = obj.fit_observed_superset(body, baseline, 32000)
    assert proposed is body and projection is baseline and not audit["added_labels"]
    replacement["evidence"].pop(0)
    proposed, projection, audit = obj.fit_observed_superset(body, baseline, 32000)
    assert proposed is body and projection is baseline and not audit["added_labels"]


def test_does_not_change_an_ordinary_context_or_overflow_existing_request_limit():
    obj, body, baseline, _, _ = context_fixture()
    ordinary = dict(baseline)
    ordinary.pop("selection_fallback")
    proposed, projection, audit = obj.fit_observed_superset(body, ordinary, 32000)
    assert proposed is body and projection is ordinary and not audit["added_labels"]
    crowded = deepcopy(body)
    crowded["messages"][0]["content"] += "reserved envelope " * 500
    assert len(serialize_request(crowded)) + 2048 <= 27904
    proposed, projection, audit = obj.fit_observed_superset(crowded, baseline, 32000)
    assert len(serialize_request(proposed)) + 2048 <= 27904
    assert all(row in projection["evidence"] for row in baseline["evidence"])


def test_candidate_requires_explicit_profile(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    from real_e2e_execution import release_agent_tools

    assert release_agent_tools({"agent_profile": "bounded-v4"}) is SupersetBoundedClosureTools
    assert release_agent_tools({"agent_profile": "bounded-v3"}) is GuidedBoundedClosureTools
    assert not getattr(GuidedBoundedClosureTools, "observed_superset_fit", False)
    assert SupersetBoundedClosureTools.prompt_name == GuidedBoundedClosureTools.prompt_name


def test_final_locators_free_room_for_an_entire_observed_read():
    obj, body, _, _, read = context_fixture()
    obj.final_phase = True
    obj.final_locator_projection_revision = "closed-locator-receipts-v1"
    obj.required_read_groups = lambda: (tuple(row["label"] for row in read),)
    obj.receipts.insert(
        0,
        dict(
            proposal={},
            result=dict(
                call_id="catalogue",
                tool="list_source_locations",
                status="OK",
                data={
                    "locations": [
                        {"location_ref": "N" + str(i), "path": "Published locator metadata " * 20}
                        for i in range(1, 17)
                    ]
                },
            ),
        ),
    )
    obj.tool_revision = "shared-source-acquisition-v8"
    baseline = obj.working_set(obj.goal, 128, prefer_spans=True, preserve_metadata=True)
    body["tool_choice"] = "none"
    proposed, projection, audit = obj.fit_observed_superset(body, baseline, 32000)
    wire = json.loads(proposed["messages"][-1]["content"][len(MARKER) :])
    assert len(serialize_request(proposed)) + 2048 <= 32000 - 4096
    assert audit["final_locator_projection"] == "closed-locator-receipts-v1"
    assert all(row in projection["evidence"] for row in read)
    assert "locations" not in wire["receipts"][0]["non_evidence"]
    assert expand_working_set(wire, projection) == projection
    wire["receipts"][0]["non_evidence"]["closed_locator_audit"]["count"] -= 1
    with pytest.raises(ValueError, match="working_set_closed_locator_identity"):
        expand_working_set(wire, projection)
    obj.final_phase = False
    proposed, selected, audit = obj.fit_observed_superset(body, baseline, 32000)
    assert proposed is body and selected is baseline and not audit["added_labels"]


def test_final_pdf_projection_keeps_exact_labels_coordinates_offsets_and_quotes():
    _, _, projection, _, _ = context_fixture()
    projection["evidence"][0]["block_id"] = "page-0-line-0-part-0"
    projection["evidence"][1]["block_id"] = "page-15-line-29-part-2"
    projection["evidence"][2]["block_id"] = "page-1-line-42"
    wire = compact_working_set(projection, recovery=True, closed_locators=True, compact_pdf_reads=True)
    assert wire["wire_revision"] == "working-set-table-v4"
    table = wire["evidence"]["evidence"]
    assert "evidence_id" not in table["columns"]
    assert [row[2] for row in table["rows"]] == [[0, 0, 0], [15, 29, 2], [1, 42]]
    assert expand_working_set(wire, projection) == projection

    changed_coordinate = deepcopy(wire)
    changed_coordinate["evidence"]["evidence"]["rows"][0][2][0] = False
    with pytest.raises(ValueError, match="working_set_pdf_identity"):
        expand_working_set(changed_coordinate, projection)
    swapped_rows = deepcopy(wire)
    swapped_rows["evidence"]["evidence"]["rows"].reverse()
    with pytest.raises(ValueError, match="working_set_pdf_identity"):
        expand_working_set(swapped_rows, projection)
    projection["evidence"][0]["block_id"] = "page-00-line-0-part-0"
    with pytest.raises(ValueError, match="working_set_pdf_block"):
        compact_working_set(projection, recovery=True, closed_locators=True, compact_pdf_reads=True)
