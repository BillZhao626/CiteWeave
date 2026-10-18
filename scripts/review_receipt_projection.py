"""Lossless review storage references and actual Agent input reading; no inference."""

import hashlib
import json

from citeweave.agent_closure import MARKER, expand_working_set
from citeweave.evaluation.foundation.contracts import digest

LOCATORS = "native-locators.json"


def share_locator(span, catalogue):
    """Factor only native source geometry, retaining every quote and exact offset."""
    result = dict(span)
    locator = result.pop("physical_locator")
    identity = digest(locator)
    if identity in catalogue and catalogue[identity] != locator:
        raise ValueError("review_locator_catalogue_conflict")
    catalogue[identity] = locator
    result["physical_locator_ref"] = dict(file=LOCATORS, value_sha256=identity)
    return result


def verify_locator_reading(span, catalogue):
    ref = span["physical_locator_ref"]
    if ref["file"] != LOCATORS:
        raise ValueError("review_locator_portable_file")
    boxes = catalogue[ref["value_sha256"]]
    if digest(boxes) != ref["value_sha256"]:
        raise ValueError("review_locator_value_hash")
    if span["pdf_pages"] != sorted({b["page_index"] + 1 for b in boxes}):
        raise ValueError("review_locator_pdf_pages")
    if hashlib.sha256(span["quote"].encode("utf8")).hexdigest() != span["quote_sha256"]:
        raise ValueError("review_locator_quote_hash")
    return boxes


def agent_visible_rows(view):
    """Read only actual serialized requests; unseen tool/Gold text cannot enter."""
    if not view:
        return dict(status="NOT_AVAILABLE", reason="No captured Agent view", steps=[])
    working, observations, native_rows, steps = None, [], {}, []
    for event in view.get("trace", []):
        kind = event["kind"]
        if kind == "tool_result":
            observations.append(event["model_observation"])
            for row in event["result"]["data"].get("evidence", []):
                if row["label"] in native_rows and native_rows[row["label"]] != row:
                    raise ValueError("review_agent_label_identity")
                native_rows[row["label"]] = row
        elif kind == "evidence_working_set":
            working = event
        elif kind == "model_request":
            body, wire = event["body"], event["wire_body"]
            if (
                json.loads(wire) != body
                or hashlib.sha256(wire.encode("utf8")).hexdigest() != event["request_sha256"]
            ):
                raise ValueError("review_agent_actual_request_identity")
            if working is None or working["step"] != event["step"]:
                raise ValueError("review_agent_missing_working_set")
            projection = working.get("projection")
            if projection is not None:
                content = body["messages"][-1]["content"]
                if not content.startswith(MARKER):
                    raise ValueError("review_agent_projection_marker")
                decoded = expand_working_set(json.loads(content[len(MARKER) :]), projection)
                if decoded != projection or any(m["role"] in {"assistant", "tool"} for m in body["messages"]):
                    raise ValueError("review_agent_projection_identity")
                rows = decoded["evidence"]
                if any(native_rows.get(r["label"]) != r for r in rows):
                    raise ValueError("review_agent_unobserved_projection_row")
            else:
                if [m["content"] for m in body["messages"] if m["role"] == "tool"] != observations:
                    raise ValueError("review_agent_native_history_identity")
                rows = list(native_rows.values())
            if {r["label"] for r in rows} != set(working["visible_labels"]):
                raise ValueError("review_agent_actual_visibility_identity")
            steps.append(
                dict(
                    step=event["step"],
                    mode=working["mode"],
                    request_sha256=event["request_sha256"],
                    actual_conservative_bytes=working["actual_conservative_bytes"],
                    evidence=rows,
                    role="EXACT_ACTUAL_SENT_EVIDENCE_NOT_ALL_TOOL_RESULTS_OR_GOLD",
                    missing_evidence="Omitted material stays in separate raw tool trace; never filled here",
                )
            )
    return dict(
        status="AVAILABLE" if steps else "NOT_AVAILABLE",
        reason="Decoded actual request identity and source-row membership verified"
        if steps
        else "No captured model request",
        steps=steps,
    )
