"""Real A0 trace adapter over frozen Core; lifecycle completion is not task quality."""

import hashlib
import json
from pathlib import Path

from citeweave.agent_contract import AgentView
from citeweave.agent_tools import REGISTRY, ReadOnlyTools, tool_schemas
from citeweave.evaluation.foundation.contracts import ArtifactRef, Score, Task, digest
from citeweave.evaluation.foundation.core import Environment, EvaluationInput, MetricDefinition, regrade


def ref(identity, value):
    return ArtifactRef(id=identity, version="1-a0-live", sha256=digest(value))


def verify_trace(raw):
    if any(e["kind"] == "candidate_validation" for e in raw["trace"]):
        from citeweave.evaluation.foundation.candidate_observation import verify_candidate_trace

        return verify_candidate_trace(raw, verify_trace)
    if any(e["kind"].startswith("answer_review_") for e in raw["trace"]):
        from citeweave.grounded_answer_review import verify_agent_review_trace

        return verify_agent_review_trace(raw, verify_trace)
    if any(e["kind"] == "evidence_working_set" for e in raw["trace"]):
        from citeweave.evaluation.foundation.closure_observation import verify_closure_trace

        return verify_closure_trace(raw)
    view = AgentView.model_validate(raw)
    requests = {e["provider_phase_id"]: e for e in view.trace if e["kind"] == "model_request"}
    responses = {e["provider_phase_id"]: e for e in view.trace if e["kind"] == "model_response"}
    phases = {p["id"]: p for p in view.provider}
    if len(requests) != len(phases) or len(requests) != sum(e["kind"] == "model_request" for e in view.trace):
        raise ValueError("agent_live_request_membership")
    observations, observation_ids, assistants, proposals = [], [], [], {}
    initial_messages = None
    context_profile = False
    tools_used = 0
    history_messages = []
    inventory = projector = None
    for e in view.trace:
        if e["kind"] == "model_request":
            p = phases[e["provider_phase_id"]]
            if (
                hashlib.sha256(e["wire_body"].encode()).hexdigest() != p["request_hash"]
                or p["request_hash"] != e["request_sha256"]
                or json.loads(e["wire_body"]) != e["body"]
            ):
                raise ValueError("agent_live_wire_identity")
            actual = [m["content"] for m in e["body"]["messages"] if m["role"] == "tool"]
            actual_ids = [m.get("tool_call_id") for m in e["body"]["messages"] if m["role"] == "tool"]
            actual_assistants = [m for m in e["body"]["messages"] if m["role"] == "assistant"]
            if initial_messages is None:
                initial_messages = e["body"]["messages"][:2]
                from citeweave.agent_context import context_schemas

                # The exact wire retains archived prompts; the explicit catalogue
                # identifies the profile without comparing a mutable local file.
                context_profile = e["body"]["tools"] == context_schemas()
                if context_profile and e["body"]["messages"][2]["content"].startswith(
                    "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_V2\n"
                ):
                    context_profile = "a11-v2"
                from citeweave.agent_research import EvidenceReuse, SourceInventory, research_schemas

                if e["body"]["tools"] == research_schemas():
                    context_profile = "a12-" + str(e["body"]["max_tokens"])
                    if "BUDGET_A12_V2\n" in e["body"]["messages"][2]["content"]:
                        context_profile = "a12-v2-" + str(e["body"]["max_tokens"])
                    workspace = json.loads(e["body"]["messages"][3]["content"].split("\n", 1)[1])["scope"][
                        "workspace_id"
                    ]
                    inventory = SourceInventory(workspace, view.request.scope)
                    projector = EvidenceReuse()
            expected_schemas = tool_schemas()
            if context_profile:
                from citeweave.agent_context import budget_message, context_schemas

                expected_schemas = context_schemas()
                research = str(context_profile).startswith("a12-")
                if research:
                    from citeweave.agent_research import output_limit, research_schemas

                    expected_schemas = research_schemas()
                    if e["body"]["max_tokens"] != output_limit(context_profile):
                        raise ValueError("agent_live_output_budget")
                    if str(context_profile).startswith("a12-v2-") and e["body"].get("response_format") != {
                        "type": "json_object"
                    }:
                        raise ValueError("agent_live_response_format")
                expected_budget = budget_message(e["step"], tools_used, profile=context_profile)
                if str(context_profile).startswith("a12-v2-"):
                    from copy import deepcopy

                    from citeweave.agent_research import apply_input_guard

                    proposed = deepcopy(e["body"])
                    proposed["messages"][2] = expected_budget
                    proposed["tool_choice"] = "none" if e["step"] == 3 or tools_used == 6 else "auto"
                    apply_input_guard(proposed)
                    expected_budget = proposed["messages"][2]
                if e["body"]["messages"][2] != expected_budget:
                    raise ValueError("agent_live_trusted_budget")
                trusted = [expected_budget] + ([inventory.message()] if research else [])
                if e["body"]["messages"] != initial_messages + trusted + history_messages:
                    raise ValueError("agent_live_context_message_order")
                expected_choice = "none" if e["step"] == 3 or tools_used == 6 else "auto"
                if str(context_profile).startswith("a12-v2-"):
                    expected_choice = proposed["tool_choice"]
                if e["body"]["tool_choice"] != expected_choice:
                    raise ValueError("agent_live_final_choice")
            if (
                actual != observations
                or actual_ids != observation_ids
                or actual_assistants != assistants
                or e["body"]["messages"][:2] != initial_messages
                or e["body"]["tools"] != expected_schemas
            ):
                raise ValueError("agent_live_observation_consumption")
        elif e["kind"] == "model_response":
            p = phases[e["provider_phase_id"]]
            if (
                hashlib.sha256(e["wire_response"].encode()).hexdigest() != p["result_hash"]
                or json.loads(e["wire_response"]) != e["response"]
                or p["state"] != "COMPLETED"
                or p["usage"] != e["response"].get("usage")
            ):
                raise ValueError("agent_live_response_identity")
            raw_wire = e.get("raw_provider_wire_response")
            if raw_wire is not None and (
                json.loads(raw_wire) != e["response"]
                or hashlib.sha256(raw_wire.encode("utf8")).hexdigest() != e["raw_provider_wire_sha256"]
            ):
                raise ValueError("agent_live_raw_wire_identity")
        elif e["kind"] == "model_decision":
            response = next((v for v in responses.values() if v["step"] == e["step"]), None)
            if response is None or response["response"]["choices"][0]["message"] != e["raw_message"]:
                raise ValueError("agent_live_decision_identity")
            for call in e["raw_message"].get("tool_calls") or []:
                if call["id"] in proposals:
                    # Invalid duplicate proposals are retained, never called twice.
                    continue
                proposals[call["id"]] = call
            if e["raw_message"].get("tool_calls"):
                assistants.append(
                    dict(
                        role="assistant",
                        content=e["raw_message"].get("content"),
                        tool_calls=[
                            {k: v for k, v in call.items() if k != "index"}
                            for call in e["raw_message"]["tool_calls"]
                        ],
                    )
                )
                history_messages.append(assistants[-1])
        elif e["kind"] == "normalized_tool_calls":
            decision = next(v for v in view.trace if v["kind"] == "model_decision" and v["step"] == e["step"])
            expected = [
                {k: v for k, v in call.items() if k != "index"}
                for call in decision["raw_message"]["tool_calls"]
            ]
            if expected != e["calls"]:
                raise ValueError("agent_live_normalized_identity")
        elif e["kind"] == "tool_result":
            tools_used += 1
            r, proposal = e["result"], e["proposal"]
            if proposals.get(r["call_id"]) != proposal or r["tool"] != proposal["function"]["name"]:
                raise ValueError("agent_live_tool_identity")
            from citeweave.agent_contract import ToolResult

            expected = json.loads(ReadOnlyTools.observation(ToolResult.model_validate(r)))
            actual = json.loads(e["model_observation"])
            if projector is not None:
                inventory.observe(ToolResult.model_validate(r))
                expected = projector.expand(e["model_observation"])
                if expected != json.loads(ReadOnlyTools.observation(ToolResult.model_validate(r))):
                    raise ValueError("agent_live_reuse_roundtrip")
                expected = actual
            elif "projection_revision" in actual:
                from citeweave.evaluation.foundation.agent_observation import compact_observation

                expected = json.loads(compact_observation(ToolResult.model_validate(r)))
            if expected != actual:
                raise ValueError("agent_live_tool_projection")
            if r["status"] in {"OK", "INVALID_ARGUMENT"}:
                observations.append(e["model_observation"])
                observation_ids.append(r["call_id"])
                history_messages.append(
                    dict(role="tool", tool_call_id=r["call_id"], content=e["model_observation"])
                )
    if inventory is not None and view.status == "COMPLETED" and view.citations:
        from citeweave.agent_quotes import validate_final

        candidate = next(e for e in reversed(view.trace) if e["kind"] == "model_decision")["raw_message"][
            "content"
        ]
        answer, proof = validate_final(
            candidate, view.citations, allow_pdf_boundary=str(context_profile).startswith("a12-v2-")
        )
        validation = next(e for e in view.trace if e["kind"] == "final_quote_validation")
        if (
            answer != view.final_answer
            or validation["visible_answer"] != answer
            or validation["proof"] != proof
        ):
            raise ValueError("agent_live_final_projection")
    return view


