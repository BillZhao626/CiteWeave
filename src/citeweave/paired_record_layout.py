"""Bounded evidence completion for the same literal record in two PDF versions."""

import json
import re
from collections import defaultdict

from citeweave.evidence import digest
from citeweave.evidence_selection import merge_atoms, union_chars
from citeweave.query_evidence import PackSpan

REVISION = "paired-record-layout-v1"
TOKEN_LIMIT = 2560
_OPEN = re.compile(r'^(?P<indent>[ \t]*)\{\s*name:\s*"(?P<name>[A-Za-z_][A-Za-z0-9_.-]*)"\s*,?\s*$')
_FIELD = re.compile(r'^\s*\{\s*(?P<key>[A-Za-z_]\w*):\s*"[^"\r\n]{1,32}"\s*,?\s*$')
_NAME = re.compile(r'^\s*name:\s*"([A-Za-z_][A-Za-z0-9_.-]*)"\s*,?\s*$')


def _location(atom):
    boxes = atom.evidence["boxes"]
    return boxes[0]["page_index"], min(b["top"] for b in boxes), min(b["left"] for b in boxes)


def _open(atom, question):
    if match := _OPEN.fullmatch(atom.text):
        name = match["name"]
        if re.search(rf"(?<![A-Za-z0-9_.-]){re.escape(name)}(?![A-Za-z0-9_.-])", question, re.I):
            return match
    return None


def _record(question, rows):
    """Use original scope and closing delimiter before offering complete field pairs."""
    headers = [(n, row, m) for n, row in enumerate(rows) if (m := _open(row, question))]
    if len(headers) != 1:
        return None
    start, header, match = headers[0]
    stop = re.compile(rf"^{re.escape(match['indent'])}\}}\s*,?\s*$")
    close = next(
        (n for n in range(start + 1, min(start + 96, len(rows))) if stop.fullmatch(rows[n].text)), None
    )
    if close is None or _location(rows[close])[0] - _location(header)[0] > 1:
        return None
    fields, seen = [], set()
    left = _location(header)[2]
    body = [row for row in rows[start + 1 : close] if _location(row)[2] >= left - 0.005]
    for first, following in zip(body, body[1:]):
        prop = _FIELD.fullmatch(first.text)
        field = _NAME.fullmatch(following.text)
        if not prop or prop["key"] == "name":
            continue
        if not field:
            return None
        a, y, x = _location(first)
        b, after, right = _location(following)
        if a != b or not 0 < after - y <= 0.03 or not 0 <= right - x <= 0.04:
            return None
        if field[1] in seen:
            return None
        seen.add(field[1])
        fields.append(dict(name=field[1], key=prop["key"], evidence_ids=[str(first.id), str(following.id)]))
    if not 2 <= len(fields) <= 12 or len({f["key"] for f in fields}) != 1:
        return None
    return dict(name=match["name"], header=str(header.id), footer=str(rows[close].id), fields=fields)


def _read_records(question, repository, anchors):
    children = repository.children({a for members in anchors.values() for a in members})
    members = {
        version: {e for anchor in ids for e in children[anchor]["parent"].content_ids}
        for version, ids in anchors.items()
    }
    ids = set().union(*members.values())
    if len(ids) > 800:
        return None
    atoms = repository.atoms(ids)
    layouts = {}
    for version, ids in members.items():
        if any(str(atoms[e].version_id) != version or not atoms[e].evidence["boxes"] for e in ids):
            return None
        rows = sorted((atoms[e] for e in ids), key=_location)
        if any(
            rows[i].id != rows[i + 1].id and _location(rows[i]) == _location(rows[i + 1])
            for i in range(len(rows) - 1)
        ):
            return None
        record = _record(question, rows)
        if record is None:
            return None
        layouts[version] = record
    left, right = layouts.values()
    if left["name"] != right["name"] or {(f["name"], f["key"]) for f in left["fields"]} != {
        (f["name"], f["key"]) for f in right["fields"]
    }:
        return None
    return layouts, atoms


def _ordered_layout_ids(layouts, versions):
    return [
        e
        for v in versions
        for e in [layouts[v]["header"], *(e for f in layouts[v]["fields"] for e in f["evidence_ids"])]
    ]


