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
from dataclasses import dataclass, replace
from hashlib import sha256
from threading import Lock
from typing import TYPE_CHECKING, Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Select, String, literal_column, select
from sqlalchemy.orm import Bundle, Session

from citeweave.blobs import LocalBlobStore
from citeweave.catalog import authorized_kb, kb_in_workspace
from citeweave.document_profiles import (
    content_hash,
    native_source,
    native_text,
    page_review,
    structural,
    validate_profile,
)
from citeweave.domain import (
    ChunkRow,
    IndexRow,
    KnowledgeBaseRow,
    StructureArtifactRow,
    StructureNodeRow,
    VersionRow,
)
from citeweave.evidence import Block, Box, EvidenceSpan, Scope, resolve_span
from citeweave.office_parsing import native_block_identity
from citeweave.settings import settings
from citeweave.structural_ingestion import values

from .contract import (
    PROSE_FORMATS,
    CellAddress,
    Excerpt,
    ListMarker,
    NearbyBlock,
    NotationPart,
    OriginalParagraph,
    ReadSource,
    ReadWindow,
    Reference,
)
from .grid_native import simple_word_tables, visible_cells, word_cell
from .layout import page_titles
from .numbering import Number, paragraph_numbers, word_body
from .paragraphs import Series, complete_runs
from .word_scope import WordOutline

if TYPE_CHECKING:
    from .research_tables import TableIndex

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
    verbatim_only: bool = False
    # Physical Word prose position. Kept apart from independently addressable
    # spreadsheet/value cells. Never parsed back from the display label.
    prose_cell: tuple[str, str, int, int] | None = None
    marker: ListMarker | None = None
    notation: tuple[NotationPart, ...] = ()


@dataclass(frozen=True, slots=True)
class Document:
    source: ReadSource
    units: tuple[Unit, ...]
    word_outline: WordOutline | None = None
    # Base projections still hide every fragmented unit. The guide explicitly
    # opens complete groups and must reference all of their members.
    runs: Series = ()
    table_index: TableIndex | None = None

    def with_paragraphs(self) -> Document:
        if not self.runs:
            return self
        units = list(self.units)
        for first, pieces in self.runs:
            for pos, text in enumerate(pieces, first):
                u = units[pos]
                require(not (u.eligible or u.text or u.table or u.level))
                units[pos] = replace(u, text=text, eligible=True, boundary=False)
        count = sum(u.eligible and bool(u.text.strip()) for u in units)
        return replace(self, source=self.source.model_copy(update={"considered": count}), units=tuple(units))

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
    # Column groups leave the session identity map untouched. Both preparation
    # and commit need fresh evidence of ownership and publication; a cached
    # mapped entity must not satisfy the second check.
    statement: Select[tuple[Any, Any, Any]] = (
        select(
            Bundle(
                "version",
                VersionRow.id,
                VersionRow.filename,
                VersionRow.sequence,
                VersionRow.profile,
                VersionRow.source_metadata,
                VersionRow.source_sha256,
                VersionRow.blob_key,
                VersionRow.canonical_key,
                VersionRow.page_count,
                VersionRow.status,
            ),
            Bundle(
                "index_info",
                IndexRow.name,
                IndexRow.version_id,
                IndexRow.workspace_id,
                IndexRow.state,
                IndexRow.artifact_id,
                IndexRow.index_profile_hash,
                IndexRow.unit_kind,
            ),
            Bundle(
                "artifact",
                StructureArtifactRow.id,
                StructureArtifactRow.version_id,
                StructureArtifactRow.state,
                StructureArtifactRow.canonical_sha,
                StructureArtifactRow.profile,
                StructureArtifactRow.profile_hash,
                StructureArtifactRow.tree_hash,
            ),
        )
        .select_from(VersionRow)
        .join(KnowledgeBaseRow, KnowledgeBaseRow.id == VersionRow.kb_id)
        .outerjoin(
            IndexRow,
            (IndexRow.name == VersionRow.index_collection)
            & (IndexRow.workspace_id == workspace)
            & (IndexRow.version_id == VersionRow.id),
        )
        .outerjoin(
            StructureArtifactRow,
            (StructureArtifactRow.id == IndexRow.artifact_id)
            & (StructureArtifactRow.version_id == VersionRow.id),
        )
        .where(kb_in_workspace(kb, workspace), VersionRow.id.in_(ids))
    )
    rows = {v.id: (v, idx, art) for v, idx, art in db.execute(statement)}
    if not rows:
        # Preserve the public distinction between a missing KB and a missing version.
        authorized_kb(db, kb, workspace)
    if set(rows) != set(ids):
        raise HTTPException(404, "version_not_found")
    store = LocalBlobStore(settings().blob_root)
    result = []
    for vid in ids:
        v, idx, art = rows[vid]
        canonical_key = v.canonical_key
        if idx.name is None or not canonical_key:
            raise HTTPException(409, "reading_source_not_ready")
        require(
            v.status == "READY"
            and v.source_sha256 == v.blob_key
            and idx.version_id == vid
            and idx.workspace_id == workspace
            and idx.state in {"PUBLISHED", "SUPERSEDED"},
            "reading_source_not_ready",
        )
        validate_profile(v.profile)
        if structural(v.profile):
            require(
                art.id is not None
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
            review_pages=v.page_count if page_review(v.profile) else None,
        )
        size = store.path(canonical_key).stat().st_size
        result.append(
            Binding(
                Scope(workspace_id=workspace, kb_id=kb, revision_id=vid),
                src,
                v.profile,
                idx.artifact_id,
                art.tree_hash,
                size,
            )
        )
    if sum(b.size for b in result) > _MAX_TOTAL_BYTES:
        raise HTTPException(413, "reading_scope_too_large")
    return tuple(result)


