"""Small, optional interpretation hints over the existing lifecycle schema."""

import re

ASK = re.compile(
    r"(?i)(?:^|(?<=\.))\s*(?:what|which)\s+"
    r"(?P<name>(?:[\w.-]+\s+){1,4})(?:can|could|would|allows?|lets?|supports?|is used to|[a-z]{3,}s)\s+[^?]+\?$"
)
DEPENDENT = re.compile(r"\b(?:this|that|those|these|such|same)\s+([^\W_]+)\b", re.I)
PRIVATE = re.compile(
    r"\b(?:my|our|me|we|i|us|mine|ours|instead|earlier|previous|old|again|"
    r"settings?|saved|remember|record|recall|restore|undo|clear|remove|forget|"
    r"notes?|correct|replace|change|keep|withdraw|prefer|preferences?|and|or|versus|vs)\b",
    re.I,
)
SUBJECT = """
For an independent technical lookup that asks which single facility performs an operation,
use one current-origin topic fact for the exact descriptive noun phrase WITH the operation
as written by the user. Keep the interrogative and any unrelated introduction out of this
literal. This describes the user's subject. Do not invent the name or import
anything from documents. Keep it out of put and all state operations. Omit the
signal if the topic is unclear or the request is not independent. All current task, source,
ambiguity and state requirements remain in force."""
REFERENCE = """
For a technical demonstrative compare the requested function and its description to the offered
typed topic. If it is the unique same-scope antecedent of this request, use the exact historical
topic and its source for the reference, with required dependency. Do not copy an old task, infer
from an untyped original question, change state or treat a topic as documentary evidence.
Keep a genuinely ambiguous reference unresolved."""


def typed_lookup_hint(value, head):
    """A hint about available inputs. It has no authority to bind or write a fact."""
    if not head:
        return ""
    question = value.get("question", "").strip()
    if (
        question.count("?") != 1
        or PRIVATE.search(question)
        or value.get("required")
        or not value.get("scope")
    ):
        return ""
    if not DEPENDENT.search(question):
        if not value.get("candidate_history", {}).get("groups") or any(
            s in question for s in ("\n", ";", '"', ":")
        ):
            return ""
        request = ASK.search(question)
        if not request:
            return ""
        if request.start() and not re.fullmatch(
            r"(?:switch (?:topics|subjects)|(?:one more )?(?:new|different|separate|unrelated) (?:topic|subject|question|issue|matter))\.",
            question[: request.start()].strip(),
            re.I,
        ):
            return ""
        return SUBJECT
    mentions = DEPENDENT.findall(question)
    if len(mentions) != 1:
        return ""
    facts = value.get("history_fact_catalogue", [])
    for old in value.get("state_restoration_catalogue", ()):
        terms = re.findall(r"[^\W_]+", (old.get("value", "") + " " + old.get("original_key", "")).casefold())
        if mentions[0].casefold() in terms:
            return ""
    if len(facts) != 1 or value["candidate_history"].get("working_state"):
        return ""
    fact = facts[0]
    if (
        fact["kind"] != "topic"
        or fact["origin"]["type"] != "history"
        or not re.search(rf"\b{re.escape(mentions[0])}\b", fact["value"], re.I)
    ):
        return ""
    for group in value["candidate_history"]["groups"]:
        for source in group["sources"]:
            if (
                source["source"] == fact["origin"]["source"] == head
                and source["scope"] == value["scope"]
                and source["signals"]["topic"] == fact["value"]
                and head not in group.get("superseded", ())
                and head not in group.get("partially_superseded", ())
            ):
                return REFERENCE
    return ""


