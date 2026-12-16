"""Append physically consecutive qualifications without displacing any existing evidence.

Only a single published PDF and its admitted BGE order are eligible. No answer,
prior citation use, corpus rules, generation or second retrieval is consulted.
"""

import json
import re
from hashlib import sha256
from types import SimpleNamespace

from citeweave import named_entries, passage_units
from citeweave.context_tokens import ContextTokenizer
from citeweave.evidence_selection import select_evidence, union_chars
from citeweave.local_context_tokens import count
from citeweave.passage_evidence import DEPENDENCY, READ_CAP, words
from citeweave.query_evidence import PackSpan
from citeweave.source_corridors import EXTRA_CHARACTERS, physical

REVISION = "retained_passages_v3"
CONDITIONS = "retain-conditions-v4"
UNITS = "retain-units-v4"
EXAMPLES = "retain-examples-v4"
EDGES = "retain-edges-v4"
LINKS = "retain-links-v4"
LOOKUPS = "retain-lookups-v4"
REFERENCES = "retain-references-v4"
RELATED = "retain-related-v4"
OPERANDS = "retain-operands-v4"
FACETS = "retain-facets-v4"
BLOCKS = "retain-rule-blocks-v4"
RECORDS = "retain-open-records-v4"
LINKED_EXAMPLES = "retain-linked-examples-v4"
SECTION_COMMAND = "retain-section-command-v4"
INTERIOR = "retain-interior-condition-v4"
PROFILES = {
    named_entries.PROFILE,
    named_entries.RANKED,
    "retain-v3",
    "retain-local-v3",
    passage_units.PROFILE,
    CONDITIONS,
    UNITS,
    EXAMPLES,
    EDGES,
    LINKS,
    LOOKUPS,
    REFERENCES,
    RELATED,
    OPERANDS,
    FACETS,
    BLOCKS,
    RECORDS,
    LINKED_EXAMPLES,
    SECTION_COMMAND,
    INTERIOR,
}
DEPTH = 12
WINDOW = 6
MAX_ADDED = 3
END = re.compile(r"""[.!?。！？][\x60'")\]}]*\s*$""")
START = re.compile(r"^(?:[A-Z]|[一-鿿]|[-*] |[:\x60])")
BREAK = re.compile(r"(?:[?;？！；]|\b(?:and|but|while|whereas|versus|or)\b)", re.I)


def clauses(query):
    return [part for text in BREAK.split(query) if (part := words(text))]


def source_regions(children, ranked, seeds, local):
    """Reserve all seed pages before considering additional in-pool children."""
    regions = {}
    for key in dict.fromkeys([*seeds, *ranked[:DEPTH]]):
        child = children[key]
        node = child["parent"]
        pid = str(node.id)
        if local and key not in seeds and pid not in regions:
            continue
        if node.confidence != "FALLBACK_PAGE" or node.kind not in {"page", "partition"}:
            return {}
        ids = list(node.content_ids)
        if (
            not ids
            or len(set(ids)) != len(ids)
            or not child["span_ids"]
            or not set(child["span_ids"]) <= set(ids)
        ):
            return {}
        region = regions.setdefault(pid, dict(owner=key, ids=ids, selected=set(), rank={}))
        if region["ids"] != ids:
            return {}
        for eid in child["span_ids"]:
            i = ids.index(eid)
            region["selected"].update(ids[max(0, i - WINDOW) : i + WINDOW + 1])
            region["rank"][eid] = min(region["rank"].get(eid, 61), ranked.index(key) + 1)
    return regions


def sentences(region, atoms):
    """Do not bridge a gap, heading, open boundary or multi-page partition."""
    ids = region["ids"]
    consumed = -1
    for start, eid in enumerate(ids):
        if start <= consumed:
            continue
        if eid not in region["selected"]:
            continue
        text = atoms[eid].text.strip()
        if not START.match(text) or text.startswith((".. ", "#", "|", "\x60\x60\x60")):
            continue
        if start and ids[start - 1] in region["selected"]:
            prior = atoms[ids[start - 1]].text.strip()
            if not END.search(prior) and prior.endswith((",", "，", ":", "：")):
                continue
        for stop in range(start, min(start + 7, len(ids))):
            here = ids[stop]
            if here not in region["selected"]:
                break
            line = atoms[here].text.strip()
            if (
                line.startswith((".. ", "#", "|", "===", "---", "~~~", "***", "\x60\x60\x60"))
                or (stop > start and line.startswith(("* ", "- ")))
                or re.match(r"^[^\s:]{1,18}:\s+\d", line)
            ):
                break
            if END.search(line) and not re.search(r"(?:[A-Za-z]\.){2,}$", line):
                consumed = stop
                yield ids[start : stop + 1]
                break


