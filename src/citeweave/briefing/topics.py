"""Suggest comparable searches, never synthesize a verdict or store an answer."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from uuid import UUID, uuid4

from pydantic import Field

from .approval import _signature, publisher_key
from .choice import Resolved
from .contract import Fixed, Reading, ReadingScope, ReadRequest
from .extract import _MARK
from .focus import pattern, route
from .sources import Document, require
from .submissions import _MEASURE, _support, _surface, proposal_focus, statements

# A single page of suggestions, not a truncation of a search or an answer.
_PAGE = 12
# Bound intermediate dictionary size independently of the number of source
# blocks. Never publish the prefix of a scan that ran out of workspace.
_MAX_KEYS = 8192
_CODE = re.compile(r"(?<![\w.-])[A-Z][A-Z0-9-]{0,23}[A-Z0-9](?![\w-]|\.\d)", re.ASCII)
_AXES = {name: pattern(values) for name, values in _MEASURE.items()}
Key = tuple[str, ...]


class ProposalTopic(Fixed):
    terms: tuple[str, ...] = Field(min_length=1, max_length=2)
    counts: tuple[int, ...] = Field(min_length=2, max_length=4)
    question: str = Field(min_length=1, max_length=1200)


class ProposalTopics(ReadingScope):
    turn_id: UUID
    rows: tuple[ProposalTopic, ...] = Field(max_length=_PAGE)


def _seeds(text: str) -> set[Key]:
    # Use only as search terms. A pair requires co-occurrence in one
    # complete recommendation, never neighbouring observations or other files.
    codes = set(_CODE.findall(text))
    aspects = {name for name, test in _AXES.items() if test.search(text)}
    return {(word,) for word in codes | aspects} | {
        (code, name) for code in codes for name in aspects if not _AXES[name].fullmatch(code)
    }


def _density(keys: Key, counts: list[Counter[Key]]) -> tuple:
    support = [side[keys] for side in counts if side[keys]]
    return -len(support), -min(support), -len(keys), -sum(support), keys


def discover(
    docs: tuple[Document, ...],
    prior: Reading,
    resolve: Callable[[ReadRequest, UUID], Resolved],
    aliases: dict[str, tuple[str, ...]],
    *,
    linked: bool,
) -> ProposalTopics:
    ids = tuple(d.source.version_id for d in docs)
    require(
        len(ids) >= 2
        and ids == prior.request.version_ids == prior.effective_ids
        and all(d.source.kind == "VENDOR_CONTRIBUTION" and _signature(d) for d in docs),
        "reading_topic_scope",
    )
    issuers = {publisher_key(d.source.publisher or "") for d in docs}
    require(len(issuers) == len(ids), "reading_topic_scope")

    # Repetition in the abstract and conclusion should not dominate the menu.
    # Answer counts still include each location kept by the ordinary reader.
    groups = [tuple(x for x in statements(d) if x.kind == "proposal") for d in docs]
    counts: list[Counter[Key]] = []
    coverage: Counter[Key] = Counter()
    for group in groups:
        seen: set[str] = set()
        tally: Counter[Key] = Counter()
        for entry in group:
            text = _MARK.sub("", _surface(entry).strip(), count=1)
            identity = " ".join(text.split()).casefold()
            if identity not in seen:
                seen.add(identity)
                tally.update(_seeds(text))
                require(len(tally) <= _MAX_KEYS, "reading_topic_capacity")
        coverage.update(tally.keys())
        counts.append(tally)

    keys = sorted((k for k, n in coverage.items() if n >= 2), key=lambda k: _density(k, counts))
    rows = []
    # Plan only the strongest suggestions. Do not issue a reading request for
    # any of them. The real submit rechecks all rights, versions and the head.
    for key in keys[:_PAGE]:
        question = f"各方对 {' '.join(key)} 分别有什么建议？"
        request = ReadRequest(
            question=question,
            version_ids=ids,
            thread_id=prior.thread_id,
            expected_head=prior.id,
            header_checks=prior.request.header_checks,
        )
        turn = uuid4()
        scope = resolve(request, turn)
        if scope.issue or scope.contrast or scope.request != request:
            continue
        initial, _ = route(request, turn, prior, linked=linked)
        focus = proposal_focus(request, initial, prior, turn, aliases)
        # An earlier subject, publisher alias or correction must not silently
        # narrow the offer or add a condition that is absent from its label.
        if not focus or tuple(f.name for f in focus.facets) != key:
            continue
        tests = tuple(pattern(f.alternatives) for f in focus.facets)
        hits = tuple(sum(_support(x, tests) for x in group) for group in groups)
        if sum(n > 0 for n in hits) >= 2:
            rows.append(ProposalTopic(terms=key, counts=hits, question=question))
    return ProposalTopics(turn_id=prior.id, version_ids=ids, rows=tuple(rows))