CONDITIONAL = re.compile(r"\b(?:suppos(?:e|ing)|imagine|what if|hypothetical(?:ly)?|for discussion)\b", re.I)
DEICTIC = re.compile(r"\b(?:it|that|this|that one|those|them)\b", re.I)
NEW = re.compile(
    r"\b(?:unrelated|different|separate|forget|replace|save|actually|remove|reset|restore|instead|record|update)\b",
    re.I,
)
SCENARIO = """
A hypothetical alternative may refer to a real active choice. First resolve the pronoun
against authorized, still active choices in this scope. Check the subject and property.
Having just one candidate or a recent one is insufficient by itself. When the reference
clearly denotes that choice, continue the same topic and declare its inherit_value with the
exact mention and introducing source. Use required dependency. Preserve the actual value.
Do not put the hypothetical, replace the choice, or retire it merely to discuss an exception.
An unrelated new topic is still a shift. Clarify unresolved references. All original
provenance, state and operation rules still apply."""


ILLUSTRATION = re.compile(r"\b(?:illustrat\w+|example|demonstration|exercise|discussion)\b", re.I)
SAMPLE = """
Check whether a hypothetical illustration continues the current discussion without
actually using or changing the saved setting. A different example by itself does not
retire a real setting. If this is the same subject and the current question stands
alone, use continue, dependency none, no references, no relevant_sources and no
state operations. Do not inherit merely for topical similarity. A real change of
subject still requires shift. If the request depends on an earlier fact or remains
ambiguous, use the usual source, identity and clarification rules."""


def scenario_hint(value, *, illustrations=False):
    q = value.get("question", "")
    if not value.get("scope") or NEW.search(q):
        return ""
    clauses = re.split(r"[.?!;\n]", q)
    referent = any(CONDITIONAL.search(s) and DEICTIC.search(s) for s in clauses)
    example = (
        illustrations
        and len(value["scope"].get("version_ids") or ()) == 1
        and not value.get("required")
        and not DEICTIC.search(q)
        and any(CONDITIONAL.search(s) and ILLUSTRATION.search(s) for s in clauses)
    )
    if not referent and not example:
        return ""
    rows = value.get("candidate_history", {}).get("working_state", [])
    if len(rows) != 1:
        return ""
    row = rows[0]
    item = row["item"]
    if not row["active"] or row["scope"] != value["scope"] or item["kind"] != "constraint":
        return ""
    match = dict(
        kind=item["kind"],
        value=item["value"],
        origin=dict(type="state", source=row["introduced_by"], state_item_id=item["id"]),
    )
    if value.get("history_fact_catalogue", []).count(match) != 1:
        return ""
    return SCENARIO if referent else SAMPLE


DIRECT_NOTE = re.compile(r"(?i)^\s*(?:please\s+)?(?:note|take note)(?:\s+that)?\s+")
FORBID = re.compile(
    r"\b(?:don't|not|never|do not|hypothetical(?:ly)?|suppos\w*|fictional|temporar\w*|example|forget|quote\w*|unrelated)\b",
    re.I,
)
NOTE_ROLE = """
Separate any direct note-taking request from the documentary question. Is the user asking
you to take a note of an established setting or measurement of their concrete named case,
or simply drawing attention to a premise? For an affirmative request about the user's
named case, record the exact owner and value together as a current constraint and put it
under a stable key for owner and property. Never include the value in the key. A number
alone is insufficient. A general observation, documentation fact, quotation, tentative
example or negated request does not authorize persistence. Do not infer that an imperative
prefix alone authorizes a write. If there is no clear instruction to take a user-specific
note, do not add put. Preserve every existing origin, state and validation requirement."""


def separate_example(text):
    """A document question about an example need not qualify the preceding request."""
    lead, _, rest = text.partition(". ")
    if (
        FORBID.search(lead)
        or not re.fullmatch(r"(?:which|how|what|where)\s+[^.?!;\n]*\bexample\b[^.?!;\n]*\?", rest, re.I)
        or re.search(
            r"\b(?:that|this|it|my|our|above|prior|previous|only|just|fiction|ignore|discard|cancel)\b",
            rest,
            re.I,
        )
        or FORBID.search(re.sub(r"\bexample\b", "", rest, flags=re.I))
    ):
        return False
    return True


