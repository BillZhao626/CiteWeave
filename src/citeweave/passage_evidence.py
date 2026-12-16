"""Opt-in, single-version PDF selection. A source unit is never a semantic certificate."""

import json
import re
from hashlib import sha256

from citeweave.evidence_selection import union_chars
from citeweave.local_context_tokens import count
from citeweave.query_evidence import EvidencePack, PackSpan
from citeweave.source_metadata import prompt_source

REVISION = "query_passage_selection_v1"
# Each interval is local to an already admitted immutable seed Parent. The
# physical page and partition stay distinct even when lines wrap across them.
RADIUS = 14
READ_CAP = 192
STOP = frozenset(
    "the and are how does this these what when which can could into for from with that have should would there then will explain also between both after before about why may where supplied only example".split()
)
DEPENDENCY = re.compile(
    r"\b(?:if|unless|except|instead|otherwise|however|but|while|default|must|cannot|no|not|only|since|when|then|first|once|until|requires?)\b|\b\d+\.\d+|--[a-z]",
    re.I,
)


def words(value: str) -> set[str]:
    return {w for w in re.findall(r"[\w]+", value.casefold()) if len(w) > 2 and w not in STOP}


def segments(ids, atoms):
    """Bound a unit even for code, lists or missing punctuation."""
    run = []
    for eid in ids:
        value = atoms[eid].text.strip()
        if run and (value.startswith((".. ", "$ ", "# ", "* ", "- ", "|")) or len(run) >= 7):
            yield run
            run = []
        run.append(eid)
        if value.endswith((".", "!", "?", "。")) or value.startswith(("$ ", "|")):
            yield run
            run = []
    if run:
        yield run


def position(atom):
    return min((b["page_index"], b["top"], b["left"]) for b in atom.evidence["boxes"])


def candidates(query, sequences, atoms, pins, ranks, profile):
    wanted = words(query)
    covered = words(" ".join(atoms[e].text for e in pins))
    pending = []
    for ids in sequences:
        centers = [i for i, e in enumerate(ids) if e in pins]
        for group in segments(ids, atoms):
            if set(group) <= pins:
                continue
            combined = " ".join(atoms[e].text for e in group)
            terms = words(combined)
            affinity = terms & wanted
            dist, rank = min(
                ((abs(ids.index(e) - i), ranks[ids[i]]) for i in centers for e in group), default=(9, 6)
            )
            closes = bool(pins.intersection(group))
            linked = bool(DEPENDENCY.search(combined)) and dist <= 6
            if not closes and not affinity and not (profile == "coverage-v1" and linked and dist <= 2):
                continue
            # Both controls share the same anchors, materialization and caps.
            # The control values query match; the treatment rewards new terms
            # and nearby qualifications even if their words are redundant.
            base = 9 * int(closes) + 5 * len(affinity) - dist - rank / 4
            if profile == "coverage-v1":
                base += 5 * int(linked) + 12 * int(bool(affinity) and not centers)
                if affinity and DEPENDENCY.search(combined):
                    base += 6
                base -= max(0, len(group) - 3)
            pending.append((group, affinity, base))
    while pending:

        def score(item):
            group, match, base = item
            bonus = 16 * len(match - covered) if profile == "coverage-v1" else 0
            return base + bonus, -len(group)

        best = max(pending, key=score)
        pending.remove(best)
        if score(best)[0] < 5:
            break
        if (yield best[0]):
            covered.update(best[1])


