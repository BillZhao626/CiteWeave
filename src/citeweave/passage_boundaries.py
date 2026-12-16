"""Close a syntax unit at an already selected boundary using only validated rows."""

import re

from citeweave.passage_evidence import words
from citeweave.passage_units import page

DIRECTIVE = re.compile(
    r"^\.\. (?:[\w:-]+:)?(?:method|function|classmethod|staticmethod|class)::\s+([\w.]+)\(.*\)$"
)
EXAMPLE = re.compile(r"^\.\. (?:code-block|code|sourcecode):: (?:console|shell|bash|sh|zsh)$")
SEPARATOR = re.compile(r"^:?-+:?$")
PREDICATE = re.compile(r"^(?:are|is|can|has|have|was|were|must|will|should|would|does|do|may)\b")


def cells(line):
    return [s.strip() for s in line[1:-1].split("|")] if line.startswith("|") and line.endswith("|") else []


def operands(text):
    # Require the actual option, path, file name, quoted operand or identifier.
    return {
        v.strip("'\".,:").casefold()
        for v in re.findall(
            r"(?:--[\w-]+|(?:[\w.-]+/)+[\w/.*-]+|[\w-]+\.\w+|\w+_\w+|[0-9a-f]{8,})", text, re.I
        )
    }


def local(ids, selected, atoms, prior, query):
    text = [atoms[e].text.strip() if e in selected else "" for e in ids]
    focus = words(query)
    for i, e in enumerate(ids):
        if not text[i] or e not in prior:
            continue
        after = text[i + 1 : i + 3]
        if i > 0 and ids[i - 1] not in prior and (m := DIRECTIVE.fullmatch(text[i - 1])):
            name = m[1].split(".")[-1]
            if name.casefold() in focus and atoms[e].text.startswith(" "):
                yield "schema_declaration", ids[i - 1 : i + 1]
        if text[i].endswith(":") and len(after) == 2 and (header := cells(after[0])):
            rule = cells(after[1])
            if (
                len(header) == len(rule)
                and all(header)
                and all(SEPARATOR.fullmatch(s) for s in rule)
                and focus & words(" ".join(text[max(0, i - 1) : i + 1]))
            ):
                yield "table_columns", ids[i : i + 3]
        if after and EXAMPLE.fullmatch(text[i]) and after[0].startswith("$ ") and not after[0].endswith("\\"):
            if operands(query) & operands(after[0]):
                if i + 2 < len(ids) and (
                    not after[1]
                    or (atoms[ids[i + 2]].text.startswith((" ", "\t")) and not after[1].startswith("$ "))
                ):
                    continue
                yield "declared_command", ids[i : i + 2]
        if not (i and ids[i - 1] not in prior and PREDICATE.match(text[i])):
            continue
        start = i
        while (
            start > 0
            and text[start - 1]
            and not re.search(r"[.?!:;]$", text[start - 1])
            and text[start - 1][0].isalnum()
        ):
            start -= 1
            if text[start][0].isupper():
                break
        if start < i and text[start][0].isupper() and focus & words(text[i - 1].split()[-1]):
            yield "predicate_subject", ids[start : i + 1]


def units(regions, atoms, prior, query):
    yield from definitions(regions, atoms, prior, query)
    for pid, region in regions.items():
        if region.get("code_only"):
            continue
        ids = region["ids"]
        for kind, group in local(ids, region["selected"], atoms, prior, query):
            if not set(group) <= prior and len({page(atoms[i]) for i in group}) == 1:
                yield pid, kind, group
        # A command split across pages can lose its introducing caption and first invocation.
        if len(ids) < 2 or not set(ids[-2:]) <= region["selected"] or ids[-1] in prior:
            continue
        lead, last = [atoms[e] for e in ids[-2:]]
        labels = re.findall(r"\[([^]]+)\]\([^)]+\)", lead.text)
        if not lead.text.rstrip().endswith(":") or not words(query) & words(" ".join(labels)):
            continue
        prefix = last.text.split()
        if len(prefix) < 3 or not all(re.fullmatch(r"[\w-]+", p) for p in prefix[:2]):
            continue
        candidates = []
        for other in regions.values():
            pair = other["ids"][:2]
            if len(pair) != 2 or not set(pair) <= prior or not set(pair) <= other["selected"]:
                continue
            first, closing = [atoms[e] for e in pair]
            if (
                lead.version_id == last.version_id == first.version_id == closing.version_id
                and page(lead) == page(last) == page(first) - 1
                and page(first) == page(closing)
                and closing.text.strip() == "```"
                and first.text.split()[:2] == prefix[:2]
                and last.evidence["boxes"][-1]["top"] > first.evidence["boxes"][0]["top"]
            ):
                candidates.append(pair[0])
        if len(candidates) == 1:
            yield pid, "continued_command", [*ids[-2:], candidates[0]]


