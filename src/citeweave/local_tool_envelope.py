"""Explicit Qwen tool-envelope projection; original HTTP bytes remain retained.

Some local server versions return the model's complete native tool envelope as
content. Parse only that declared representation, never prose, inferred calls,
partial JSON or arguments. Existing tool validation still decides execution.
"""

import copy
import hashlib
import json
import re

from citeweave.agent_tools import unique_object

REVISION = "qwen3-envelope-v1"


def project_response(response, request, raw):
    choices = response.get("choices", [])
    if (
        not isinstance(choices, list)
        or len(choices) != 1
        or not isinstance(choices[0], dict)
        or choices[0].get("finish_reason") != "stop"
    ):
        return response
    message = choices[0].get("message", {})
    if not isinstance(message, dict):
        return response
    content = message.get("content")
    if message.get("role") != "assistant" or message.get("tool_calls") or not isinstance(content, str):
        return response
    text = content.strip()
    reasoning = None
    if text.startswith("<think>"):
        thought = re.match(r"<think>(.*?)</think>\s*", text, flags=re.DOTALL)
        if thought is None:
            return response
        reasoning = thought[1].strip()
        captured = message.get("reasoning_content")
        if captured is not None and (not isinstance(captured, str) or captured.strip() != reasoning):
            return response
        text = text[thought.end() :]
    if not request.get("tools") or request.get("tool_choice") == "none":
        return response
    offered = {t["function"]["name"] for t in request["tools"]}
    envelopes = re.findall(r"<tool_call>\s*(.*?)\s*</tool_call>\s*", text, flags=re.DOTALL)
    if not envelopes or len(envelopes) > 6:
        return response
    # Every byte outside the optional leading reasoning and explicit envelopes
    # must be whitespace. Quoted examples and embedded source text are not calls.
    if re.sub(r"<tool_call>\s*.*?\s*</tool_call>\s*", "", text, flags=re.DOTALL).strip():
        return response
    proposals = []
    for envelope in envelopes:
        try:
            value = json.loads(envelope, object_pairs_hook=unique_object)
        except ValueError:
            return response
        if (
            not isinstance(value, dict)
            or set(value) != {"name", "arguments"}
            or not isinstance(value["name"], str)
            or value["name"] not in offered
            or not isinstance(value["arguments"], dict)
        ):
            return response
        proposals.append(value)
    digest = hashlib.sha256(raw.encode("utf8")).hexdigest()
    result = copy.deepcopy(response)
    projected = result["choices"][0]["message"]
    projected["content"] = None
    if reasoning is not None:
        projected["reasoning_content"] = reasoning
    projected["tool_calls"] = [
        dict(
            id=f"call_cw_{digest[:24]}_{i}",
            type="function",
            function=dict(
                name=p["name"],
                arguments=json.dumps(p["arguments"], ensure_ascii=False, separators=(",", ":")),
            ),
        )
        for i, p in enumerate(proposals)
    ]
    result["choices"][0]["finish_reason"] = "tool_calls"
    result["local_output_projection"] = dict(
        revision=REVISION,
        original_wire_sha256=digest,
        authority="REPRESENTATION_ONLY_EXISTING_TOOL_VALIDATION_REQUIRED",
        call_ids="DERIVED_FROM_WIRE_HASH_AND_ORDER_NOT_MODEL_IDENTIFIERS",
    )
    return result