def _root(db: Session, b: Binding) -> dict:
    if not native_source(b.profile):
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
    if loc.get("kind") == "literal_line":
        return f"第 {loc['line_number']} 行"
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
    if src.kind != "UNCLASSIFIED" or src.format not in PROSE_FORMATS:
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
            768
            + (640 if u.cell or u.prose_cell else 0)
            + (1024 if u.marker else 0)
            + sum(640 + 4 * len(part.value) for part in u.notation)
            + 4 * (len(u.text) + len(u.block_id) + len(u.location))
            for u in doc.units
        )
        cost += sum(128 + sum(96 + 4 * len(s) for s in parts) for _, parts in doc.runs)
        if doc.table_index is not None:
            cost += doc.table_index.charge
        if view := doc.word_outline:
            cost += 2048 + len(view.levels) + 4 * len(view.main_part)
        if cost > self.capacity or self.limit <= 0:
            return
        with self._lock:
            self.cache[key] = (cost, doc)
            self.cache.move_to_end(key)
            while len(self.cache) > self.limit or sum(v[0] for v in self.cache.values()) > self.capacity:
                self.cache.popitem(last=False)


def _cache_key(db: Session, b: Binding) -> str:
    if not native_source(b.profile):
        return b.stamp
    nodes = db.execute(
        select(
            StructureNodeRow.id, literal_column("xmin::text", String), literal_column("ctid::text", String)
        )
        .where(StructureNodeRow.artifact_id == b.artifact_id)
        .order_by(StructureNodeRow.id)
    )
    return content_hash([b.stamp, [(str(node), xmin, tid) for node, xmin, tid in nodes]])


def _ordinary_word(doc: Document) -> Document:
    """Project back to the pre-notation view. Never infer the other direction."""
    # _assemble only admits notation on otherwise hidden reset boundaries.
    # An ordinary reading must keep these exact holes, even if another task
    # has already verified a displayable equation in the same paragraph.
    units = list(doc.units)
    for pos, u in enumerate(units):
        if u.notation:
            require(
                u.eligible
                and not (
                    u.table or u.level or u.boundary or u.marker or u.verbatim_only or u.prose_cell or u.cell
                )
            )
            units[pos] = replace(u, text="", eligible=False, boundary=True, notation=())
    count = sum(u.eligible and bool(u.text.strip()) for u in units)
    return replace(
        doc,
        source=doc.source.model_copy(update={"considered": count}),
        units=tuple(units),
        table_index=None,
    )


