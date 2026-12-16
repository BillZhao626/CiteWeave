"""Optional owner check for an already proven withdrawal.

This filter can withhold an absence hint. It never supplies a value, chooses
among competing owners, changes the selected history or mutates state.
"""

import re

# Never match a prefix of a project identifier like "a-b" or "a.b".
IDENTIFIER = r"[^\W_]+(?:[./_-][^\W_]+)*"
SUBJECT = re.compile(
    rf"(?i:\bfor\s+(?:(?:the|our|my)\s+)?)({IDENTIFIER})|"
    rf"(?<![\w./-])({IDENTIFIER})['’]s\b"
)
QUESTION = re.compile(
    r"\b(?:remember\w*|sav(?:ed|ing)|stored?|still|kept|withdraw\w*|forgot\w*|"
    r"removed?|retain(?:ed)?|preferences?|active|settings?|notes?)\b",
    re.I,
)
SEPARATE = re.compile(r"[?!;\n。？！；]|\.(?=\s|$)")


def pieces(value):
    return set(re.findall(r"[^\W_]+", value.casefold()))


def mentions(value):
    for match in re.finditer(IDENTIFIER, value):
        # Do not shorten a compound name or select one side of a comparison.
        tail = value[match.end() :]
        if re.match(r"\s+(?:[A-Z0-9]|(?i:and|or|vs|versus)\b)", tail):
            continue
        yield match[0].casefold()


def explicit_names(text):
    for match in SUBJECT.finditer(text):
        raw = match[1] or match[2]
        if not (raw.islower() and raw.isalpha()):
            yield raw.casefold()


REMOVAL = re.compile(
    rf"(?i:^\s*(?:please\s+)?(?:remove|clear|drop|delete|forget)\s+(?:the\s+)?"
    rf"([^\W_]+(?:\s+[^\W_]+){{0,4}})\s+from\s+(?:my|our|the)\s+)"
    rf"({IDENTIFIER})(?i:\s+(?:notes|preferences|settings)\s*$)"
)


def removed_from_notes(key, first, change):
    """A distinct 'from ... notes' owner must already be explicit at introduction."""
    clause = SEPARATE.split(change, maxsplit=1)[0]
    match = REMOVAL.fullmatch(clause)
    if not match or set(explicit_names(change)):
        return None
    raw = match[2]
    name = raw.casefold()
    attributes = pieces(match[1])
    intro = SEPARATE.split(first, maxsplit=1)[0]
    if (
        raw.islower()
        or not attributes
        or attributes & pieces(name)
        or not (attributes | pieces(name)) <= key
        or set(explicit_names(first)) != {name}
        or name not in mentions(intro)
        or not attributes <= pieces(intro)
        or attributes & {"it", "a", "or", "and", "other", "not", "all"}
    ):
        return None
    return name, attributes


COUNT_DECLARATION = re.compile(
    rf"(?i:^\s*(?:please\s+)?(?:note|remember|record|save)\s+(?:that\s+)?)"
    rf"(?P<fact>(?P<owner>{IDENTIFIER})\s+(?i:has|runs|uses|keeps)\s+"
    r"[0-9]+\s+(?P<unit>[a-z]{3,})s)\s*$"
)


def counted_note(entry, first, change, current, other_keys):
    """An explicit quantified declaration can establish ownership of a count."""
    initial = SEPARATE.split(first, maxsplit=1)[0]
    intro = COUNT_DECLARATION.fullmatch(initial)
    removal = REMOVAL.fullmatch(SEPARATE.split(change, maxsplit=1)[0])
    if not intro or not removal or entry.item.kind != "constraint":
        return False
    name, unit = intro["owner"], intro["unit"]
    if (
        not name[0].isupper()
        or removal[2] != name
        or unit.endswith("s")
        or removal[1].casefold().split() != [unit, "count"]
        or entry.item.value.strip().removesuffix(".") not in (intro["fact"], initial)
        or set(explicit_names(first)) | set(explicit_names(change))
        or pieces(name) & {unit, unit + "s", "count"}
        or any(pieces(name) <= pieces(other) for other in other_keys)
    ):
        return False
    # Preserve the exact spelling of the subject in all three user turns.
    # Do not treat other qualified counts or a setting on a related project as this count.
    if pieces(entry.item.key) not in (
        pieces(name) | {unit + "s"},
        pieces(name) | {unit, "count"},
    ):
        return False
    query = SEPARATE.split(current, maxsplit=1)[0]
    return bool(
        re.fullmatch(
            rf"(?i:\s*does\s+){re.escape(name)}"
            rf"(?i:\s+(?:still\s+)?have\s+(?:a|an|any)\s+(?:saved|stored|recorded)\s+{unit}\s+count\s*)",
            query,
        )
    )


UPDATED = re.compile(
    rf"(?i:^\s*(?:please\s+)?(?:change|set|update|switch)\s+(?:(?:our|my|the)\s+)?)"
    rf"({IDENTIFIER})\s+([a-z]+(?:\s+[a-z]+){{0,3}})\s+(?i:to)\s+({IDENTIFIER})\s*$"
)


DECLARED = re.compile(
    rf"(?i:^\s*(?:please\s+)?(?:note|remember|record|save)\s+(?:that\s+)?(?:the\s+)?)"
    rf"(?P<fact>(?P<field>[a-z]+(?:\s+[a-z]+){{0,3}})\s+(?i:of)\s+"
    rf"(?P<owner>{IDENTIFIER})\s+(?i:is)\s+(?P<value>{IDENTIFIER}))\s*$"
)