def temporal_predicates(query):
    # A timing question can repeat every topic word in a heading, while
    # the actual time or phase occurs only in a following conditional.
    parts = re.split(r"[;?]|\b(?:and|or|but)\b", query, flags=re.I)
    return [timing_words(part) for part in parts if re.match(r"^\s*,?\s*when\b", part, re.I)]


def timing_words(text):
    return {re.sub(r"(?:ed|es|ing)$", "", word) for word in words(text) if len(word) > 3}


def answers_when(predicates, rule):
    if not predicates or not re.match(r"^(?:if|once|unless|when|while)\b", rule, re.I):
        return False
    event = re.split(r"\b(?:before|after|during|until|upon|while)\b", rule, maxsplit=1, flags=re.I)
    if len(event) != 2 or not event[1].strip():
        return False
    terms = timing_words(event[0])
    return any(terms & p for p in predicates)


def page_literal(regions, atoms, prior, query):
    # Only join already loaded source rows. Continuations must be unambiguous
    # at a physical page boundary, not merely nearby in the ranking.
    for pid, region in regions.items():
        ids = region["ids"]
        head = ids[0]
        if head not in region["selected"] or head in prior:
            continue
        first = atoms[head]
        literal = re.match(r"^`{2}([^`\s]+)`{2}\s+[a-z]", first.text.strip())
        if not literal or not END.search(first.text) or literal[1] not in re.findall(r"[\w.-]+", query):
            continue
        preceding = []
        for src in regions.values():
            key = src["ids"][-1]
            if key not in prior or key not in src["selected"]:
                continue
            prev = atoms[key]
            if (
                prev.version_id == first.version_id
                and passage_units.page(prev) + 1 == passage_units.page(first)
                and re.search(r"\b[a-z]+$", prev.text.rstrip())
                and prev.evidence["boxes"][-1]["top"] > first.evidence["boxes"][0]["top"]
            ):
                preceding.append(key)
        if len(preceding) == 1:
            yield dict(
                parent=pid,
                anchor=region["owner"],
                ids=[preceding[0], head],
                new_terms=0,
                justify=True,
                clauses=[],
                score=100,
                rank=region.get("owner_rank"),
                outcome="pending",
                unit="physical_literal_continuation",
            )


