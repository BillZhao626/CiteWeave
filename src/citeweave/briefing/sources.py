"""A bounded reading projection of the already published canonical artifact.

The canonical blob supplies document order. PostgreSQL supplies authorization,
version, publication, coverage and the actual citable spans. A derived outline
is never an authority for any of those.
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import String, literal_column, select
from sqlalchemy.orm import Session, load_only

from citeweave.blobs import LocalBlobStore
from citeweave.catalog import authorized_kb
from citeweave.document_profiles import content_hash, native_office, structural, validate_profile
from citeweave.domain import ChunkRow, IndexRow, StructureArtifactRow, StructureNodeRow, VersionRow
from citeweave.evidence import Block, Box, EvidenceSpan, Scope, resolve_span
from citeweave.office_parsing import native_block_identity
from citeweave.settings import settings
from citeweave.structural_ingestion import values

from .contract import CellAddress, Excerpt, NearbyBlock, ReadSource, ReadWindow, Reference
from .grid_native import simple_word_tables, visible_cells, word_cell
from .layout import page_titles
from .numbering import Number, paragraph_numbers, word_body

_MAX_TOTAL_BYTES = 128 * 1024 * 1024
_MAX_BLOCKS = 100_000


def require(ok: Any, code: str = "reading_source_invalid") -> None:
    if not ok:
        raise HTTPException(409, code)


@dataclass(frozen=True, slots=True)
class Unit:
    pos: int
    block_id: str
    text: str
    location: str
    level: int = 0
    section: int | None = None
    table: bool = False
    eligible: bool = True
    boundary: bool = False
    numbering: Number | None = None
    cell: CellAddress | None = None
    position_hash: str | None = None


@dataclass(frozen=True, slots=True)
class Document:
    source: ReadSource
    units: tuple[Unit, ...]

    def heading(self, u: Unit) -> str:
        if u.section is None:
            return ""
        title = self.units[u.section].text.strip()
        return title if len(title) <= 160 else title[:159] + "…"


@dataclass(frozen=True)
class Binding:
    scope: Scope
    source: ReadSource
    profile: dict
    artifact_id: UUID | None
    tree_hash: str | None
    size: int

    @property
    def stamp(self):
        return content_hash(
            [
                self.scope.model_dump(mode="json"),
                self.source.model_dump(mode="json"),
                self.profile,
                str(self.artifact_id),
                self.tree_hash,
            ]
        )


def bindings(db: Session, workspace: UUID, kb: UUID, ids: tuple[UUID, ...]) -> tuple[Binding, ...]:
    authorized_kb(db, kb, workspace)
    rows = {
        v.id: v for v in db.scalars(select(VersionRow).where(VersionRow.kb_id == kb, VersionRow.id.in_(ids)))
    }
    if set(rows) != set(ids):
        raise HTTPException(404, "version_not_found")
    indexed = {
        i.name: i
        for i in db.scalars(
            select(IndexRow)
            .options(
                load_only(
                    IndexRow.name,
                    IndexRow.version_id,
                    IndexRow.workspace_id,
                    IndexRow.state,
                    IndexRow.artifact_id,
                    IndexRow.index_profile_hash,
                    IndexRow.unit_kind,
                )
            )
            .where(IndexRow.name.in_([v.index_collection for v in rows.values()]))
        )
    }
    arts = {
        a.id: a
        for a in db.scalars(
            select(StructureArtifactRow).where(
                StructureArtifactRow.id.in_([i.artifact_id for i in indexed.values() if i.artifact_id])
            )
        )
    }
    store = LocalBlobStore(settings().blob_root)
    result = []
    for vid in ids:
        v = rows[vid]
        canonical_key = v.canonical_key
        if v.index_collection not in indexed or not canonical_key:
            raise HTTPException(409, "reading_source_not_ready")
        idx = indexed[v.index_collection]
        require(
            v.status == "READY"
            and v.source_sha256 == v.blob_key
            and idx.version_id == vid
            and idx.workspace_id == workspace
            and idx.state in {"PUBLISHED", "SUPERSEDED"},
            "reading_source_not_ready",
        )
        validate_profile(v.profile)
        art = arts.get(idx.artifact_id) if idx.artifact_id is not None else None
        if structural(v.profile):
            require(
                art
                and art.version_id == vid
                and art.state == "PUBLISHED"
                and art.canonical_sha == canonical_key
                and art.profile == v.profile
                and art.profile_hash == idx.index_profile_hash == content_hash(v.profile)
                and idx.unit_kind == "structural_child"
            )
        else:
            require(idx.artifact_id is None and idx.unit_kind == "legacy_span")
        meta = v.source_metadata or {}
        src = ReadSource(
            version_id=vid,
            filename=v.filename,
            sequence=v.sequence,
            source_sha256=v.source_sha256,
            canonical_sha256=canonical_key,
            kind=meta.get("kind", "UNCLASSIFIED"),
            publisher=meta.get("publisher"),
            version_label=meta.get("version_label"),
            catalogue_status=meta.get("catalogue_status"),
            format=v.profile.get("source_format", "PDF"),
            blocks=0,
            considered=0,
            sections=0,
            gaps=0,
            matched=0,
            label=v.filename,
        )
        size = store.path(canonical_key).stat().st_size
        result.append(
            Binding(
                Scope(workspace_id=workspace, kb_id=kb, revision_id=vid),
                src,
                v.profile,
                idx.artifact_id,
                art.tree_hash if art else None,
                size,
            )
        )
    if sum(b.size for b in result) > _MAX_TOTAL_BYTES:
        raise HTTPException(413, "reading_scope_too_large")
    return tuple(result)


def _root(db: Session, b: Binding) -> dict:
    if not native_office(b.profile):
        return {}
    # Authenticate the authored hierarchy before consuming native gaps or styles.
    rows = [
        values(r)
        for r in db.scalars(select(StructureNodeRow).where(StructureNodeRow.artifact_id == b.artifact_id))
    ]
    rows.sort(key=lambda r: r["details"]["artifact_order"])
    require(
        rows and content_hash(rows) == b.tree_hash and rows[0]["kind"] == "document",
        "reading_structure_invalid",
    )
    details = rows[0]["details"]
    meta = details["native_metadata"]
    require(meta["source_sha256"] == b.source.source_sha256 and meta["source_format"] == b.source.format)
    return details


def native_location(loc: dict) -> str:
    if loc.get("sheet_name") and loc.get("cell"):
        return f"{loc['sheet_name']} · {loc['cell']}"
    path = loc["path"]
    cells = re.search(r"/tbl\[(\d+)\]/tr\[(\d+)\]/tc\[(\d+)\]", path)
    if cells:
        return f"表 {cells[1]} · 行 {cells[2]} · 单元格 {cells[3]}"
    p = re.search(r"/p\[(\d+)\]$", path)
    if p:
        return f"正文 ¶{p[1]}"
    return path


def _office(info: dict, raw: dict) -> tuple[str, int, bool, bool, bool]:
    key = raw["block_id"]
    hint = info["native_locators"][key]
    loc = hint["native_locator"]
    require(
        key == native_block_identity(loc)
        and info["native_metadata"]["parsed_part_hashes"][loc["part"]] == loc["part_sha256"]
        and info["canonical_blocks"][key] == content_hash(raw)
    )
    level = re.fullmatch(r"(?:Heading|标题)\s*([1-9])", loc.get("paragraph_style") or "", re.I)
    # This view does not turn an incomplete equation, tracked change,
    # unsupported object, or a detached segment into a prose assertion.
    omit = bool(
        hint.get("excluded")
        or loc.get("math_count")
        or loc.get("segmented")
        or loc.get("sheet_state", "visible") != "visible"
        or loc.get("role") not in ("BODY", None)
    )
    table = bool("table_path" in loc or "cell" in loc)
    return native_location(loc), int(level[1]) if level and not table else 0, table, not omit, omit


def _plain(raw: dict, pos: int) -> tuple[str, int, bool, bool, bool]:
    page = raw.get("boxes") or raw.get("char_boxes")
    label = f"第 {page[0]['page_index'] + 1} 页" if page else f"正文 · {pos + 1}"
    text = raw["text"].strip()
    heading = re.match(
        r"^(?:(\d{1,3}(?:\.\d{1,3}){0,4})\.?\s+\S|第[一二三四五六七八九十百\d]+[章节]|(?:摘要|结论|参考文献|Abstract|Introduction|Conclusions?|References|Summary)$)",
        text,
        re.I,
    )
    level = (
        1 + (heading[1] or "").count(".")
        if heading and len(text) < 115 and not text.endswith(("。", "?", "!", "."))
        else 0
    )
    return label, level, raw.get("locator_kind") == "table_cells", bool(text), False


def opening_title(db: Session, b: Binding) -> str:
    """Only an eligible opening block can resolve a record number.

    Read a hash-verified canonical blob for a checked version. Decode the first
    block only. No table expansion, passage search or answer uses the other
    records. The selected block is rechecked and cited in the full projection.
    """
    src = b.source
    if src.kind != "UNCLASSIFIED" or src.format not in {"DOCX", "PDF"}:
        return ""
    blob = LocalBlobStore(settings().blob_root).get(src.canonical_sha256)
    require(len(blob) == b.size)
    data = blob.decode("utf-8")
    first = re.match(r"\s*\[\s*", data)
    if not first:
        raise ValueError("reading_source_invalid")
    raw, _ = json.JSONDecoder().raw_decode(data, first.end())
    require(
        isinstance(raw, dict)
        and raw["scope"] == b.scope.model_dump(mode="json")
        and raw["source_sha256"] == src.source_sha256
    )
    info = _root(db, b)
    _, _, table, eligible, boundary = _office(info, raw) if info else _plain(raw, 0)
    return raw["text"] if eligible and not boundary and not table else ""


class ProjectionCache:
    """App-local LRU of immutable units. Never cache authorization, answers or quotes for a caller.

    A lookup rechecks source bytes and the current published binding first. PostgreSQL
    tuple versions invalidate the optimization on an edit to any hierarchy node,
    even if the stored tree hash was not updated. Misses use full tree verification.
    """

    def __init__(self, capacity: int = 64 * 1024 * 1024, entries: int = 8):
        self.capacity = capacity
        self.limit = entries
        self.cache: OrderedDict[str, tuple[int, Document]] = OrderedDict()
        self._lock = Lock()
        self._loaders: dict[str, tuple[Lock, int]] = {}

    @contextmanager
    def building(self, key: str):
        """Share a cold projection across a preview and a submit. Never nest keys."""
        with self._lock:
            gate, n = self._loaders.get(key, (Lock(), 0))
            self._loaders[key] = (gate, n + 1)
        try:
            with gate:
                yield
        finally:
            with self._lock:
                _, current = self._loaders[key]
                if current == 1:
                    del self._loaders[key]
                else:
                    self._loaders[key] = (gate, current - 1)

    def get(self, key: str) -> Document | None:
        with self._lock:
            if key not in self.cache:
                return None
            self.cache.move_to_end(key)
            return self.cache[key][1]

    def put(self, key: str, doc: Document) -> None:
        # A conservative charge for Python unit records, string payloads and indexes.
        cost = 4096 + sum(
            768 + (640 if u.cell else 0) + 4 * (len(u.text) + len(u.block_id) + len(u.location))
            for u in doc.units
        )
        if cost > self.capacity or self.limit <= 0:
            return
        with self._lock:
            self.cache[key] = (cost, doc)
            self.cache.move_to_end(key)
            while len(self.cache) > self.limit or sum(v[0] for v in self.cache.values()) > self.capacity:
                self.cache.popitem(last=False)


def _cache_key(db: Session, b: Binding) -> str:
    if not native_office(b.profile):
        return b.stamp
    nodes = db.execute(
        select(
            StructureNodeRow.id, literal_column("xmin::text", String), literal_column("ctid::text", String)
        )
        .where(StructureNodeRow.artifact_id == b.artifact_id)
        .order_by(StructureNodeRow.id)
    )
    return content_hash([b.stamp, [(str(node), xmin, tid) for node, xmin, tid in nodes]])


def project(db: Session, binding: Binding, cache: ProjectionCache | None = None) -> Document:
    src = binding.source
    blob = LocalBlobStore(settings().blob_root).get(src.canonical_sha256)
    require(len(blob) == binding.size)
    office_data = (
        LocalBlobStore(settings().blob_root).get(src.source_sha256)
        if native_office(binding.profile)
        else None
    )
    cache_key = _cache_key(db, binding) if cache is not None else ""
    if cache is not None and (found := cache.get(cache_key)) is not None:
        return found
    if cache is None:
        return _assemble(db, binding, blob, office_data)
    with cache.building(cache_key):
        # Waiters have already authenticated and verified both blobs themselves.
        # Do not serve the joined result if a node changed in the meantime.
        found = cache.get(cache_key)
        if found is not None and cache_key == _cache_key(db, binding):
            return found
        value = _assemble(db, binding, blob, office_data)
        if cache_key == _cache_key(db, binding):
            cache.put(cache_key, value)
        return value


def _assemble(db: Session, binding: Binding, blob: bytes, office_data: bytes | None) -> Document:
    src = binding.source
    blocks = json.loads(blob)
    if not isinstance(blocks, list) or not 0 < len(blocks) <= _MAX_BLOCKS:
        raise HTTPException(413, "reading_scope_too_large")
    info = _root(db, binding)
    numbering = {}
    simple: set[str] = set()
    visible: dict[tuple[str, str], CellAddress] = {}
    if info and office_data is not None:
        if src.format == "DOCX":
            body = word_body(office_data, info["native_metadata"]["parsed_part_hashes"])
            numbering = paragraph_numbers(body)
            simple = simple_word_tables(body)
            del body
        elif src.format == "XLSX":
            visible = visible_cells(office_data, info)
    scope = binding.scope.model_dump(mode="json")
    units = []
    current = None
    seen = set()
    titles = set()
    if (
        not info
        and src.format == "PDF"
        and src.kind == "UNCLASSIFIED"
        and not any(_plain(raw, i)[1] for i, raw in enumerate(blocks))
    ):
        titles = page_titles(blocks)
    for pos, raw in enumerate(blocks):
        key = raw["block_id"]
        require(key not in seen and raw["scope"] == scope and raw["source_sha256"] == src.source_sha256)
        seen.add(key)
        place, level, table, eligible, reset = _office(info, raw) if info else _plain(raw, pos)
        if pos in titles:
            level = 1
        cell = None
        if info and table:
            loc = info["native_locators"][key]["native_locator"]
            if src.format == "XLSX":
                cell = visible.get((loc["part"], loc.get("cell", "")))
                eligible = eligible and cell is not None and loc["kind"] == "literal_cell_value"
            elif src.format == "DOCX":
                cell = word_cell(loc, simple)
        if level:
            current = pos if eligible else None
        number = numbering.get(info["native_locators"][key]["native_locator"]["path"]) if numbering else None
        units.append(
            Unit(
                pos,
                key,
                raw["text"] if eligible else "",
                place,
                level,
                current,
                table,
                eligible,
                reset,
                number,
                cell if eligible else None,
                content_hash(raw.get("char_boxes") or raw["boxes"])
                if src.format == "PDF" and raw.get("locator_kind") == "pdf_bbox"
                else None,
            )
        )
    if info:
        require(set(info["canonical_blocks"]) == seen)
    view = src.model_copy(
        update=dict(
            blocks=len(units),
            considered=sum(u.eligible and bool(u.text.strip()) for u in units),
            sections=sum(bool(u.level) and u.eligible for u in units),
            gaps=len(info.get("native_coverage", ())),
        )
    )
    return Document(view, tuple(units))


def _chunks(db: Session, version: UUID, selected: list[Unit]) -> dict[str, tuple[UUID, ...]]:
    identities: dict[str, list[tuple[int, UUID]]] = {}
    for c in db.execute(
        select(
            ChunkRow.id, ChunkRow.evidence["start_offset"].as_integer(), ChunkRow.block["block_id"].astext
        ).where(
            ChunkRow.version_id == version,
            ChunkRow.block["block_id"].astext.in_([u.block_id for u in selected]),
        )
    ):
        identities.setdefault(c[2], []).append((c[1], c[0]))
    return {k: tuple(id_ for _, id_ in sorted(v)) for k, v in identities.items()}


def references(
    db: Session, documents: tuple[Document, ...], wanted: dict[tuple[UUID, int], str]
) -> tuple[Reference, ...]:
    refs = []
    for doc in documents:
        v = doc.source.version_id
        selected = [doc.units[pos] for version, pos in wanted if version == v]
        if not selected:
            continue
        ids = _chunks(db, v, selected)
        for u in selected:
            require(u.eligible and u.text.strip() and ids.get(u.block_id), "reading_membership_invalid")
            refs.append(
                Reference(
                    label=wanted[v, u.pos],
                    version_id=v,
                    ordinal=u.pos,
                    location=u.location,
                    section=doc.heading(u),
                    block_id=u.block_id,
                    cell=u.cell,
                    evidence_ids=ids[u.block_id],
                    text_sha256=sha256(u.text.encode()).hexdigest(),
                )
            )
    return tuple(refs)


def resolve(db: Session, bound: tuple[Binding, ...], refs: tuple[Reference, ...]) -> tuple[Excerpt, ...]:
    blocks = resolved_blocks(db, bound, refs)
    return tuple(Excerpt(label=ref.label, text=block.text) for ref, block in zip(refs, blocks, strict=True))


def resolved_blocks(
    db: Session, bound: tuple[Binding, ...], refs: tuple[Reference, ...]
) -> tuple[Block, ...]:
    scopes = {b.source.version_id: b for b in bound}
    ids = {identity for ref in refs for identity in ref.evidence_ids}
    chunks = (
        {
            c.id: c
            for c in db.scalars(select(ChunkRow).where(ChunkRow.id.in_(ids), ChunkRow.version_id.in_(scopes)))
        }
        if ids
        else {}
    )
    require(set(chunks) == ids, "reading_membership_invalid")
    output = []
    for ref in refs:
        b = scopes[ref.version_id]
        previous = None
        offset = 0
        for identity in ref.evidence_ids:
            c = chunks[identity]
            block = Block.model_validate(c.block)
            span = EvidenceSpan.model_validate(c.evidence)
            require(
                c.version_id == ref.version_id
                and span.id == identity
                and block.block_id == ref.block_id
                and block.source_sha256 == b.source.source_sha256
                and span.start_offset == offset
                and span.canonical_text_sha256 == ref.text_sha256
                and (previous is None or block == previous)
                and resolve_span(span, block, b.scope) == c.text,
                "reading_evidence_invalid",
            )
            offset = span.end_offset
            previous = block
        if previous is None or offset != len(previous.text):
            raise HTTPException(409, "reading_incomplete_block")
        output.append(previous)
    return tuple(output)


def page_coordinates(doc: Document, ref: Reference, block: Block) -> tuple[Box, ...]:
    if doc.source.format != "PDF" or block.locator_kind != "pdf_bbox":
        return ()
    boxes = block.char_boxes or block.boxes
    require(
        block.block_id == ref.block_id
        and block.source_sha256 == doc.source.source_sha256
        and doc.units[ref.ordinal].position_hash == content_hash([b.model_dump(mode="json") for b in boxes]),
        "reading_page_mismatch",
    )
    return boxes


def window(doc: Document, ref: Reference, center: int | None, *, boxes: tuple[Box, ...] = ()) -> ReadWindow:
    u = doc.units[ref.ordinal]
    require(
        doc.source.version_id == ref.version_id
        and u.eligible
        and u.block_id == ref.block_id
        and u.location == ref.location
        and u.cell == ref.cell
        and sha256(u.text.encode()).hexdigest() == ref.text_sha256
    )
    cursor = u.pos if center is None else center
    if not 0 <= cursor < len(doc.units):
        raise HTTPException(422, "invalid_reading_position")
    lo = max(0, cursor - 6)
    hi = min(len(doc.units), cursor + 7)
    visible = doc.units[lo:hi]
    rows = tuple(
        NearbyBlock(
            ordinal=x.pos,
            location=x.location,
            text=x.text,
            selected=x.pos == u.pos,
            heading=bool(x.level),
            cell=x.cell,
        )
        for x in visible
        if x.eligible and x.text.strip()
    )
    return ReadWindow(
        reference=ref,
        blocks=rows,
        boxes=boxes,
        skipped=sum(not x.eligible for x in visible),
        previous=max(0, lo - 6) if lo else None,
        next=min(len(doc.units) - 1, hi + 5) if hi < len(doc.units) else None,
    )
