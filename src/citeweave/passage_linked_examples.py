"""Close explicitly scoped command and parameter examples under the existing retention fences."""

import re

from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_links import offer
from citeweave.passage_related import neighborhoods

HEAD = re.compile(r"#{2,6} +(?:on |for )?([^#]+)", re.I)
LINK = re.compile(r"\[([a-zA-Z][\w.-]+)\]\(https?://[^)\s]+\)")
COMMAND = re.compile(r"(?:\$ )?([a-zA-Z][\w.-]+) +[- a-zA-Z0-9_./=+]+")
FENCE = "```"


def ranked_on_parent(group, pid, children, ranked):
    available = set()
    for k in ranked:
        c = children[k]
        if str(c["parent"].id) == pid:
            available.update(c["span_ids"])
    return set(group) <= available


def linked_fences(repo, children, ranked, atoms, prior, query, version, audit):
    if not query.strip():
        return
    questions = [words(s) for s in re.split(r"[?.!;]", query.splitlines()[0])]

    def match(s):
        m = COMMAND.fullmatch(s.strip())
        return bool(m and any(m[1].casefold() in q for q in questions))

    hits = {}
    check_reads = {}
    if audit is not None:
        check_reads = audit
    omitted = len(check_reads.get("read_limit_skips", ()))
    for pid, r in neighborhoods(
        repo,
        children,
        ranked,
        atoms,
        version,
        check_reads,
        lambda txt: any(match(s) for s in txt.splitlines()),
        lookbehind=12,
    ):
        keys = r["ids"]
        lines = [atoms[e].text.strip() for e in keys]
        for i, text in enumerate(lines):
            title = HEAD.fullmatch(text)
            if not title or not words(title[1]):
                continue
            for j in range(i + 1, min(len(keys), i + 6)):
                if lines[j].startswith(("#", "~~~", FENCE)):
                    break
                if lines[j].endswith(":"):
                    labels = {name.casefold() for name in LINK.findall(" ".join(lines[i + 1 : j + 1]))}
                    for k in range(j + 1, len(keys) - 2, 3):
                        cmd = COMMAND.fullmatch(lines[k + 1])
                        if lines[k] != FENCE or lines[k + 2] != lines[k] or not cmd:
                            break
                        name = cmd[1].casefold()
                        if keys[k + 1] not in r["rank"] or name not in labels:
                            continue
                        if not any(words(title[1]) <= q and q & labels == {name} for q in questions):
                            continue
                        group = keys[i : k + 3]
                        if sequence(group, atoms) and ranked_on_parent(group, pid, children, ranked):
                            hits.setdefault(tuple(group), offer("linked_command", pid, r, group))
                    break
    if len(hits) == 1 and len(check_reads.get("read_limit_skips", ())) == omitted:
        row = next(iter(hits.values()))
        if not set(row["ids"]) <= prior:
            yield row


DECORATOR = re.compile(r"@([a-zA-Z_][\w.]*)(?:\([^()]*\))?")
ARG = re.compile(r"\x60\x60([a-zA-Z_]\w*)\x60\x60 parameter")
REQUEST = re.compile(r"\b(?:keyword|parameter|argument)s?\b", re.I)


def terms(text):
    result = words(text) - {
        "keyword",
        "argument",
        "parameter",
        "keywords",
        "arguments",
        "parameters",
        "you",
        "use",
        "can",
    }
    return {w[:-2] if len(w) >= 6 and w.endswith("ed") else w for w in result}


def parameter_examples(repo, children, ranked, atoms, prior, query, version, audit):
    if not query.strip():
        return
    questions = [terms(s) for s in re.split(r"[?!;]|\.(?:\s|$)", query.splitlines()[0]) if REQUEST.search(s)]
    if not questions:
        return
    active = {m[1] for e in prior if (m := DECORATOR.fullmatch(atoms[e].text.strip()))}
    if not active:
        return
    hits = {}
    check_reads = {}
    if audit is not None:
        check_reads = audit
    omitted = len(check_reads.get("read_limit_skips", ()))
    for pid, r in neighborhoods(
        repo,
        children,
        ranked,
        atoms,
        version,
        check_reads,
        lambda s: any(ARG.fullmatch(x.strip()) for x in s.splitlines()),
    ):
        ids = r["ids"]
        lines = [atoms[e].text.strip() for e in ids]
        for i in range(len(ids) - 5):
            head = ARG.fullmatch(lines[i])
            if not head or ids[i] not in r["rank"] or not re.fullmatch(r"~{3,}", lines[i + 1]):
                continue
            key = head[1]
            marker = "\x60\x60" + key + "\x60\x60"
            if not (
                marker in lines[i + 2]
                and lines[i + 2].endswith(":")
                and lines[i + 3] == ".. code-block:: python"
            ):
                continue
            decorator = DECORATOR.fullmatch(lines[i + 4])
            if not decorator or decorator[1] not in active:
                continue
            name = decorator[1]
            if not re.fullmatch(
                r"@" + re.escape(name) + r"\(" + re.escape(key) + r"\s*=(?!=)[^()]+\)", lines[i + 4]
            ):
                continue
            if not re.fullmatch(r"(?:async )?def \w+\([^()]*\): \.\.\.", lines[i + 5]):
                continue
            group = ids[i : i + 6]
            if not set(group) <= r["rank"]:
                continue
            if not any(len(terms(lines[i + 2]) & q) >= 2 for q in questions) or not sequence(group, atoms):
                continue
            hits.setdefault(tuple(group), offer("parameter_example", pid, r, group))
    if len(hits) == 1 and len(check_reads.get("read_limit_skips", ())) == omitted:
        row = next(iter(hits.values()))
        if not set(row["ids"]) <= prior:
            yield row


def examples(repo, children, ranked, regions, atoms, prior, query, version, audit):
    from citeweave.passage_records import close_records

    records = list(close_records(repo, children, ranked, regions, atoms, prior, query, version, audit))
    if records:
        yield from records
        return
    yield from linked_fences(repo, children, ranked, atoms, prior, query, version, audit)
    yield from parameter_examples(repo, children, ranked, atoms, prior, query, version, audit)
