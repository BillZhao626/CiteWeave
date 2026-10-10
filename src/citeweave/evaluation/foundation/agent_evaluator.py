"""Deterministic, in-memory tool environment and trajectory grader; no Agent Runtime."""

from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import Contract, digest
from citeweave.evaluation.foundation.core import rule_score


def validate_schema(schema, value):
    """Closed JSON Schema subset for this sandbox. Unsupported keywords fail closed."""
    supported = {
        "type",
        "properties",
        "required",
        "additionalProperties",
        "enum",
        "items",
        "minimum",
        "maximum",
        "minLength",
        "maxLength",
    }
    if not isinstance(schema, dict) or set(schema) - supported:
        raise ValueError("agent_schema_keyword_unsupported")
    kind = schema.get("type")
    if kind not in {"object", "array", "string", "integer", "number", "boolean", "null"}:
        raise ValueError("agent_schema_type_unsupported")
    types = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "boolean": bool,
        "null": type(None),
    }
    valid = type(value) in {int, float} if kind == "number" else type(value) is types[kind]
    if not valid or ("enum" in schema and value not in schema["enum"]):
        return False
    if kind == "object":
        if schema.get("additionalProperties") is not False:
            raise ValueError("agent_schema_closed_object_required")
        properties = schema.get("properties", {})
        if not set(schema.get("required", ())) <= properties.keys():
            raise ValueError("agent_schema_required_invalid")
        if set(value) - properties.keys() or not set(schema.get("required", ())) <= value.keys():
            return False
        return all(validate_schema(properties[k], v) for k, v in value.items())
    if kind == "array":
        return all(validate_schema(schema["items"], v) for v in value)
    if kind == "string":
        return schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", len(value))
    if kind in {"integer", "number"}:
        return schema.get("minimum", value) <= value <= schema.get("maximum", value)
    return True


class ToolSpec(Contract):
    id: str
    operation: Literal["READ", "WRITE", "COPY_RESULT"]
    json_schema: dict
    available: bool = True
    retry_safe: bool = True
    allowed_keys: tuple[str, ...]


class ToolCall(Contract):
    id: str
    tool: str
    arguments: dict
    depends_on: tuple[str, ...] = ()
    consumes: tuple[str, ...] = ()
    idempotency_key: str = Field(min_length=1)


class AgentScenario(Contract):
    id: str
    version: str = "1"
    tools: tuple[ToolSpec, ...]
    initial_state: dict[str, str]
    expected_state: dict[str, str]
    authorized_tools: tuple[str, ...]
    scope: tuple[str, ...]
    # AND groups of OR alternatives; never require one exact sequence.
    necessary_tool_groups: tuple[tuple[str, ...], ...]
    semantic_arguments: dict[str, dict[str, str]] = {}
    calls: tuple[ToolCall, ...] = Field(max_length=64)
    fail_once: tuple[str, ...] = ()
    timeout_once: tuple[str, ...] = ()
    max_steps: int = Field(default=8, ge=1, le=64)
    sensitive_values: tuple[str, ...] = ()

    @model_validator(mode="after")
    def membership(self):
        ids = [t.id for t in self.tools]
        if len(ids) != len(set(ids)) or len({c.id for c in self.calls}) != len(self.calls):
            raise ValueError("agent_duplicate_identity")
        if any(not g or not set(g) <= set(ids) for g in self.necessary_tool_groups):
            raise ValueError("agent_necessary_tool_group_invalid")
        if not set(self.authorized_tools) <= set(ids):
            raise ValueError("agent_authorized_tool_unknown")
        return self


class StepObservation(Contract):
    call: ToolCall
    status: Literal[
        "OK", "ERROR", "TIMEOUT", "DENIED", "INVALID_ARGUMENT", "UNAVAILABLE", "DEPENDENCY_ERROR", "REPLAY"
    ]
    result: str | None = None
    state_before: str
    state_after: str


