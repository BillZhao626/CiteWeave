"""Finite native Function Calling loop; exact proposals and final citation validation."""

import json
import time
from dataclasses import dataclass

from citeweave.agent_tools import ReadOnlyTools, tool_schemas
from citeweave.answering import REFUSAL, validate_citations
from citeweave.settings import ROOT

DIRECT = "我可以在授权文档内检索证据、查看文档元数据和读取精确证据片段。"


@dataclass(frozen=True)
class LoopOutcome:
    status: str
    answer: str | None = None
    citations: tuple = ()
    error: str | None = None


def run_loop(request, tools, decision, record, *, max_decisions=4, max_tools=6, context_profile=False):
    from citeweave.agent_context import context_revision

    revision = context_revision(context_profile)
    from citeweave.agent_research import output_limit

    research = revision in ("agent-a12-v1", "agent-a12-v2", "agent-a13-v1")
    closure, finalize = revision == "agent-a13-v1", False
    messages = [
        dict(
            role="system",
            content=(ROOT / f"prompts/{revision}.txt").read_text("utf8"),
        ),
        dict(role="user", content=json.dumps(request.model_dump(mode="json"), ensure_ascii=False)),
    ]
    seen_ids, tool_count = set(), 0
    for step in range(max_decisions):
        visible = messages
        if context_profile:
            from citeweave.agent_context import budget_message

            visible = (
                messages[:2]
                + [budget_message(step, tool_count, max_decisions, max_tools, profile=context_profile)]
                + messages[2:]
            )
            if research:
                visible.insert(3, tools.inventory_message())
        body = dict(
            model="deepseek-flash",
            thinking={"type": "disabled"},
            stream=False,
            max_tokens=output_limit(context_profile),
            messages=visible,
            tools=getattr(tools, "schemas", tool_schemas)(),
            tool_choice="none"
            if context_profile and (step == max_decisions - 1 or tool_count == max_tools)
            else "auto",
        )
        if revision == "agent-a12-v2":
            body["response_format"] = {"type": "json_object"}
            from citeweave.agent_research import apply_input_guard

            apply_input_guard(body)
        if closure:
            body = tools.prepare(body, request, step, record, context_profile, finalize)
        response = decision(body, step)
        choices = response.get("choices", [])
        if (
            not isinstance(choices, list)
            or len(choices) != 1
            or not isinstance(choices[0], dict)
            or choices[0].get("finish_reason") not in {"stop", "tool_calls"}
        ):
            return LoopOutcome("FAILED", error="agent_decision_incomplete")
        message = choices[0].get("message", {})
        if not isinstance(message, dict):
            return LoopOutcome("FAILED", error="agent_decision_invalid")
        calls, text = message.get("tool_calls"), message.get("content")
        if calls is None:
            calls = []
        if not isinstance(calls, list):
            return LoopOutcome("FAILED", error="agent_decision_invalid")
        if message.get("role") != "assistant" or (text is not None and not isinstance(text, str)):
            return LoopOutcome("FAILED", error="agent_decision_invalid")
        record(
            dict(
                kind="model_decision",
                step=step,
                raw_message=message,
                finish_reason=choices[0]["finish_reason"],
            )
        )
        if not calls:
            if choices[0]["finish_reason"] != "stop" or not text:
                return LoopOutcome("FAILED", error="agent_empty_answer")
            if closure and not tools.final_phase:
                try:
                    feedback = getattr(tools, "acquisition_feedback", lambda *a, **kw: None)(
                        text,
                        step=step,
                        decisions_remaining=max_decisions - step - 1,
                        tools_remaining=max_tools - tool_count,
                    )
                except Exception as exc:
                    record(
                        dict(
                            kind="acquisition_guidance_failed",
                            step=step,
                            error_class=type(exc).__name__,
                            ownership="APPLICATION_METADATA_READ",
                            visible_answer=None,
                        )
                    )
                    raise
                if feedback:
                    record(
                        dict(
                            kind="acquisition_deferred",
                            step=step,
                            raw_signal=text,
                            guidance=feedback,
                            ownership="APPLICATION_METADATA_OPPORTUNITY_NOT_MODEL_TOOL_CALL",
                            visible_answer=None,
                        )
                    )
                    continue
                record(dict(kind="acquisition_stop", step=step, raw_signal=text, visible_answer=None))
                finalize = True
                continue
            if text == REFUSAL:
                return LoopOutcome("REFUSED", text)
            if text == DIRECT and tool_count == 0:
                return LoopOutcome("COMPLETED", text)
            try:
                if research:
                    text, proof = tools.final_answer(text)
                    record(dict(kind="final_quote_validation", step=step, proof=proof, visible_answer=text))
                    if text == REFUSAL:
                        return LoopOutcome("REFUSED", text)
                    if text == DIRECT and tool_count == 0:
                        return LoopOutcome("COMPLETED", text)
                selected = tuple(validate_citations(text, tuple(tools.citations.values())))
                if not selected:
                    raise ValueError("agent_documentary_citations_required")
            except ValueError as exc:
                if research:
                    record(
                        dict(
                            kind="final_quote_rejected",
                            step=step,
                            error_code=str(exc)
                            if str(exc).startswith("agent_quote_")
                            else "agent_final_protocol_invalid",
                        )
                    )
                return LoopOutcome("FAILED", error=str(exc) if closure else "agent_final_citation_invalid")
            return LoopOutcome("COMPLETED", text, selected)
        if not isinstance(calls, list) or not 1 <= len(calls) <= max_tools - tool_count:
            return LoopOutcome("LIMIT", error="agent_tool_limit")
        if context_profile and step == max_decisions - 1:
            return LoopOutcome("LIMIT", error="agent_decision_limit")
        if (revision == "agent-a12-v2" or closure) and body["tool_choice"] == "none":
            return LoopOutcome("LIMIT", error="agent_context_input_limit")
        if choices[0]["finish_reason"] != "tool_calls":
            return LoopOutcome("FAILED", error="agent_decision_invalid")
        for position, call in enumerate(calls):
            if (
                not isinstance(call, dict)
                or set(call) not in ({"id", "type", "function"}, {"id", "type", "function", "index"})
                or ("index" in call and (type(call["index"]) is not int or call["index"] != position))
                or call["type"] != "function"
                or not isinstance(call["id"], str)
                or not 0 < len(call["id"]) <= 200
                or call["id"] in seen_ids
                or not isinstance(call["function"], dict)
                or set(call["function"]) != {"name", "arguments"}
                or not isinstance(call["function"]["name"], str)
                or not isinstance(call["function"]["arguments"], str)
            ):
                return LoopOutcome("FAILED", error="agent_call_identity_invalid")
            seen_ids.add(call["id"])
        record(
            dict(
                kind="normalized_tool_calls",
                step=step,
                calls=[{k: v for k, v in call.items() if k != "index"} for call in calls],
            )
        )
        # Retain the exact response/proposals in Trace. The provider's positional
        # response metadata is not part of an assistant request's tool contract.
        messages.append(
            dict(
                role="assistant",
                content=text,
                tool_calls=[{k: v for k, v in call.items() if k != "index"} for call in calls],
            )
        )
        for call in calls:
            tool_count += 1
            record(dict(kind="tool_started", step=step, proposal=call))
            started = time.perf_counter()
            result = tools.execute(call)
            observed = getattr(tools, "observation", ReadOnlyTools.observation)(result)
            record(
                dict(
                    kind="tool_result",
                    step=step,
                    proposal=call,
                    result=result.model_dump(mode="json"),
                    model_observation=observed,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                )
            )
            if result.status == "REPLAY":
                if (
                    closure
                    and getattr(tools, "finalize_on_replay", False)
                    and step + 1 < max_decisions
                    and result.side_effect == "READ_ONLY"
                ):
                    # Successful cached reads do not access a source again.
                    # Stop acquisition; use only an already-budgeted final slot.
                    finalize = True
                    record(
                        dict(
                            kind="acquisition_no_progress",
                            step=step,
                            cause="successful_read_only_replay",
                            decision="FINALIZE_WITH_RETAINED_EVIDENCE",
                            additional_decision_budget=0,
                            semantic_support="NOT_ASSESSED",
                        )
                    )
                else:
                    return LoopOutcome("LIMIT", error="agent_repeated_call")
            recoverable_budget = (
                closure
                and result.status == "ERROR"
                and result.error_code
                in (
                    {
                        "agent_context_atom_bound",
                        "agent_context_token_bound",
                        "agent_context_bytes_or_anchor_bound",
                        "agent_context_serialization_bound",
                    }
                    | getattr(tools, "recoverable_tool_errors", set())
                )
                and getattr(tools, "recovery_working_set", False)
            )
            if result.status in {"DENIED", "TIMEOUT", "ERROR"} and not recoverable_budget:
                return LoopOutcome("FAILED", error=result.error_code)
            messages.append(dict(role="tool", tool_call_id=call["id"], content=observed))
    return LoopOutcome("LIMIT", error="agent_decision_limit")