def build(repo, children, seeds, query, coverage, profile, tokenizer_path):
    if (
        not query
        or profile not in {"coverage-v1", "relevance-v1", "all-seeds-v3"}
        or len(repo.snapshot.bindings) != 1
        or not 1 <= len(seeds) <= (4 if repo.snapshot.evidence_mode == "single" else 6)
        or len(set(seeds)) != len(seeds)
        or not tokenizer_path
    ):
        return None
    binding = repo.snapshot.bindings[0]
    # Reserve room for conditions where the serialized six/four seeds alone
    # occupy most of the envelope. Hold both leading hits and one additional parent.
    if profile != "all-seeds-v3" and sum(len(children[k]["span_ids"]) for k in seeds) > 30:
        keep = []
        used = set()
        for k in seeds:
            parent_id = str(children[k]["parent"].id)
            if len(keep) < 2 or (len(used) < 2 and parent_id not in used):
                keep.append(k)
                used.add(parent_id)
        seeds = keep
    by_parent = {}
    owners = {}
    ranks = {}
    spans = {}
    for rank, key in enumerate(seeds, 1):
        child = children[key]
        parent = child["parent"]
        if parent.kind not in {"page", "partition"} or parent.confidence != "FALLBACK_PAGE":
            return None
        ids = list(parent.content_ids)
        if not ids or len(set(ids)) != len(ids) or not set(child["span_ids"]) <= set(ids):
            return None
        for eid in child["span_ids"]:
            owners.setdefault(eid, key)
            ranks.setdefault(eid, rank)
            i = ids.index(eid)
            window = by_parent.setdefault(str(parent.id), set())
            window.update(ids[max(0, i - RADIUS) : i + RADIUS + 1])
            # Also inspect both edge fragments of an already anchored page.
            # A join must earn its own relevance; no missing page is inferred.
            window.update(ids[:3])
            window.update(ids[-3:])
            if len(ids) <= 32:
                window.update(ids)
        spans[str(parent.id)] = ids
    if sum(map(len, by_parent.values())) > READ_CAP:
        return None
    atoms = repo.atoms(set().union(*by_parent.values()))
    if any(
        str(a.version_id) != binding.version_id
        or a.evidence.get("locator_kind") != "pdf_bbox"
        or not a.evidence.get("boxes")
        for a in atoms.values()
    ):
        return None
    pins = set(owners)
    sequences = []
    for pid, wanted in by_parent.items():
        source = spans[pid]
        current = []
        for i, e in enumerate(source):
            if e not in wanted:
                if current:
                    sequences.append(current)
                    current = []
                continue
            current.append(e)
            if e not in pins:
                anchor = min(
                    (p for p in pins if p in source), key=lambda p: (abs(source.index(p) - i), ranks[p], p)
                )
                owners[e] = owners[anchor]
        if current:
            sequences.append(current)
    if any(len({position(atoms[e])[0] for e in ids}) != 1 for ids in sequences):
        return None
    if len(owners) != sum(map(len, sequences)):
        return None
    order = sorted(owners, key=lambda e: (position(atoms[e]), e))

    def ordered(subset):
        return [e for e in order if e in subset]

    def encode(subset):
        value = dict(
            sources=[prompt_source(binding, "S1")],
            source_gaps=coverage.missing,
            evidence=[
                dict(label=f"E{i + 1}", source="S1", text=atoms[e].text)
                for i, e in enumerate(ordered(subset))
            ],
        )
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def tokens(value):
        return count([value], tokenizer_path)[0]["bge"]

    seed_chars = union_chars(atoms[e] for e in pins)
    seed_tokens = tokens("\n".join(atoms[e].text for e in ordered(pins)))
    if (
        len(pins) > 64
        or seed_chars > 3200
        or seed_tokens > 1024
        or sum(len(atoms[e].text) for e in pins) != seed_chars
    ):
        return None
    chosen = set(pins)
    proposals = candidates(query, sequences, atoms, pins, ranks, profile)
    accepted = None
    groups = []
    for _ in range(32):
        try:
            group = proposals.send(accepted)
        except StopIteration:
            break
        offered = chosen.union(group)
        chars = sum(len(atoms[e].text) for e in offered)
        payload = encode(offered)
        accepted = (
            len(offered) <= 96
            and chars - seed_chars <= 3200
            and len(payload) <= 6400
            and union_chars(atoms[e] for e in offered) == chars
            and tokens(payload) <= 2048
        )
        if accepted:
            chosen = offered
            groups.append(group)
    if chosen == pins:
        return None
    encoded = encode(chosen)
    total = union_chars(atoms[e] for e in chosen)
    rows = [
        PackSpan(
            label=f"E{i + 1}",
            evidence_id=e,
            document_id=binding.document_id,
            version_id=binding.version_id,
            parent_id=str(children[owners[e]]["parent"].id),
            seed_child_id=owners[e],
            origin="seed" if e in pins else "sibling",
            cross_page=False,
            budget_before=0 if e in pins else seed_chars,
            budget_after=seed_chars if e in pins else total,
        )
        for i, e in enumerate(ordered(chosen))
    ]
    audit = dict(
        reason=REVISION,
        profile=profile,
        query_sha256=sha256(query.encode()).hexdigest(),
        seed_ids=ordered(pins),
        additional_units=groups,
        source_atoms_read=len(atoms),
    )
    pack = EvidencePack(
        evidence_mode=repo.snapshot.evidence_mode,
        spans=rows,
        seed_child_ids=seeds,
        source_coverage=coverage,
        seed_chars=seed_chars,
        seed_tokens=seed_tokens,
        seed_spans=len(pins),
        added_chars=total - seed_chars,
        serialized_chars=len(encoded),
        serialized_tokens=tokens(encoded),
        prompt_json=encoded,
        decisions=[audit],
    )
    return [atoms[e] for e in ordered(chosen)], pack


def verify(repo, children, pack, query, config):
    decisions = [d for d in pack.decisions if d.get("reason") == REVISION]
    if not decisions:
        return
    if len(decisions) != 1 or config.structural_passage_selection == "off":
        raise ValueError("passage_not_enabled")
    rebuilt = build(
        repo,
        children,
        pack.seed_child_ids,
        query,
        pack.source_coverage,
        config.structural_passage_selection,
        config.structural_context_tokenizer_path,
    )
    if rebuilt is None or rebuilt[1] != pack.model_copy(update={"decisions": decisions}):
        raise ValueError("passage_identity_conflict")
