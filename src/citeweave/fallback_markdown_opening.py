"""Append a proven literal Markdown subsection opening from an adjacent fallback page."""

import json
import re
from hashlib import sha256

from citeweave.evidence_selection import union_chars
from citeweave.query_evidence import PackSpan

REVISION = "fallback-markdown-page-opening-v1"
_HEADING = re.compile(r"(#{2,6})[ \t]+([\w][\w -]{0,79})")
_LINE = re.compile(r"page-(\d+)-line-(\d+)-part-0")
_OPTION = re.compile(r"`--([a-zA-Z0-9][a-zA-Z0-9-]*)(?: [^`\r\n]+)?`")


def _positions(ids, atoms):
    locations = [_LINE.fullmatch(atoms[e].evidence["block_id"]) for e in ids]
    if not all(locations):
        return []
    return [tuple(map(int, position.groups())) for position in locations]


def _opening(before, after, atoms, prefix):
    pa, pb = before["parent"], after["parent"]
    ra, rb = before["row"], after["row"]
    if (
        pa.kind != "page"
        or pb.kind != "page"
        or pa.confidence != "FALLBACK_PAGE"
        or pb.confidence != "FALLBACK_PAGE"
        or pa.id == pb.id
        or pa.parent_node_id is None
        or pa.parent_node_id != pb.parent_node_id
        or ra.version_id != rb.version_id
        or ra.artifact_id != rb.artifact_id
    ):
        return []
    tail = pa.content_ids[-8:]
    heading = next(
        (
            (i, match)
            for i in reversed(range(len(tail)))
            if tail[i] in atoms and (match := _HEADING.fullmatch(atoms[tail[i]].text.strip()))
        ),
        None,
    )
    ids = pb.content_ids[:2]
    if not heading or len(ids) != 2 or any(e not in atoms for e in ids):
        return []
    i, title = heading
    origin = tail[i:]
    if len(origin) < 2 or not set(origin) <= set(before["span_ids"]) & prefix or ids[1] in prefix:
        return []
    left, right = _positions(origin, atoms), _positions(ids, atoms)
    if (
        not left
        or not right
        or (
            any(p != left[0][0] for p, _ in left)
            or right[0][0] != left[0][0] + 1
            or right[1] != (right[0][0], right[0][1] + 1)
            or any(b[1] != a[1] + 1 for a, b in zip(left, left[1:]))
        )
    ):
        return []
    child = _HEADING.fullmatch(atoms[ids[0]].text.strip())
    prose = atoms[ids[1]].text.strip()
    options = _OPTION.findall(prose)
    if (
        not child
        or len(child[1]) != len(title[1]) + 1
        or not re.fullmatch(r"[A-Za-z0-9]+", child[2])
        or not 1 <= len(options) <= 2
        or len(prose) > 240
        or not re.match(r"[A-Z]", prose)
        or prose[-1] not in ".!:?"
    ):
        return []
    term = child[2].casefold()
    summary = " ".join(atoms[e].text for e in origin[1:]).casefold()
    if not re.search(rf"\b{re.escape(term)}\b", summary) or not any(
        term in option.casefold().split("-") for option in options
    ):
        return []
    return ids


def _offer(seeds, children, atoms, prefix):
    first, *other = seeds
    for identity in other:
        ids = _opening(children[first], children[identity], atoms, prefix)
        if ids:
            return identity, ids
    return None


def append_markdown_opening(pack, chunks, children, atoms, tokenizer):
    if pack.evidence_mode != "single" or pack.degraded or len(pack.seed_child_ids) < 2:
        return pack, chunks
    prefix = {s.evidence_id for s in pack.spans}
    offer = _offer(pack.seed_child_ids, children, atoms, prefix)
    if not offer:
        return pack, chunks
    anchor, ids = offer
    child = children[anchor]
    base = json.loads(pack.prompt_json)
    if len(base["sources"]) != 1 or "source_parts" in base:
        return pack, chunks
    b = child["binding"]
    incoming = [e for e in ids if e not in prefix]
    candidate = [*chunks, *(atoms[e] for e in incoming)]
    before, after = union_chars(chunks), union_chars(candidate)
    if len(candidate) > 96 or after - pack.seed_chars > min(pack.seed_chars, 3200):
        return pack, chunks
    spans = list(pack.spans)
    for eid in incoming:
        label = f"E{len(spans) + 1}"
        base["evidence"].append(dict(label=label, source="S1", text=atoms[eid].text))
        spans.append(
            PackSpan(
                label=label,
                evidence_id=eid,
                document_id=b.document_id,
                version_id=b.version_id,
                parent_id=str(child["parent"].id),
                seed_child_id=anchor,
                origin="sibling",
                cross_page=False,
                budget_before=before,
                budget_after=after,
            )
        )
    encoded = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > 6400:
        return pack, chunks
    count = tokenizer.count([encoded])[0]["bge"]
    if count > 2048:
        return pack, chunks
    receipt = dict(
        reason=REVISION,
        base_count=len(pack.spans),
        base_prompt_sha256=sha256(pack.prompt_json.encode("utf8")).hexdigest(),
        anchor_child_id=anchor,
        evidence_ids=ids,
    )
    return pack.model_copy(
        update=dict(
            spans=spans,
            added_chars=after - pack.seed_chars,
            serialized_chars=len(encoded),
            serialized_tokens=count,
            prompt_json=encoded,
            decisions=[*pack.decisions, receipt],
        )
    ), candidate


def markdown_opening_receipt(pack):
    receipts = [d for d in pack.decisions if d.get("reason") == REVISION]
    if not receipts:
        return None
    (receipt,) = receipts
    n = receipt["base_count"]
    ids = receipt["evidence_ids"]
    anchor = receipt["anchor_child_id"]
    if (
        set(receipt) != {"reason", "base_count", "base_prompt_sha256", "anchor_child_id", "evidence_ids"}
        or pack.evidence_mode != "single"
        or type(n) is not int
        or not 0 < n < len(pack.spans)
        or pack.decisions[-1] != receipt
        or anchor not in pack.seed_child_ids[1:]
        or not isinstance(ids, list)
        or len(ids) != 2
        or len(set(ids)) != 2
    ):
        raise ValueError("markdown_opening_shape")
    prefix = {s.evidence_id for s in pack.spans[:n]}
    if (
        ids[-1] in prefix
        or [s.evidence_id for s in pack.spans[n:]] != [eid for eid in ids if eid not in prefix]
        or any(s.seed_child_id != anchor or s.origin != "sibling" or s.cross_page for s in pack.spans[n:])
    ):
        raise ValueError("markdown_opening_suffix")
    value = json.loads(pack.prompt_json)
    value["evidence"] = value["evidence"][:n]
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if sha256(encoded.encode("utf8")).hexdigest() != receipt["base_prompt_sha256"]:
        raise ValueError("markdown_opening_prefix")
    return receipt


def verify_markdown_opening(repository, pack, children, receipt):
    # Only the accepted anchors' immutable page boundary ranges are reread.
    ids = set(children[pack.seed_child_ids[0]]["parent"].content_ids[-8:])
    ids.update(e for i in pack.seed_child_ids[1:] for e in children[i]["parent"].content_ids[:2])
    atoms = repository.atoms(ids)
    before = pack.spans[: receipt["base_count"]]
    if _offer(pack.seed_child_ids, children, atoms, {s.evidence_id for s in before}) != (
        receipt["anchor_child_id"],
        receipt["evidence_ids"],
    ):
        raise ValueError("markdown_opening_source_identity")
