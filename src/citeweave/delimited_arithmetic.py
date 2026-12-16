"""Exact arithmetic inside complete, delimited numeric expressions.

Never execute source text, rewrite a formula or infer the correctness of its
premises. Ordinary prose and unsupported notation stay on the existing path.
"""

import re

from citeweave.source_arithmetic import UnverifiableCalculation

LEGACY = "literal_tex_chain_v1"
CHECK = "literal_tex_chain_v2"
# Only terminal prose punctuation is metadata. Never remove interior separators.
SUFFIX = re.compile(
    r"(?:[ \t]*(?:\\[,;! ])?[ \t]*\\text\{[ \t]*[A-Za-z]{1,24}[ \t]*\})?[ \t]*[.,;:!?。；，：！？]?\s*$"
)
FRAMES = re.compile(r"\\\((?P<inline>.{1,512}?)\\\)|\\\[(?P<display>[\s\S]{1,512}?)\\\]")
OP = re.compile(r"\\(?:times|cdot|div)\b")
UNIT = re.compile(r"\\text\{[ \t]*[A-Za-z]{1,24}[ \t]*\}[.]?\s*$")
MATH = re.compile(r"[-+*×÷−/().0-9 \t]+")
OPERATORS = {r"\times": "*", r"\cdot": "*", r"\div": "/"}


def delimited_equations(text, value, *, revision=CHECK):
    """Yield full frames with exact values for every term or an explicit failure."""
    for frame in FRAMES.finditer(text):
        inner = (frame["inline"] or frame["display"]).strip()
        if "=" not in inner or not OP.search(inner):
            continue
        if revision == LEGACY:
            formula = UNIT.sub("", inner)
        elif revision == CHECK:
            formula = SUFFIX.sub("", inner, count=1)
        else:
            raise ValueError("unknown_numeric_check")
        terms = OP.sub(lambda match: OPERATORS[match[0]], formula).split("=")
        if not all(MATH.fullmatch(term) for term in terms):
            continue
        try:
            if len(terms) > 12 or any(not term.strip() or "**" in term or "//" in term for term in terms):
                raise UnverifiableCalculation("unsupported_tex_chain")
            results = [value(term.strip()) for term in terms]
        except UnverifiableCalculation as exc:
            yield frame, False, str(exc)
            continue
        yield frame, len(set(results)) == 1, " = ".join(str(q) for q in results)
