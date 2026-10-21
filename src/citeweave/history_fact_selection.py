"""Select existing contextual fact identities; never infer facts from audit prose."""

import copy
import json

from citeweave.conversation_contract import CoreConflict


def fact_catalogue(payload):
    facts = []
    for group in payload.groups:
        for source in group.sources:
            signals = source.signals
            for kind, values in (
                ("topic", (signals.topic,)),
                ("task", (signals.task,)),
                ("entity", signals.entities),
                ("constraint", signals.constraints),
            ):
                for value in values:
                    if value is not None:
                        facts.append(
                            dict(
                                kind=kind,
                                value=value,
                                origin=dict(type="history", source=source.source.model_dump(mode="json")),
                            )
                        )
    for entry in payload.working_state:
        if entry.active and entry.item.kind in {"topic", "task", "entity", "constraint"}:
            facts.append(
                dict(
                    kind=entry.item.kind,
                    value=entry.item.value,
                    origin=dict(
                        type="state",
                        source=entry.introduced_by.model_dump(mode="json"),
                        state_item_id=str(entry.item.id),
                    ),
                )
            )
    return facts


def offer_selection(value):
    """Provider schema changes only the representation of inherited facts."""
    facts = value["history_fact_catalogue"]
    value["history_fact_choices"] = [{"fact_id": f"F{i}", **fact} for i, fact in enumerate(facts, 1)]
    original = value["output_schema"]["$defs"]["FormatFact"]
    current = copy.deepcopy(original)
    current.pop("allOf", None)
    current["properties"]["origin"] = {"$ref": "#/$defs/CurrentOrigin"}
    # turn_task is current user intent, never a selectable historical fact.
    # It shares FormatFact in the original Schema, so keep it outside the
    # inherited-fact representation replacement below.
    if "turn_task" in value["output_schema"]["properties"]:
        value["output_schema"]["properties"]["turn_task"] = copy.deepcopy(current)
    choices = dict(
        type="object",
        additionalProperties=False,
        required=["fact_id"],
        properties=dict(fact_id=dict(type="string", enum=[f"F{i}" for i in range(1, len(facts) + 1)])),
    )
    value["output_schema"]["$defs"]["FormatFact"] = dict(anyOf=[current, choices] if facts else [current])
    value["history_fact_selection_contract"] = (
        "Current facts keep kind/value/current occurrence. For inherited facts in facts or reference/ambiguity "
        "candidates, return only {fact_id: offered F-id}; the application supplies its exact existing kind/value/origin. "
        "Audit original_question is never a fact. State correction IDs remain separate: keep all existing explicit "
        "relation, dependency, relevant_sources, correction, ambiguity and return requirements. "
        "An offered ID is not authorization, evidence, or permission to clear unresolved state."
    )


def materialize_selection(raw, payload):
    facts = {f"F{i}": fact for i, fact in enumerate(fact_catalogue(payload), 1)}
    try:
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError

        def resolve(fact):
            if not isinstance(fact, dict):
                raise ValueError
            if "fact_id" in fact:
                if (
                    set(fact) != {"fact_id"}
                    or not isinstance(fact["fact_id"], str)
                    or fact["fact_id"] not in facts
                ):
                    raise ValueError
                return copy.deepcopy(facts[fact["fact_id"]])
            if fact.get("origin", {}).get("type") != "current":
                raise ValueError
            return fact

        if "facts" in value:
            value["facts"] = [resolve(f) for f in value["facts"]]
        for field in ("references", "ambiguities"):
            for entry in value.get(field, []):
                if "candidates" in entry:
                    entry["candidates"] = [resolve(f) for f in entry["candidates"]]
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise CoreConflict("interpretation_fact_selection") from None