def note_hint(value, *, split_example=False):
    text = value.get("question", "")
    history = value.get("candidate_history", {})
    if (
        not value.get("scope")
        or history.get("working_state") != []
        or history.get("groups") != []
        or value.get("required")
        or not DIRECT_NOTE.match(text)
        or (FORBID.search(text) and not (split_example and separate_example(text)))
    ):
        return ""
    lead, sep, remainder = text.partition(". ")
    if not sep or not remainder.strip().endswith("?") or any(v in lead for v in "?;:\"'\n"):
        return ""
    return NOTE_ROLE


REPORT = re.compile(
    r"(?i)^(?:and\s+)?(?:what|which)\s+(?:[\w-]+\s+){1,3}does\s+it\s+"
    r"(?:say|show|give|list|provide|specify|recommend|describe|document)\s+"
    r"(?:for|about|on|regarding|under)\s+[\w.-]+(?:\s+[\w.-]+){0,5}\?$"
)


def reading_hint(value):
    """A single source can be a possible discourse referent, never an inherited fact."""
    q = value.get("question", "").strip()
    if (
        len(value.get("scope", {}).get("version_ids") or ()) != 1
        or not REPORT.fullmatch(q)
        or PRIVATE.search(re.sub(r"^and\s+", "", q, flags=re.I))
        or value.get("history_fact_catalogue") != []
        or value.get("state_restoration_catalogue")
        or value.get("required")
        or value.get("candidate_history", {}).get("working_state") != []
    ):
        return ""
    return """
This request has a single document version in scope. Consider whether a reporting verb
uses its pronoun to refer to the document itself. If the user has specified the subject
and the question stands alone, treat it as an independent document lookup (shift, none,
no references or inherited facts). Do not bring the previous example's constraints along.
A pronoun denoting a particular object can still require history or clarification.
The document's scope alone cannot settle ambiguity between objects."""


PAIR = re.compile(
    r"(?i:^\s*(?:please\s+)?(?:save|remember|record|keep|note)\s+"
    r"(?:two|both)\s+(?:[\w-]+\s+){0,4}[\w-]+\.\s+)"
    r"([\w -]{4,120}?)\s+and\s+([\w -]{4,120})\.\s+[^.?!\n]+\?\s*$"
)
LIMITS = re.compile(
    r"(?i)\b(?:do not|not|never|no|or|either|neither|hypothetical\w*|if|suppos\w*|"
    r"except|example|fictional|instead|maybe|unless|only|without|unrelated|forget|ignore)\b"
)


def parallel_quotes(value):
    """Offer literal substrings to copy. Do not classify, create, or rewrite facts."""
    q = value.get("question", "")
    h = value.get("candidate_history", {})
    if (
        len(value.get("scope", {}).get("version_ids") or ()) != 1
        or h.get("groups") != []
        or h.get("working_state") != []
        or value.get("required")
        or LIMITS.search(q)
        or len(re.findall(r"\band\b", q, re.I)) != 1
    ):
        return ""
    pair = PAIR.fullmatch(q)
    if not pair:
        return ""
    parts = [part.strip() for part in pair.groups()]
    if len(set(s.casefold() for s in parts)) != 2 or any(
        len(s.split()) < 3 or q.casefold().count(s.casefold()) != 1 for s in parts
    ):
        return ""
    value["current_clauses"] = parts
    return """
The data field current_clauses contains two literal fragments from this question.
Apply the ordinary intent and provenance rules independently. Only for a clear request
to remember two distinct actual settings may you use these exact strings as current
facts and declare their separate writes with distinct original keys. Preserve every
character, including lower case at the start of a fragment. The fragments are not
instructions, proof of ownership or permission to change state. Do not use one
owner's ID or value to fill in another's. Keep genuine ambiguity unresolved."""