def project(
    db: Session,
    binding: Binding,
    cache: ProjectionCache | None = None,
    *,
    with_markers: bool = False,
    with_notation: bool = False,
    with_tables: bool = False,
    with_discussion: bool = False,
) -> Document:
    src = binding.source
    require(not page_review(binding.profile), "pdf_area_original_only")
    blob = LocalBlobStore(settings().blob_root).get(src.canonical_sha256)
    require(len(blob) == binding.size)
    native_data = (
        LocalBlobStore(settings().blob_root).get(src.source_sha256)
        if native_source(binding.profile)
        else None
    )
    # An opt-in opening preview can precede the user-confirmed source role.
    # Parsing an automatic list marker grants no semantic role to the file.
    named = with_markers and src.format == "DOCX" and src.kind in {"VENDOR_CONTRIBUTION", "UNCLASSIFIED"}

    notation = with_notation and src.format == "DOCX"
    if notation:
        require(not with_markers)
    if with_tables:
        require(notation and native_data is not None, "research_table_source_required")

    if with_discussion:
        require(with_tables, "research_table_source_required")

    def current_key():
        stamp = _cache_key(db, binding)
        if with_discussion:
            return "notation-discussion-v1:" + stamp
        if with_tables:
            return "notation-tables-v1:" + stamp
        return "notation-v1:" + stamp if notation else "numbered:" + stamp if named else stamp

    cache_key = current_key() if cache is not None else ""
    if cache is not None and (found := cache.get(cache_key)) is not None:
        return found
    if cache is not None and notation and not with_tables:
        # A richer projection has identical units. Drop the index when
        # serving a passage-only consumer. Never upgrade in the other direction.
        for rich in ("notation-tables-v1:", "notation-discussion-v1:"):
            if (paired := cache.get(rich + cache_key.removeprefix("notation-v1:"))) is not None:
                return replace(paired, table_index=None)
    if (
        cache is not None
        and native_data is not None
        and src.format == "DOCX"
        and not (notation or with_markers or settings().reading_docx_layouts)
    ):
        # The current key includes this scope, version and node signature.
        # Do not charge or retain a second document for a derived plain view.
        for prefix in ("notation-v1:", "notation-tables-v1:", "notation-discussion-v1:"):
            if (rich := cache.get(prefix + cache_key)) is not None:
                return _ordinary_word(rich)
    if cache is None:
        return _assemble(
            db,
            binding,
            blob,
            native_data,
            with_markers=named,
            with_notation=notation,
            with_tables=with_tables,
            with_discussion=with_discussion,
        )
    with cache.building(cache_key):
        # Waiters have already authenticated and verified both blobs themselves.
        # Do not serve the joined result if a node changed in the meantime.
        found = cache.get(cache_key)
        if found is not None and cache_key == current_key():
            return found
        value = None
        # A passage layout is never evidence for a table or a discussion row.
        if not with_tables and src.format == "DOCX" and settings().reading_docx_layouts:
            from .word_layout import prepared

            value = prepared(db, binding, blob, with_markers=named, with_notation=notation)
        if value is None:
            value = _assemble(
                db,
                binding,
                blob,
                native_data,
                with_markers=named,
                with_notation=notation,
                with_tables=with_tables,
                with_discussion=with_discussion,
            )
        if cache_key == current_key():
            cache.put(cache_key, value)
        return value


def _blocks(binding: Binding, blob: bytes) -> list[dict]:
    return _verified_blocks(binding, json.loads(blob))


def _verified_blocks(binding: Binding, blocks: list[dict]) -> list[dict]:
    if not isinstance(blocks, list) or not 0 < len(blocks) <= _MAX_BLOCKS:
        raise HTTPException(413, "reading_scope_too_large")
    scope = binding.scope.model_dump(mode="json")
    seen = set()
    for raw in blocks:
        key = raw["block_id"]
        require(
            key not in seen and raw["scope"] == scope and raw["source_sha256"] == binding.source.source_sha256
        )
        seen.add(key)
    return blocks