def proposals(regions, atoms, previous, query, *, structured=False, conditions=False):
    if conditions:
        yield from page_literal(regions, atoms, previous, query)
    timings = temporal_predicates(query) if conditions else []
    facets = clauses(query)
    query_terms = words(query)
    known = words(" ".join(atoms[e].text for e in previous))
    for pid, r in regions.items():
        if structured:
            for kind, group in passage_units.units(r, atoms, previous, query):
                yield dict(
                    unit=kind,
                    new_terms=0,
                    justify=True,
                    parent=pid,
                    anchor=r["owner"],
                    ids=group,
                    clauses=[
                        n for n, t in enumerate(facets) if t & words(" ".join(atoms[e].text for e in group))
                    ],
                    score=100,
                    rank=r.get("owner_rank"),
                    outcome="pending",
                )
        if r.get("code_only"):
            continue
        for group in sentences(r, atoms):
            if set(group) <= previous:
                continue
            combined = " ".join(atoms[e].text.strip() for e in group)
            matched = words(combined) & query_terms
            hits = [r["rank"][e] for e in group if e in r["rank"]]
            closing = bool(previous.intersection(group))
            nearby = any(
                e in previous
                for e in r["ids"][max(0, r["ids"].index(group[0]) - 1) : r["ids"].index(group[-1]) + 2]
            )
            linked = bool(DEPENDENCY.search(combined))
            novel = matched - known
            aligned = [n for n, terms in enumerate(facets) if matched & terms]
            # Require a link to a ranked area. A raw keyword far from a hit
            # or a partial copy of the same text is not a useful addition.
            if not (closing or nearby or hits):
                continue
            # Disambiguate shared vocabulary from a missing independent clause.
            # Extend a dangling conditional, a local negative rule, or an
            # unseen exception. New lexical matches by themselves do not suffice.
            contrast = bool(
                re.search(r"\b(?:if|unless|except|instead|cannot|no|never|must|requires?)\b", combined, re.I)
            )
            anchored_tail = (
                closing
                and group[0] in previous
                and group[-1] not in previous
                and len(set(group) - previous) <= 2
                and not combined.startswith(("* ", "- "))
                and (
                    len(matched) >= 2
                    or (
                        len(set(group) - previous) == 1
                        and linked
                        and atoms[group[-2]].text.rstrip().endswith((",", "，"))
                    )
                )
            )
            # A topical match in a different example is not itself a missing
            # rule. Look for a fronted qualification or a new matching term.
            fronted = re.match(r"^(?:if|when|unless|once|no|never|except)\b(?! you\b)", combined, re.I)
            local_rule = bool(nearby and hits and fronted and len(matched) >= 2)
            conditional = bool(hits and min(hits) <= DEPTH // 2 and contrast and novel and len(matched) >= 2)
            new_aspect = bool(
                linked
                and hits
                and len(novel) >= 2
                and len(aligned) >= 2
                and (contrast or min(hits) <= DEPTH // 2 or len(matched) >= 5 and len(group) <= 3)
            )
            temporal = bool(hits and timings and answers_when(timings, combined))
            usable = bool(anchored_tail or local_rule or conditional or new_aspect or temporal)
            justify = bool(
                temporal or anchored_tail or (len(facets) >= 2 and (local_rule or conditional or new_aspect))
            )
            score = (
                5 * int(contrast)
                + 3 * int(closing)
                + 2 * int(nearby)
                + 4 * int(linked)
                + 3 * len(novel)
                + 2 * len(matched)
                + len(aligned)
                - min(hits or [DEPTH]) / 4
            )
            yield dict(
                new_terms=len(novel),
                justify=justify,
                parent=pid,
                anchor=r["owner"],
                ids=group,
                clauses=aligned,
                score=score,
                rank=min(hits, default=None),
                outcome="pending" if usable else "no_incremental_signal",
                **(
                    {"criterion": "timed_event"}
                    if temporal and not (anchored_tail or local_rule or conditional or new_aspect)
                    else {}
                ),
            )


def active(cfg):
    return cfg.structural_passage_selection in PROFILES or (
        cfg.structural_passage_selection == "off" and cfg.structural_passage_budget != "legacy-v1"
    )


def proxy_limit(mode, tokens, justify):
    if mode == "fixed-4096":
        return 4096
    if mode == "adaptive-v3" and justify:
        return min(4096, max(2048, 256 * ((tokens + 255) // 256)))
    return 2048


def validation_limit(pack, cfg):
    """A receipt cannot authorize itself. Enforce actual length before use.

    Durable Acceptance independently re-derives full membership and the grant.
    """
    from citeweave.passage_blocks import serialized_limit

    markers = [r for r in pack.decisions if r.get("reason") == REVISION]
    if not markers:
        return 2048
    if (
        len(markers) != 1
        or not active(cfg)
        or cfg.structural_context_tokenizer != "local-bge-v1"
        or markers[0].get("profile") != cfg.structural_passage_selection
        or markers[0].get("budget") != cfg.structural_passage_budget
        or len(pack.prompt_json) > serialized_limit(pack, cfg)
        or not cfg.structural_context_tokenizer_path
    ):
        raise ValueError("invalid_passage_capacity")
    actual = count([pack.prompt_json], cfg.structural_context_tokenizer_path)[0]["bge"]
    limit = proxy_limit(cfg.structural_passage_budget, actual, True)
    if actual != pack.serialized_tokens or limit != markers[0].get("limit") or actual > limit:
        raise ValueError("invalid_passage_measurement")
    return limit


def join(used, members):
    """Insert missing lines only if existing rows retain their complete relative order."""
    positions = [i for i, e in enumerate(used) if e in members]
    if not positions:
        return used + members
    start, end = positions[0], positions[-1] + 1
    if used[start:end] != [e for e in members if e in used]:
        return None
    return used[:start] + members + used[end:]


def proof(base, query, ranked, cfg, cost, **details):
    return dict(
        reason=REVISION,
        profile=cfg.structural_passage_selection,
        budget=cfg.structural_passage_budget,
        limit=proxy_limit(cfg.structural_passage_budget, cost, True),
        ranked=ranked,
        query_sha256=sha256(query.encode()).hexdigest(),
        original_seeds=base.seed_child_ids,
        base_sha256=sha256(base.prompt_json.encode()).hexdigest(),
        **details,
    )


def capacity_control(repo, children, ranked, query, base, cfg):
    """Budget-only control. Keep seed admission fixed, vary final capacity alone."""
    candidates = {k: SimpleNamespace(document_id=children[k]["binding"].document_id) for k in ranked}
    chunks, wide = primary(repo, children, ranked, candidates, cfg, proxy=4096)
    previous = {s.evidence_id for s in base.spans}
    if wide.seed_child_ids != base.seed_child_ids or not previous < {s.evidence_id for s in wide.spans}:
        return None
    if cfg.structural_passage_budget == "adaptive-v3":
        added = " ".join(c.text for c in chunks if str(c.id) not in previous)
        if len(clauses(query)) < 2 or not DEPENDENCY.search(added) or not words(added) & words(query):
            return None
    receipt = proof(base, query, ranked, cfg, wide.serialized_tokens, capacity_only=True)
    return chunks, wide.model_copy(update=dict(decisions=wide.decisions + [receipt]))


def extend(repo, children, ranked, query, base, config, *, audit=None):
    from citeweave.passage_blocks import blocks

    block_mode = config.structural_passage_selection == BLOCKS
    profile = FACETS if block_mode else config.structural_passage_selection
    if (
        not active(config)
        or not query
        or not base.spans
        or base.degraded
        or len(repo.snapshot.bindings) != 1
        or not 1 <= len(ranked) <= 60
        or len(set(ranked)) != len(ranked)
        or not 1 <= len(base.seed_child_ids) <= (4 if base.evidence_mode == "single" else 6)
        or not set(base.seed_child_ids) <= set(ranked)
        or not config.structural_context_tokenizer_path
        or config.structural_context_tokenizer != "local-bge-v1"
    ):
        return None
    binding = repo.snapshot.bindings[0]
    if any(children[k]["parent"].confidence != "FALLBACK_PAGE" for k in base.seed_child_ids):
        return None
    if profile == "off":
        return capacity_control(repo, children, ranked, query, base, config)
    original = [s.evidence_id for s in base.spans]
    prior = set(original)
    if profile in {named_entries.PROFILE, named_entries.RANKED}:
        atoms, candidates = named_entries.entries(
            repo,
            children,
            ranked,
            base.seed_child_ids,
            prior,
            query,
            binding.version_id,
            audit,
            linked=profile == named_entries.RANKED,
        )
        if not candidates:
            return None
        return admit(candidates, atoms, base, query, ranked, config, binding, audit)
    regions = source_regions(children, ranked, base.seed_child_ids, profile == "retain-local-v3")
    if not regions:
        return None
    # Entire non-seed windows can be skipped at the read cap. A seed window
    # is never silently shortened to make room for a new region.
    wanted = set(prior)
    for pid, r in list(regions.items()):
        if len(wanted | r["selected"]) > READ_CAP and r["owner"] not in base.seed_child_ids:
            if audit is not None:
                audit.setdefault("read_limit_skips", []).append(pid)
            del regions[pid]
        else:
            wanted.update(r["selected"])
    if audit is not None:
        audit.update(read=sorted(wanted), windows={pid: sorted(r["selected"]) for pid, r in regions.items()})
    if len(wanted) > READ_CAP:
        if audit is not None:
            audit["fallback"] = "read_cap"
        return None
    atoms = repo.atoms(wanted)
    if atoms.keys() != wanted or not all(
        physical(r["selected"], atoms, binding.version_id) for r in regions.values()
    ):
        return None
    structured = profile in {
        passage_units.PROFILE,
        CONDITIONS,
        UNITS,
        EXAMPLES,
        EDGES,
        LINKS,
        LOOKUPS,
        REFERENCES,
        RELATED,
        OPERANDS,
        FACETS,
    }
    if structured:
        passage_units.discover(regions, repo, children, ranked, atoms, prior, binding.version_id, audit)
        if profile in {UNITS, EXAMPLES, EDGES, LINKS, LOOKUPS, REFERENCES, RELATED, OPERANDS, FACETS}:
            from citeweave.passage_boundaries import extra_rules

            extra_rules(regions, repo, children, ranked, atoms, binding.version_id, query, audit)
        for r in regions.values():
            r["owner_rank"] = ranked.index(r["owner"]) + 1
    if profile == INTERIOR:
        from citeweave.passage_interior import interiors

        candidates = interiors(regions, atoms, prior, query)
    elif profile == SECTION_COMMAND:
        from citeweave.passage_section_command import page_examples

        candidates = page_examples(children, ranked, regions, atoms, prior, query)
    elif profile in {RECORDS, LINKED_EXAMPLES}:
        from citeweave.passage_linked_examples import examples
        from citeweave.passage_records import close_records

        build = examples if profile == LINKED_EXAMPLES else close_records
        candidates = build(repo, children, ranked, regions, atoms, prior, query, binding.version_id, audit)
    else:
        candidates = proposals(
            regions,
            atoms,
            prior,
            query,
            structured=structured,
            conditions=profile
            in {CONDITIONS, UNITS, EXAMPLES, EDGES, LINKS, LOOKUPS, REFERENCES, RELATED, OPERANDS, FACETS},
        )
    if profile in {UNITS, EXAMPLES, EDGES, LINKS, LOOKUPS, REFERENCES, RELATED, OPERANDS, FACETS}:
        from itertools import chain

        from citeweave.passage_boundaries import offers

        candidates = chain(candidates, offers(regions, atoms, prior, query))
        if profile in {EXAMPLES, EDGES, LINKS, LOOKUPS, REFERENCES, RELATED, OPERANDS, FACETS}:
            from citeweave.passage_examples import more
            from citeweave.passage_qualifiers import detached_supported

            candidates = (
                p
                for p in candidates
                if p["outcome"] != "pending" or detached_supported(p, query, atoms, prior)
            )

            candidates = chain(candidates, more(regions, atoms, prior, query))
            from citeweave.passage_examples import option_context

            item = option_context(repo, children, ranked, atoms, binding.version_id, query, prior, audit)
            if item:
                candidates = chain(candidates, [item])
            if profile in {EDGES, LINKS, LOOKUPS, REFERENCES, RELATED, OPERANDS, FACETS}:
                from citeweave.passage_edges import edges

                candidates = chain(candidates, edges(regions, children, atoms, prior, query))
            if profile in {LINKS, LOOKUPS, REFERENCES, RELATED, OPERANDS, FACETS}:
                from citeweave.passage_links import supplements

                candidates = chain(
                    candidates,
                    supplements(
                        repo, children, ranked, regions, atoms, prior, query, binding.version_id, audit
                    ),
                )
            if profile in {LOOKUPS, REFERENCES, RELATED, OPERANDS, FACETS}:
                from citeweave.passage_lookups import lookups

                candidates = chain(candidates, lookups(children, regions, atoms, prior, query))
            if profile in {REFERENCES, RELATED, OPERANDS, FACETS}:
                from citeweave.passage_references import references

                candidates = chain(candidates, references(regions, atoms, prior, query))
            if profile in {RELATED, OPERANDS, FACETS}:
                from citeweave.passage_related import related

                candidates = chain(
                    candidates,
                    related(repo, children, ranked, regions, atoms, prior, query, binding.version_id, audit),
                )
            if profile in {OPERANDS, FACETS}:
                from citeweave.passage_operands import operands

                candidates = chain(candidates, operands(children, regions, atoms, prior, query))
                if profile == FACETS:
                    from citeweave.passage_facets import facets

                    candidates = chain(
                        candidates,
                        facets(
                            repo, children, ranked, regions, atoms, prior, query, binding.version_id, audit
                        ),
                    )
                    if block_mode:
                        candidates = chain(
                            candidates,
                            blocks(repo, children, ranked, atoms, prior, query, binding.version_id, audit),
                        )
    return admit(candidates, atoms, base, query, ranked, config, binding, audit)


def admit(candidates, atoms, base, query, ranked, config, binding, audit):
    """Every selector uses the same bounded admission, measurement and replay."""
    from citeweave.passage_blocks import EXTRA_LIMIT, closes_pair
    from citeweave.passage_operands import eligible_operand

    original = [s.evidence_id for s in base.spans]
    block_mode = config.structural_passage_selection == BLOCKS
    profile = FACETS if block_mode else config.structural_passage_selection
    pending = sorted(
        candidates,
        key=lambda p: (-p["score"], p["ids"]),
    )
    if audit is not None:
        audit["offers"] = pending
    used = list(original)
    selected = []
    anchors = list(base.seed_child_ids)
    cost = base.serialized_tokens
    spans = list(base.spans)
    value = json.loads(base.prompt_json)
    if set(value) != {"sources", "source_gaps", "evidence"}:
        return None
    extent = union_chars(atoms[e] for e in used)
    attempts = 0
    for p in pending:
        if p["outcome"] != "pending":
            continue
        extra = [e for e in p["ids"] if e not in used]
        anchor = p["anchor"]
        if not extra or any((set(p["ids"]) & set(a["ids"])) for a in selected):
            p["outcome"] = "already_covered"
            continue
        if len(selected) >= MAX_ADDED or attempts >= 24:
            p["outcome"] = "proposal_limit"
            continue
        continuation = p.get("continuation")
        required = [anchor] if not continuation else [anchor, continuation["anchor"]]
        original_six = len(base.seed_child_ids) == 6
        extra_clock = (
            profile in {RELATED, OPERANDS, FACETS}
            and len(anchors) == 6
            and original_six
            and p.get("unit") == "clocked_records"
        )
        use_operand = (
            profile in {OPERANDS, FACETS}
            and original_six
            and (
                (len(anchors) == 6 and eligible_operand(p, anchors) and len(extra) == len(p["ids"]))
                or (len(anchors) == 7 and set(required) <= set(base.seed_child_ids))
            )
        )
        final_block = (
            block_mode
            and original_six
            and len(anchors) == 7
            and anchor not in anchors
            and len(extra) == len(p["ids"])
            and closes_pair(p)
            and any(eligible_operand(row, base.seed_child_ids) for row in selected)
        )
        extra_entry = profile == named_entries.RANKED and p.get("unit") == "named_entry"
        allowed = 8 if final_block else 7 if extra_clock or use_operand or extra_entry else 6
        if len(set(required).union(anchors)) > allowed:
            p["outcome"] = "anchor_limit"
            continue
        after = extent + sum(len(atoms[e].text) for e in extra)
        if (
            len(used) + len(extra) > 96
            or after - base.seed_chars > EXTRA_CHARACTERS
            or after != union_chars(atoms[e] for e in used + extra)
        ):
            p["outcome"] = "atom_or_char_limit_or_overlap"
            continue
        candidate = join(used, p["ids"])
        if candidate is None:
            p["outcome"] = "would_reorder_existing_spans"
            continue
        proposal = {
            **value,
            "evidence": [
                dict(label=f"E{n}", source="S1", text=atoms[e].text) for n, e in enumerate(candidate, 1)
            ],
        }
        payload = json.dumps(proposal, ensure_ascii=False, separators=(",", ":"))
        if len(payload) > (EXTRA_LIMIT if final_block else 6400):
            p["outcome"] = "serialized_limit"
            continue
        attempts += 1
        p["bge"] = count([payload], config.structural_context_tokenizer_path)[0]["bge"]
        p["limit"] = proxy_limit(config.structural_passage_budget, p["bge"], p["justify"])
        if p["bge"] > p["limit"]:
            p["outcome"] = "token_limit"
            continue
        p["outcome"] = "selected"
        selected.append(p)
        anchors.extend(key for key in required if key not in anchors)
        for eid in extra:
            owner = continuation if continuation and eid in continuation["ids"] else p
            spans.append(
                PackSpan(
                    label=f"E{candidate.index(eid) + 1}",
                    evidence_id=eid,
                    document_id=binding.document_id,
                    version_id=binding.version_id,
                    parent_id=owner["parent"],
                    seed_child_id=owner["anchor"],
                    origin="sibling",
                    cross_page=False,
                    budget_before=extent,
                    budget_after=after,
                )
            )
        by_id = {s.evidence_id: s for s in spans}
        used = candidate
        spans = [by_id[e].model_copy(update=dict(label=f"E{i}")) for i, e in enumerate(used, 1)]
        extent, cost, value, encoded = after, p["bge"], proposal, payload
    if not selected:
        return None
    receipt = proof(
        base,
        query,
        ranked,
        config,
        cost,
        windows_read=len(atoms),
        selected=selected,
        offers_sha256=sha256(json.dumps(pending, sort_keys=True).encode()).hexdigest(),
    )
    updated = base.model_copy(
        update=dict(
            seed_child_ids=anchors,
            spans=spans,
            prompt_json=encoded,
            serialized_chars=len(encoded),
            serialized_tokens=cost,
            added_chars=extent - base.seed_chars,
            decisions=base.decisions + [receipt],
        )
    )
    return [atoms[e] for e in used], updated


def primary(
    repo,
    children,
    order,
    candidates,
    config,
    *,
    model=None,
    atoms=None,
    degraded=None,
    reason=None,
    parent_expansion=True,
    proxy=2048,
):
    """Single implementation of the existing ordinary selection path for replay and commit."""
    return select_evidence(
        order,
        candidates,
        {i: children[i] for i in order},
        repo,
        ContextTokenizer(model),
        degraded,
        reason,
        seed_atoms=atoms,
        parent_expansion=parent_expansion,
        ordinary_final_proxy=proxy,
        fallback_line_continuation=config.structural_fallback_line_continuation,
        fallback_paragraph_completion=config.structural_fallback_paragraph_completion,
        paragraph_budget_order=config.structural_paragraph_budget_order,
        fallback_open_boundary_completion=config.structural_fallback_open_boundary_completion,
        fallback_labelled_branch_completion=(
            parent_expansion
            and config.structural_fallback_paragraph_completion
            and config.structural_fallback_labelled_branch_completion
        ),
        native_parent_completion=config.structural_native_parent_completion,
        native_source_identity=config.structural_native_source_identity,
    )


def verify(repo, pack, query, config):
    receipts = [d for d in pack.decisions if d.get("reason") == REVISION]
    if not receipts:
        return
    if (
        len(receipts) != 1
        or not active(config)
        or config.structural_context_tokenizer != "local-bge-v1"
        or config.structural_ranked_paragraph_completion
        or config.structural_source_corridor_sentence_completion
        or config.structural_fallback_markdown_page_opening
    ):
        raise ValueError("retention_not_enabled")
    ranked = receipts[0]["ranked"]
    if (
        not isinstance(ranked, list)
        or not 1 <= len(ranked) <= min(60, config.structural_rerank_pool_size)
        or not all(isinstance(e, str) for e in ranked)
        or len(set(ranked)) != len(ranked)
    ):
        raise ValueError("retention_rank_identity")
    children = repo.children(set(ranked))
    candidates = {k: SimpleNamespace(document_id=children[k]["binding"].document_id) for k in ranked}
    _, base = primary(repo, children, ranked, candidates, config)
    rebuilt = extend(repo, children, ranked, query, base, config)
    # A lexical-query receipt is attached by the conversation adapter after retrieval.
    decisions = [d for d in pack.decisions if d.get("reason") != "lexical_query_plan_v1"]
    if rebuilt is None or rebuilt[1] != pack.model_copy(update={"decisions": decisions}):
        raise ValueError("retention_identity_conflict")
