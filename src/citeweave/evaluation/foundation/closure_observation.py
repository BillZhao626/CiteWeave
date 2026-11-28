"""Receipt and exact working-set verification for the opt-in closure adapter."""

import hashlib
import json
from types import SimpleNamespace

from citeweave.agent_closure import (
    FINAL_LOCATOR_PROJECTION,
    FINAL_PDF_READ_PROJECTION,
    ClosureTools,
    affirmative_quote_claim,
    expand_working_set,
    validate_closure,
)
from citeweave.agent_contract import AgentView, ToolResult
from citeweave.agent_required_evidence import (
    FINAL_ATTRIBUTION_INSTRUCTION,
    final_source_attribution_receipt,
    has_multiple_complete_source_reads,
)
from citeweave.agent_research import EvidenceReuse
from citeweave.agent_tools import ReadOnlyTools, excerpt
from citeweave.catalog import fingerprint
from citeweave.provider_accounting import serialize_request


def verify_closure_trace(raw):
    view = AgentView.model_validate(raw)
    phases = {p["id"]: p for p in view.provider}
    requests = [e for e in view.trace if e["kind"] == "model_request"]
    if len(requests) != len(phases) or len({e["provider_phase_id"] for e in requests}) != len(phases):
        raise ValueError("closure_request_membership")
    receipts: list[dict] = []
    responses, working, tools, decoder = {}, None, None, EvidenceReuse()
    required, initial_catalogue = None, None
    source_attribution = False
    for e in view.trace:
        if e["kind"] == "source_catalogue_observed":
            if (
                initial_catalogue is not None
                or tools is not None
                or fingerprint(e["data"]) != e["data_sha256"]
            ):
                raise ValueError("closure_initial_catalogue_identity")
            initial_catalogue = e["data"]
            if (
                initial_catalogue.get("revision") != "published-initial-literal-locator-metadata-v1"
                or {s["document_version_id"] for s in initial_catalogue["sources"]}
                != {str(v) for v in view.request.scope.version_ids}
                or len(initial_catalogue["locations"]) > 16
                or len(json.dumps(initial_catalogue, ensure_ascii=False).encode("utf8")) > 12000
            ):
                raise ValueError("closure_initial_catalogue_scope")
        elif e["kind"] == "evidence_working_set":
            working = e
        elif e["kind"] == "model_request":
            p = phases[e["provider_phase_id"]]
            if (
                json.loads(e["wire_body"]) != e["body"]
                or hashlib.sha256(e["wire_body"].encode()).hexdigest() != p["request_hash"]
                or p["request_hash"] != e["request_sha256"]
            ):
                raise ValueError("closure_request_identity")
            body = e["body"]
            if tools is None:
                inventory = json.loads(body["messages"][3]["content"].split("\n", 1)[1])
                tools = ClosureTools(inventory["scope"]["workspace_id"], view.request.scope, None)
                budget = json.loads(body["messages"][2]["content"].split("\n", 1)[1])
                if "required_evidence_contract" in budget:
                    from citeweave.evaluation.foundation.required_observation import RequiredObservation

                    options = {}
                    if budget.get("source_acquisition_contract") in {
                        "shared-source-acquisition-v1",
                        "shared-source-acquisition-v2",
                        "shared-source-acquisition-v3",
                        "shared-source-acquisition-v4",
                        "shared-source-acquisition-v5",
                        "shared-source-acquisition-v6",
                        "shared-source-acquisition-v7",
                        "shared-source-acquisition-v8",
                    }:
                        from citeweave.agent_source_acquisition import SourceAcquisitionTools

                        options["tools_factory"] = SourceAcquisitionTools
                    required = RequiredObservation(
                        inventory["scope"]["workspace_id"], view.request, tools.inventory, **options
                    )
                    if options:
                        if initial_catalogue is not None:
                            required.state.observe_location_data(initial_catalogue)
                        tools.tool_revision = required.state.tool_revision
                        tools.read_tools = required.state.read_tools
                        tools.required_read_groups = required.state.required_read_groups
            budget = json.loads(body["messages"][2]["content"].split("\n", 1)[1])
            if budget.get("initial_source_catalogue") != initial_catalogue:
                raise ValueError("closure_initial_catalogue_visibility")
            if working is None or working["step"] != e["step"]:
                raise ValueError("closure_working_set_missing")
            actual_bytes = len(serialize_request(body)) + 2048
            if (
                actual_bytes != working["actual_conservative_bytes"]
                or actual_bytes > working["hard_limit"] - 4096
            ):
                raise ValueError("closure_budget_headroom")
            if body["messages"][3] != tools.inventory_message():
                raise ValueError("closure_inventory_identity")
            projection = working["projection"]
            if projection:
                from citeweave.agent_closure import MARKER

                shown = json.loads(body["messages"][-1]["content"][len(MARKER) :])
                wire_revision = shown.get("wire_revision")
                final_projection = {
                    "working-set-table-v3": FINAL_LOCATOR_PROJECTION,
                    "working-set-table-v4": FINAL_PDF_READ_PROJECTION,
                }.get(wire_revision)
                if final_projection and (
                    not working["final_phase"]
                    or body["tool_choice"] != "none"
                    or working.get("observed_superset_fit", {}).get("final_locator_projection")
                    != final_projection
                ):
                    raise ValueError("closure_final_locator_authority")
                if final_projection == FINAL_PDF_READ_PROJECTION:
                    if required is None:
                        raise ValueError("closure_final_pdf_read_authority")
                    read_labels = {label for group in tools.required_read_groups() for label in group}
                    sources = {row["label"]: row["document_version_id"] for row in projection["evidence"]}
                    if (
                        not read_labels <= sources.keys()
                        or len({sources[label] for label in read_labels}) < 2
                    ):
                        raise ValueError("closure_final_pdf_read_authority")
                shown = expand_working_set(shown, projection)
                selection = projection.get("selection_revision")
                tools.read_first_working_set = selection == "read-first-ordered-groups-v1"
                reproduced = tools.working_set(
                    view.request.goal,
                    projection.get(
                        "selection_budget", sum(len(serialize_request(r)) for r in projection["evidence"])
                    ),
                    prefer_spans=selection in {"bounded-span-groups-v2", "read-first-ordered-groups-v1"},
                    preserve_metadata=projection.get("metadata_revision") == "observed-metadata-v2",
                    preserve_structure=projection.get("structure_revision")
                    == "observed-expression-groups-v1",
                    derived_cost=projection.get("cost_revision") == "derived-quote-hash-v1",
                    read_groups_only=projection.get("selection_fallback")
                    == "whole-read-groups-if-admitted-v1",
                )
                if "receipt_hash_revision" not in projection:
                    # Original first-task opaque SHA used insertion order before JSONB.
                    # Its wire/projection, exact row membership and receipt identity are
                    # still verified. Do not claim that legacy SHA is replayable.
                    reproduced.pop("receipt_hash_revision")
                    for expected, original in zip(
                        reproduced["receipts"], projection["receipts"], strict=True
                    ):
                        expected["result_sha256"] = original["result_sha256"]
                        if sorted(original["omitted_fields"]) == expected["omitted_fields"]:
                            expected["omitted_fields"] = original["omitted_fields"]
                if shown != projection or reproduced != projection:
                    raise ValueError("closure_projection_identity")
                labels = {r["label"] for r in projection["evidence"]}
                if any(m["role"] in {"assistant", "tool"} for m in body["messages"]):
                    raise ValueError("closure_fabricated_history")
            else:
                actual = [m["content"] for m in body["messages"] if m["role"] == "tool"]
                if actual != [r["model_observation"] for r in receipts]:
                    raise ValueError("closure_native_observation_identity")
                labels = {
                    r["label"] for receipt in receipts for r in receipt["result"]["data"].get("evidence", [])
                }
            if set(working["visible_labels"]) != labels or body["tool_choice"] != (
                "none" if working["final_phase"] else "auto"
            ):
                raise ValueError("closure_visibility_identity")
            if required is not None:
                expected_coverage = required.coverage(labels)
                budget = json.loads(body["messages"][2]["content"].split("\n", 1)[1])
                actual_coverage = dict(budget.get("required_evidence_contract", {}))
                source_attribution = actual_coverage.pop("instruction", None) == FINAL_ATTRIBUTION_INSTRUCTION
                if (
                    actual_coverage != expected_coverage
                    or working.get("required_evidence_coverage") != expected_coverage
                ):
                    raise ValueError("closure_need_coverage_identity")
                if source_attribution and (
                    not working["final_phase"] or not has_multiple_complete_source_reads(expected_coverage)
                ):
                    raise ValueError("closure_source_attribution_authority")
            final_format = body.get("response_format") == {"type": "json_object"}
            if isinstance(body.get("response_format"), dict) and "schema" in body["response_format"]:
                from citeweave.agent_claim_blocks import claim_output_schema
                from citeweave.local_model import closure_output_schema

                budget = json.loads(body["messages"][2]["content"].split("\n", 1)[1])
                final_format = (
                    p.get("provider") == "llama_cpp_local"
                    and body.get("tool_choice") == "none"
                    and "tools" not in body
                    and body["response_format"]
                    in (
                        dict(
                            type="json_object", schema=closure_output_schema(budget["exact_quote_required"])
                        ),
                        dict(
                            type="json_object",
                            schema=claim_output_schema(
                                list(working["visible_labels"]), budget["exact_quote_required"]
                            ),
                        ),
                    )
                )
            if working["final_phase"] != final_format:
                raise ValueError("closure_json_phase")
        elif e["kind"] == "model_response":
            p = phases[e["provider_phase_id"]]
            if (
                json.loads(e["wire_response"]) != e["response"]
                or hashlib.sha256(e["wire_response"].encode()).hexdigest() != p["result_hash"]
                or p["usage"] != e["response"].get("usage")
                or p["state"] != "COMPLETED"
            ):
                raise ValueError("closure_response_identity")
            wire = e.get("raw_provider_wire_response")
            if wire is not None and (
                json.loads(wire) != e["response"]
                or hashlib.sha256(wire.encode()).hexdigest() != e["raw_provider_wire_sha256"]
            ):
                raise ValueError("closure_raw_wire_identity")
            responses[e["step"]] = e["response"]
        elif e["kind"] == "model_decision":
            if responses[e["step"]]["choices"][0]["message"] != e["raw_message"]:
                raise ValueError("closure_decision_identity")
        elif e["kind"] == "tool_result":
            if tools is None:
                raise ValueError("closure_tool_before_request")
            proposal = e["proposal"]
            calls = responses[e["step"]]["choices"][0]["message"]["tool_calls"]
            if proposal not in calls or e["result"]["call_id"] != proposal["id"]:
                raise ValueError("closure_tool_identity")
            result = ToolResult.model_validate(e["result"])
            if decoder.expand(e["model_observation"]) != json.loads(ReadOnlyTools.observation(result)):
                raise ValueError("closure_raw_observation_identity")
            if required is not None:
                required.observe(proposal, result)
            tools.inventory.observe(result)
            tools.receipts.append(dict(proposal=proposal, result=e["result"]))
            for row in result.data.get("evidence", []):
                tools.citations[row["evidence_id"]] = SimpleNamespace(label=row["label"])
                if required is not None:
                    required.state.citations[row["evidence_id"]] = SimpleNamespace(
                        label=row["label"], document_version_id=row["document_version_id"]
                    )
            receipts.append(e)
    if view.status in {"COMPLETED", "REFUSED"}:
        validation = next(e for e in view.trace if e["kind"] == "final_quote_validation")
        final_raw = responses[validation["step"]]["choices"][0]["message"]["content"]
        observed = {
            r["label"]: r for receipt in receipts for r in receipt["result"]["data"].get("evidence", [])
        }
        for c in view.citations:
            if c.label not in labels or observed.get(c.label) != excerpt(c):
                raise ValueError("closure_final_observed_identity")
        normalization = validation["proof"].get("normalization_revision")
        if normalization not in {None, "observed-citation-presentation-v1"}:
            raise ValueError("closure_normalization_revision")
        representation = None
        if validation["proof"].get("output_representation") is not None:
            from citeweave.agent_claim_blocks import REVISION, render_claim_input

            if validation["proof"]["output_representation"] != REVISION:
                raise ValueError("closure_output_representation")
            final_raw, representation = render_claim_input(final_raw, labels)
        answer, proof = validate_closure(
            final_raw,
            view.citations,
            exact_required=affirmative_quote_claim(view.request.goal),
            normalize=normalization == "observed-citation-presentation-v1",
            syntax_recovery=validation["proof"].get("syntax_recovery") is not None,
        )
        proof.update(representation or {})
        if required is not None:
            proof["required_evidence_coverage"] = required.coverage(labels)
            if source_attribution:
                proof["final_source_attribution"] = final_source_attribution_receipt(
                    proof["required_evidence_coverage"], [c.label for c in view.citations]
                )
        if (
            answer != view.final_answer
            or proof != validation["proof"]
            or validation["visible_answer"] != answer
        ):
            raise ValueError("closure_final_identity")
    return view
