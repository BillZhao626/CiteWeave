"""Opt-in recovery of an observed unique-current-fact ordinal mismatch.

Only a current fact referenced by a valid declared-fact write is eligible.
Raw Provider output remains separate; callers must persist the audit before
using any effective reply. No global quote_span or source semantics change.
"""

import json
from typing import Literal

from citeweave.conversation_contract import CoreConflict, DurableDTO
from citeweave.conversation_interpretation import FactKind, TextSpan
from citeweave.interpretation_format import CurrentOrigin, FormatFact, quote_span
from citeweave.state_fact_writes import DeclaredFactWrite


class CurrentFactLocationRepair(DurableDTO):
    revision: Literal["unique-declared-current-fact-location-v1"] = "unique-declared-current-fact-location-v1"
    path: str
    kind: FactKind
    value: str
    original_occurrence: Literal[1] = 1
    effective_occurrence: Literal[0] = 0
    current_span: TextSpan
    proof: Literal["exact_value_has_one_overlapping_occurrence"] = (
        "exact_value_has_one_overlapping_occurrence"
    )


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CoreConflict("interpretation_current_fact_location_duplicate_key")
        result[key] = value
    return result


def normalize_current_fact_locations(raw, question, *, enabled=False):
    """Return (effective raw, audits); disabled and unchanged paths preserve bytes.

    Exactly the observed valid ordinal 1 can become 0. A second (overlapping)
    exact occurrence makes recovery ineligible. Only facts selected by original
    put.fact_index are inspected; turn_task, other facts, references, ambiguity,
    correction and action mentions never gain a different location here.
    """
    if not enabled:
        return raw, ()
    try:
        value = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(value, dict):
            raise ValueError
        facts, writes = value.get("facts", []), value.get("put", [])
        if not isinstance(facts, list) or not isinstance(writes, list):
            raise ValueError
        indices = []
        for proposed in writes:
            write = DeclaredFactWrite.model_validate(proposed)
            if write.fact_index >= len(facts):
                raise ValueError
            if write.fact_index not in indices:
                indices.append(write.fact_index)
        repairs = []
        for index in indices:
            proposed = facts[index]
            if not isinstance(proposed, dict):
                raise ValueError
            origin = proposed.get("origin")
            if not isinstance(origin, dict) or origin.get("type") != "current":
                continue  # Historical/state origin semantics belong to existing guards.
            fact = FormatFact.model_validate(proposed)
            assert isinstance(fact.origin, CurrentOrigin)
            if fact.origin.occurrence != 1:
                continue
            try:
                quote_span(question, fact.value, 1)
            except CoreConflict:
                try:
                    span = quote_span(question, fact.value, 0)
                except CoreConflict:
                    continue  # Missing text never gains an invented location.
                facts[index]["origin"]["occurrence"] = 0
                repairs.append(
                    CurrentFactLocationRepair(
                        path=f"/facts/{index}/origin/occurrence",
                        kind=fact.kind,
                        value=fact.value,
                        current_span=span,
                    )
                )
        if not repairs:
            return raw, ()
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")), tuple(repairs)
    except CoreConflict:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise CoreConflict("interpretation_current_fact_location_schema") from exc
