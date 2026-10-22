"""Opt-in state-write references; facts and domain guards retain authority."""

import json
from uuid import UUID, uuid5

from pydantic import Field, ValidationError

from citeweave.catalog import fingerprint
from citeweave.conversation_contract import CoreConflict, DurableDTO, StateValue
from citeweave.conversation_interpretation import _state_kind
from citeweave.history_fact_selection import fact_catalogue
from citeweave.interpretation_format import CurrentOrigin, FormatFact, quote_span

CONTRACT = (
    "State-write wire interface: declare every needed contextual fact in facts with its legal current "
    "origin or offered historical identity first. put contains only {fact_index: zero-based index into "
    "this response's facts array, key: existing semantic state key, replaces: explicit old StateItem IDs}. "
    "Do not copy kind/value or invent a new UUID in put. The application validates the declared fact, "
    "derives the original state kind/value, and assigns its turn-scoped identity. turn_task, references "
    "and ambiguity candidates are not indexed by put. A put never creates or repairs a fact. Empty facts "
    "means put must be empty. Keep all original relevance, scope, correction, replaces, ambiguity and "
    "return rules; an index is not permission to inherit or persist an unverified fact."
)


class DeclaredFactWrite(DurableDTO):
    fact_index: int = Field(ge=0, strict=True)
    key: str = Field(min_length=1)
    replaces: tuple[UUID, ...] = ()


def offer_state_writes(value):
    value["output_schema"]["properties"]["put"] = {
        "type": "array",
        "items": DeclaredFactWrite.model_json_schema(),
        "default": [],
    }
    value["state_write_contract"] = CONTRACT


def materialize_state_writes(raw, *, context, payload):
    """Convert references without inventing facts, relations or durable state.

    The generated UUID is only a proposed draft identity. The unchanged core
    validates relevance, state/correction availability and reduce_state before
    the acceptance transaction may persist it.
    """
    try:
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError
        writes = value.get("put", [])
        facts = value.get("facts", [])
        if not isinstance(writes, list) or not isinstance(facts, list):
            raise ValueError
        catalogue = fact_catalogue(payload)
        materialized = []
        for raw_write in writes:
            write = DeclaredFactWrite.model_validate(raw_write)
            if write.fact_index >= len(facts):
                raise ValueError
            fact = FormatFact.model_validate(facts[write.fact_index])
            canonical = fact.model_dump(mode="json")
            if isinstance(fact.origin, CurrentOrigin):
                quote_span(context.request.question, fact.value, fact.origin.occurrence)
            elif canonical not in catalogue:
                raise ValueError
            identity = fingerprint(
                dict(fact=canonical, **write.model_dump(mode="json", exclude={"fact_index"}))
            )
            materialized.append(
                StateValue(
                    id=uuid5(context.turn_id, "declared-fact-write-v1:" + identity),
                    kind=_state_kind(fact.kind),
                    key=write.key,
                    value=fact.value,
                    replaces=write.replaces,
                ).model_dump(mode="json")
            )
        if "put" in value:
            value["put"] = materialized
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (KeyError, TypeError, ValueError, AttributeError, ValidationError):
        raise CoreConflict("interpretation_state_write_reference") from None