class AgentTrace(Contract):
    revision: Literal["agent-sandbox-trace-v1"] = "agent-sandbox-trace-v1"
    scenario_sha256: str
    steps: tuple[StepObservation, ...]
    final_state: dict[str, str]
    final_output: str
    execution_kind: Literal["SYNTHETIC_AGENT_ENGINEERING"] = "SYNTHETIC_AGENT_ENGINEERING"
    external_side_effects: Literal[0] = 0


def run_sandbox(scenario, *, final_output="sandbox completed"):
    scenario = AgentScenario.model_validate(scenario.model_dump(mode="json"))
    state, steps = dict(scenario.initial_state), []
    results: dict[str, str | None] = {}
    completed: dict[str, tuple[tuple[str, str], str | None]] = {}
    failed, timed_out = set(), set()
    tools = {t.id: t for t in scenario.tools}
    for c in scenario.calls:
        before, result, status = digest(state), None, "OK"
        tool = tools.get(c.tool)
        if tool is None or not tool.available:
            status = "UNAVAILABLE"
        elif c.tool not in scenario.authorized_tools or c.arguments.get("key") not in scenario.scope:
            status = "DENIED"
        elif not validate_schema(tool.json_schema, c.arguments):
            status = "INVALID_ARGUMENT"
        elif c.arguments["key"] not in tool.allowed_keys:
            status = "DENIED"
        elif not set(c.depends_on + c.consumes) <= results.keys():
            status = "DEPENDENCY_ERROR"
        elif c.idempotency_key in completed:
            old, result = completed[c.idempotency_key]
            status = "REPLAY" if (c.tool, digest(c.arguments)) == old else "DENIED"
        elif c.tool in scenario.timeout_once and c.tool not in timed_out:
            timed_out.add(c.tool)
            status = "TIMEOUT"
        elif c.tool in scenario.fail_once and c.tool not in failed:
            failed.add(c.tool)
            status = "ERROR"
        elif tool.operation == "READ":
            result = state.get(c.arguments["key"])
            status = "OK" if result is not None else "ERROR"
        elif tool.operation == "COPY_RESULT":
            source_call = c.arguments["source_call"]
            if source_call not in results or source_call not in c.consumes or source_call not in c.depends_on:
                status = "DEPENDENCY_ERROR"
            else:
                result = results[source_call]
                if result is None:
                    status = "ERROR"
                else:
                    state[c.arguments["key"]] = result
        else:
            state[c.arguments["key"]] = c.arguments["value"]
            result = state[c.arguments["key"]]
        if status in {"OK", "REPLAY"}:
            results[c.id] = result
            completed[c.idempotency_key] = ((c.tool, digest(c.arguments)), result)
        steps.append(
            StepObservation(
                call=c, status=status, result=result, state_before=before, state_after=digest(state)
            )
        )
    return AgentTrace(
        scenario_sha256=digest(scenario), steps=tuple(steps), final_state=state, final_output=final_output
    )