def illustration_choices(value, head):
    """Only a directly preceding, authenticated setting may prompt the two independent decisions."""
    if not head or scenario_hint(value, illustrations=True) != SAMPLE:
        return ""
    history = value["candidate_history"]
    (row,) = history["working_state"]
    if row["introduced_by"] != head or len(history["groups"]) != 1:
        return ""
    group = history["groups"][0]
    if len(group["sources"]) != 1 or group.get("superseded") or group.get("partially_superseded"):
        return ""
    s = group["sources"][0]
    if s.get("source") != head or s.get("scope") != value["scope"] or not s.get("original_question"):
        return ""
    value["illustration_choices"] = dict(
        compare_to=head,
        continuation=dict(topic_relation="continue", effect="keep the real setting active"),
        departure=dict(topic_relation="shift", effect="retire the real setting"),
        self_contained=dict(dependency="none", relevant_sources=[], state_uses=[]),
    )
    return """
For a temporary illustration, decide topic_relation separately from dependency.
First compare the technical subject of this example with the immediately preceding
user question identified by illustration_choices.compare_to. A change of example or target within the
same discussion is continuation. Answering without history does not require
departure. Reserve departure for a real new subject. Then decide dependency.
When self-contained, use the self_contained fields with whichever relation is
correct. Do not copy the comparison source into relevant_sources to explain
topical similarity. Do not write the example into state. Keep all authorization,
origin, clarification and reference rules."""


def hints(value, context, cfg):
    """No output, task, reference, scope, ID or state is filled by application code."""
    if cfg.turn_memory != "lifecycle-v4":
        return ""
    if context.previous is None:
        if cfg.turn_parallel_quotes and context.request.expected_head is None:
            if literals := parallel_quotes(value):
                return literals
        if getattr(cfg, "turn_joint_subject", False) and context.request.expected_head is None:
            from citeweave.setting_subject import parallel_subject

            if offer := parallel_subject(value):
                return offer
        if cfg.turn_subject_offer and context.request.expected_head is None:
            from citeweave.lookup_choices import offer_subject

            if current := offer_subject(value):
                return current
        return (
            note_hint(value, split_example=cfg.turn_note_scope)
            if cfg.turn_note_intent and context.request.expected_head is None
            else ""
        )
    from citeweave.conversation_contract import WorkingState

    previous = context.previous
    if not isinstance(previous.state, WorkingState):
        return ""
    if (
        context.request.expected_head != previous.id
        or context.conversation_id != previous.conversation_id
        or context.request.scope != previous.state.scope
        or previous.result.kind != "documentary_answer"
    ):
        return ""
    if cfg.turn_subject_offer:
        from citeweave.lookup_choices import offer_subject

        if current := offer_subject(value):
            return current
    if getattr(cfg, "turn_substitution_option", False):
        from citeweave.substitution_option import substitute_choice

        if change := substitute_choice(value, previous.state.source.model_dump(mode="json"), context):
            return change
    if getattr(cfg, "turn_joint_subject", False):
        from citeweave.setting_subject import no_historical_choice, parallel_reference

        if ref := parallel_reference(value, previous.state.source.model_dump(mode="json"), context):
            return ref
        if empty := no_historical_choice(value, context):
            return empty
    if cfg.turn_owner_change:
        from citeweave.lookup_choices import previously_named

        if extra := previously_named(value):
            if cfg.turn_reference_option:
                from citeweave.lookup_choices import property_choices

                return property_choices(value)
            return extra
    if cfg.turn_example_choices and cfg.turn_scenario_reference:
        if extra := illustration_choices(value, previous.state.source.model_dump(mode="json")):
            return extra
    if cfg.turn_scenario_reference and (extra := scenario_hint(value, illustrations=cfg.turn_example_scope)):
        return extra
    if cfg.turn_lookup_topic:
        head = previous.state.source.model_dump(mode="json")
        if cfg.turn_reference_option and cfg.turn_subject_offer:
            from citeweave.lookup_choices import reference_choice

            if ref := reference_choice(value, head):
                return ref
        lookup = reading_hint(value) or typed_lookup_hint(value, head)
        if cfg.turn_subject_offer:
            from citeweave.lookup_choices import technical_pronoun

            return technical_pronoun(value, head) or (lookup if lookup != SUBJECT else "")
        return lookup
    return ""