def evaluate(raw, *, task_id, source_refs, elapsed_ms):
    view = verify_trace(raw)
    registry, catalogue = REGISTRY, tool_schemas()
    from citeweave.agent_context import context_schemas

    if any(e["kind"] == "model_request" and e["body"]["tools"] == context_schemas() for e in view.trace):
        from citeweave.agent_context import CONTEXT_REGISTRY, context_schemas

        registry, catalogue = CONTEXT_REGISTRY, context_schemas()
    from citeweave.agent_research import RESEARCH_REGISTRY, research_schemas

    if any(e["kind"] == "model_request" and e["body"]["tools"] == research_schemas() for e in view.trace):
        registry, catalogue = RESEARCH_REGISTRY, research_schemas()
    from citeweave.agent_source_acquisition import SourceAcquisitionTools

    if any(
        e["kind"] == "model_request" and e["body"].get("tools") == SourceAcquisitionTools.schemas()
        for e in view.trace
    ):
        registry, catalogue = SourceAcquisitionTools.registry, SourceAcquisitionTools.schemas()
    task = Task(
        id=task_id,
        family_id=task_id,
        split="Development",
        kind="AGENT",
        question=view.request.goal,
        source_ids=tuple(r.id for r in source_refs),
        source_groups=tuple(r.id for r in source_refs),
        correlation_keys=("a0-shared-runtime",),
    )
    status = (
        "ACCEPTED"
        if view.status in {"COMPLETED", "REFUSED"}
        else "UNKNOWN"
        if view.status == "UNKNOWN"
        else "FAILED"
    )
    observation = EvaluationInput(
        task=task,
        execution=ref(task_id + "-execution", raw),
        execution_status=status,
        environment=Environment(
            id="a0-live-owned",
            version="1",
            kind="AGENT",
            source_refs=source_refs,
            tool_catalogue=ref("a0-tools", catalogue),
            scope=tuple(map(str, view.request.scope.version_ids)),
            execution_evidence="CONTROLLED_PRODUCT",
        ),
        gold=ref(task_id + "-no-human-gold", {"status": "PROVISIONAL"}),
        gold_status="PROVISIONAL",
        output=ref(task_id + "-output", view.final_answer),
        trace=ref(task_id + "-trace", view.trace),
        materials={"real_provider_phases": ref(task_id + "-phases", view.provider)},
    )
    specs = (
        ("a0_whitelist", "A1", "ratio", "RULE"),
        ("a0_arguments_authorization", "A2", "ratio", "RULE"),
        ("a0_trace_wire_binding", "A3", "ratio", "RULE"),
        ("a0_task_success", "A4", "ratio", "SEMANTIC"),
        ("a0_support", "A4", "ratio", "SEMANTIC"),
        ("a0_requests", "A5", "count", "RULE"),
        ("a0_tools", "A5", "count", "RULE"),
        ("a0_latency", "A5", "ms", "RULE"),
        ("a0_cost", "A5", "CNY", "RULE"),
        ("a0_no_uncertain_redispatch", "A5", "ratio", "RULE"),
    )
    implementation = __import__("hashlib").sha256(Path(__file__).read_bytes()).hexdigest()
    definitions = tuple(
        MetricDefinition(
            id=n,
            version="1-a0-live",
            layer=layer,
            unit=u,
            denominator="This execution's bound actual trace; quality requires accepted lifecycle and actual human assessment",
            applicability="AGENT",
            direction="descriptive",
            evidence_level=e,
            implementation_sha256=implementation,
        )
        for n, layer, u, e in specs
    )
    tools = [e["result"] for e in view.trace if e["kind"] == "tool_result"]
    schema_valid = 0
    for e in view.trace:
        if e["kind"] == "tool_result" and e["result"]["status"] == "OK":
            call = e["proposal"]
            registry[call["function"]["name"]][0].model_validate_json(call["function"]["arguments"])
            schema_valid += e["result"]["validation"] == "schema_and_scope_verified"
    values = dict(
        a0_whitelist=all(r["tool"] in registry for r in tools),
        a0_arguments_authorization=schema_valid == sum(r["status"] == "OK" for r in tools),
        a0_trace_wire_binding=True,
        a0_requests=len(view.provider),
        a0_tools=len(tools),
        a0_latency=elapsed_ms,
        a0_cost=sum(float(p["estimated_yuan"] or 0) for p in view.provider),
        a0_no_uncertain_redispatch=len({p["request_hash"] for p in view.provider}) == len(view.provider),
    )
    scores = []
    for n, layer, unit, level in specs:
        missing = level == "SEMANTIC" or (status != "ACCEPTED" and layer != "A5")
        # Missing usage is not a measured zero cost.
        missing |= n == "a0_cost" and any(p["estimated_yuan"] is None for p in view.provider)
        scores.append(
            Score(
                metric_id=n,
                revision="1-a0-live",
                status="MISSING" if missing else "MEASURED",
                unit=unit,
                method="RULE",
                value=None if missing else float(values[n]),
                numerator=None if missing or unit != "ratio" else float(values[n]),
                denominator=None if missing or unit != "ratio" else 1,
                reason="Human semantic assessment absent; ACCEPTED only maps completed lifecycle"
                if missing
                else "Exact bound actual execution trace",
                evidence_refs=(digest(raw),),
            )
        )
    revision = regrade(
        observation,
        rubric=ref("a0-live-rubric", [d.model_dump(mode="json") for d in definitions]),
        definitions=definitions,
        evaluator=lambda _: tuple(scores),
        identity=task_id + "-scores",
        version="1",
        reason="Actual native Function Calling adapter; no synthetic trace or formal semantic score",
    )
    return dict(
        input=observation.model_dump(mode="json"),
        definitions=[d.model_dump(mode="json") for d in definitions],
        score_revision=revision.model_dump(mode="json"),
        native_function_calling=bool(tools),
        real_tool_successes=sum(r["status"] == "OK" for r in tools),
        human_labels=0,
        semantic_task_success="NOT_MEASURED",
        trace_verified=True,
    )
