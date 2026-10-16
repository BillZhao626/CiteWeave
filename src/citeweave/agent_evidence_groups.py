"""Preserve observed expressions and their observed same-version definitions.

Selection only: no arithmetic, semantic entailment or source-wide completeness
is inferred. Every member is an unchanged row from an actual tool receipt.
"""

import re

LOCATION = re.compile(r"page-(\d+)-line-(\d+)-part-0$")
DEFINITION = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*[-+]?\d+(?:\.\d+)?\s*$")
PROSE_DEFINITION = re.compile(r"\bvalue\s+(?:for|of)\s+([A-Za-z_]\w*)\s+is\s+[-+]?\d+(?:\.\d+)?\b", re.I)
IDENTIFIER = re.compile(r"[A-Za-z_]\w*")


def observed_expression_groups(rows, goal):
    terms = set(re.findall(r"[a-z0-9]{3,}", goal.lower()))
    definitions, locations = {}, {}
    for label, row in rows.items():
        version = row["document_version_id"]
        match = DEFINITION.fullmatch(row["quote"]) or PROSE_DEFINITION.search(row["quote"])
        if match:
            definitions.setdefault((version, match[1]), []).append(label)
        loc = LOCATION.fullmatch(row["block_id"])
        if loc:
            locations.setdefault((version, int(loc[1]), int(loc[2])), []).append(label)
    result = []
    for label, row in rows.items():
        quote, version = row["quote"], row["document_version_id"]
        score = sum(t in quote.lower() for t in terms)
        if not score or not re.search(r"[+*/]", quote) or not IDENTIFIER.search(quote):
            continue
        members = [label]
        loc = LOCATION.fullmatch(row["block_id"])
        if loc:
            page, line = int(loc[1]), int(loc[2])
            previous = locations.get((version, page, line - 1), [])
            if len(previous) == 1 and rows[previous[0]]["quote"].rstrip().endswith(":"):
                members = previous + members
            # Only actually observed consecutive physical lines, never fetch or
            # synthesize an absent continuation. Ambiguous locators do not bind.
            tail = quote
            for step in range(1, 4):
                if not (
                    tail.rstrip().endswith(("+", "-", "*", "/", "=")) or tail.count("(") > tail.count(")")
                ):
                    break
                following = locations.get((version, page, line + step), [])
                if len(following) != 1:
                    break
                members.extend(following)
                tail = rows[following[0]]["quote"]
        symbols = {s for member in members for s in IDENTIFIER.findall(rows[member]["quote"])}
        for symbol in sorted(symbols):
            found = definitions.get((version, symbol), [])
            # Keep competing observed definitions together; never select one
            # value as authoritative or merge different immutable versions.
            if len(found) <= 4:
                for definition in found:
                    d = rows[definition]
                    location = LOCATION.fullmatch(d["block_id"])
                    if location:
                        p, n = int(location[1]), int(location[2])
                        if DEFINITION.fullmatch(d["quote"]):
                            # An assignment may belong to a worked example.
                            # Keep nearby observed context instead of silently
                            # promoting that input to a normative constant.
                            for delta in (3, 2, 1):
                                context = locations.get((version, p, n - delta), [])
                                if len(context) == 1:
                                    members.extend(context)
                        members.append(definition)
                        tail = d["quote"]
                        for delta in range(1, 4):
                            if re.search(r"[.!?。！？]\s*$", tail) or DEFINITION.fullmatch(tail):
                                break
                            continuation = locations.get((version, p, n + delta), [])
                            if len(continuation) != 1:
                                break
                            members.extend(continuation)
                            tail = rows[continuation[0]]["quote"]
                    else:
                        members.append(definition)
        members = tuple(dict.fromkeys(members))
        if len(members) > 1 and members not in [r[1] for r in result]:
            result.append((score, members))
    return [members for _, members in sorted(result, key=lambda r: (-r[0], r[1]))]
