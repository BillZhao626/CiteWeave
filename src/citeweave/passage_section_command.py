"""Connect an admitted page-end section title to the immediately following ranked example."""

import re

from citeweave.passage_edges import sequence
from citeweave.passage_evidence import words
from citeweave.passage_linked_examples import ranked_on_parent
from citeweave.passage_links import offer
from citeweave.passage_related import at_edge
from citeweave.passage_units import DIRECTIVE, page

SHELL = re.compile(r"^\s+\$ ([a-zA-Z][\w.-]*)\s+\S.*$")
LITERAL = re.compile(r"(?<!\x60)(\x60{1,2})([a-zA-Z][\w.-]*)\1(?!\x60)")


def opening(ids, available, atoms):
    """Consecutive full lead-in, code marker and one closed command, with a dedent witness."""
    for i in range(1, min(7, len(ids) - 2)):
        prefix, command, after = ids[: i + 2], ids[i + 1], ids[i + 2]
        if not set([*prefix, after]) <= available:
            return
        if not DIRECTIVE.fullmatch(atoms[ids[i]].text.strip()):
            continue
        lead = [atoms[e].text for e in ids[:i]]
        if (
            not lead[-1].rstrip().endswith(":")
            or any(not re.match(r"^[A-Za-z]", s) for s in lead)
            or not sequence([*prefix, after], atoms)
            or not re.match(r"^[A-Z]", atoms[after].text)
            or atoms[command].text.rstrip().endswith(("\\", "|", "&&"))
        ):
            return
        shell = SHELL.fullmatch(atoms[command].text.rstrip())
        prose = " ".join(lead)
        handles = {m[2] for m in LITERAL.finditer(prose)}
        if shell and len(handles) == 1 and handles <= set(atoms[command].text.split()):
            return prefix, words(prose), shell[1].casefold()
        return


def page_examples(children, ranked, regions, atoms, prior, query):
    """Both pages already admitted. No expansion and no inference from rank alone."""
    questions = [words(s) for s in re.split(r"[?;!\n]|\.(?:\s|$)", query)]
    candidates = []
    for pid, left in regions.items():
        ending = left["ids"][-2:]
        if (
            len(ending) < 2
            or not set(ending) <= prior
            or not at_edge(left, children, -1)
            or not sequence(ending, atoms)
        ):
            continue
        title, bar = [atoms[e].text.strip() for e in ending]
        if not re.fullmatch(r"(?:={3,}|-{3,}|~{3,})", bar) or len(bar) < len(title):
            continue
        if not re.match(r"^[A-Za-z]", title) or len(words(title)) < 2:
            continue
        last = atoms[ending[-1]]
        for other, right in regions.items():
            if pid == other or not at_edge(right, children, 0):
                continue
            example = opening(right["ids"], right["selected"], atoms)
            if not example:
                continue
            group, lead, exe = example
            first = atoms[group[0]]
            common = lead & words(title)
            if (
                first.version_id != last.version_id
                or page(first) != page(last) + 1
                or first.evidence["boxes"][0]["top"] >= last.evidence["boxes"][-1]["top"]
                or set(group) & prior
                or not ranked_on_parent(group, other, children, ranked)
                or len(common) < 2
                or not any(exe in q and q & (common - {exe}) for q in questions)
            ):
                continue
            candidates.append(
                offer(
                    "section_command",
                    pid,
                    left,
                    [*ending, *group],
                    continuation=dict(parent=other, anchor=right["owner"], ids=group),
                )
            )
    if len(candidates) == 1:
        yield candidates[0]