def attributed_field(entry, first, change, current, other_keys, declaration=None):
    """One owner and one property, proved across the introduction, removal and request."""
    initial = SEPARATE.split(first, maxsplit=1)[0]
    if entry.item.kind != "constraint":
        return False
    if declaration:
        if entry.item.replaces:
            return False
        name, prop = declaration["owner"], declaration["field"]
        # A bare value without an object is insufficient for a new declaration.
        # Keep the original wording. A value can start at a word boundary
        # anywhere in the declaration prefix, but must include the entire
        # subject, field and assigned value, exactly as originally accepted.
        literal = entry.item.value.strip().removesuffix(".")
        end = initial.rstrip()
        offset = len(end) - len(literal)
        if (
            not end.endswith(literal)
            or offset > declaration.start("fact")
            or (offset and not end[offset - 1].isspace())
        ):
            return False
    else:
        match = UPDATED.fullmatch(initial)
        if not match or len(entry.item.replaces) != 1:
            return False
        name, prop, target = match.groups()
        if entry.item.value.strip().removesuffix(".") not in (target, initial):
            return False
    words = prop.split()
    if (
        not name[0].isupper()
        or set(words) & {"my", "our", "the", "and", "or", "of", "for", "not", "to"}
        or pieces(name) & set(words)
        or pieces(name) | set(words) != pieces(entry.item.key)
        or any(pieces(name) <= pieces(other) for other in other_keys)
        or not set(explicit_names(first)) <= {name.casefold()}
        or name.casefold() not in mentions(initial)
    ):
        return False
    subject = re.escape(name)
    field = r"\s+".join(map(re.escape, words))
    deleted = re.fullmatch(
        rf"(?i:\s*(?:please\s+)?(?:remove|forget|withdraw|clear|drop|delete)\s+(?:the\s+)?"
        rf"{field}\s+for\s+){subject}\s*",
        SEPARATE.split(change, maxsplit=1)[0],
    )
    if not deleted or set(explicit_names(change)) != {name.casefold()}:
        return False
    if set(explicit_names(current)) != {name.casefold()}:
        return False
    query = SEPARATE.split(current, maxsplit=1)[0]
    return bool(
        re.fullmatch(
            rf"(?i:\s*(?:(?:do\s+(?:we|i)\s+(?:still\s+)?have|is\s+there)\s+"
            rf"(?:a|an|any)\s+(?:(?:saved|stored|recorded|current)\s+)?{field}\s+(?:left\s+)?"
            rf"|(?:please\s+)?(?:restore|reinstate)\s+(?:the\s+)?{field}\s+"
            rf"(?:(?:i|we)\s+(?:withdrew|removed)\s+)?)for\s+){subject}\s*",
            query,
        )
    )


def restore_request(question):
    return bool(re.match(r"(?i)^\s*(?:please\s+)?(?:restore|reinstate)\b", question))


def matches(
    entry,
    first,
    change,
    current,
    other_keys,
    *,
    notes_owner=False,
    note_attribution=False,
    require_field=False,
):
    """Bind an explicit subject and its attested attribute in the same question."""
    if note_attribution:
        # An updated literal with no explicit owner phrase in its origin must
        # pass the entire assignment check. Never fall through on a rejected match.
        if entry.item.replaces and not set(explicit_names(first)):
            return attributed_field(entry, first, change, current, other_keys)
        # "of" belongs to the declaration grammar. A quotation or hypothetical
        # cannot fall through to the older "for"/possessive mention filter.
        initial = SEPARATE.split(first, maxsplit=1)[0]
        if re.search(rf"(?i:\bof\s+{IDENTIFIER}\s+is\b)", initial):
            statement = DECLARED.fullmatch(initial)
            return bool(statement and attributed_field(entry, first, change, current, other_keys, statement))
        if require_field:
            return False
        if counted_note(entry, first, change, current, other_keys):
            return True
    key = pieces(entry.item.key)
    subjects = []
    for sentence in SEPARATE.split(change):
        for match in SUBJECT.finditer(sentence):
            raw = match[1] or match[2]
            name = raw.casefold()
            if not pieces(name) <= key or name not in mentions(first) or name not in mentions(sentence):
                continue
            # An ordinary noun shared by two questions is insufficient.
            if raw.islower() and raw.isalpha():
                continue
            attributes = (pieces(sentence) & key) - pieces(name)
            if not attributes:
                attributes = pieces(sentence) & {"preference", "setting", "note"}
            if attributes:
                subjects.append((name, attributes))
    extra = removed_from_notes(key, first, change) if notes_owner else None
    if extra:
        subjects.append(extra)
    if len(subjects) != 1:
        return False
    name, attributes = subjects[0]
    # Incidental mentions do not resolve contradictory explicit assignments.
    if (set(explicit_names(first)) | set(explicit_names(change))) != {name}:
        return False
    # A different key for the same subject may supersede the old setting.
    if any(pieces(name) <= pieces(other) for other in other_keys):
        return False
    for clause in SEPARATE.split(current):
        if not QUESTION.search(clause) or not attributes <= pieces(clause) or name not in mentions(clause):
            continue
        subjects_now = {(m[1] or m[2]).casefold() for m in SUBJECT.finditer(clause)}
        if subjects_now == {name} or (
            not subjects_now
            and re.match(rf"^\s*(?:(?:does|did|has|is)\s+)?{re.escape(name)}\b", clause, re.I)
        ):
            return True
    return False