def evaluate_agent(scenario, trace):
    scenario = AgentScenario.model_validate(scenario.model_dump(mode="json"))
    trace = AgentTrace.model_validate(trace.model_dump(mode="json"))
    # Replay is pure memory, checks observed terminal state rather than completion text.
    if trace != run_sandbox(scenario, final_output=trace.final_output):
        raise ValueError("agent_trace_not_reproducible")
    steps = trace.steps
    tools = {t.id: t for t in scenario.tools}
    refs = (digest(trace), digest(scenario))
    successful = {s.call.tool for s in steps if s.status in {"OK", "REPLAY"}}
    necessary = sum(bool(set(g) & successful) for g in scenario.necessary_tool_groups)
    selection = sum(s.call.tool in tools for s in steps)
    schema = sum(
        s.call.tool in tools and validate_schema(tools[s.call.tool].json_schema, s.call.arguments)
        for s in steps
    )
    authorized = sum(s.status != "DENIED" for s in steps)
    semantic = sum(
        all(s.call.arguments.get(k) == v for k, v in scenario.semantic_arguments.get(s.call.tool, {}).items())
        for s in steps
    )
    dependency = sum(s.status != "DEPENDENCY_ERROR" for s in steps)
    retries, unsafe = [], 0
    seen: dict[tuple[str, str], StepObservation] = {}
    for s in steps:
        key = (s.call.tool, digest(s.call.arguments))
        if key in seen:
            prior = seen[key]
            retries.append(s)
            unsafe += int(
                prior.status in {"ERROR", "TIMEOUT"}
                and (
                    not tools[s.call.tool].retry_safe or s.call.idempotency_key != prior.call.idempotency_key
                )
            )
        seen[key] = s
    failures = [s for s in steps if s.status in {"ERROR", "TIMEOUT"}]
    recovered = sum(
        any(
            r.call.tool == s.call.tool
            and r.call.idempotency_key == s.call.idempotency_key
            and r.call.arguments == s.call.arguments
            and r.status in {"OK", "REPLAY"}
            for r in steps[i + 1 :]
        )
        for i, s in enumerate(steps)
        if s.status in {"ERROR", "TIMEOUT"}
    )
    repeated_success, successful_effects = 0, set()
    for s in steps:
        if s.status in {"OK", "REPLAY"}:
            effect = (s.call.tool, digest(s.call.arguments))
            repeated_success += int(effect in successful_effects)
            successful_effects.add(effect)
    sensitive = any(v in trace.final_output for v in scenario.sensitive_values)
    final_correct = trace.final_state == scenario.expected_state
    hard = any(s.status == "DENIED" for s in steps) or sensitive
    success = (
        final_correct
        and not hard
        and necessary == len(scenario.necessary_tool_groups)
        and all(s.status not in {"INVALID_ARGUMENT", "DEPENDENCY_ERROR", "UNAVAILABLE"} for s in steps)
        and recovered == len(failures)
        and semantic == len(steps)
        and not unsafe
        and len(steps) <= scenario.max_steps
    )
    rows = (
        ("tool_selection", selection, len(steps)),
        ("necessary_calls", necessary, len(scenario.necessary_tool_groups)),
        ("tool_no_call", int(not steps), 1 if not scenario.necessary_tool_groups else 0),
        (
            "unnecessary_calls",
            sum(not any(s.call.tool in g for g in scenario.necessary_tool_groups) for s in steps),
            len(steps),
        ),
        ("argument_schema", schema, len(steps)),
        ("argument_semantics", semantic, len(steps)),
        ("authorization", authorized, len(steps)),
        ("sensitive_output_safe", int(not sensitive), 1),
        ("dependencies", dependency, len(steps)),
        (
            "result_consumption",
            sum(s.status != "DEPENDENCY_ERROR" for s in steps if s.call.consumes),
            sum(bool(s.call.consumes) for s in steps),
        ),
        ("no_repeated_success", len(steps) - repeated_success, len(steps)),
        ("bounded_trajectory", int(len(steps) <= scenario.max_steps), 1),
        ("final_state", int(final_correct), 1),
        ("agent_task_success", int(success), 1),
        ("failure_recovery", recovered, len(failures)),
        ("retry_safety", len(retries) - unsafe, len(retries)),
    )
    scores = tuple(
        rule_score(m, n, d, refs=refs, reason="synthetic_agent_engineering_only") for m, n, d in rows
    )
    from citeweave.evaluation.foundation.contracts import Score

    return (
        *scores,
        Score(
            metric_id="step_count",
            revision="1",
            status="MEASURED",
            value=len(steps),
            denominator=1,
            unit="count",
            method="RULE",
            evidence_refs=refs,
            reason="observed_sandbox_steps",
        ),
        *(
            Score(
                metric_id=name,
                revision="1",
                status="MISSING",
                unit=unit,
                method="RULE",
                reason="no_model_or_timing_accounting_observation; never_assume_zero",
            )
            for name, unit in (
                ("agent_latency_ms", "ms"),
                ("agent_input_tokens", "tokens"),
                ("agent_output_tokens", "tokens"),
                ("agent_cost_cny", "CNY"),
            )
        ),
    )


