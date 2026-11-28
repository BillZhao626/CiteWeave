"""Resolve only exact documented command options in the current immutable source."""

import re
from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import or_, select

from citeweave.conversation_contract import DurableDTO
from citeweave.domain import ChunkRow
from citeweave.structural_repository import StructuralRepository

REVISION = "source-option-aliases-v1"
_SHORT = re.compile(r"(?<![A-Za-z0-9_-])-[A-Za-z](?![A-Za-z0-9_-])")
_LONG = re.compile(r"(?<![A-Za-z0-9_-])--[a-zA-Z][a-zA-Z0-9-]{1,45}(?![A-Za-z0-9_-])")
_DECLARATION = re.compile(r"\s*(?:[-*]\s+)?`(--[a-zA-Z][a-zA-Z0-9-]{1,45})`\s*/\s*`(-[A-Za-z])`:\s*")


class OptionAlias(DurableDTO):
    short: str = Field(pattern=r"^-[A-Za-z]$")
    long: str = Field(pattern=r"^--[a-zA-Z][a-zA-Z0-9-]{1,45}$")
    evidence_id: UUID


class OptionAliasProjection(DurableDTO):
    reason: Literal["source-option-aliases-v1"] = REVISION
    version_id: UUID
    original_query: str = Field(min_length=1, max_length=256)
    projected_query: str = Field(min_length=1, max_length=512)
    aliases: tuple[OptionAlias, ...] = Field(min_length=2, max_length=4)


def requested_short_options(query):
    if len(query) > 256 or "\n" in query or "\r" in query:
        return ()
    flags = tuple(dict.fromkeys(_SHORT.findall(query)))
    return flags if 2 <= len(flags) <= 4 else ()


def expanded_query(query, aliases):
    existing = set(_LONG.findall(query))
    additions = list(dict.fromkeys(a.long for a in aliases if a.long not in existing))
    return query + " " + " ".join(additions) if additions else query


def bind_option_declarations(query, version, flags, records):
    """Read exact declarations, preserve the original query and require an unambiguous mapping."""
    found = {s: {} for s in flags}
    for atom in records:
        match = _DECLARATION.fullmatch(atom.text)
        if match and match[2] in found:
            found[match[2]].setdefault(match[1], []).append(atom.id)
    if any(len(found[s]) != 1 for s in flags):
        return None
    aliases = []
    for short in flags:
        ((long, ids),) = found[short].items()
        if len(set(ids)) != 1:
            return None
        aliases.append(OptionAlias(short=short, long=long, evidence_id=ids[0]))
    projected = expanded_query(query, aliases)
    if projected == query:
        return None
    return OptionAliasProjection(
        version_id=version,
        original_query=query,
        projected_query=projected,
        aliases=tuple(aliases),
    )


def source_option_projection(db, snapshot, query):
    flags = requested_short_options(query)
    if not flags or snapshot.evidence_mode != "single" or len(snapshot.bindings) != 1:
        return None
    version = UUID(snapshot.bindings[0].version_id)
    rows = db.scalars(
        select(ChunkRow.id)
        .where(
            ChunkRow.version_id == version,
            or_(*(ChunkRow.text.contains(f"`{s}`", autoescape=True) for s in flags)),
        )
        .limit(33)
    ).all()
    if not rows or len(rows) > 32:
        return None
    repo = StructuralRepository(snapshot, session=db)
    repo.builds()
    exact = repo.atoms({str(e) for e in rows})
    return bind_option_declarations(query, version, flags, exact.values())


def option_alias_receipt(pack, snapshot):
    matches = [r for r in pack.decisions if r.get("reason") == REVISION]
    if not matches:
        return None
    (raw,) = matches
    receipt = OptionAliasProjection.model_validate(raw)
    flags = requested_short_options(receipt.original_query)
    actual_ids = {s.evidence_id for s in pack.spans}
    if (
        len(snapshot.bindings) != 1
        or snapshot.evidence_mode != "single"
        or str(receipt.version_id) != snapshot.bindings[0].version_id
        or tuple(a.short for a in receipt.aliases) != flags
        or receipt.projected_query == receipt.original_query
        or receipt.projected_query != expanded_query(receipt.original_query, receipt.aliases)
        or not {str(a.evidence_id) for a in receipt.aliases} <= actual_ids
    ):
        raise ValueError("source_option_alias_identity")
    return receipt