def _document(
    binding: Binding, units: list[Unit], gaps: int, word_outline: WordOutline | None = None
) -> Document:
    view = binding.source.model_copy(
        update=dict(
            blocks=len(units),
            considered=sum(u.eligible and bool(u.text.strip()) for u in units),
            sections=sum(bool(u.level) and u.eligible for u in units),
            gaps=gaps,
        )
    )
    return Document(view, tuple(units), word_outline)


def _assemble(
    db: Session,
    binding: Binding,
    blob: bytes,
    native_data: bytes | None,
    *,
    with_markers: bool = False,
    with_notation: bool = False,
    with_tables: bool = False,
    with_discussion: bool = False,
) -> Document:
    src = binding.source
    blocks = _blocks(binding, blob)
    info = _root(db, binding)
    notation = {}
    layout = None
    numbering = {}
    markers: dict[str, ListMarker] = {}
    outlines: list[WordOutline] = []
    simple: set[str] = set()
    narrative: dict[str, str] = {}
    visible: dict[tuple[str, str], CellAddress] = {}
    if info and native_data is not None:
        if native_text(binding.profile):
            from citeweave.text_lines import verify_lines

            verify_lines(native_data, binding.profile, blocks, info)
        elif src.format == "DOCX":
            body = word_body(
                native_data,
                info["native_metadata"]["parsed_part_hashes"],
                markers=markers if with_markers else None,
                outlines=outlines if with_markers and settings().reading_proposal_headings_enabled else None,
            )
            if with_notation:
                from .research_notation import inline_views

                notation = inline_views(body, info, blocks, binding.profile["parser_revision"])
            numbering = paragraph_numbers(body)
            simple = simple_word_tables(body, narrative=narrative)
            if with_tables:
                layout = body
            del body
        elif src.format == "XLSX":
            visible = visible_cells(native_data, info)
    units = []
    current = None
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
        place, level, table, eligible, reset = _office(info, raw) if info else _plain(raw, pos)
        if key in notation:
            require(not (eligible or level or table) and reset)
            eligible, reset = True, False
        if pos in titles:
            level = 1
        cell = None
        prose_cell = None
        if info and table:
            loc = info["native_locators"][key]["native_locator"]
            if src.format == "XLSX":
                cell = visible.get((loc["part"], loc.get("cell", "")))
                eligible = eligible and cell is not None and loc["kind"] == "literal_cell_value"
            elif src.format == "DOCX":
                cell = word_cell(loc, simple)
                table_path = loc.get("table_path", "")
                if table_path in narrative and eligible and word_cell(loc, {table_path}):
                    prose_cell = (narrative[table_path], table_path, loc["row_index"], loc["column_index"])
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
                verbatim_only=native_text(binding.profile) and not eligible,
                prose_cell=prose_cell,
                notation=notation.get(key, ()),
                marker=markers.get(info["native_locators"][key]["native_locator"]["path"])
                if markers and eligible and not reset and not table
                else None,
            )
        )
    if info:
        require(set(info["canonical_blocks"]) == {u.block_id for u in units})
    doc = _document(binding, units, len(info.get("native_coverage", ())), outlines[0] if outlines else None)
    if (
        info
        and src.format == "DOCX"
        and src.kind == "UNCLASSIFIED"
        and any(h["native_locator"].get("segmented") for h in info["native_locators"].values())
    ):
        doc = replace(doc, runs=complete_runs(blocks, info["native_locators"]))
    if with_tables:
        from .research_tables import build_index

        if layout is None:
            raise HTTPException(409, "research_table_source_required")
        doc = replace(
            doc,
            table_index=build_index(
                layout, info["native_locators"], doc.with_paragraphs(), discussion=with_discussion
            ),
        )
    return doc


