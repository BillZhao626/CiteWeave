"""Source-led research selections. No model, relevance rescoring or claim inference."""

import unicodedata
from uuid import UUID

from sqlalchemy.orm import Session

from citeweave.document_profiles import content_hash
from citeweave.settings import settings

from .contract import ReadResult, ReadSource, Reference
from .research_contract import EvidenceGroup, Original, ResearchMaterial
from .sources import Binding, Document, ProjectionCache, Unit, project, references, require, resolve

MAX_CELLS = 160


def _key(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _distinct_text(headings: list[Unit]) -> bool:
    names = {_key(u.text) for u in headings}
    return len(names) == len(headings) and all(len(x) <= 160 and any(c.isalpha() for c in x) for x in names)


def rectangle(doc: Document, frame: str) -> tuple[tuple[Unit | None, ...], ...]:
    """A literal matrix, including the common unlabelled top-left corner.

    Never pack nonempty cells left. Only a header plus two or more complete
    rows, with distinct row/column labels, can enter this projection.
    """
    points: dict[tuple[int, int], Unit] = {}
    for unit in doc.units:
        cell = unit.cell
        if cell is None or cell.frame != frame:
            continue
        key = cell.row, cell.column
        if not unit.eligible or not unit.text.strip() or key in points or len(points) >= MAX_CELLS:
            return ()
        points[key] = unit
    if not points:
        return ()
    height = max(row for row, _ in points)
    width = max(col for _, col in points)
    if not (3 <= height <= 40 and 3 <= width <= 12 and height * width <= MAX_CELLS):
        return ()
    expected = {(i, j) for i in range(1, height + 1) for j in range(1, width + 1)}
    if expected - points.keys() not in (set(), {(1, 1)}):
        return ()
    if not _distinct_text([points[1, i] for i in range(2, width + 1)]) or not _distinct_text(
        [points[i, 1] for i in range(2, height + 1)]
    ):
        return ()
    return tuple(tuple(points.get((row, col)) for col in range(1, width + 1)) for row in range(1, height + 1))


def _sheet(
    db: Session,
    source: ReadSource,
    b: Binding,
    cache: ProjectionCache,
    anchor: Reference,
    prefix: str,
    identity: tuple[str, ...],
) -> tuple[EvidenceGroup, tuple[Original, ...]] | None:
    if not anchor.cell or source.format not in {"DOCX", "XLSX"}:
        return None
    doc = project(db, b, cache).with_paragraphs()
    table = rectangle(doc, anchor.cell.frame)
    if not table:
        return None
    names = {
        (source.version_id, x.pos): f"T{prefix}-{x.pos + 1}" for row in table for x in row if x is not None
    }
    if (source.version_id, anchor.ordinal) not in names:
        return None
    refs = references(db, (doc,), names)
    original = next(r for r in refs if r.ordinal == anchor.ordinal)
    require(original.model_copy(update={"label": anchor.label}) == anchor, "research_table_changed")
    excerpts = resolve(db, (b,), refs)
    return (
        EvidenceGroup(
            key="sheet-" + anchor.label,
            title=f"原表 · {len(table) - 1} 行数据 · {len(table[0]) - 1} 列数值或说明",
            role="sheet",
            source=source,
            labels=tuple(r.label for r in refs),
            identity=identity,
            cells=tuple(
                tuple(names[source.version_id, x.pos] if x is not None else None for x in row)
                for row in table
            ),
        ),
        tuple(Original(ref=r, text=e.text) for r, e in zip(refs, excerpts, strict=True)),
    )


def selection_hash(
    reading_id: UUID, groups: tuple[EvidenceGroup, ...], originals: tuple[Original, ...]
) -> str:
    return content_hash(
        [
            str(reading_id),
            [g.model_dump(mode="json") for g in groups],
            [x.ref.model_dump(mode="json") for x in originals],
        ]
    )


def _package(result: ReadResult, groups: list[EvidenceGroup], texts: dict[str, Original]) -> ResearchMaterial:
    r = result.reading
    labels = dict.fromkeys(k for group in groups for k in group.labels + group.identity)
    originals = tuple(texts[k] for k in labels)
    digest = selection_hash(r.id, tuple(groups), originals)
    return ResearchMaterial(
        reading_id=r.id,
        kb_id=r.kb_id,
        question=r.request.question,
        title=r.title,
        groups=tuple(groups),
        originals=originals,
        evidence_digest=digest,
    )


def collect(
    db: Session,
    result: ReadResult,
    bound: tuple[Binding, ...],
    cache: ProjectionCache,
    slots: tuple[str, ...] | None = None,
) -> ResearchMaterial:
    """Offer complete groups from the reading. Identity lines travel with a selected group."""
    r = result.reading
    docs = {doc.source.version_id: doc.source for doc in r.documents}
    keys = {b.source.version_id: b for b in bound}
    require(tuple(docs) == r.effective_ids and set(docs) == set(keys), "research_scope_changed")
    texts = {
        ref.label: Original(ref=ref, text=e.text)
        for ref, e in zip(r.references, result.excerpts, strict=True)
        if ref.label == e.label
    }
    require(len(texts) == len(r.references), "research_excerpts_changed")
    groups: list[EvidenceGroup] = []
    identities: dict[UUID, tuple[str, ...]] = {}
    covered: set[str] = set()
    # These exact groups have their own fixed receipt. Do not let a
    # selection turn the matching amount or the user's question into an answer.
    proof = r.condition_passages
    if proof and (
        settings().reading_quantity_review_enabled
        or proof.method == "value-locations-v1"
        or (slots and any(k.startswith("condition-Q") for k in slots))
    ):
        for link, line in zip(proof.links(), result.condition_lines, strict=True):
            require(link.label not in texts and link.label == line.label, "research_excerpts_changed")
            texts[link.label] = Original(ref=link, text=line.text, notation=line.notation)
        for g in proof.groups:
            link = g.references[0]
            where = link.location
            if g.references[-1].location != where:
                where += " – " + g.references[-1].location
            groups.append(
                EvidenceGroup(
                    key="condition-" + link.label,
                    title=f"{where} · {proof.expression}",
                    role="passage",
                    source=docs[link.version_id],
                    labels=tuple(item.label for item in g.references),
                )
            )
    for doc in r.documents:
        v = doc.source.version_id
        identity = tuple(
            dict.fromkeys(label for p in doc.points if p.category == "identity" for label in p.labels)
        )
        identities[v] = identity
        if r.study_proof and r.request.study:
            # Keep each version's headings, context and measurements together.
            # Arithmetic is reproducible from the turn and is never a source.
            labels = r.study_proof.labels_for(r.request.study, v)
            groups.append(
                EvidenceGroup(
                    key="compare-" + labels[0],
                    title=r.title,
                    role="mention",
                    source=doc.source,
                    labels=labels,
                )
            )
            covered.update(labels)
        if r.revision_proof and doc.grid:
            # Keep the register and all of the selected component. An isolated
            # destination cell cannot establish a link, direction or status.
            group = EvidenceGroup(
                key="register-" + r.revision_proof.selected,
                title=r.title,
                role="register",
                source=doc.source,
                labels=doc.grid.labels(),
                cells=(doc.grid.headers, *doc.grid.rows),
            )
            groups.append(group)
            covered.update(group.labels)
        for i, point in enumerate(doc.points, 1):
            # Never convert a fragment, a model annotation, or an omitted citation into a source.
            labels = point.labels
            if not labels or any(k not in texts or texts[k].ref.version_id != v for k in labels):
                continue
            groups.append(
                EvidenceGroup(
                    key=f"point-{labels[0]}-{i}",
                    title=point.summary,
                    role=point.category,
                    labels=labels,
                    source=doc.source,
                    identity=tuple(k for k in identity if k not in labels),
                )
            )
            covered.update(labels)
    for claim in r.claims:
        labels = tuple(k for k in claim.labels if k in texts)
        if not labels or len(labels) != len(claim.labels) or set(labels) <= covered:
            continue
        v = texts[labels[0]].ref.version_id
        if all(texts[k].ref.version_id == v for k in labels):
            groups.append(
                EvidenceGroup(
                    key=f"claim-{labels[0]}-{len(groups)}",
                    title=claim.text,
                    role="mention",
                    labels=labels,
                    source=docs[v],
                    identity=tuple(k for k in identities[v] if k not in labels),
                )
            )
            covered.update(labels)
    for ref in r.references:
        if ref.label not in covered and "#representation[" not in ref.block_id:
            groups.append(
                EvidenceGroup(
                    key="ref-" + ref.label,
                    title=ref.location,
                    role="mention",
                    labels=(ref.label,),
                    source=docs[ref.version_id],
                    identity=identities[ref.version_id],
                )
            )
    # Open only frames that already have a physical anchor in this reading.
    anchors: dict[tuple[UUID, str], Reference] = {}
    for ref in r.references:
        if ref.cell and not (r.revision_proof or r.study_proof):
            anchors.setdefault((ref.version_id, ref.cell.frame), ref)
    for i, ((v, _), ref) in enumerate(list(anchors.items())[:4], 1):
        if slots is not None and "sheet-" + ref.label not in slots:
            continue
        sheet = _sheet(db, docs[v], keys[v], cache, ref, str(i), identities[v])
        if sheet:
            group, material = sheet
            groups.insert(0, group)
            texts.update({x.ref.label: x for x in material})
    if slots is not None:
        lookup = {g.key: g for g in groups}
        require(len(lookup) == len(groups) and all(k in lookup for k in slots), "research_selection_changed")
        groups = [lookup[k] for k in slots]
    for g in groups:
        require(
            all(texts[k].ref.version_id == g.source.version_id for k in g.labels + g.identity),
            "research_group_mixed",
        )
    return _package(result, groups, texts)
