"""Read-only count references. The caller proves the sole selected replacement."""

import re

from citeweave.withdrawal_binding import SEPARATE, pieces

# Only an unqualified personal count lookup can share an existing selection.
# No owner, comparison, hypothetical, coordinated action or change may follow.
_LOOKUP = re.compile(
    r"(?:how many|what|which) (?P<field>[a-z]+(?:[ -][a-z]+)*?)"
    r" (?:(?:do|did|have|are) we|(?:do|did|have|am) I)"
    r" (?:(?:still|now|currently|actually|finally|willing to) )?"
    r"(?:accept(?:ed)?|allow(?:ed)?|choose|chosen|decide(?:d)? on|set|agree(?:d)? on|"
    r"settle(?:d)? on|select(?:ed)?|save(?:d)?|specify|keep|record(?:ed)?|use(?:d)?)\s*"
)
_REFERENCE = re.compile(r"(?:this|that|the same|the current) ([a-z-]+)(?:['’]s setting)?")
_COUNT = re.compile(r"(?:to |with )?([0-9]+)")


_QUANTITY = {"count", "number", "quantity", "total"}


def _words(text):
    return tuple(
        word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
        for word in re.findall(r"[^\W_]+", text.casefold())
    )


def _contains(text, unit):
    words = _words(text)
    return any(words[i : i + len(unit)] == unit for i in range(len(words) - len(unit) + 1))


def _measure(field, change, subject, key, original):
    # Intersecting nouns loses restrictive modifiers and argument order.
    # Accept a whole unit, with one trailing measure word in the edit.
    query = _words(field)
    if query and query[-1] in _QUANTITY:
        query = query[:-1]
    if (
        not query
        or _QUANTITY.intersection(query)
        or not _contains(key, query)
        or not _contains(original, query)
    ):
        return False
    target = change.split(" ", 1)[1].rsplit(" ", 2)[0].removeprefix("the ")
    if target.startswith(subject + " "):
        target = target[len(subject) + 1 :]
    elif target.endswith(" for " + subject):
        target = target[: -len(" for " + subject)]
    else:
        return False
    parts = _words(target)
    if not parts or parts[-1] not in _QUANTITY:
        return False
    unit = parts[:-1]
    if unit == query:
        return True
    # "accepted tickets" can refer to "accept 7 tickets". A verb
    # elsewhere in the declaration does not prove this relationship.
    if unit[1:] != query or not unit[0].endswith("ed"):
        return False
    words = _words(original)
    for i, count in enumerate(words):
        if i and count.isdecimal() and words[i + 1 : i + 1 + len(query)] == query:
            verb = words[i - 1]
            if verb + ("d" if verb.endswith("e") else "ed") == unit[0]:
                return True
    return False


def same_field(question, quote, item, old_literal, declaration, correction):
    """Require the full requested unit in the key, declaration and latest edit."""
    mention = _REFERENCE.fullmatch(quote)
    count = _COUNT.fullmatch(item.value)
    if not mention or not count:
        return False
    key = pieces(item.key)
    if mention[1] not in key and mention[1] not in {"plan", "setting", "choice", "decision"}:
        return False
    if mention[1] not in key and re.search(r"['’]", quote):
        return False
    first, sep, tail = question.partition("?")
    if re.search(
        r"\b(?:my|our|I|we|us|they|it|that|these|those|your|instead|change|update|withdraw|save|correct|remember|remove|set|rename|forget|delete|replace)\b",
        tail,
        re.I,
    ):
        return False
    prefix, found, rest = first.partition(quote)
    if not sep or not found or prefix.lower() not in ("", "for ", "under ", "using ", "with ", "in "):
        return False
    query = _LOOKUP.fullmatch(rest.removeprefix(",").strip())
    if not query:
        return False
    change = SEPARATE.split(correction, maxsplit=1)[0].rstrip()
    if not change.endswith(" " + item.value) or not re.fullmatch(
        r"(?i:change|correct|set|update|replace) [\w -]+ (?i:to|with) [0-9]+", change
    ):
        return False
    # Keep the entire named subject, not a prefix of a nearby name.
    initial = SEPARATE.split(declaration, maxsplit=1)[0]
    names = re.findall(r"(?<![\w-])[A-Z][\w-]*", change.split(" ", 1)[1])
    if len(names) != 1 or names[0].casefold() not in key:
        return False
    subject = names[0]
    if (
        re.findall(r"(?<![\w-])[A-Z][\w-]*", initial.split(" ", 1)[-1]) != names
        or old_literal.strip().removesuffix(".") not in initial
        or subject in tail
        or re.search(r"\b(?:and|or|except|instead|unless|but|if|not)\b", change, re.I)
    ):
        return False
    return _measure(query["field"], change, subject, item.key, old_literal)