def offers(regions, atoms, prior, query):
    for pid, kind, group in units(regions, atoms, prior, query):
        r = regions[pid]
        yield dict(
            unit=kind,
            new_terms=0,
            justify=True,
            parent=pid,
            anchor=r["owner"],
            ids=group,
            clauses=[],
            score=100,
            rank=r.get("owner_rank"),
            outcome="pending",
        )


BULLET = re.compile(r"^[-*]\s+`{2}(--[\w-]+)`{2}(:?)\s+(.+)$")
NORMATIVE = re.compile(r"\b(?:recommended|required|must|should|advised|necessary|forbidden)\b", re.I)


def normative_anchor(question, fragment):
    directive = NORMATIVE.search(fragment)
    if not directive or not re.search(r"`{2}[^\s`]+`{2}", fragment):
        return False

    def normalized(text):
        return {t.removesuffix("s") for t in words(text) if len(t) > 3}

    return (
        directive[0].casefold() in words(question) and len(normalized(question) & normalized(fragment)) >= 2
    )


def extra_rules(regions, repo, children, ranked, atoms, version, query, audit):
    from citeweave.passage_evidence import READ_CAP
    from citeweave.source_corridors import physical

    if not NORMATIVE.search(query):
        return
    for key in ranked:
        child = children[key]
        if not normative_anchor(query, child["row"].retrieval_text):
            continue
        node = child["parent"]
        pid = str(node.id)
        if node.confidence != "FALLBACK_PAGE" or node.kind not in {"page", "partition"}:
            continue
        ids = list(node.content_ids)
        if (
            not ids
            or len(ids) != len(set(ids))
            or not child["span_ids"]
            or not set(child["span_ids"]) <= set(ids)
        ):
            continue
        starts = [ids.index(e) for e in child["span_ids"]]
        selected = set(ids[min(starts) : max(starts) + 7])
        if selected <= set(atoms):
            continue
        if len(set(atoms) | selected) > READ_CAP:
            continue
        found = repo.atoms(selected)
        if found.keys() != selected or not physical(selected, found, version):
            raise ValueError("unverified_rule_region")
        atoms.update(found)
        if pid in regions:
            if regions[pid]["ids"] != ids:
                raise ValueError("changed_rule_region")
            regions[pid]["selected"].update(selected)
        else:
            regions[pid] = dict(
                ids=ids, owner=key, selected=selected, rank={}, code_only=True, rule_only=True
            )
        if audit is not None:
            audit["read"] = sorted(atoms)
            audit["windows"][pid] = sorted(regions[pid]["selected"])
        return


def definitions(regions, atoms, prior, query):
    flags = set(re.findall(r"--[\w-]+", query))
    visible = " ".join(atoms[e].text for e in prior)
    mentioned = set(re.findall(r"--[\w-]+", visible))
    from citeweave.retained_passages import sentences

    for pid, r in regions.items():
        if r.get("rule_only") or not r.get("code_only"):
            for group in sentences(r, atoms):
                if (
                    not set(group) <= prior
                    and len({page(atoms[e]) for e in group}) == 1
                    and normative_anchor(query, " ".join(atoms[e].text for e in group))
                ):
                    yield pid, "normative_clause", group
        if r.get("code_only"):
            continue
        ids = r["ids"]
        for i, e in enumerate(ids):
            if e not in r["selected"] or e in prior:
                continue
            line = atoms[e].text.strip()
            m = BULLET.fullmatch(line)
            if not m:
                continue
            if m[1] in flags and m[2] and line.endswith(".") and not line.endswith("..."):
                yield pid, "flag_definition", [e]
            if m[1] not in mentioned or not i or ids[i - 1] not in r["selected"]:
                continue
            match = re.fullmatch(r"Same as `{2}(-*[\w-]+)`{2} but (.+)", m[3], re.I)
            if not match or not (
                {t.removesuffix("s") for t in words(query)} & {t.removesuffix("s") for t in words(match[2])}
            ):
                continue
            previous = BULLET.fullmatch(atoms[ids[i - 1]].text.strip())
            if (
                previous
                and previous[1].lstrip("-") == match[1].lstrip("-")
                and page(atoms[e]) == page(atoms[ids[i - 1]])
            ):
                yield pid, "paired_options", ids[i - 1 : i + 1]