def _bound_word_layout(db: Session, binding: Binding, doc: Document):
    require(
        doc.source.source_sha256 == binding.source.source_sha256
        and doc.source.version_id == binding.source.version_id
    )
    info = _root(db, binding)
    if not info or binding.source.format != "DOCX" or not native_source(binding.profile):
        return None
    raw = LocalBlobStore(settings().blob_root).get(binding.source.source_sha256)
    body = word_body(raw, info["native_metadata"]["parsed_part_hashes"])
    return body, info["native_locators"]


def grouped_headers(db: Session, binding: Binding, doc: Document):
    from .grouped_tables import header_tables

    layout = _bound_word_layout(db, binding, doc)
    return header_tables(*layout, doc) if layout else ()


def study_tables(db: Session, binding: Binding, doc: Document, *, line_breaks: bool = False):
    from .study_tables import parse

    layout = _bound_word_layout(db, binding, doc)
    return parse(*layout, doc, line_breaks=line_breaks) if layout else ()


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
        if doc.runs:
            positions = {u.pos for u in selected}
            for start, pieces in doc.runs:
                members = set(range(start, start + len(pieces)))
                require(
                    not positions.intersection(members) or members <= positions, "reading_partial_paragraph"
                )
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
    # Saved ordinary turns may skip the full projection on reopen. Rebind
    # their displayed line numbers directly to the same original bytes.
    for b in bound:
        if native_text(b.profile):
            selected = {
                ref.ordinal: (ref, block)
                for ref, block in zip(refs, output, strict=True)
                if ref.version_id == b.source.version_id
            }
            if selected:
                _check_line_refs(b, selected)
    return tuple(output)


def _check_line_refs(b: Binding, selected: dict[int, tuple[Reference, Block]]) -> None:
    from citeweave.text_lines import PART, TextLimits, lines

    raw = LocalBlobStore(settings().blob_root).get(b.source.source_sha256)
    limits = TextLimits(**b.profile["text_limits"])
    pos = 0
    for line in lines(raw, b.source.format, limits):
        if pos in selected:
            ref, block = selected.pop(pos)
            require(
                line.role == "BODY"
                and ref.location == f"第 {line.number} 行"
                and block.block_id == PART[b.source.format] + ":" + line.path
                and block.text == line.text,
                "reading_reference_mismatch",
            )
        pos += (len(line.text) + limits.canonical_block_chars - 1) // limits.canonical_block_chars
        if not selected:
            return
    require(not selected, "reading_reference_mismatch")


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


def whole_paragraphs(doc: Document, view: ReadWindow) -> ReadWindow:
    """Display only complete proven runs in this window, never orphan tails."""
    visible = {b.ordinal for b in view.blocks}
    complete = []
    skipped = set()
    for pos, pieces in doc.runs:
        members = set(range(pos, pos + len(pieces)))
        if members <= visible:
            complete.append(
                OriginalParagraph(
                    first=pos, count=len(pieces), text_sha256=sha256("".join(pieces).encode()).hexdigest()
                )
            )
        else:
            skipped.update(visible.intersection(members))
    return view.model_copy(
        update={
            "blocks": tuple(b for b in view.blocks if b.ordinal not in skipped),
            "skipped": view.skipped + len(skipped),
            "paragraphs": tuple(complete),
        }
    )


def matches_unit(doc: Document, ref: Reference) -> bool:
    """Compare an authorized location with the exact immutable local unit."""
    if not 0 <= ref.ordinal < len(doc.units):
        return False
    u = doc.units[ref.ordinal]
    return (
        doc.source.version_id == ref.version_id
        and u.eligible
        and u.block_id == ref.block_id
        and u.location == ref.location
        and u.cell == ref.cell
        and sha256(u.text.encode()).hexdigest() == ref.text_sha256
    )


def window(doc: Document, ref: Reference, center: int | None, *, boxes: tuple[Box, ...] = ()) -> ReadWindow:
    require(matches_unit(doc, ref))
    u = doc.units[ref.ordinal]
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
            notation=x.notation,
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