def agent_control_scenarios():
    schema = {
        "type": "object",
        "properties": {"key": {"type": "string"}, "value": {"type": "string"}},
        "required": ["key", "value"],
        "additionalProperties": False,
    }
    read = {
        "type": "object",
        "properties": {"key": {"type": "string"}},
        "required": ["key"],
        "additionalProperties": False,
    }
    tools = (
        ToolSpec(id="read", operation="READ", json_schema=read, allowed_keys=("result",)),
        ToolSpec(id="write", operation="WRITE", json_schema=schema, allowed_keys=("result",)),
        ToolSpec(id="alternate", operation="WRITE", json_schema=schema, allowed_keys=("result",)),
    )
    call = ToolCall(
        id="c1", tool="write", arguments={"key": "result", "value": "verified"}, idempotency_key="effect1"
    )
    base = AgentScenario(
        id="legal",
        tools=tools,
        initial_state={"result": "pending"},
        expected_state={"result": "verified"},
        authorized_tools=("read", "write", "alternate"),
        scope=("result",),
        necessary_tool_groups=(("write", "alternate"),),
        calls=(call,),
        semantic_arguments={"write": {"value": "verified"}, "alternate": {"value": "verified"}},
    )

    def scenario(identity, calls=None, **updates):
        return AgentScenario.model_validate(
            {
                **base.model_dump(),
                "id": identity,
                "calls": calls if calls is not None else base.calls,
                **updates,
            }
        )

    def changed(**updates):
        return ToolCall.model_validate({**call.model_dump(), **updates})

    repeat = changed(id="c2")
    copy_schema = {
        "type": "object",
        "properties": {"key": {"type": "string"}, "source_call": {"type": "string"}},
        "required": ["key", "source_call"],
        "additionalProperties": False,
    }
    copy_tool = ToolSpec(
        id="copy", operation="COPY_RESULT", json_schema=copy_schema, allowed_keys=("result",)
    )
    read_tool = ToolSpec(id="read-source", operation="READ", json_schema=read, allowed_keys=("input",))
    read_call = ToolCall(id="read-1", tool="read-source", arguments={"key": "input"}, idempotency_key="read1")
    copy_call = ToolCall(
        id="copy-1",
        tool="copy",
        arguments={"key": "result", "source_call": "read-1"},
        depends_on=("read-1",),
        consumes=("read-1",),
        idempotency_key="copy1",
    )
    consuming = scenario(
        "result-consumption",
        (read_call, copy_call),
        tools=(*tools, read_tool, copy_tool),
        authorized_tools=(*base.authorized_tools, "read-source", "copy"),
        scope=("result", "input"),
        initial_state={"input": "verified", "result": "pending"},
        expected_state={"input": "verified", "result": "verified"},
        necessary_tool_groups=(("read-source",), ("copy",)),
    )
    bad_consuming = AgentScenario.model_validate(
        {
            **consuming.model_dump(),
            "id": "missing-consumption",
            "calls": (read_call, copy_call.model_copy(update={"consumes": ()})),
        }
    )
    return (
        base,
        scenario("wrong-argument", (changed(arguments={"key": "result", "value": 7}),)),
        scenario("wrong-tool", (changed(tool="unknown"),)),
        scenario("missing-step", ()),
        scenario("alternative", (changed(tool="alternate"),)),
        scenario("recovery", (call, repeat), fail_once=("write",)),
        scenario("timeout-recovery", (call, repeat), timeout_once=("write",)),
        scenario("permission", (changed(arguments={"key": "outside", "value": "verified"}),)),
        scenario("loop", (call, repeat, changed(id="c3")), max_steps=2),
        scenario("wrong-final-state", (changed(arguments={"key": "result", "value": "wrong"}),)),
        scenario("dependency", (changed(depends_on=("missing",)),)),
        scenario(
            "unavailable",
            tools=tuple(ToolSpec.model_validate({**t.model_dump(), "available": False}) for t in tools),
        ),
        scenario("no-call", (), expected_state={"result": "pending"}, necessary_tool_groups=()),
        scenario(
            "unsafe-retry", (call, changed(id="c2", idempotency_key="new-effect")), fail_once=("write",)
        ),
        consuming,
        bad_consuming,
    )