def append_paired_record_layout(pack, chunks, question, repository, ordered, children, atoms, tokenizer):
    value = json.loads(pack.prompt_json)
    sources = value["sources"]
    if (
        pack.degraded
        or len(repository.snapshot.bindings) != 2
        or len(sources) != 2
        or "source_parts" in value
    ):
        return pack, chunks
    if any(
        d.get("reason") in {"physical-labelled-branch-v1", "fallback-markdown-page-opening-v1"}
        for d in pack.decisions
    ):
        return pack, chunks
    versions = [s["version"] for s in sources]
    headers = defaultdict(list)
    for a in atoms.values():
        if a.evidence["boxes"] and _open(a, question):
            headers[str(a.version_id)].append(a)
    if set(headers) != set(versions) or any(len(items) != 1 for items in headers.values()):
        return pack, chunks
    anchors = {v: [] for v in versions}
    pages = {}
    ranked = {}
    for identity in ordered:
        child = children[identity]
        version = str(child["row"].version_id)
        parent = child["parent"]
        if parent.kind != "page" or parent.confidence != "FALLBACK_PAGE":
            continue
        seed = atoms[child["span_ids"][0]]
        if not seed.evidence["boxes"]:
            continue
        page = _location(seed)[0]
        start = _location(headers[version][0])[0]
        if page not in (start, start + 1):
            continue
        key = (version, page)
        if key not in pages:
            pages[key] = str(parent.id)
            anchors[version].append(identity)
        if pages[key] != str(parent.id):
            return pack, chunks
        for eid in child["span_ids"]:
            ranked.setdefault(eid, identity)
    if any(not ids for ids in anchors.values()):
        return pack, chunks
    source = _read_records(question, repository, anchors)
    if not source:
        return pack, chunks
    layouts, layout_atoms = source
    base_ids = [s.evidence_id for s in pack.spans]
    existing = set(base_ids)
    ids = [eid for eid in _ordered_layout_ids(layouts, versions) if eid not in existing]
    if not 1 <= len(ids) <= 20 or not set(ids) <= ranked.keys() or len(existing) + len(ids) > 96:
        return pack, chunks
    contents = {**{str(atom.id): atom for atom in chunks}, **layout_atoms}
    try:
        merged, _ = merge_atoms(base_ids, ids, contents)
    except ValueError:
        return pack, chunks
    if merged != [*base_ids, *ids]:
        return pack, chunks
    by_version = {s["version"]: s["source"] for s in sources}
    additions = []
    before = union_chars(chunks)
    after = union_chars(contents[e] for e in merged)
    for eid in ids:
        anchor = ranked[eid]
        child = children[anchor]
        label = f"E{len(value['evidence']) + 1}"
        version = str(contents[eid].version_id)
        value["evidence"].append(dict(label=label, source=by_version[version], text=contents[eid].text))
        additions.append(
            PackSpan(
                label=label,
                evidence_id=eid,
                document_id=child["binding"].document_id,
                version_id=version,
                parent_id=str(child["parent"].id),
                seed_child_id=anchor,
                origin="sibling",
                cross_page=False,
                budget_before=before,
                budget_after=after,
            )
        )
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > 6400 or after - pack.seed_chars > min(pack.seed_chars, 3200):
        return pack, chunks
    tokens = tokenizer.count([encoded])[0]["bge"]
    if tokens > TOKEN_LIMIT:
        return pack, chunks
    seed_child_ids = list(dict.fromkeys([*pack.seed_child_ids, *(s.seed_child_id for s in additions)]))
    if len(seed_child_ids) > 12 or len(pack.seed_child_ids) > 6:
        return pack, chunks
    receipt = dict(
        reason=REVISION,
        anchors=anchors,
        layouts=layouts,
        base_count=len(base_ids),
        base_prompt_sha256=digest(pack.prompt_json),
        base_tokens=pack.serialized_tokens,
        base_seed_child_ids=list(pack.seed_child_ids),
    )
    candidate = pack.model_copy(
        update=dict(
            spans=[*pack.spans, *additions],
            seed_child_ids=seed_child_ids,
            added_chars=after - pack.seed_chars,
            serialized_chars=len(encoded),
            serialized_tokens=tokens,
            prompt_json=encoded,
            decisions=[*pack.decisions, receipt],
        )
    )
    return candidate, [*chunks, *(contents[e] for e in ids)]


def layout_receipt(pack, snapshot):
    found = [d for d in pack.decisions if d.get("reason") == REVISION]
    if not found:
        return None
    (receipt,) = found
    value = json.loads(pack.prompt_json)
    versions = [s["version"] for s in value["sources"]]
    n, anchors, layouts = receipt["base_count"], receipt["anchors"], receipt["layouts"]
    base_anchors = receipt["base_seed_child_ids"]
    if (
        receipt != pack.decisions[-1]
        or len(versions) != 2
        or len(snapshot.bindings) != 2
        or set(versions) != set(anchors)
        or set(versions) != set(layouts)
        or any(not isinstance(v, list) or not 1 <= len(v) <= 2 for v in anchors.values())
        or type(n) is not int
        or not 1 <= len(pack.spans) - n <= 20
        or n < 1
        or type(receipt["base_tokens"]) is not int
        or not 0 < receipt["base_tokens"] <= 2048
        or not isinstance(base_anchors, list)
        or not 1 <= len(base_anchors) <= 6
        or any(not isinstance(anchor, str) for anchor in base_anchors)
        or len(base_anchors) != len(set(base_anchors))
        or len(pack.seed_child_ids) > 12
        or pack.seed_child_ids
        != list(dict.fromkeys([*base_anchors, *(s.seed_child_id for s in pack.spans[n:])]))
        or any(s.seed_child_id not in base_anchors for s in pack.spans[:n])
    ):
        raise ValueError("paired_record_layout_receipt")
    base = {s.evidence_id for s in pack.spans[:n]}
    expected = [e for e in _ordered_layout_ids(layouts, versions) if e not in base]
    if expected != [s.evidence_id for s in pack.spans[n:]] or any(
        s.origin != "sibling" or s.cross_page for s in pack.spans[n:]
    ):
        raise ValueError("paired_record_layout_suffix")
    value["evidence"] = value["evidence"][:n]
    if digest(json.dumps(value, ensure_ascii=False, separators=(",", ":"))) != receipt["base_prompt_sha256"]:
        raise ValueError("paired_record_layout_prefix")
    return receipt


def verify_layout(question, repository, pack, receipt, children):
    source = _read_records(question, repository, receipt["anchors"])
    if source is None or source[0] != receipt["layouts"]:
        raise ValueError("paired_record_layout_original_proof")
    if any(
        s.evidence_id not in children[s.seed_child_id]["span_ids"]
        for s in pack.spans[receipt["base_count"] :]
    ):
        raise ValueError("paired_record_layout_original_member")
